"""Persistent adapter (stdlib sqlite3) and the in-memory adapter, same method surface.

Each write runs in BEGIN IMMEDIATE: state is replayed from the event rows, the core decides,
the event row is inserted and COMMIT happens. Any exception rolls back. WAL + synchronous=FULL
gives crash durability for committed writes; an uncommitted write leaves no row.
"""
import json
import sqlite3

from board_core import Board, append, ack, apply, decide_append, decide_ack, read, replay


class MemoryBoard:
    def __init__(self, board=None):
        self.b = board or Board()

    def append(self, sender, key, recipient, kind, body, at, task_id="", reply_to=0):
        return append(self.b, sender, key, recipient, kind, body, at, task_id, reply_to)

    def ack(self, message_id, recipient, note, at):
        return ack(self.b, message_id, recipient, note, at)

    def read(self, recipient, cursor, limit, include_acked=False, direction="asc"):
        return read(self.b, recipient, cursor, limit, include_acked, direction)

    def events(self):
        return list(self.b.log)


class SqliteBoard:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, record TEXT NOT NULL)")

    def close(self):
        self.db.close()

    def events(self):
        return [json.loads(r) for (r,) in self.db.execute("SELECT record FROM events ORDER BY seq")]

    def _txn(self, decide):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            plan = decide(replay(self.events()))
            if plan.write:
                self.db.execute("INSERT INTO events (record) VALUES (?)", (json.dumps(plan.event),))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return plan.outcome

    def append(self, sender, key, recipient, kind, body, at, task_id="", reply_to=0):
        return self._txn(lambda b: decide_append(b, sender, key, recipient, kind, body, at, task_id, reply_to))

    def ack(self, message_id, recipient, note, at):
        return self._txn(lambda b: decide_ack(b, message_id, recipient, note, at))

    def read(self, recipient, cursor, limit, include_acked=False, direction="asc"):
        return read(replay(self.events()), recipient, cursor, limit, include_acked, direction)

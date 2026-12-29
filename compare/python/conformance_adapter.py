"""Conformance adapter for conformance/mailbox.jsonl, on the sqlite adapter. Usage: conformance_adapter.py DB_PATH < ops.jsonl

One operation array per line in (bare or {"op": [...]}), one JSON value out. "reopen" closes the sqlite connection and opens the file again.
NOT_FOUND maps to COORDINATION_MESSAGE_NOT_FOUND, the same wire name the Blood adapter prints.
"""
import json
import sys

from board_core import BoardError
from sqlite_board import SqliteBoard


def run(db, t, at):
    op = t[0]
    if op == "post":
        o = db.append(t[1], t[2], t[3], "note", t[4], at)
        return [o["sequence"], o["duplicate"]]
    if op == "read":
        p = db.read(t[1], t[2], t[3], t[4], t[5])
        return [[it["message"].sequence for it in p["items"]], p["next_cursor"], p["has_more"]]
    if op == "ack":
        return db.ack(t[1], t[2], "", at)["duplicate"]
    raise ValueError(f"unknown op {op}")


def main(path):
    db = SqliteBoard(path)
    at = 0
    for line in sys.stdin:
        if not line.strip():
            continue
        at += 1
        v = json.loads(line)
        t = v["op"] if isinstance(v, dict) else v  # bare array or {"op": array}
        if t[0] == "reopen":
            db.close()
            db = SqliteBoard(path)
            out = True
        else:
            try:
                out = run(db, t, at)
            except BoardError as e:
                out = "COORDINATION_MESSAGE_NOT_FOUND" if e.code == "NOT_FOUND" else str(e)
        print(json.dumps(out), flush=True)
    db.close()


if __name__ == "__main__":
    main(sys.argv[1])

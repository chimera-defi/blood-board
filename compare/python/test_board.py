"""Same cases as src/board_tests.blood, run against the in-memory and the sqlite adapters."""
import os
import sqlite3
import tempfile
import unittest

from board_core import BoardError, Board, apply, decide_append
from sqlite_board import MemoryBoard, SqliteBoard


def post(s, sender, key, recipient, body, at, kind="note", task_id="", reply_to=0):
    try:
        o = s.append(sender, key, recipient, kind, body, at, task_id, reply_to)
        return f"{o['sequence']}:{str(o['duplicate']).lower()}:{o['at']}"
    except BoardError as e:
        return str(e)


def take(s, message_id, who, note, at):
    try:
        o = s.ack(message_id, who, note, at)
        flag = ":ignored" if o["requested_note_ignored"] else ""
        return f"{o['at']}:{str(o['duplicate']).lower()}{flag}"
    except BoardError as e:
        return str(e)


def show(p):
    parts = [f"{it['message'].sequence}{'*' if it['acked'] else ''}" for it in p["items"]]
    return " ".join(parts) + f" | next={p['next_cursor']}"


def page(s, who, after, limit, include=False):
    return show(s.read(who, after, limit, include))


def filled(n):
    return "x" * n


class BoardCases:
    """Subclasses supply self.make() -> store with append/ack/read/events and snapshot via MemoryBoard(replay)."""

    def make(self):
        raise NotImplementedError

    def test_sequences_are_strictly_increasing_from_1(self):
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 10), "1:false:10")
        self.assertEqual(post(b, "alice", "k2", "bob", "again", 11), "2:false:11")
        self.assertEqual(post(b, "bob", "k3", "alice", "yes", 12), "3:false:12")

    def test_blank_or_missing_required_fields_are_rejected(self):
        b = self.make()
        self.assertEqual(post(b, "  ", "k", "bob", "x", 1), "INVALID sender: blank")
        self.assertEqual(post(b, "alice", "", "bob", "x", 1), "INVALID key: blank")
        self.assertEqual(post(b, "alice", "k", " ", "x", 1), "INVALID recipient: blank")
        self.assertEqual(post(b, "alice", "k", "bob", "\t", 1), "INVALID body: blank")
        self.assertEqual(post(b, "alice", "k", "bob", "x", 1, kind=" "), "INVALID kind: blank")
        self.assertEqual(len(b.events()), 0)

    def test_field_limits_are_in_bytes_inclusive(self):
        b = self.make()
        self.assertEqual(post(b, filled(64), "k", "bob", "x", 1), "1:false:1")
        self.assertEqual(post(b, filled(65), "k", "bob", "x", 1), "INVALID sender: over limit")
        self.assertEqual(post(b, "alice", filled(128), "bob", "x", 1), "2:false:1")
        self.assertEqual(post(b, "alice", filled(129), "bob", "x", 1), "INVALID key: over limit")
        self.assertEqual(post(b, "alice", "k3", filled(64), "x", 1), "3:false:1")
        self.assertEqual(post(b, "alice", "k4", filled(65), "x", 1), "INVALID recipient: over limit")
        self.assertEqual(post(b, "alice", "k5", "bob", filled(4000), 1), "4:false:1")
        self.assertEqual(post(b, "alice", "k6", "bob", filled(4001), 1), "INVALID body: over limit")
        self.assertEqual(post(b, "alice", "k7", "bob", "x", 1, kind=filled(65)), "INVALID kind: over limit")
        self.assertEqual(post(b, "alice", "k8", "bob", "x", 1, task_id=filled(129)), "INVALID task_id: over limit")
        self.assertEqual(post(b, "alice", "k9", "bob", "x", 1, task_id=filled(128)), "5:false:1")

    def test_retry_with_same_content_returns_original_and_writes_nothing(self):
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 10), "1:false:10")
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 99), "1:true:10")
        self.assertEqual(len(b.events()), 1)

    def test_same_key_with_any_different_content_is_conflict_and_writes_nothing(self):
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 10), "1:false:10")
        self.assertEqual(post(b, "alice", "k1", "carol", "hi", 11), "IDEMPOTENCY_CONFLICT")
        self.assertEqual(post(b, "alice", "k1", "bob", "hey", 11), "IDEMPOTENCY_CONFLICT")
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 11, task_id="t1"), "IDEMPOTENCY_CONFLICT")
        self.assertEqual(len(b.events()), 1)
        self.assertEqual(page(b, "bob", 0, 10, True), "1 | next=1")

    def test_same_key_from_another_sender_is_independent(self):
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 10), "1:false:10")
        self.assertEqual(post(b, "carol", "k1", "bob", "hi", 11), "2:false:11")

    def test_retry_after_ack_is_still_duplicate_with_original_time(self):
        b = self.make()
        post(b, "alice", "k1", "bob", "hi", 10)
        self.assertEqual(take(b, 1, "bob", "", 20), "20:false")
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 99), "1:true:10")
        self.assertEqual(page(b, "bob", 0, 10, True), "1* | next=1")

    def test_read_is_ascending_and_strictly_after_cursor(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "alice", "b", "bob", "2", 1)
        post(b, "alice", "c", "bob", "3", 1)
        self.assertEqual(page(b, "bob", 0, 2), "1 2 | next=2")
        self.assertEqual(page(b, "bob", 2, 2), "3 | next=3")
        self.assertEqual(page(b, "bob", 1, 10), "2 3 | next=3")
        self.assertEqual(page(b, "carol", 0, 10), " | next=0")

    def test_empty_page_keeps_cursor(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        self.assertEqual(page(b, "bob", 1, 10), " | next=1")
        self.assertEqual(page(b, "bob", 7, 10), " | next=7")

    def test_limit_is_clamped_to_1_through_100(self):
        b = self.make()
        for i in range(101):
            post(b, "alice", f"k{i}", "bob", "m", 1)
        self.assertEqual(page(b, "bob", 0, 0), "1 | next=1")
        self.assertEqual(len(b.read("bob", 0, 500)["items"]), 100)
        self.assertEqual(b.read("bob", 0, 500)["next_cursor"], 100)

    def test_reads_hide_acked_messages_unless_include_acked(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "alice", "b", "bob", "2", 1)
        self.assertEqual(take(b, 1, "bob", "", 5), "5:false")
        self.assertEqual(page(b, "bob", 0, 10), "2 | next=2")
        self.assertEqual(page(b, "bob", 0, 10, True), "1* 2 | next=2")

    def test_reading_never_acks(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        page(b, "bob", 0, 10, True)
        self.assertEqual(take(b, 1, "bob", "", 5), "5:false")

    def test_ack_by_non_recipient_or_unknown_id_is_not_found(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        self.assertEqual(take(b, 1, "carol", "", 5), "NOT_FOUND")
        self.assertEqual(take(b, 1, "alice", "", 5), "NOT_FOUND")
        self.assertEqual(take(b, 99, "bob", "", 5), "NOT_FOUND")
        self.assertEqual(take(b, 0, "bob", "", 5), "NOT_FOUND")
        self.assertEqual(page(b, "bob", 0, 10, True), "1 | next=1")

    def test_ack_is_first_wins_repeat_is_duplicate_different_note_is_flagged(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        self.assertEqual(take(b, 1, "bob", "seen", 20), "20:false")
        self.assertEqual(take(b, 1, "bob", "seen", 30), "20:true")
        self.assertEqual(take(b, 1, "bob", "other", 40), "20:true:ignored")
        self.assertEqual(take(b, 1, "bob", "", 50), "20:true:ignored")
        self.assertEqual(take(b, 1, "bob", filled(1001), 50), "INVALID note: over limit")
        self.assertEqual(len(b.events()), 2)

    def test_read_desc_starts_newest_first_and_pages_back_with_has_more(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "alice", "b", "bob", "2", 1)
        post(b, "alice", "c", "bob", "3", 1)
        p = b.read("bob", 0, 2, False, "desc")
        self.assertEqual([it["message"].sequence for it in p["items"]], [3, 2])
        self.assertEqual((p["next_cursor"], p["has_more"]), (2, True))
        q = b.read("bob", 2, 2, False, "desc")
        self.assertEqual((q["items"][0]["message"].sequence, q["next_cursor"], q["has_more"]), (1, 1, False))
        self.assertEqual(page(b, "bob", 0, 10), "1 2 3 | next=3")
        self.assertEqual(show(b.read("bob", 1, 10, False, "desc")), " | next=1")

    def test_read_asc_sets_has_more_until_last_visible_message(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "alice", "b", "bob", "2", 1)
        p = b.read("bob", 0, 1)
        self.assertEqual((show(p), p["has_more"]), ("1 | next=1", True))
        q = b.read("bob", 1, 1)
        self.assertEqual((show(q), q["has_more"]), ("2 | next=2", False))

    def test_has_more_ignores_acked_messages_unless_include_acked(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "alice", "b", "bob", "2", 1)
        take(b, 2, "bob", "", 5)
        self.assertFalse(b.read("bob", 0, 1)["has_more"])
        self.assertTrue(b.read("bob", 0, 1, True)["has_more"])

    def test_reply_to_must_name_message_replier_sent_or_received(self):
        b = self.make()
        post(b, "alice", "a", "bob", "hi", 1)
        self.assertEqual(post(b, "bob", "r1", "alice", "hey", 2, reply_to=1), "2:false:2")
        self.assertEqual(post(b, "carol", "r2", "alice", "hey", 2, reply_to=1), "BAD_REPLY_TO")
        self.assertEqual(post(b, "bob", "r3", "alice", "hey", 2, reply_to=99), "BAD_REPLY_TO")
        self.assertEqual(len(b.events()), 2)

    def test_replay_rebuilds_identical_reads_sequences_acks_and_idempotency(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        post(b, "bob", "b", "alice", "2", 2)
        post(b, "alice", "c", "bob", "3", 3, reply_to=2)
        post(b, "alice", "a", "bob", "1", 4)
        post(b, "alice", "a", "carol", "1", 4)
        take(b, 1, "bob", "ok", 5)
        take(b, 1, "bob", "ok", 6)
        r = MemoryBoard(_replayed(b.events()))
        self.assertEqual(page(b, "bob", 0, 10, True), page(r, "bob", 0, 10, True))
        self.assertEqual(page(b, "alice", 0, 10, True), page(r, "alice", 0, 10, True))
        self.assertEqual(page(r, "bob", 0, 10, True), "1* 3 | next=3")
        self.assertEqual(len(r.events()), len(b.events()))
        self.assertEqual(post(r, "alice", "a", "bob", "1", 9), "1:true:1")
        self.assertEqual(post(r, "alice", "a", "carol", "1", 9), "IDEMPOTENCY_CONFLICT")
        self.assertEqual(post(r, "alice", "z", "bob", "new", 9), "4:false:9")
        self.assertEqual(take(r, 1, "bob", "ok", 9), "5:true")


def _replayed(events):
    from board_core import replay
    return replay(events)


class MemoryBoardCases(BoardCases, unittest.TestCase):
    def make(self):
        return MemoryBoard()

    def test_replay_of_memory_board_has_same_events(self):
        b = self.make()
        post(b, "alice", "a", "bob", "1", 1)
        self.assertEqual(MemoryBoard(_replayed(b.events())).events(), b.events())


class SqliteBoardCases(BoardCases, unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "board.db")

    def make(self):
        board = SqliteBoard(self.path)
        self.addCleanup(board.close)
        return board

    def test_state_survives_reopen_and_duplicates_still_hold(self):
        b = self.make()
        post(b, "alice", "k1", "bob", "hi", 10)
        take(b, 1, "bob", "", 20)
        b.db.close()
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 99), "1:true:10")
        self.assertEqual(page(b, "bob", 0, 10, True), "1* | next=1")
        self.assertEqual(post(b, "alice", "k2", "bob", "next", 30), "2:false:30")

    def test_uncommitted_write_leaves_no_row(self):
        b = self.make()
        post(b, "alice", "k1", "bob", "hi", 10)
        b.db.close()
        raw = sqlite3.connect(self.path, isolation_level=None)
        raw.execute("BEGIN IMMEDIATE")
        raw.execute("INSERT INTO events (record) VALUES ('{\"op\":\"append\"}')")
        raw.close()
        b = self.make()
        self.assertEqual(len(b.events()), 1)
        self.assertEqual(post(b, "alice", "k2", "bob", "next", 11), "2:false:11")

    def test_rejected_write_rolls_back_and_writes_nothing(self):
        b = self.make()
        self.assertEqual(post(b, "alice", "k1", "bob", "hi", 10), "1:false:10")
        self.assertEqual(post(b, "alice", "k1", "carol", "hi", 10), "IDEMPOTENCY_CONFLICT")
        self.assertEqual(len(b.events()), 1)

    def test_bad_reply_to_writes_nothing(self):
        b = self.make()
        self.assertEqual(post(b, "carol", "r", "alice", "hey", 2, reply_to=5), "BAD_REPLY_TO")
        self.assertEqual(len(b.events()), 0)


if __name__ == "__main__":
    unittest.main()

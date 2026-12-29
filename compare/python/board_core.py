"""Pure core, same semantics as src/core.blood. No clock, storage or I/O: the caller passes `at`."""
from dataclasses import dataclass, field

LIMITS = {"sender": 64, "key": 128, "recipient": 64, "kind": 64, "body": 4000, "task_id": 128}
NOTE_LIMIT = 1000


class BoardError(Exception):
    def __init__(self, code, field_name="", reason=""):
        self.code, self.field_name, self.reason = code, field_name, reason
        super().__init__(str(self))

    def __str__(self):
        return f"INVALID {self.field_name}: {self.reason}" if self.code == "INVALID" else self.code


@dataclass
class Message:
    sequence: int
    sender: str
    key: str
    recipient: str
    kind: str
    body: str
    task_id: str
    reply_to: int
    created_at: int


@dataclass
class Board:
    log: list = field(default_factory=list)
    messages: list = field(default_factory=list)
    scopes: dict = field(default_factory=dict)
    acks: dict = field(default_factory=dict)  # message sequence -> (note, at)


@dataclass
class Plan:
    write: bool
    outcome: dict
    event: dict


def _check(name, value, max_bytes):
    if value.strip() == "":
        raise BoardError("INVALID", name, "blank")
    if len(value.encode("utf-8")) > max_bytes:
        raise BoardError("INVALID", name, "over limit")


def _scope(sender, key):
    return f"{len(sender.encode())}:{sender}:{key}"


def decide_append(b, sender, key, recipient, kind, body, at, task_id="", reply_to=0):
    for name, value in (("sender", sender), ("key", key), ("recipient", recipient), ("kind", kind), ("body", body)):
        _check(name, value, LIMITS.get(name, 4000))
    if task_id:
        _check("task_id", task_id, LIMITS["task_id"])
    if reply_to != 0:
        if not 1 <= reply_to <= len(b.messages):
            raise BoardError("BAD_REPLY_TO")
        parent = b.messages[reply_to - 1]
        if parent.sender != sender and parent.recipient != sender:
            raise BoardError("BAD_REPLY_TO")
    seq = b.scopes.get(_scope(sender, key))
    if seq is not None:
        old = b.messages[seq - 1]
        if (old.recipient, old.kind, old.body, old.task_id, old.reply_to) != (recipient, kind, body, task_id, reply_to):
            raise BoardError("IDEMPOTENCY_CONFLICT")
        return Plan(False, {"id": seq, "sequence": seq, "at": old.created_at, "duplicate": True,
                            "requested_note_ignored": False}, {})
    seq = len(b.messages) + 1
    event = {"op": "append", "sequence": seq, "sender": sender, "key": key, "recipient": recipient,
             "kind": kind, "body": body, "task_id": task_id, "reply_to": reply_to, "at": at, "note": ""}
    return Plan(True, {"id": seq, "sequence": seq, "at": at, "duplicate": False, "requested_note_ignored": False}, event)


def decide_ack(b, message_id, recipient, note, at):
    _check("recipient", recipient, LIMITS["recipient"])
    if len(note.encode()) > NOTE_LIMIT:
        raise BoardError("INVALID", "note", "over limit")
    if message_id < 1 or message_id > len(b.messages) or b.messages[message_id - 1].recipient != recipient:
        raise BoardError("NOT_FOUND")
    if message_id in b.acks:
        prev_note, prev_at = b.acks[message_id]
        return Plan(False, {"id": message_id, "sequence": message_id, "at": prev_at, "duplicate": True,
                            "requested_note_ignored": prev_note != note}, {})
    event = {"op": "ack", "sequence": message_id, "sender": "", "key": "", "recipient": recipient,
             "kind": "", "body": "", "task_id": "", "reply_to": 0, "at": at, "note": note}
    return Plan(True, {"id": message_id, "sequence": message_id, "at": at, "duplicate": False,
                       "requested_note_ignored": False}, event)


def apply(b, e):
    if e["op"] == "append":
        b.scopes[_scope(e["sender"], e["key"])] = e["sequence"]
        b.messages.append(Message(e["sequence"], e["sender"], e["key"], e["recipient"], e["kind"],
                                  e["body"], e["task_id"], e["reply_to"], e["at"]))
    else:
        b.acks[e["sequence"]] = (e["note"], e["at"])
    b.log.append(e)


def replay(events):
    b = Board()
    for e in events:
        apply(b, dict(e))
    return b


def append(b, sender, key, recipient, kind, body, at, task_id="", reply_to=0):
    plan = decide_append(b, sender, key, recipient, kind, body, at, task_id, reply_to)
    if plan.write:
        apply(b, plan.event)
    return plan.outcome


def ack(b, message_id, recipient, note, at):
    plan = decide_ack(b, message_id, recipient, note, at)
    if plan.write:
        apply(b, plan.event)
    return plan.outcome


def read(b, recipient, cursor, limit, include_acked=False, direction="asc"):
    """Asc: sequence > cursor. Desc: sequence < cursor, cursor 0 means newest first. Same rules as src/core.blood."""
    n = min(max(limit, 1), 100)
    ln = len(b.messages)
    hi = ln if cursor == 0 or cursor > ln else cursor - 1
    seqs = range(max(1, cursor + 1), ln + 1) if direction == "asc" else range(hi, 0, -1)
    items = []
    more = False
    for s in seqs:
        m = b.messages[s - 1]
        if m.recipient != recipient:
            continue
        acked = s in b.acks
        if acked and not include_acked:
            continue
        if len(items) == n:
            more = True
            break
        items.append({"message": m, "acked": acked, "acked_at": b.acks[s][1] if acked else 0})
    next_cursor = items[-1]["message"].sequence if items else cursor
    return {"items": items, "next_cursor": next_cursor, "has_more": more}

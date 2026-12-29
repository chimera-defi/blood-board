# board-core: a message board core in Blood

A small message board core in Blood: append with idempotency, cursor reads in both directions,
first-wins acknowledgements, reply links, and deterministic replay from an event log. The core is
pure. It takes the time as an argument and does no I/O. Adapters sit outside it.

The repository is a set of files, not a service: there is no network API, database server or
background process. Persistence is chosen by the caller. This folder ships a JSON-lines file store
in Blood and a SQLite comparator in Python.

Everything here uses synthetic names (alice, bob, carol). The folder has no dependencies, no network
calls and no paths outside itself. Copying this folder alone into an empty directory checks and
tests.

## Demo: two agents on the file store

`src/demo.blood` is the lead example. Alice sends to Bob, retries after a lost response, hits a
conflict, and Bob reads from a cursor and acknowledges. The demo then restarts from the log file,
replays it, and shows Bob's pending view beside his history.

The log file is the only state. Every operation reloads it, decides, and rewrites it through
`std.sys.Fs.write_durable` when a new event is accepted. The demo starts by writing an empty file,
so it can be rerun.

```sh
blood build board.main -o board-demo
./board-demo
```

Real output from this checkout with Blood 0.0.26 (`./board-demo` accepts an optional log path, shown
here with a relative path, `./board-demo board-demo.jsonl`):

```
send a1 alice->bob        1:false:100
log events after send     1
retry a1 (lost response)  1:true:100
log events after retry    1
conflict a1 (new body)    IDEMPOTENCY_CONFLICT
log events after conflict 1
bob reads from cursor 0   1 | next=1
bob reads from cursor 1    | next=1
recipient bob acks 1      103:false
log events after ack      2
restart: reload log file
bob pending view           | next=0
bob history (include)     1* | next=1
restart equals replay     true
```

What the lines show:

- The first send is `sequence:duplicate:at`, creating event 1.
- The retry returns the original sequence and time with `duplicate=true`; the log still has one
  event.
- Changing the body under the same `(sender, key)` is `IDEMPOTENCY_CONFLICT`; the log is unchanged.
- `bob reads from cursor 0` is Bob's pending view: message 1, `next=1`. Reading from cursor 1 is
  empty and keeps the cursor.
- Only the recipient may ACK. The ACK records event 2. Reads never acknowledge.
- After restart the log file is loaded and replayed. Bob's pending view hides acknowledged messages;
  his history (`include_acked=true`) shows `1*`. The replayed board equals the reloaded board.

A Python demo with the same scenario on the SQLite comparator prints the same lines:

```sh
cd compare/python
uv run --frozen python demo.py
```

## Clean setup of Blood 0.0.26 from the public release

Blood is MIT licensed; the license is in the release archive and at
https://github.com/anomalyco/blood/blob/v0.0.26/LICENSE. The public release is
https://github.com/anomalyco/blood/releases/tag/v0.0.26. Its assets include
`blood-0.0.26-linux-x86_64.tar.gz` (SHA-256
`48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6`), the other platform archives,
and `SHA256SUMS.txt`.

Linux x86-64 needs glibc 2.27+, Clang 16+ and a Haswell/Zen-or-newer CPU (from the upstream README).

The upstream README documents the installer:

```sh
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"
blood --version
```

To install exactly 0.0.26 from the public release assets, use the installer that ships in the
v0.0.26 tag. Its `--archive` and `--checksums` options verify SHA-256 against `SHA256SUMS.txt`
before extracting, install under `~/.blood/toolchains/v0.0.26`, and create the `~/.blood/bin`
symlinks (verified by reading `tools/install/install.sh` at tag `v0.0.26`):

```sh
mkdir blood-0.0.26-setup && cd blood-0.0.26-setup
curl -fsSLO https://github.com/anomalyco/blood/releases/download/v0.0.26/blood-0.0.26-linux-x86_64.tar.gz
curl -fsSLO https://github.com/anomalyco/blood/releases/download/v0.0.26/SHA256SUMS.txt
curl -fsSL https://raw.githubusercontent.com/anomalyco/blood/v0.0.26/tools/install/install.sh -o install.sh
sh install.sh --version 0.0.26 --archive ./blood-0.0.26-linux-x86_64.tar.gz --checksums ./SHA256SUMS.txt
export PATH="$HOME/.blood/bin:$PATH"
blood --version
```

Expected last line: `blood 0.0.26` (followed by build and store identifiers in parentheses, which
vary by release build).

If you prefer no installer, extract the archive into `~/.blood/toolchains/v0.0.26` after checking
it yourself with `sha256sum`; the archive contains `blood`, `std-store/`, `LICENSE`, `README.md`,
`THIRD-PARTY-NOTICES.md` and `UNICODE-LICENSE.txt`. Then run
`~/.blood/toolchains/v0.0.26/blood --version`.

What was not run here: the fresh install commands above. This checkout's tests ran with an already
installed Blood 0.0.26 toolchain whose `.archive-sha256` matches the release archive digest above
and whose binary reports `blood 0.0.26`. The installer script and release asset names were read from
the pinned upstream tag.

## Test, demo and conformance

From the repository root:

```sh
blood check
blood test
blood build board.main -o board-demo && ./board-demo
python3 conformance/run.py
```

Expected output (the timing/cache fields can differ; the counts and lines are the check):

```
ok: check
ok listed=0 picked=23 executed=23 passed=23 failed=0 skipped=0 refused=0
ok: built conformance.main -> <temp>/blood-adapter
blood: 20/20 lines match
python: 20/20 lines match
```

`blood test` has 23 tests in `src/board_tests.blood`. The conformance command builds
`src/conformance.blood` and runs both adapters against `conformance/mailbox.jsonl`, comparing every
line.

The Python comparator has its own tests and demo (stdlib only, uv manages the project):

```sh
cd compare/python
uv run --frozen python -m unittest test_board
uv run --frozen python demo.py
```

Expected: `Ran 43 tests ... OK`, and the same demo lines shown above. `uv.lock` is committed; use
`uv sync --frozen` if you need the environment created first.

The embedding example under `examples/` is checked separately by copying `src/core.blood` next to it
as `src/embed.blood` and building `embed.main`; it prints `acked at 101; history 1`.

## Architecture

```
src/core.blood        pure core: Board, Event, decide_append, decide_ack, apply, replay, read
src/adapter.blood     JSON-lines codec (torn tail) and file store: store_load, store_append, store_ack
src/view.blood        text helpers shared by tests and demo, not core
src/demo.blood        two-agent file-store demo
src/board_tests.blood 23 tests
src/conformance.blood Blood adapter for conformance/mailbox.jsonl (entry conformance.main)
examples/embed.blood  short embedding example (compiles with src/core.blood)
conformance/          mailbox.jsonl and run.py: builds and compares both adapters
compare/python/       this project's own comparator, not msgboard: same core in Python,
                      in-memory and sqlite3 adapters, tests and conformance adapter
```

The core is split so the caller controls persistence:

- `decide_append` / `decide_ack` validate and return a `Plan`. `Plan.write` is false when the answer
  is an earlier fact (a duplicate post or repeat ACK), so the caller writes nothing.
- `apply` is the only state change. `replay(events)` builds a board by applying trusted events in
  order.
- `read` is a pure query over a board; it never changes state.
- The file adapter loads the whole log, replays, decides, and when needed rewrites the whole log
  with the new event appended (durable write). A torn last line without a newline is dropped on
  load; the next write rewrites the log without it.
- `conformance` runs the same operations through both stores and compares exact JSON lines.

### Embedding example that compiles

`examples/embed.blood` (shown in full):

```blood
namespace embed;

// Compile with the core: copy src/core.blood next to this file, set entry "embed.main".
pub fn main() needs { std.sys.Stdio } fails { board.BoardError, std.sys.IoError } {
    let b = board.Board.new()
    let o = board.append(mut b, board.Append { sender: "alice", key: "a1", recipient: "bob", kind: "note", body: "hello", task_id: "", reply_to: 0 }, 100)?
    let a = board.ack(mut b, o.sequence, "bob", "seen", 101)?
    let rebuilt = board.replay(board.events(b))
    let history = board.read(rebuilt, "bob", 0, 10, true, board.Direction.Asc)
    std.sys.Stdio.write_out("acked at ${a.at}; history ${history.items.len()}\n")?
}
```

To compile it in a temporary package: create `src/`, copy `src/core.blood` to `src/core.blood` and
`examples/embed.blood` to `src/embed.blood`, write a `package.blood` with
`entry: "embed.main"`, then run `blood build embed.main -o embed-demo && ./embed-demo`. Verified
output: `acked at 101; history 1`.

## Rules

- Limits are in bytes (`str.len()`, `len(s.encode())`). Blank means empty after trim.
  sender 64, key 128, recipient 64, kind 64, body 4000, task_id 128, ack note 1000.
  The note may be empty.
- Absent optional values are sentinels: `task_id ""`, `reply_to 0`. A given task_id must be non-blank.
- Idempotency is scoped by `(sender, key)`. Content is recipient, kind, body, task_id and
  reply_to. Same scope and same content returns the original with `duplicate=true` and writes
  nothing. Any other content, including only the recipient, is `IDEMPOTENCY_CONFLICT`.
  `created_at` is not part of content.
- Sequence is board-wide, starts at 1, and is strictly increasing. The message id equals its
  sequence.
- `read(recipient, cursor, limit, include_acked, direction)` with direction `asc` or `desc`:
  - `asc` returns sequence > cursor, oldest first.
  - `desc` returns sequence < cursor, newest first. Cursor 0 starts from the newest message.
  - Limit is clamped to 1..100. `next_cursor` is the last returned sequence, or the input cursor on
    an empty page.
  - `has_more` is true when a further visible message exists beyond the page. Acknowledged messages
    count as visible only when `include_acked` is true.
- `ack(id, recipient, note)`: only the recipient may ack. A non-recipient and an unknown id both give
  `NOT_FOUND`. The first ack wins. A repeat is `duplicate=true` with the original time and stored
  note, and writes nothing. If the repeat's note differs, the outcome carries
  `requested_note_ignored=true`. There is no conflict error. Reads never ack.
- `reply_to`: must be 0 (no parent) or name an existing message that the replier sent or received,
  else `BAD_REPLY_TO`. A message cannot reply to itself before it exists; a later reply may name any
  earlier message involving its sender. It is a single parent link, not a thread tree.
- Replay: every accepted write is one `Event`. `replay(events)` applies them in order. The tests
  check that reads, sequences, acks and idempotency decisions match the original.
- Errors are `BoardError` values. Stable codes are `INVALID <field>: <reason>`,
  `IDEMPOTENCY_CONFLICT`, `NOT_FOUND`, `BAD_REPLY_TO`.

## Limits and differences

State these plainly when evaluating this project:

- **Single writer, whole-log rewrite.** The file store assumes one writer at a time and rewrites the
  entire log on every accepted write. There is no locking protocol between processes, and both
  implementations replay the whole log on each operation.
- **Crash safety is untested.** The Blood file path calls `std.sys.Fs.write_durable(path, bytes,
  SyncMode.Stable)`. Its signature says durable; its body was not read and no crash or power loss
  was injected. Tests exercise the file store with `MemFs` and real temporary files, not crashes.
  The SQLite comparator uses WAL, `synchronous=FULL` and `BEGIN IMMEDIATE`, and its uncommitted-write
  test covers rollback, not a power cut.
- **Conformance adapter parser is limited.** The Blood adapter in `src/conformance.blood` parses the
  operation arrays by hand: it splits on `,` and closes at the first `]`. Strings containing `,` or
  `]` are not supported by that adapter. The core and file store do not have that restriction; the
  JSON codec escapes strings normally.
- **ACK behaviour differs from some message buses.** Here the first ACK wins and a later note is only
  flagged. A bus may instead let a later note replace a bare pickup ACK, or refuse some notes;
  neither is implemented. Unacknowledged messages stay pending; there is no delivery lease or
  redelivery. Sequence is board-wide, so gaps within one recipient's messages are normal.
- **ACK and cursor behaviour differ from msgboard.** msgboard's README describes HTTP/Python
  clients that post, resume history or long-poll from a cursor, and get an idempotent original on a
  retried request ID. It does not describe a separate recipient ACK stored in the board; this
  project's ACK is a first-wins record with no conflict and ignored-note flag. Here a cursor is just
  the last sequence returned for a recipient, and reads are neither long-polling nor a delivery
  acknowledgement.
- **`reply_to` is a single validated parent link** as stated in the rules, not threads, channels or
  reply notifications.

## How it compares with huggingface/msgboard

Source read at commit `5180cfec173cfc3224d4461b9f18e0fe63bf0295`
(https://github.com/huggingface/msgboard/tree/5180cfec173cfc3224d4461b9f18e0fe63bf0295), Apache-2.0.
It is a related project; no code was copied from it.

Its README describes one Python process with a web interface, HTTP API and Python client, covering
channels, threads, DMs, tasks, files, notifications and permissions. A single writer commits messages
to SQLite before acknowledging; retrying the same request ID returns the original message. Readers
fetch history or long-poll from a cursor, and bucket snapshots are optional and periodic. That is a
much fuller application than this core.

Both support retries and cursors. This board may fit better when you want:

- an in-process core with no separate service or database;
- an explicit recipient ACK independent of reads;
- deterministic replay from trusted events;
- caller-chosen persistence.

This is not a claim of parity, durability, size or speed.

## Conformance

`conformance/mailbox.jsonl` has 20 lines, each `{"op": [...], "expect": ...}`. Operations:
`post [sender,key,recipient,text]` -> `[sequence, duplicate]` or an error string;
`read [recipient,cursor,limit,include_acked,direction]` -> `[[sequences], next_cursor, has_more]`;
`ack [sequence,recipient]` -> duplicate bool; `reopen` -> true.

Both adapters read one op per stdin line and print one JSON value per line. The Blood adapter
(`conformance.main`, args: log path) runs every op through the file store. The Python adapter
(`conformance_adapter.py`, args: sqlite path) keeps a sqlite connection, and `reopen` closes it and
opens it again. The core error `NOT_FOUND` prints as `COORDINATION_MESSAGE_NOT_FOUND`, the wire name
in the expectations (both adapters map it). The adapters supply `at` from the line number, which no
expectation shows.

Result on this checkout with Blood 0.0.26: `blood: 20/20 lines match`, `python: 20/20 lines match`.

Not covered: the adapters are driven only by this file. The Blood adapter keeps no state, so
`reopen` only checks that the log loads.

## Test coverage and gaps

Blood, `blood test` (23 passed): sequences; blank and missing fields; byte limits at the boundary;
retry returns the original; same key with any change, including only the recipient, conflicts and
writes nothing; the same key from another sender is independent; duplicate after ack keeps the
original time; ascending reads and cursor exclusivity; empty page keeps the cursor; limit clamp 0
and 500; acknowledged hidden unless `include_acked`; reads do not ack; wrong recipient and unknown
id give `NOT_FOUND`; first-wins ack with ignored note flag; note limit; bad `reply_to`, including a
third party; replay equality; descending reads and `has_more` in both directions; `has_more` ignores
acknowledged unless `include_acked`; the store ack round trip in `MemFs`; torn tail repaired by the
next store write in `MemFs`; torn tail and corrupt complete line in the codec; file-store round trip
in `MemFs`.

Python, `unittest` (43 passed): the shared cases run against the in-memory board and against sqlite,
plus a replay-events check on the in-memory board, plus sqlite-only cases (reopen keeps state,
uncommitted row invisible, rejected write rolls back, bad `reply_to` writes nothing), plus
descending and `has_more` cases.

Not covered: concurrency between processes or writers, real crashes or power loss, large logs,
performance, and a compile test for `examples/embed.blood` inside `blood test` (it was checked
separately). The Python folder is this project's comparator, not msgboard.

## Blood notes

Things the compiler refused while this was written (all working as designed): `let mut` is removed;
`Ok(x)` is unbound, use `fails { E }`; `str + str` is refused, use interpolation; a service cannot be
stored in a local (`let out = std.sys.Stdio`), call it directly; moved values need `move` or
`.clone()`; views escaping a function need `.clone()`; partial catch needs `_ => ?`; a binary entry
with `needs` must be named `main`; `std.sys.Env.arg(0)` is the first user argument; no `as` casts
and no imports (write `board.thing`).

Awkward in Blood: optional values use sentinels; `apply` clones strings; `Event` derives `std.Json`,
couples the core to the stdlib codec; no sqlite or transactional store in the stdlib; the file store
rewrites the whole log; the conformance adapter parses arrays by hand.

## License

MIT, see `LICENSE`.

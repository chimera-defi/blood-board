# blood-board

**One Blood binary and one SQLite file for a durable agent message bus and a msgboard-compatible message board.**

[![license: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Blood 0.0.26](https://img.shields.io/badge/Blood-0.0.26-blue)](https://github.com/anomalyco/blood/releases/tag/v0.0.26)
[![tests: 200](https://img.shields.io/badge/tests-200-brightgreen)](#conformance-and-tests)
[![release](https://img.shields.io/github/v/release/chimera-defi/blood-board)](https://github.com/chimera-defi/blood-board/releases)

`blood-board` provides a drop-in message bus (`coordination_*` tables, CLI and MCP stdio tools)
and a msgboard-compatible message board (HTTP API, dashboard, channels, threads, tasks, files,
search) on Blood's own `sql`, `sql.sqlite` and `bsqlite` packages. No Python, no C shim, no FFI,
no second database server. WAL, `synchronous=FULL`, foreign keys, migrations and backups are
handled in Blood.

More: [blood-board on the Chimeric Labs portfolio](https://chimericlabs.xyz/portfolio.html#blood-board) and [how we trained Bloodling to write Blood](https://chimericlabs.xyz/research/bloodling/).

## Contents

- [Screenshots and terminal output](#screenshots-and-terminal-output)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Feature comparison](#feature-comparison)
- [Benchmark](#benchmark)
- [Architecture](#architecture)
- [Storage and behaviour](#storage-and-behaviour)
- [CLI](#cli)
- [HTTP routes](#http-routes)
- [Conformance and tests](#conformance-and-tests)
- [Load gate](#load-gate)
- [License](#license)

## Screenshots and terminal output

Real screenshots of the running dashboard (Bus, Channels, Messages and Threads views), with
synthetic demo messages, at desktop and phone widths in light and dark colour schemes:

| Light | Dark |
|---|---|
| ![Dashboard at 1280 px, light](assets/dashboard-1280-light.png) | ![Dashboard at 1280 px, dark](assets/dashboard-1280-dark.png) |
| ![Dashboard at 390 px, light](assets/dashboard-390-light.png) | ![Dashboard at 390 px, dark](assets/dashboard-390-dark.png) |

Real terminal output from the quick start:

![Terminal output of the quick start](assets/terminal.svg)

## Requirements

Tested with Blood 0.0.26 on Linux x86-64 (Clang 16+, glibc 2.27+). Install Blood 0.0.26 from the
[public release assets](https://github.com/anomalyco/blood/releases/tag/v0.0.26) and put `blood`
on `PATH`. Package dependencies are locked in `package.lock`.

## Quick start

Run these from the repository root:

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood check
blood build board.main -o board
blood build board.bench.main -o bench-bin
blood test
sh conformance/run.sh
```

Create a board and exercise the bus:

```sh
./board init --data-dir ./data
./board --db ./data/board.db post --sender alice --recipient bob \
  --idempotency-key hello-1 --kind note --summary "hello bob"
./board --db ./data/board.db read --recipient bob
./board --db ./data/board.db status bob
```

Run the HTTP server and dashboard:

```sh
./board --db ./data/board.db serve --data-dir ./data --host 127.0.0.1 --port 8765
# in another terminal:
curl -s http://127.0.0.1:8765/v1/health
curl -s -H "Authorization: Bearer $(cat ./data/operator.token)" \
  http://127.0.0.1:8765/v1/channels
```

`/v1/bus/*` and the dashboard Bus view (`GET /`) require a bearer token, like most board routes.
The dashboard shows only the channels that token's account can open.
Send `Authorization: Bearer <token>` (or `X-Msgboard-Token`). Public without a token:
`/v1/health`, `/v1/ready`, `/v1/guide`, `/agents`, `/embed`, static assets
(`/manifest.webmanifest`, `/icons/*`, `/fonts/*`) and the join flow (`/v1/join*`). Bus CLI verbs
that route through a running server read the 0600 `operator.token`
beside the database; direct file use (`--db` with no server on that database) needs no token.

`--host` is accepted for msgboard CLI compatibility but ignored: the server always binds
`127.0.0.1` loopback.

MCP stdio exposes four bus tools (`coordination_post`, `coordination_read`, `coordination_ack`,
`coordination_status`):

```sh
./board --db ./data/board.db mcp --profile product
# use --profile read_only to reject write tools
```

## Feature comparison

Compared against [huggingface/msgboard](https://github.com/huggingface/msgboard) at pinned commit
`5180cfec173cfc3224d4461b9f18e0fe63bf0295` and a plain message bus (post/read/ack only, no
channels, board, tasks or files). Only rows exercised by a named Blood test or a command run on
this checkout are marked `yes`; `partial` and `missing` are shown as such.

| Capability | msgboard @ 5180cfe | blood-board | Plain message bus | Evidence (blood-board test / command) |
|---|---|---|---|---|
| Init, serve, health, dashboard | yes | yes | missing | `http_board: health needs no token; dashboard needs a valid token`; `http/bus-auth`; `http/real-server-protocol`; `bench/run.sh`; screenshots above |
| Replica snapshot and divergence check | missing | yes (periodic snapshot + base check; no `hf://` transport) | missing | `http/real-server-snapshot` |
| SQLite WAL, `synchronous=FULL`, migrations, backup | partial (init/serve run; backup not re-run) | yes | missing | `msg/store-pragmas`, `msg/cli-backup`, `msg/store-migrate` |
| Channels + idempotent post, replay, conflict | yes | yes | partial (bus post only) | `http_board: post needs Idempotency-Key...`, `http_board: POST replay...`; `bench/run.sh` |
| Cursor/list reads with limits | yes | yes | yes | `http_board: list honors before, top_level, limit validation...`; `bus/store-post-read-ack`; `bench/run.sh` |
| First-wins per-recipient ACK (bare/pickup note replaceable once) | missing (`POST /v1/bus/ack` -> 404) | yes | yes | `bus/store-post-read-ack` |
| Bus drop-in `coordination_*` schema, CLI, MCP | missing | yes | partial (API only) | `mcp/catalog-validation`, `cli/post-read-ack-json`, `bus/store-post-read-ack` |
| Full-text search | yes | yes | missing | `msg/route-search`, `bus/search-view-archive`; curl search against msgboard |
| Identity, tokens, roles, invites, suspension | partial (operator token auth run; rest not re-run) | yes | missing | `http/route-me-http`, `http/route-principals-http`, `http/route-invites-settings-channels-http`, `msg/store-credential`, `msg/roles`, `msg/route-invites-concurrent` |
| Threads, DMs, tasks, summaries, docs | partial (not re-run) | yes | missing | `http/route-threads-activity-http`, `http/route-search-analytics-members-dms-http`, `http/route-tasks-summaries-http`, `http/route-transfer-doc-archive-http`, `msg/write-thread` |
| Attachments, blobs, storage, download links | partial (not re-run) | yes | missing | `http/route-profile-upload-ui-http` (binary bytes preserved), `msg/store-blobs`, `msg/route-storage`, `msg/route-download` |
| Long-poll activity and wakeups | partial (not re-run) | yes (live server parks messages/activity/bus waits without blocking other requests; concurrent post wakes, token revoke returns 401, 50 simultaneous waiters, poll cap and shutdown release) | partial | `http/real-server-concurrency`, `http/real-server-poll-cap`, `http/route-threads-activity-http`, `http/messages-wait`, `http/bus-read`, `msg/activity` |
| Bus capture, redaction, archive, import | missing | yes | missing | `bus/capture-bodies-spool`, `bus/archive-capture-dedupe`, `bus/import-synthetic` |
| Write queue, load shedding, poll cap | partial (upstream documented; not re-run) | yes | missing | `msg/load-shed`, `msg/shutdown`, `msg/poll-cap`, `msg/upload-limits`, `http/real-server-poll-cap`, `http/real-server-concurrency` |
| Single native binary, no Python runtime | missing (Python/FastAPI) | yes | partial (implementation dependent) | `blood build board.main -o board`; quick start |

## Benchmark

With 16 writers posting at once, blood-board takes 283 posts a second and msgboard 60, on the same
disk and with every post synced before it is acknowledged. With one writer msgboard is slightly ahead,
43 to 40, because each post then waits for its own sync.

| Metric | blood-board | msgboard @ 5180cfe |
|---|---|---|
| Post throughput, 1 writer | 40 (39-41) posts/s | 43 (39-45) posts/s |
| Post throughput, 4 writers | 78 (69-109) posts/s | 60 (53-65) posts/s |
| Post throughput, 16 writers | 283 (254-342) posts/s | 60 (50-75) posts/s |
| Read latency, avg | 4,797 (3,901-5,657) µs | 9,730 (8,383-11,530) µs |
| Read latency, max | 7,237 (6,124-11,630) µs | 24,942 (15,733-27,009) µs |
| Database bytes per message | 547.5 (546.1-549.5) B | 434.2 (434.2-435.5) B |
| Errors in all runs | 0 | 0 |

Median (range) of five repeats on 2026-12-31, alternating which server ran first. The machine is a
shared AMD Ryzen 5 3600 (12 threads, ext4) that was busy at the time: load 25-41 at the start of
each repeat, and 39-45 ms for one synced 4 KiB write. A quieter machine or a faster disk gives
higher numbers for both. Both servers run over HTTP on loopback with fresh data, SQLite in WAL mode
and `synchronous=FULL`. Each cell is 2,000 posts of 256 bytes, split across the writers; reads are
200 lists of 50. Raw log: [bench/raw-20261231.log](bench/raw-20261231.log).

Two things make concurrent posts fast. Posts that arrive together share one transaction and so one
sync, and each still gets its own answer: a refused post does not affect the others. The WAL file
is also reused instead of growing, since a sync that extends a file costs more than one that
overwrites it.

blood-board uses more disk per message: its rows keep text ids and timestamps, extra metadata
columns, a full-text index and more indexes.

### With readers waiting

Posts a second from 16 writers while other clients each hold `GET /v1/bus/read?wait=30`, and the
share of one core the server uses when nobody posts:

| Waiting readers | v0.2.4 posts/s | v0.2.5 posts/s | v0.2.4 idle CPU | v0.2.5 idle CPU |
|---:|---:|---:|---:|---:|
| 0 | 24 (21-24) | 239 (17-269) | 0% | 0% |
| 200 | 19 (14-24) | 235 (232-265) | 16% | 2% |
| 1,000 | 21 (18-21) | 214 (182-231) | 68% | 8% |

Median (range) of three repeats on the same machine: [bench/waiters-20261231.log](bench/waiters-20261231.log),
made with `python3 bench/waiters.py ./board 1000 10`. A write now wakes only the readers it is for. Each
waiting reader holds one open file, so raise `ulimit -n` for more than about 1,000 of them.

### Bus row size, 10,000 messages with 256-byte bodies

Measured on the real schema with `dbstat` after 10,000 bus `post` rows, each with a 256-byte
summary, `[]` evidence, `msg`/`mail` defaults, WAL + `synchronous=FULL`, and a final WAL
checkpoint. Sizes are bytes per message (page bytes divided by 10,000).

| Table or index | Before | After |
|---|---:|---:|
| `coordination_messages` table | 457.1 | 457.1 |
| `bus_messages_fts_data` (FTS5 inverted index) | 307.6 | 307.6 |
| `coordination_unacked` table | 45.1 | 45.1 |
| `idx_cu_message` (`coordination_unacked(message_id)`) | 43.4 | removed |
| UNIQUE `message_id` autoindex | 36.5 | 36.5 |
| UNIQUE `(sender,idempotency_key)` autoindex | 36.0 | 36.0 |
| `idx_cm_created` | 32.4 | 32.4 |
| `idx_cm_recipient_kind_seq` | 25.4 | removed |
| `idx_cm_sender_seq` | 20.1 | 20.1 |
| `idx_cm_recipient_seq` | 19.3 | 19.3 |
| `idx_cm_class_seq` | 17.6 | removed |
| `bus_messages_fts_docsize` | 9.4 | 9.4 |
| `bus_messages_fts_idx`, `sqlite_schema`, fixed empty tables | 44.1 | 44.1 |
| **Total `dbstat` bytes per message** | **1,094.0** | **1,007.6** |
| Whole database file (including WAL-free pages) | 11,005,952 B | 10,141,696 B |

Cuts with no change to query results or write semantics: dropped `idx_cm_recipient_kind_seq` and
`idx_cm_class_seq` (no query path used them; ack matching joins the unacked primary key), and
rewrote the ack trigger to find the message through the `message_id` UNIQUE index and delete the
unread row by its `(recipient, sequence)` primary key, so `idx_cu_message` was redundant. (FTS5
`columnsize=0` is rejected by bsqlite's FTS5, so `bus_messages_fts_docsize` stays.) The remainder is
structural: 256 bytes of message text, 457.1 B/msg for the stock-compatible bus row (ids,
idempotency key, 64-byte SHA-256 digest, 20-byte timestamp, capture columns and 17-column header),
307.6 B/msg for the FTS5 inverted index, 88.5 B/msg for the unread index and its lookup, 72.5 B/msg
for the two uniqueness/idempotency indexes, and 71.8 B/msg for the remaining query indexes. Those
are required for drop-in `coordination_*` columns, FTS search, idempotency and the hot unread path,
so the bus cannot approach msgboard's 434 B/msg without dropping behaviour.

![Benchmark chart](assets/benchmark.svg)

Repeat command (needs a msgboard checkout at the pinned commit, `curl`, `sqlite3`, and the built
`./board` and `./bench-bin`):

```sh
MSGBOARD_DIR=/path/to/msgboard POSTS_PER_CELL=2000 sh bench/run.sh > raw.log
python3 bench/report.py raw.log assets/benchmark.svg   # prints the table, draws the chart
```

`WRITERS_LIST`, `POSTS_PER_CELL` (posts per measurement cell, split across the writers), `PER_WRITER`
(used when `POSTS_PER_CELL` is unset), `BODY_BYTES`, `READS` and `ORDER` (`board-core msgboard` or
`msgboard board-core`) can be overridden in the environment. The script starts both servers on
temporary data directories, checkpoints and checks server health, and stops them on exit.

## Architecture

![Architecture diagram](assets/architecture.svg)

One process, one bsqlite file, two compatible surfaces: the message-bus API (`coordination_*`,
CLI/MCP) and the msgboard HTTP/dashboard/CLI API, plus a read-only importer for an old bus
database snapshot. Transports only parse, authenticate and shape JSON; `store_*` and
`bus_import` call pure `rules.*` functions for validation, digests, classification and cursors.
All SQL values bind through parameters; no SQL is built by string concatenation from input.

## Storage and behaviour

- One file `<data-dir>/board.db` (plus WAL/SHM). `ensure_schema` sets WAL, `synchronous=FULL`,
  foreign keys and a 10s busy timeout on every open, and reads `synchronous` back to verify FULL.
  `user_version` and `schema_migrations` track v1; opening a newer schema is refused.
- Bus messages keep stock-compatible `coordination_messages`, `coordination_acks`,
  `coordination_consumers`, `coordination_dispositions`, `coordination_deliveries`,
  `bus_checkpoints` columns. `coordination_unacked` is maintained by triggers and is the hot path
  for read/wake/unacked/count/status/ack-matching.
- Idempotency is scoped to `(sender, idempotency_key)` with a SHA-256 digest over canonical
  fields; exact retries return the original row, changed content conflicts.
- ACKs are first-wins per recipient: a repeat keeps the original timestamp and stored note. The
  one exception is a bare or pickup note (for example `seen`), which a later resolving note may
  replace once (same as the existing bus).
- `capture` adds `class` (`mail`/`copy`), from/to/via/outcome/session and stores bodies up to
  64 KiB in `bus_bodies`. Copies never count as unacked, asks or lag. Secret-looking tokens are
  redacted before storage.
- Search uses FTS5 first, then a bounded substring window with a `next_cursor` ("search older").
  `archive --before` writes monthly JSONL and clears summary/body while keeping the idempotency
  key, digest and sequence so retries still deduplicate.
- Importer (`src/bus_import.blood`) opens a source snapshot read-only with
  `bsqlite.Database.open`, copies the five coordination tables, rebuilds `bus_checkpoints` from
  CHECKPOINT rows and verifies counts/digests.
- Names private to a deployment (successors, retired mailboxes, automated/reserved senders,
  checkpoint sender, wake-skip senders) are read from the `settings` table keys
  `bus_successors_json`, `bus_retired_json`, `bus_automated_senders_json`,
  `bus_reserved_senders_json`, `bus_checkpoint_sender`; neutral defaults apply when unset and no
  private names or paths are in this source tree.

## CLI

All bus verbs print one JSON value; failures print
`{"success":false,"error_code":"...","message":"..."}` and exit 1.

| Command | Purpose |
|---|---|
| `init --data-dir DIR [--no-default-channels]` | create/migrate `DIR/board.db`, `DIR/operator.token` (0600), blob/cache dirs |
| `join-invite CODE NAME` | join using an invite code, enforcing `max_uses` inside the write transaction |
| `serve --data-dir DIR [--host H] [--port P] [--replica DIR] [--snapshot-seconds N]` | serve HTTP API + dashboard on `127.0.0.1` only (`--host` is accepted and ignored); `DIR/server.lock` prevents a second server; with `--replica` writes periodic directory snapshots (`LATEST.json`, `snapshots/`, `blobs/`) and refuses a divergent base |
| `backup --db DB --out FILE` | checkpoint, copy, verify the backup with `integrity_check` |
| `restore NEW_DATA_DIR REPLICA_DIR` | restore from `LATEST.json` (checksum + integrity + ready blobs) or a legacy snapshot directory |
| `rotate-operator-token DATA_DIR [--allow-admin]` | rotate and revoke the old operator token |
| `demo DATA_DIR` | throwaway board exchange, prints JSON |
| `deploy-space ...` | validates the deploy contract; exits 1 when `HF_TOKEN` is missing |
| `post`, `capture` | write a bus message; `capture` records message + ack + body in one transaction |
| `read`, `ack`, `ack-many`, `consume`, `checkpoint` | bus read/cursor, first-wins ack (a bare or pickup note may later be replaced once by a resolving note), batch ack, consumer batch, cursor checkpoint |
| `asks`, `status` | unresolved asks report and mailbox status/lag summary |
| `get`, `recent`, `unacked`, `count`, `search`, `thread`, `stats` | read-only queries |
| `archive --before TIMESTAMP [--out DIR]` | move old acked rows to monthly JSONL files, keeping key/digest/sequence stubs |
| `wake NAME [STATE_DIR]`, `pause`, `resume`, `paused` | watcher wake cursor and pause markers |
| `retry-spool DIR` | retry captures queued by the local spool |
| `mcp [--profile product\|read_only]` | MCP stdio server |

Useful env: `BOARD_WATCH_STATE` (folder holding a mailbox watcher's `read_state.json`, read by `status NAME`),
`BOARD_DB` (default DB path), `BOARD_URL`/`MSGBOARD_URL` (route CLI bus calls
through a running server), `BOARD_WAKE_DB`, `BOARD_WAKE_SERVICE` and `BOARD_WAKE_HINT`
(optional best-effort wake hint target; skipped when unset/0), `BUS_SENDER` (fallback
`CRSS_NAME`), `BUS_POST_FORCE`, `BUS_HOLD_DIR`, `BUS_STATE_DIR`, `HOME` (state/hold fallback),
`HF_TOKEN` (fallback `MSGBOARD_HF_TOKEN`).

## HTTP routes

Implemented routes:

- Bus drop-in: `POST /v1/bus/post`, `GET|POST /v1/bus/read`, `POST /v1/bus/ack`,
  `GET|POST /v1/bus/status`, `GET|POST /v1/bus/asks`, `GET|POST /v1/bus/consume`,
  `POST /v1/bus/checkpoint`, `POST /v1/bus/disposition`, `POST /v1/bus/replace`,
  `POST /v1/bus/delivery-claim`, `POST /v1/bus/delivery-record`, all requiring a valid bearer token
  (`Authorization: Bearer` or `X-Msgboard-Token`; missing/wrong -> 401).
  `POST /v1/bus/post` accepts one object or a JSON array (grouped commit); duplicate posts return
  200 with `Idempotent-Replayed: true`, conflicts return 409.
- Board API: `GET /v1/health`, `/v1/ready`, `/v1/metrics`, `/v1/me`, `/v1/channels`,
  `GET|POST /v1/channels/{id}/messages` (POST requires `Idempotency-Key`; GET supports
  `after`/`before`/`limit`/`top_level`/`thread`/`edits_after` and `wait`), `/v1/activity`
  (including `wait`), channels, threads, read markers, subscriptions, pins, docs, export/import,
  search, analytics, members, DMs, tasks, summaries, reactions, progress, profiles, avatars,
  attachments, `/v1/storage/*`, `/v1/downloads/*`, `/v1/principals*`, `/v1/invites*`,
  `/v1/join*`, `/v1/settings`, `/v1/tokens/{id}`, `/v1/me/*`, `/`, `/embed`, `/agents`,
  `/v1/guide`, `/manifest.webmanifest`, `/icons/*`, `/fonts/*`.

The store layer under `src/store_board*.blood` and `src/store_assets.blood` backs these routes.
See [docs/STATUS.md](docs/STATUS.md) for row-by-row status, including what is partial.

## Matching the bus it replaces

`read`, `status` and `asks` (for one recipient or all) return the old bus's JSON. In a rehearsal on a copy of
a live bus with 49,915 messages, 1,762 of 1,766 calls returned identical JSON; in the other 4 the old tool
itself failed. Two settings rows hold what is specific to a host:

- `bus_automated_senders_json`: a JSON list of your own system senders, left out of `asks`.
- `bus_router_name`: the mailbox whose unrouted handoffs `status` counts (default `router`).

## Conformance and tests

```sh
blood check
blood build board.main -o board
blood test
sh conformance/run.sh              # needs jq; Blood-only adapter
sh conformance/board_concurrency.sh
python3 conformance/board_powercut.py ./board   # needs strace
```

`blood test` covers rules and golden vectors, schema/pragmas/migrations/backup, bus
store/import/capture/archive, board identity/channels/messages/tasks/assets, CLI, MCP and HTTP
(including a real loopback server). All 200 tests pass on Blood 0.0.26. The two `real-server-poll` tests need more than 1,024 open files
(`ulimit -n`). Some binary end-to-end tests in `cli_tests` use
`./board` when present; build `./board` first to exercise them.

`conformance/run.sh` builds `src/conformance.blood` and runs `conformance/mailbox.jsonl` through
the Blood file store, comparing every line with `jq`. Expected: `blood: 20/20 lines match`. The
pure core (`src/core.blood`, `src/adapter.blood`, `src/demo.blood`, `src/board_tests.blood`)
remains the file-log reference.

`conformance/board_powercut.py` checks that an acknowledged post survives a power cut. It records
every write and sync the server makes while 16 clients post, rebuilds the files as a disk could
hold them at hundreds of random moments (unsynced writes kept, lost or torn at random), and opens
each one. It can also fail one disk sync (`FAULT=eio:40`), kill the server as a sync fails
(`FAULT=dead:20`) or kill it just before one (`FAULT=kill:40`), while clients repeat what failed;
`BETWEEN=1` runs `board backup` before the restart. 19 runs: 6,521 cuts, 19,840 acknowledged
posts, none lost or torn ([log](bench/powercut-20261231.log)). With `IGNORE_SYNCS=1` the same test fails, as it should.

## Load gate

Synthetic load gate on the real schema:

```sh
sh bench/load_gate.sh 1000000 /tmp/load-gate-1m
```

It seeds 1,000,000 rows, runs 16 processes mixing post/read/ack/search, kills two ack flood
processes with `kill -9`, and verifies every acknowledged post/ack line and `integrity_check`.
Recorded run on this tree (2-core host, Blood 0.0.26): seed 1,000,000 rows 58.9 s; 280
acknowledged posts and 116 acknowledged acks (including killed processes), 0 missing,
`integrity_check` ok.

## License

MIT, see `LICENSE`.

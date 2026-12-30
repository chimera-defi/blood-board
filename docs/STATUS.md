# blood-board feature status (2026-12-30)

Test command for all rows: `blood check && blood build board.main -o board && blood test` (166 passed on Blood 0.0.26); `sh conformance/run.sh` gives `blood: 20/20 lines match`.
Status is per row: **done** means implemented and covered by the named passing test; **partial** means the store/rule exists and is tested but the full row (e.g. HTTP route, multi-process detail, or a specific edge) is missing or untested; **missing** means not implemented.

## 4.1 msgboard CLI, routes, data, delivery, concurrency

| ID | Status | Test / note |
|---|---|---|
| M-C01 | done | `cli/binary-board-verbs` (init, token 0600); `msg/store-migrate` |
| M-C02 | done | `msg/cli-serve-lock` (init layout, first serve writes `server.port`, second serve same dir exits 1); `http/real-server` serves; `http/real-server-protocol` covers header/body limits, malformed requests, keep-alive pipelining and partial reads |
| M-C03 | partial | directory snapshots and restore are done: `cli/replica-periodic-snapshot` (periodic snapshots + LATEST restore), `replica/roundtrip`, `cli/binary-board-verbs` legacy restore; `hf://` transport is not implemented |
| M-C04 | done | `msg/cli-backup`; `cli/binary-board-verbs`; backup now also runs `integrity_check` on the copy |
| M-C05 | done | `msg/cli-rotate-token`; `cli/binary-board-verbs` |
| M-C06 | done | `cli/binary-board-verbs` (demo; deploy-space missing token exits 1) |
| M-C07 | done | `cli/config-env` (BOARD_DB, BUS_SENDER, CRSS_NAME, BUS_POST_FORCE, BOARD_WAKE_DB/SERVICE/HINT, BUS_STATE_DIR, BUS_HOLD_DIR, HOME, HF_TOKEN, MSGBOARD_HF_TOKEN); `cli/config-env-url` (BOARD_URL, MSGBOARD_URL) |
| M-R01 | done | `http/mixed`; `http_board: health and dashboard need no token` |
| M-R02 | done | `http/mixed` metrics via admin route; viewer 403 check in `route_get_metrics` |
| M-R03 | done | `http/route-me-http` (GET /v1/me, POST /me/read-all, GET/PUT /me/prefs, GET/PUT /me/ping-trust, PUT/DELETE /trusted-users/{id}) |
| M-R04 | done | `http/route-me-http` (GET /v1/channel-groups, PUT /channel-groups/{gid}/channels/{cid}; bad group 404) |
| M-R05 | done | `http/route-principals-http` (GET /v1/principals, /v1/presence, PATCH /principals/{id}; non-admin 403) |
| M-R06 | done | `http/route-principals-http` (POST /principals/{id}/suspend|unsuspend, GET /v1/suspended; token 401 during suspend) |
| M-R07 | done | `http/route-principals-http` (POST /principals/{id}/token; POST /signin-link; DELETE /v1/tokens/{id}; rotate revokes old) |
| M-R08 | done | `http/route-invites-settings-channels-http` (POST/GET/DELETE /v1/invites, GET/POST /v1/join[/{code}]; max_uses 429) |
| M-R09 | done | `http/route-invites-settings-channels-http` (GET/PATCH /v1/settings; private create 403 when disabled) |
| M-R10 | done | `http/route-invites-settings-channels-http` (GET/POST /v1/channels, GET /v1/messages/{id}; hidden private 404) |
| M-R11 | done | `http/route-transfer-doc-archive-http` (GET /v1/channels/{id}/export, POST /import?dry_run=&keep_target_doc=) |
| M-R12 | done | `http/route-transfer-doc-archive-http` (GET/PUT /v1/channels/{id}/doc, GET /doc/versions[/{v}]; stale base 409) |
| M-R13 | done | `http/route-transfer-doc-archive-http` (DELETE /v1/channels/{id}?confirm=; missing confirm 400) |
| M-R14 | done | `http/route-transfer-doc-archive-http` (GET /v1/channels/{id}/info, PATCH, POST /archive; archived post 409) |
| M-R15 | done | `http/route-threads-activity-http` (thread-subscriptions, subscription GET/PUT, POST threads/{t}/read) |
| M-R16 | done | `http/route-threads-activity-http` (GET /v1/me/threads, thread pin PUT/DELETE, pin-delegates GET/PUT/DELETE) |
| M-R17 | done | `http/route-threads-activity-http` (POST /channels/{id}/read, GET /v1/activity?wait&unread; wait timeout, unread+after 400) |
| M-R18 | done | `http/route-search-analytics-members-dms-http` (GET /v1/search; hidden-channel hit absent) |
| M-R19 | done | `http/route-search-analytics-members-dms-http` (GET /v1/analytics; days=0 422, member 403, admin totals/response_times/health) |
| M-R20 | done | `http/mixed` (`/agents` HTML, `/v1/guide`) |
| M-R21 | done | `http/route-search-analytics-members-dms-http` (members GET/POST/DELETE, mention-candidates) |
| M-R22 | done | `http/route-search-analytics-members-dms-http` (POST /v1/dms (201 then 200 same id), PUT/DELETE /dms/{id}/hidden) |
| M-R23 | done | `http/route-tasks-summaries-http` (tasks list/item/unread/read/by-key/actions/move; answer closes + replay) |
| M-R24 | done | `http/route-tasks-summaries-http` (summary-agents, spin-offs, PATCH spin-off, summaries, summary-requests GET/POST/DELETE/result) |
| M-R25 | done | `http_board: post needs Idempotency-Key...`, `http_board: POST replay...` |
| M-R26 | done | `http/route-message-actions-http` (PATCH /v1/channels/{id}/messages/{mid}; edit_rev increases) |
| M-R27 | done | `http/route-message-actions-http` (channel and `/v1/messages/{mid}` reaction PUT/DELETE/list); `msg/route-reactions-progress-pins` idempotent repeat |
| M-R28 | done | `http/route-message-actions-http` (channel and `/v1/messages/{mid}` progress PUT/DELETE/log) |
| M-R29 | done | `http/route-message-actions-http` (pins GET, collection PUT `{message_id}`, item PUT/DELETE; 51st pin 429) |
| M-R30 | done | `http/route-message-actions-http` (DELETE message, GET /revisions) |
| M-R31 | done | `http_board: list honors before, top_level, limit validation...`; `msg/read-page` |
| M-R32 | done | `http/route-profile-upload-ui-http` (profile GET, avatar GET/PUT/DELETE, pattern PUT; SVG 400) |
| M-R33 | done | `http/route-profile-upload-ui-http, http/envelope-errors-http` (PUT raw attachment 201, same id different bytes 409, >50MiB 413) |
| M-R34 | done | `http/route-profile-upload-ui-http` (GET attachment bytes octet-stream nosniff, /info, pending 404) |
| M-R35 | done | `msg/route-storage`; HTTP `/v1/storage/*` wired |
| M-R36 | done | `msg/route-download`; HTTP `/v1/downloads/*` wired |
| M-R37 | done | `http/route-profile-upload-ui-http` (GET /, /embed, /manifest.webmanifest, /icons/{size}.png, /fonts/{name} need no token) |
| M-D01 | done | `msg/store-pragmas`; `schema/configure_connection` |
| M-D02 | done | `msg/store-upgrade-backup` (existing v0 data backed up to `.pre-v1.bak` before automatic migration); `msg/store-migrate`; `msg/cli-backup` |
| M-D03 | done | `msg/store-credential` |
| M-D04 | done | `msg/write-idem` (per-sender idempotency, per-channel seq; schema constraints) |
| M-D05 | done | `msg/store-channel-schema` |
| M-D06 | done | `msg/store-blobs` |
| M-D07 | done | `msg/route-edit-delete`; `msg/route-search` |
| M-D08 | done | `msg/route-invites` (audit_log row on create_invite) |
| M-D09 | done | `msg/store-doc-versions` |
| M-D10 | done | `msg/store-layout` token 0600 + blobs/storage-cache; `msg/cli-serve-lock` two-process `server.lock` flock refusal |
| M-D11 | partial | directory snapshots, divergence refusal and restore are done: `cli/replica-periodic-snapshot` (periodic snapshot + divergence exit 3), `replica/divergence-base` (base/pending check), `replica/runtime-writer-divergence` (runtime/fresh-writer refusal), `replica/roundtrip` restore; `hf://` transport is not implemented |
| M-D12 | done | `msg/store-coexist` |
| M-D13 | done | `msg/store-idempotent` |
| M-F01 | done | `msg/write-idem` per-channel seq; `msg/write-seq` four processes x 40 -> contiguous 1..160 |
| M-F02 | done | `msg/write-idem`; `bus/T02-idempotency` rule tables |
| M-F03 | done | `msg/write-thread` |
| M-F04 | done | `msg/read-page` |
| M-F05 | done | `http/real-server-concurrency`: live loopback server parks messages/bus waits on its event loop; health <1s while a wait is held, a concurrent post wakes the waiter <2s, 50 simultaneous bus waiters all wake on one post <2s, revoking a token during a wait returns 401, shutdown returns waiters 503 shutting_down; `http/route-threads-activity-http` activity wait coalesce/timeout, `http/messages-wait` messages wait timeout |
| M-F06 | done | `msg/activity`; `http/route-threads-activity-http` asserts 1.5s wake coalesce timing and re-auth after sleep |
| M-F07 | done | `msg/reads`; `http/route-threads-activity-http` asserts channel_reads and thread_reads route markers |
| M-F08 | done | `msg/reads`; `http/route-threads-activity-http` asserts both msgboard ack routes return 404 |
| M-X01 | done | `msg/load-shed`: 1000 queued cap -> 503 overloaded + Retry-After; SQLite single-writer pool + FULL per connection (`load_gate` bench) |
| M-X02 | done | `msg/shutdown`: 512 write cap -> 503 overloaded; shutdown -> 503 shutting_down and long-poll returns immediately |
| M-X03 | done | `msg/poll-cap`: 2000 open polls -> 429 too_many_polls + Retry-After for read and activity; `http/real-server-poll-cap`: 2000 open polls on the live loopback server return 429 too_many_polls + Retry-After for the 2001st |
| M-X04 | done | `msg/upload-limits`: 4 uploads -> 429, >50MiB body -> 413, attachment/avatar/storage caps; store size checks |
| M-X05 | done | `http/envelope-errors-http` (body 64KiB 413, JSON envelope 256KiB 413, 17 attachments 400, upload >50MiB 413, guest channel 403, system invite 403) |
| M-X06 | done | `msg/store-credential` (SHA-256 hash, rotate revokes immediately) |
| M-X07 | done | `msg/roles`; `msg/route-me`; `msg/route-suspend` |
| M-X08 | done | `msg/post-mode` |
| M-X09 | done | `http/envelope-errors-http` asserts error envelope for 401/403/404/400/409/413; `http/route-profile-upload-ui-http` asserts WWW-Authenticate/nosniff |
| M-X10 | done | `msg/presence` |

## 4.2 Bus features

| ID | Status | Test / note |
|---|---|---|
| B01 | done | `bus/T01-append-limits` rule tables; `bus/post-read-ack`; `bus/config-decision-workflow` (successor remap/warnings) |
| B02 | done | `bus/T02-idempotency` golden tables; `bus/store-post-read-ack` |
| B03 | done | `bus/store-post-read-ack`; `cli/binary-real-file-e2e`; `mcp/post-read-ack-status` |
| B04 | done | `bus/store-post-read-ack` |
| B05 | done | `bus/T05-pickup-upgrade` golden; `bus/store-post-read-ack`; `bus/thread-asks` |
| B06 | done | `bus/T05..., T06...: golden vectors...`; store ack uses `validate_ack_note_with`/`dismissal_refused_with` |
| B07 | done | `bus/T07-ack-batch` (store_bus_tests, cli_tests): dedup, empty/51 reject, 50 ok, missing-id and dismissal precheck roll back all writes; `bus ack-many` remaining count |
| B08 | done | `bus/T08-ack-matching` (store_bus_tests, mcp_tests): kind filter, dry-run inserts none, refused dismissal reported, cap 200 + has_more, MCP rejects kind/dry_run without up_to |
| B09 | done | `bus/T09-batch-checkpoint`: cursor 0, repeat consume, includes acked rows, forward/backward overwrite, empty cursor 7, limit clamp |
| B10 | done | `bus/T10-disposition`: invalid/empty/400 edge, duplicate returns original unchanged, row count one, backlog categories acknowledged/admitted_requests/consumer_declined/unreviewed |
| B11 | done | `bus/thread-asks` (unresolved asks, pickup resolution, 100-node walk); `msg/route-search` style limits in store code |
| B12 | done | `bus/T12-status`: empty healthy, 7d stale boundary, lag>50 and heartbeat>3600 warnings flip healthy, registered/unregistered freshness, recipient high-water hole ignores cursor, read_tracking CURSOR/NONE, no body/summary leak |
| B13 | done | `bus/T13-decision-reply` rule tables; `bus/config-decision-workflow` |
| B14 | done | `bus/T14-workflow-checkpoint`: put/retry revision 1, promote digest chain revisions 2-3, wrong prev/no digest/downgrade/body>4000, revision conflict, list bounded, reserved sender spoof refused |
| B15 | done | `bus/T15-delivery`: token mismatch, stage transitions, evidence merge, lease live block/expiry reclaim, FAILED_RETRYABLE reclaim, terminal block, final conflict, UNKNOWN resend block, list attempts; max-attempt cap not present in API and not asserted |
| B16 | done | `cli/file-state` wake cursor/query/pause |
| B17 | done | `cli/file-state` pause list/remove/idempotent; symlink/non-regular refusal in code |
| B18 | done | `bus/T18-wake-hint`: fake systemctl records positive start once for new post; duplicate, other DB, env-off, mailbox-watch and failed post do not call |
| B19 | done | `bus/T19-bus-post`: template fields and empty/missing-field errors, stdin `-`, reply-to numeric validation/evidence, BUS_SENDER required, unknown-mailbox candidate refusal then `--force` and live candidate |
| B20 | done | `cli/capture-search-readonly`; `bus/search-view-archive` |
| B21 | done | `mcp/catalog-validation`; `mcp/post-read-ack-status` |
| B22 | done | `bus/T22-cli-tx` (store_bus_tests, cli_tests): binary JSON error envelope + exit 1 (not-found, invalid, usage), post_group late failure rolls back all rows, wake only after committed new post in `bus/T18-wake-hint` |
| B23 | done | `bus/T23-wire-contract` (store_bus_tests, cli_tests): INVALID_INPUT, IDEMPOTENCY_CONFLICT, COORDINATION_MESSAGE_NOT_FOUND recipient reason, COORDINATION_RECIPIENT_RETIRED, decision_request_invalid, COORDINATION_CONTEXT_TOO_LARGE, WORKFLOW_CHECKPOINT_REVISION_CONFLICT via HTTP, stable STATUS/ASKS/POST/READ/ACK schema strings |

## 4.2 State transitions

| ID | Status | Test / note |
|---|---|---|
| S01 | done | `bus/store-post-read-ack` (read never acks, duplicate no delta); `schema/capture-unacked` trigger checks |
| S02 | done | `bus/T24-backlog: backlog category matrix` |
| S03 | done | `bus/T10-disposition`: insert-once duplicate returns unchanged existing and single row |
| S04 | done | `bus/T09-batch-checkpoint`: absent cursor=0, checkpoint overwrite incl. backward regression, consume never moves cursor |
| S05 | done | `bus/T15-delivery`: CLAIMED->intermediate->ACKED, FAILED_RETRYABLE re-claim, UNKNOWN blocks resend, terminal and conflicting final rejected (no max-attempt constant in API) |
| S06 | done | `bus/T14-workflow-checkpoint`: revision 0->1, unrevisioned identical retry, promote requires prev_digest/digest and chain checked on later writes |
| S07 | done | `cli/file-state` pause marker does not touch rows/cursors |

## 8. Review amendments

| Item | Status | Test / note |
|---|---|---|
| 8.1 unread index | done | `schema/capture-unacked`; `bus/store-post-read-ack`; importer rebuild in `bus/import-synthetic` |
| 8.2 exact bus rules | done | `bus/T05..., T06...: golden vectors...`; `conformance/bus_rules_golden.tsv`; config keys in settings |
| 8.3 importer | done | `bus/import-synthetic` (opens source with `bsqlite.Database.open`; old map/replay/digest helpers dropped) |
| 8.4 durability/throughput | done | `schema/configure_connection`; `msg/cli-serve-lock` CLI routes through running server (BOARD_URL / `server.port`) and falls back direct; `msg/cli-backup`; 1M-row FULL run repeatable with `bench/load_gate.sh` |
| 8.5 capture | done | `bus/capture-bodies-spool`; `bus/archive-capture-dedupe`; `cli/capture-search-readonly` (redaction + spool retry) |
| 8.6 growth/reading | done | `bus/search-view-archive` (FTS/older cursor/dashboard archive); `http_board: list... dashboard Bus filters`; `msg/route-search` |
| 8.7 drop-in | partial | `http/real-server` serves all `/v1/bus/{post,read,ack,status,asks,consume,checkpoint}` routes with same JSON; `read`/`status`/`asks` match the old bus in a parallel diff on a copy (1,762 of 1,766 calls, old tool failed on the other 4); host cutover (shim/outbox/freeze) has not been performed |
| 8.8 model/packages | done | model capture fields present, existing rule signatures kept; full `blood check`/`blood test` pass |
| 8.9 load gate | done | `bench/load_gate.sh 1000000 /tmp/load-gate-1m`; seed 1,000,000 rows; 16 mixed processes + kill -9 during acks; workers now FULL; repeat with the command above |

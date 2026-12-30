# blood-board feature status (2026-12-30)

Test command for all rows: `blood check && blood build board.main -o board && blood test` (146 passed on Blood 0.0.26); `sh conformance/run.sh` gives `blood: 20/20 lines match`.
Status is per row: **done** means implemented and covered by the named passing test; **partial** means the store/rule exists and is tested but the full row (e.g. HTTP route, multi-process detail, or a specific edge) is missing or untested; **missing** means not implemented.

## 4.1 msgboard CLI, routes, data, delivery, concurrency

| ID | Status | Test / note |
|---|---|---|
| M-C01 | done | `cli/binary-board-verbs` (init, token 0600); `msg/store-migrate` |
| M-C02 | done | `msg/cli-serve-lock` (init layout, first serve writes `server.port`, second serve same dir exits 1); `http/real-server` serves |
| M-C03 | partial | `cli/binary-board-verbs` restores a replica directory; no periodic snapshot or `hf://` transport |
| M-C04 | done | `msg/cli-backup`; `cli/binary-board-verbs`; backup now also runs `integrity_check` on the copy |
| M-C05 | done | `msg/cli-rotate-token`; `cli/binary-board-verbs` |
| M-C06 | done | `cli/binary-board-verbs` (demo; deploy-space missing token exits 1) |
| M-C07 | partial | constants in `model.blood`; `BOARD_DB`/`BUS_SENDER`/`HF_TOKEN` used; no config-env test for every variable |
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
| M-D02 | partial | `msg/store-migrate` (v0->v1, newer refused, backup helper); automatic pre-upgrade backup path exists but only v1 baseline is testable |
| M-D03 | done | `msg/store-credential` |
| M-D04 | done | `msg/write-idem` (per-sender idempotency, per-channel seq; schema constraints) |
| M-D05 | done | `msg/store-channel-schema` |
| M-D06 | done | `msg/store-blobs` |
| M-D07 | done | `msg/route-edit-delete`; `msg/route-search` |
| M-D08 | done | `msg/route-invites` (audit_log row on create_invite) |
| M-D09 | done | `msg/store-doc-versions` |
| M-D10 | done | `msg/store-layout` token 0600 + blobs/storage-cache; `msg/cli-serve-lock` two-process `server.lock` flock refusal |
| M-D11 | partial | directory restore tested `cli/binary-board-verbs`; periodic snapshot, divergence base check, `hf://` missing |
| M-D12 | done | `msg/store-coexist` |
| M-D13 | done | `msg/store-idempotent` |
| M-F01 | done | `msg/write-idem` per-channel seq; `msg/write-seq` four processes x 40 -> contiguous 1..160 |
| M-F02 | done | `msg/write-idem`; `bus/T02-idempotency` rule tables |
| M-F03 | done | `msg/write-thread` |
| M-F04 | done | `msg/read-page` |
| M-F05 | partial | `http/route-threads-activity-http` timed ~1s activity wait, `http/messages-wait` timed ~1s messages wait, revoke-before-wait 401; concurrent post/revoke during wait not simulated |
| M-F06 | done | `msg/activity`; `http/route-threads-activity-http` asserts 1.5s wake coalesce timing and re-auth after sleep |
| M-F07 | done | `msg/reads`; `http/route-threads-activity-http` asserts channel_reads and thread_reads route markers |
| M-F08 | done | `msg/reads`; `http/route-threads-activity-http` asserts both msgboard ack routes return 404 |
| M-X01 | done | `msg/load-shed`: 1000 queued cap -> 503 overloaded + Retry-After; SQLite single-writer pool + FULL per connection (`load_gate` bench) |
| M-X02 | done | `msg/shutdown`: 512 write cap -> 503 overloaded; shutdown -> 503 shutting_down and long-poll returns immediately |
| M-X03 | done | `msg/poll-cap`: 2000 open polls -> 429 too_many_polls + Retry-After for read and activity |
| M-X04 | done | `msg/upload-limits`: 4 uploads -> 429, >50MiB body -> 413, attachment/avatar/storage caps; store size checks |
... (+60 lines) [see remaining: rtk proxy git show 'lane/bb-auth-swarm:labs/board-notes/STATUS.md' | tail -n +79]
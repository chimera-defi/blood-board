#!/bin/sh
# Two server processes on one SQLite file, concurrent HTTP edits and same-key posts.
# Part 2: two concurrent PATCH edits must both succeed and land edit_rev 1 and 2.
# Part 3: two concurrent POSTs with the same Idempotency-Key must answer one 201 and one 200.
# Needs: curl, jq, sqlite3. Blood: $BLOOD, else `blood`, else toolchain v0.0.26.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BLOOD=${BLOOD:-$(command -v blood || echo "$HOME/.blood/toolchains/v0.0.26/blood")}
TMP=$(mktemp -d)
PIDS=""
LOCKPID=""
cleanup() {
  for p in $PIDS $LOCKPID; do kill "$p" 2>/dev/null || true; done
  for p in $PIDS $LOCKPID; do wait "$p" 2>/dev/null || true; done
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

BIN="$TMP/board"
"$BLOOD" build board.main -o "$BIN" >/dev/null
DATA="$TMP/data"
"$BIN" init --data-dir "$DATA" >/dev/null
TOKEN=$(cat "$DATA/operator.token")
DB="$DATA/board.db"

# Call this directly, not in $( ): a subshell would lose the PIDS that cleanup kills. The port is left in $port.
start_server() {
  not_port=${1:-}
  "$BIN" --db "$DB" serve --data-dir "$DATA" --port 0 >"$DATA/server.$not_port.log" 2>&1 &
  pid=$!
  PIDS="$PIDS $pid"
  i=0
  while [ $i -lt 150 ]; do
    if [ -s "$DATA/server.port" ]; then
      port=$(cat "$DATA/server.port")
      if [ "$port" != "$not_port" ] && curl -fsS "http://127.0.0.1:$port/v1/health" >/dev/null 2>&1; then
        return 0
      fi
    fi
    i=$((i + 1))
    sleep 0.1
  done
  echo "server did not become healthy" >&2
  cat "$DATA/server.$not_port.log" >&2 || true
  return 1
}

start_server ""
P1=$port
# Second server on the same database: drop the first server's lock file so the
# second process can bind the same data directory and file (the first keeps its
# lock on the unlinked inode).
rm -f "$DATA/.server.lock.lock"
start_server "$P1"
P2=$port
BASE1="http://127.0.0.1:$P1"
BASE2="http://127.0.0.1:$P2"

hold_lock() {
  ( printf 'BEGIN IMMEDIATE;\n'; sleep "$1"; printf 'COMMIT;\n' ) | sqlite3 "$DB" &
  LOCKPID=$!
  sleep 0.3
}

fail=0

# Part 2: concurrent edits of one message.
for round in 1 2 3; do
  code=$(curl -sS -o "$TMP/m.$round" -w '%{http_code}' -X POST \
    -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: edit-setup-$round" \
    -H 'Content-Type: application/json' -d '{"body":"root"}' \
    "$BASE1/v1/channels/general/messages")
  mid=$(jq -r .id "$TMP/m.$round")
  hold_lock 1.0
  curl -sS -o "$TMP/e1.$round" -w '%{http_code}' -X PATCH \
    -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
    -d "{\"body\":\"left-$round\"}" \
    "$BASE1/v1/channels/general/messages/$mid" > "$TMP/s1.$round" &
  c1=$!
  curl -sS -o "$TMP/e2.$round" -w '%{http_code}' -X PATCH \
    -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
    -d "{\"body\":\"right-$round\"}" \
    "$BASE2/v1/channels/general/messages/$mid" > "$TMP/s2.$round" &
  c2=$!
  wait "$c1" "$c2"
  wait "$LOCKPID"
  LOCKPID=""
  s1=$(cat "$TMP/s1.$round")
  s2=$(cat "$TMP/s2.$round")
  revs=$(curl -sS -H "Authorization: Bearer $TOKEN" \
    "$BASE1/v1/channels/general/messages/$mid/revisions" | jq '.revisions | length')
  rev=$(sqlite3 "$DB" "SELECT edit_rev FROM messages WHERE id='$mid';")
  if [ "$s1" != 200 ] || [ "$s2" != 200 ] || [ "$rev" != 2 ] || [ "$revs" != 2 ]; then
    echo "part2 edit round $round FAIL: statuses=$s1,$s2 edit_rev=$rev revisions=$revs"
    fail=1
  else
    echo "part2 edit round $round ok: statuses=$s1,$s2 edit_rev=$rev revisions=$revs"
  fi
done

# Part 3: concurrent same-key posts.
for round in 1 2 3; do
  key="same-key-$round"
  hold_lock 1.0
  curl -sS -o "$TMP/p1.$round" -w '%{http_code}' -X POST \
    -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: $key" \
    -H 'Content-Type: application/json' -d "{\"body\":\"same-$round\"}" \
    "$BASE1/v1/channels/general/messages" > "$TMP/ps1.$round" &
  c1=$!
  curl -sS -o "$TMP/p2.$round" -w '%{http_code}' -X POST \
    -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: $key" \
    -H 'Content-Type: application/json' -d "{\"body\":\"same-$round\"}" \
    "$BASE2/v1/channels/general/messages" > "$TMP/ps2.$round" &
  c2=$!
  wait "$c1" "$c2"
  wait "$LOCKPID"
  LOCKPID=""
  s1=$(cat "$TMP/ps1.$round")
  s2=$(cat "$TMP/ps2.$round")
  n=$(sqlite3 "$DB" "SELECT COUNT(*) FROM messages WHERE request_id='$key' AND sender_id='operator';")
  n201=0
  n200=0
  [ "$s1" = 201 ] && n201=$((n201 + 1))
  [ "$s2" = 201 ] && n201=$((n201 + 1))
  [ "$s1" = 200 ] && n200=$((n200 + 1))
  [ "$s2" = 200 ] && n200=$((n200 + 1))
  if [ "$n201" != 1 ] || [ "$n200" != 1 ] || [ "$n" != 1 ]; then
    echo "part3 same-key round $round FAIL: statuses=$s1,$s2 rows=$n"
    fail=1
  else
    echo "part3 same-key round $round ok: statuses=$s1,$s2 rows=$n"
  fi
done

if [ "$fail" != 0 ]; then
  echo "board_concurrency: FAIL"
  exit 1
fi
echo "board_concurrency: PASS"

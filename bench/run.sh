#!/bin/sh
# Repeatable benchmark: board-core HTTP vs huggingface/msgboard HTTP on this machine.
# Requires: ./board and ./bench-bin built, curl, sqlite3, and a msgboard checkout at the pinned commit.
# Usage: MSGBOARD_DIR=/path/to/msgboard sh bench/run.sh
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BOARD_BIN=${BOARD_BIN:-$ROOT/board}
BENCH_BIN=${BENCH_BIN:-$ROOT/bench-bin}
MSGBOARD_DIR=${MSGBOARD_DIR:?set MSGBOARD_DIR to a msgboard checkout}
WRITERS_LIST=${WRITERS_LIST:-"1 4 16"}
PER_WRITER=${PER_WRITER:-100}
POSTS_PER_CELL=${POSTS_PER_CELL:-}
BODY_BYTES=${BODY_BYTES:-256}
READS=${READS:-200}
ORDER=${ORDER:-"board-core msgboard"}
TMP=$(mktemp -d)
PIDS=""
cleanup() {
  for p in $PIDS; do kill "$p" 2>/dev/null || true; done
  for p in $PIDS; do wait "$p" 2>/dev/null || true; done
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

db_bytes() {
  sqlite3 -cmd '.timeout 5000' "$1/board.db" 'PRAGMA wal_checkpoint(TRUNCATE);' >/dev/null
  total=0
  for f in "$1/board.db" "$1/board.db-wal"; do
    [ -f "$f" ] && total=$((total + $(wc -c < "$f")))
  done
  echo "$total"
}

wait_health() {
  i=0
  while [ $i -lt 100 ]; do
    if curl -fsS "http://127.0.0.1:$1/v1/health" >/dev/null 2>&1; then return 0; fi
    i=$((i + 1)); sleep 0.1
  done
  echo "server on port $1 did not become healthy" >&2
  return 1
}

check_alive() {
  if ! curl -fsS "http://127.0.0.1:$1/v1/health" >/dev/null 2>&1; then
    echo "$2 server on port $1 is not alive" >&2
    return 1
  fi
}

run_one() {
  service=$1; port=$2; dir=$3; path=$4
  if [ "$service" = "board-core" ]; then
    "$BOARD_BIN" init --data-dir "$dir" >/dev/null
    token=$(cat "$dir/operator.token")
    "$BOARD_BIN" --db "$dir/board.db" serve --data-dir "$dir" --host 127.0.0.1 --port "$port" >"$dir/server.log" 2>&1 &
  else
    (cd "$MSGBOARD_DIR" && uv run msgboard init --data-dir "$dir" >/dev/null)
    token=$(cat "$dir/operator.token")
    (cd "$MSGBOARD_DIR" && exec uv run msgboard serve --data-dir "$dir" --host 127.0.0.1 --port "$port" >"$dir/server.log" 2>&1) &
  fi
  pid=$!
  PIDS="$PIDS $pid"
  wait_health "$port"
  base=$(db_bytes "$dir")
  rows=0
  for w in $WRITERS_LIST; do
    if [ -n "$POSTS_PER_CELL" ]; then
      per=$(( (POSTS_PER_CELL + w - 1) / w ))
    else
      per=$PER_WRITER
    fi
    t0=$(date +%s%N)
    wpids=""
    i=0
    while [ $i -lt "$w" ]; do
      "$BENCH_BIN" post "$port" "$path" "$token" "bench" "$i" "$per" "$BODY_BYTES" >"$dir/post-$w-$i.txt" &
      wpids="$wpids $!"
      i=$((i + 1))
    done
    for p in $wpids; do wait "$p" 2>/dev/null || true; done
    t1=$(date +%s%N)
    ok=$(cat "$dir"/post-"$w"-*.txt | awk '{for(j=1;j<=NF;j++){split($j,a,"="); if(a[1]=="ok") s+=a[2]}} END{print s+0}')
    err=$(cat "$dir"/post-"$w"-*.txt | awk '{for(j=1;j<=NF;j++){split($j,a,"="); if(a[1]=="err") s+=a[2]}} END{print s+0}')
    ms=$(( (t1 - t0) / 1000000 ))
    rate=$(awk -v n="$ok" -v ms="$ms" 'BEGIN{ if(ms>0) printf "%.0f", n*1000/ms; else print 0 }')
    echo "$service writers=$w posts=$ok errors=$err ms=$ms posts_per_s=$rate"
    rows=$((rows + ok))
    rm -f "$dir"/post-"$w"-*.txt
    check_alive "$port" "$service"
  done
  echo "$service read $( "$BENCH_BIN" read "$port" "$path" "$token" "$READS" )"
  check_alive "$port" "$service"
  after=$(db_bytes "$dir")
  check_alive "$port" "$service"
  echo "$service db_base_bytes=$base db_after_bytes=$after rows=$rows bytes_per_message=$(awk -v a="$after" -v b="$base" -v n="$rows" 'BEGIN{ if(n>0) printf "%.1f", (a-b)/n; else print 0}')"
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}

for service in $ORDER; do
  case "$service" in
    board-core) run_one board-core 18870 "$TMP/bc" /v1/channels/general/messages ;;
    msgboard) run_one msgboard 18871 "$TMP/mb" /v1/channels/1/messages ;;
    *) echo "unknown service: $service" >&2; exit 2 ;;
  esac
done

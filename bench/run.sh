#!/bin/sh
# Repeatable benchmark: board-core HTTP vs huggingface/msgboard HTTP on this machine.
# Requires: ./board and ./bench built, curl, and a msgboard checkout at the pinned commit.
# Usage: MSGBOARD_DIR=/path/to/msgboard sh bench/run.sh
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BOARD_BIN=${BOARD_BIN:-$ROOT/board}
BENCH_BIN=${BENCH_BIN:-$ROOT/bench-bin}
MSGBOARD_DIR=${MSGBOARD_DIR:?set MSGBOARD_DIR to a msgboard checkout}
WRITERS_LIST=${WRITERS_LIST:-"1 4 16"}
PER_WRITER=${PER_WRITER:-100}
BODY_BYTES=${BODY_BYTES:-256}
READS=${READS:-200}
TMP=$(mktemp -d)
PIDS=""
cleanup() {
  for p in $PIDS; do kill "$p" 2>/dev/null || true; done
  for p in $PIDS; do wait "$p" 2>/dev/null || true; done
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

db_bytes() {
  total=0
  for f in "$1/board.db" "$1/board.db-wal" "$1/board.db-shm"; do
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

run_one() {
  service=$1; port=$2; dir=$3; path=$4
  if [ "$service" = "board-core" ]; then
    "$BOARD_BIN" init --data-dir "$dir" >/dev/null
    token=$(cat "$dir/operator.token")
    "$BOARD_BIN" --db "$dir/board.db" serve --data-dir "$dir" --host 127.0.0.1 --port "$port" >"$dir/server.log" 2>&1 &
  else
    (cd "$MSGBOARD_DIR" && uv run msgboard init --data-dir "$dir" >/dev/null)
    token=$(cat "$dir/operator.token")
    (cd "$MSGBOARD_DIR" && uv run msgboard serve --data-dir "$dir" --host 127.0.0.1 --port "$port" >"$dir/server.log" 2>&1) &
  fi
  pid=$!
  PIDS="$PIDS $pid"
  wait_health "$port"
  base=$(db_bytes "$dir")
  for w in $WRITERS_LIST; do
    t0=$(date +%s%N)
    wpids=""
    i=0
    while [ $i -lt "$w" ]; do
      "$BENCH_BIN" post "$port" "$path" "$token" "bench" "$i" "$PER_WRITER" "$BODY_BYTES" >"$dir/post-$w-$i.txt" &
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
    rm -f "$dir"/post-"$w"-*.txt
  done
  echo "$service read $( "$BENCH_BIN" read "$port" "$path" "$token" "$READS" )"
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  after=$(db_bytes "$dir")
  rows=$(( $(echo $WRITERS_LIST | awk '{for(i=1;i<=NF;i++) s+=$i} END{print s}') * PER_WRITER ))
  echo "$service db_base_bytes=$base db_after_bytes=$after rows=$rows bytes_per_message=$(awk -v a="$after" -v b="$base" -v n="$rows" 'BEGIN{printf "%.1f", (a-b)/n}')"
}

run_one board-core 18870 "$TMP/bc" /v1/channels/general/messages
run_one msgboard 18871 "$TMP/mb" /v1/channels/1/messages

#!/bin/sh
# Load gate for the bus schema.
# Real board schema, seeded rows, 16 concurrent processes mixing post/read/ack/search,
# plus kill -9 during acks; verifies every acknowledged post and ack line survives.
set -eu
ROWS=${1:-1000000}
OUT=${2:-$(mktemp -d)}
mkdir -p "$OUT"
BLOOD=${BLOOD:-$(command -v blood || echo "$HOME/.blood/toolchains/v0.0.26/blood")}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BIN="$OUT/load_gate"
DB="$OUT/board.db"
rm -f "$DB" "$DB-wal" "$DB-shm"
cd "$ROOT"
"$BLOOD" build board.load_gate.main -o "$BIN" >/dev/null
"$BIN" seed "$DB" "$ROWS" | tee "$OUT/seed.txt"

start=$(date +%s)
pids=""
i=0
while [ $i -lt 7 ]; do
  "$BIN" post "$DB" "$i" 40 > "$OUT/p$i.out" 2>&1 &
  pids="$pids $!"
  i=$((i+1))
done
i=0
while [ $i -lt 4 ]; do
  "$BIN" read "$DB" "$((i+7))" 80 > "$OUT/r$i.out" 2>&1 &
  pids="$pids $!"
  i=$((i+1))
done
i=0
while [ $i -lt 2 ]; do
  "$BIN" search "$DB" "$((i+11))" 40 > "$OUT/s$i.out" 2>&1 &
  pids="$pids $!"
  i=$((i+1))
done
"$BIN" ack "$DB" 13 15 > "$OUT/a13.out" 2>&1 &
pids="$pids $!"
akill_pids=""
"$BIN" ackflood "$DB" 14 > "$OUT/a14.out" 2>&1 &
akill_pids="$akill_pids $!"
"$BIN" ackflood "$DB" 15 > "$OUT/a15.out" 2>&1 &
akill_pids="$akill_pids $!"

sleep 1.5
for p in $akill_pids; do kill -9 "$p" 2>/dev/null || true; done
for p in $pids; do wait "$p" || true; done
for p in $akill_pids; do wait "$p" || true; done
end=$(date +%s)

cat "$OUT"/p*.out "$OUT"/a*.out > "$OUT/acked.all"
"$BIN" verify "$DB" "$OUT/acked.all" "$OUT/acked.all" | tee "$OUT/result.txt"
echo "elapsed_s=$((end-start)) out=$OUT"
#!/bin/sh
# Runs mailbox.jsonl through the Blood adapter and compares every line. Needs jq.
# Blood: $BLOOD, else `blood` on PATH, else ~/.blood/toolchains/v0.0.26/blood.
set -eu
cd "$(dirname "$0")/.."
BLOOD=${BLOOD:-$(command -v blood || echo "$HOME/.blood/toolchains/v0.0.26/blood")}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$BLOOD" build conformance.main -o "$tmp/blood-adapter"
jq -c .op conformance/mailbox.jsonl > "$tmp/ops"
jq -c .expect conformance/mailbox.jsonl > "$tmp/expect"
"$tmp/blood-adapter" "$tmp/log.jsonl" < "$tmp/ops" > "$tmp/out"
jq -c . "$tmp/out" > "$tmp/got"
diff "$tmp/expect" "$tmp/got"
echo "blood: $(wc -l < "$tmp/got")/$(wc -l < "$tmp/expect") lines match"

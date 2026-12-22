#!/bin/sh
# Recompute the lock file and all results from the recorded model answers. No model needed.
set -eu
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
uv run toolshake shake benchmarks/suite.jsonl -o "$out/lock.json" --replay benchmarks/cache.jsonl
diff "$out/lock.json" benchmarks/toolshake.lock.json
uv run toolshake eval benchmarks/suite.jsonl --lock "$out/lock.json" \
  --replay benchmarks/cache.jsonl --json "$out/results.json"
diff "$out/results.json" benchmarks/results.json
echo "OK: lock file and results match the committed ones"

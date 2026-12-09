#!/usr/bin/env bash
# For helpers: runs the whole workshop on a fresh node and reports PASS or FAIL.
#   bash scripts/selftest.sh        (deletes the "marvel" index first!)
set -uo pipefail
ES="${OPENSEARCH_URL:-http://localhost:9200}"
fail() { echo "FAIL: $*"; exit 1; }

until curl -sf "$ES/_ingest/pipeline/marvel-embed" >/dev/null; do echo "waiting for workshop: READY ..."; sleep 5; done
curl -s -XDELETE "$ES/marvel" >/dev/null
# The index body, exactly as in queries/devtools.txt.
body=$(awk '/^PUT marvel$/{f=1; next} f&&/^$/{exit} f' queries/devtools.txt)
curl -sf -XPUT "$ES/marvel" -H 'Content-Type: application/json' -d "$body" >/dev/null || fail "create index"
bash scripts/load.sh | tail -1 | grep -q "All loaded" || fail "load"
python3 scripts/ask.py "who is Loki's father" | grep -q "Loki Laufeyson" || fail "semantic search"
curl -s "$ES/marvel/_search" -H 'Content-Type: application/json' \
  -d '{"size":0,"query":{"term":{"categories":"Worthy of Mjolnir"}},"aggs":{"w":{"terms":{"field":"title","size":50}}}}' \
  | grep -q "Thor Odinson" || fail "category list"
echo "PASS"

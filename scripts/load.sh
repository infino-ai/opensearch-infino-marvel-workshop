#!/usr/bin/env bash
# Sends every file in ./data to OpenSearch with the _bulk API, then checks the count.
#   bash scripts/load.sh
# The "marvel" index must exist first (README step 5). OpenSearch makes a vector
# for every chunk as it arrives, so this takes a few minutes.
set -euo pipefail

ES="${OPENSEARCH_URL:-http://localhost:9200}"
INDEX=marvel

curl -fs "$ES/$INDEX" >/dev/null || { echo "The '$INDEX' index does not exist yet. Do README step 5 first."; exit 1; }

expected=0
start=$(date +%s)
for f in data/marvel_core_*.ndjson; do
  docs=$(( $(wc -l < "$f") / 2 ))
  expected=$(( expected + docs ))
  printf "loading %s (%s chunks)... " "$(basename "$f")" "$docs"
  reply=$(curl -s -XPOST "$ES/_bulk" -H 'Content-Type: application/x-ndjson' --data-binary @"$f")
  if echo "$reply" | grep -q '"errors":false'; then
    echo "ok"
  else
    echo "FAILED"
    echo "$reply" | grep -o '"reason":"[^"]*"' | sort | uniq -c | head -5
    echo "See Troubleshooting in the README."
    exit 1
  fi
done

# Builds the vector index now instead of in the background, so searches are exact right away.
curl -s -XPOST "$ES/$INDEX/_forcemerge" >/dev/null
count=$(curl -s "$ES/$INDEX/_count" | sed -n 's/.*"count":\([0-9]*\).*/\1/p')
echo "took $(( $(date +%s) - start ))s; sent $expected chunks, the index holds $count"
[ "$count" = "$expected" ] || { echo "The numbers differ: something was lost. Tell a helper."; exit 1; }
echo "All loaded."

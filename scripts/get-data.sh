#!/usr/bin/env bash
# Downloads the workshop data (10 files, 35 MB) from Hugging Face into ./data
#   bash scripts/get-data.sh
set -euo pipefail

HF_REPO="${HF_REPO:-adityasd314/marvel-fandom-earth616}"
FILES=10
BASE="https://huggingface.co/datasets/$HF_REPO/resolve/main/workshop"

mkdir -p data
for i in $(seq -w 1 "$FILES"); do
  f="marvel_core_$i.ndjson"
  if [ -s "data/$f" ]; then
    echo "have     $f"
    continue
  fi
  echo "download $f"
  curl -fsSL --retry 3 -o "data/$f.part" "$BASE/$f"
  mv "data/$f.part" "data/$f"
done
echo "Done: $(ls data/*.ndjson | wc -l | tr -d ' ') files in ./data"

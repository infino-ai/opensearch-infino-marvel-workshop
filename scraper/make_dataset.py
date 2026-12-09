#!/usr/bin/env python3
"""Build the Hugging Face dataset files from pages.jsonl.

  python make_dataset.py pages.jsonl OUT_DIR

Writes:
  pages.jsonl                  every scraped page (infobox fields + sections)
  chunks.parquet               every page cut into ~90-word chunks, ready to embed
  workshop/marvel_core_NN.ndjson
                               the workshop subset in OpenSearch _bulk format,
                               text only (the node embeds it), 2,000 docs per file
"""
import json
import os
import shutil
import sys

import pyarrow as pa
import pyarrow.parquet as pq

import build

# The node's MiniLM reads at most 128 word pieces; 90 words stays under that.
build.CHUNK_WORDS = 90
build.OVERLAP_WORDS = 20
INDEX = "marvel"
DOCS_PER_FILE = 2000
# Workshop subset: the biggest pages of each kind, plus every page in the
# categories the workshop asks about, so list questions have full answers.
TOP = {"character": 1000, "item": 150, "team": 150, "organization": 50, "race": 50}
# At most this many chunks per page in the workshop subset, best sections first.
MAX_CHUNKS_PER_PAGE = 10
SECTION_ORDER = ["Profile", "Overview", "Powers", "Abilities", "Weaknesses", "Equipment",
                 "Weapons", "Text", "Personality", "History"]
SHOWCASE = {"Worthy of Mjolnir", "Infinity Gauntlet wielders", "Symbiotes", "Wakandans",
            "Telepathy", "Avengers members"}

src, out = sys.argv[1], sys.argv[2]
os.makedirs(f"{out}/workshop", exist_ok=True)
pages = [json.loads(line) for line in open(src)]
shutil.copy(src, f"{out}/pages.jsonl")


def size(p):
    return sum(len(t) for t in p["sections"].values())


def rows(p):
    for sec, n, text in build.chunks_of(p):
        yield {"id": f"{p['title']}#{sec}#{n}", "title": p["title"], "section": sec, "chunk": n,
               "group": p["group"], "url": p["url"], "categories": p["categories"], "text": text}


allrows = [r for p in pages for r in rows(p)]
pq.write_table(pa.Table.from_pylist(allrows), f"{out}/chunks.parquet", compression="zstd")
print(f"chunks.parquet: {len(allrows)} chunks from {len(pages)} pages")

keep = set()
for group, n in TOP.items():
    keep.update(p["title"] for p in sorted((p for p in pages if p["group"] == group),
                                           key=size, reverse=True)[:n])
keep.update(p["title"] for p in pages if SHOWCASE & set(p["categories"]))
def core_rows(p):
    order = {name: i for i, name in enumerate(SECTION_ORDER)}
    rs = sorted(rows(p), key=lambda r: (order.get(r["section"], len(order)), r["chunk"]))
    return rs[:MAX_CHUNKS_PER_PAGE]


core = [r for p in pages if p["title"] in keep for r in core_rows(p)]
for i in range(0, len(core), DOCS_PER_FILE):
    with open(f"{out}/workshop/marvel_core_{i // DOCS_PER_FILE + 1:02d}.ndjson", "w") as f:
        for r in core[i:i + DOCS_PER_FILE]:
            doc = dict(r)
            f.write(json.dumps({"index": {"_index": INDEX, "_id": doc.pop("id")}}) + "\n")
            f.write(json.dumps(doc) + "\n")
print(f"workshop: {len(core)} chunks from {len(keep)} pages, "
      f"{(len(core) + DOCS_PER_FILE - 1) // DOCS_PER_FILE} files")

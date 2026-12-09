#!/usr/bin/env python3
"""Chunk scraped Marvel pages, embed them locally, and bulk-load OpenSearch.

  python build.py --pages pages.jsonl --index marvel --model sentence-transformers/all-MiniLM-L6-v2

One document per chunk:
  title, section, group, url, categories (keyword), text (BM25), embedding (knn_vector)
"""
import argparse
import json
import time

import requests
from osclient import S
import torch
from sentence_transformers import SentenceTransformer

CHUNK_WORDS = 150    # fits all-MiniLM-L6-v2's 256-token window with the title prefix
OVERLAP_WORDS = 30   # so a fact split at a boundary is still whole in one chunk
BULK_DOCS = 500
EMBED_BATCH = 128

# Models that want an instruction prefix on documents vs queries.
PREFIX = {
    "nomic-ai/nomic-embed-text-v1.5": ("search_document: ", "search_query: "),
    "BAAI/bge-small-en-v1.5": ("", "Represent this sentence for searching relevant passages: "),
}


def profile_text(fields):
    return ". ".join(f"{k}: {v}" for k, v in fields.items() if k != "Quotation")


def chunks_of(page):
    secs = dict(page["sections"])
    if page["fields"]:
        secs = {"Profile": profile_text(page["fields"]), **secs}
    for name, text in secs.items():
        words = text.split()
        step = CHUNK_WORDS - OVERLAP_WORDS
        for n, start in enumerate(range(0, max(len(words), 1), step)):
            body = " ".join(words[start:start + CHUNK_WORDS])
            if not body:
                break
            yield name, n, f"{page['title']} | {name}: {body}"
            if start + CHUNK_WORDS >= len(words):
                break


def create_index(es, index, dim, replace):
    if replace:
        S.delete(f"{es}/{index}")
    body = {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0, "index.knn": True},
        "mappings": {"properties": {
            "title": {"type": "keyword"},
            "section": {"type": "keyword"},
            "group": {"type": "keyword"},
            "url": {"type": "keyword"},
            "categories": {"type": "keyword"},
            "chunk": {"type": "integer"},
            "text": {"type": "text"},
            "embedding": {"type": "knn_vector", "dimension": dim,
                          "space_type": "cosinesimil"},
        }},
    }
    r = S.put(f"{es}/{index}", json=body)
    print("create index:", r.status_code, r.text[:300])
    r.raise_for_status()


def bulk(es, index, docs):
    lines = []
    for d in docs:
        lines.append(json.dumps({"index": {"_index": index, "_id": d.pop("_id")}}))
        lines.append(json.dumps(d))
    r = S.post(f"{es}/_bulk", data="\n".join(lines) + "\n",
                      headers={"Content-Type": "application/x-ndjson"})
    r.raise_for_status()
    j = r.json()
    if j.get("errors"):
        bad = [i for i in j["items"] if i["index"].get("error")]
        raise RuntimeError(f"{len(bad)} bulk errors, first: {bad[0]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="pages.jsonl")
    ap.add_argument("--es", default="http://localhost:9820")
    ap.add_argument("--index", default="marvel")
    ap.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()

    torch.set_num_threads(torch.get_num_threads())
    model = SentenceTransformer(a.model, trust_remote_code=True)
    doc_prefix = PREFIX.get(a.model, ("", ""))[0]
    dim = model.get_sentence_embedding_dimension()
    create_index(a.es, a.index, dim, a.replace)

    docs = []
    with open(a.pages) as f:
        for i, line in enumerate(f):
            if a.limit and i >= a.limit:
                break
            p = json.loads(line)
            for sec, n, text in chunks_of(p):
                docs.append({"_id": f"{p['title']}#{sec}#{n}", "title": p["title"],
                             "section": sec, "chunk": n, "group": p["group"],
                             "url": p["url"], "categories": p["categories"], "text": text})
    print(f"{len(docs)} chunks from {i + 1} pages")

    t0 = time.time()
    for s in range(0, len(docs), BULK_DOCS):
        batch = docs[s:s + BULK_DOCS]
        vecs = model.encode([doc_prefix + d["text"] for d in batch],
                            batch_size=EMBED_BATCH, normalize_embeddings=True)
        for d, v in zip(batch, vecs):
            d["embedding"] = [round(float(x), 6) for x in v]
        bulk(a.es, a.index, batch)
        n = s + len(batch)
        print(f"{n}/{len(docs)}  {n / (time.time() - t0):.0f} chunks/s", flush=True)
    S.post(f"{a.es}/{a.index}/_refresh")
    print("done in", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()

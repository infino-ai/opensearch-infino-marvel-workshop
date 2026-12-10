#!/usr/bin/env python3
"""Ask the Marvel index a question three ways: keyword, semantic and hybrid.

  python3 scripts/ask.py "who is worthy of lifting Mjolnir"
  python3 scripts/ask.py "who is worthy of lifting Mjolnir" --only character
  python3 scripts/ask.py "who is worthy of lifting Mjolnir" --show-text

Needs only Python 3 (no pip install). OpenSearch turns the question into a
vector with the same model that embedded the documents.
"""
import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

# The shared server takes a password: OPENSEARCH_URL=https://user:password@host/os
_url = urllib.parse.urlsplit(os.environ.get("OPENSEARCH_URL", "http://localhost:9200"))
ES = urllib.parse.urlunsplit(_url._replace(netloc=_url.hostname + (f":{_url.port}" if _url.port else ""))).rstrip("/")
AUTH = {}
if _url.username:
    _pair = f"{urllib.parse.unquote(_url.username)}:{urllib.parse.unquote(_url.password or '')}"
    AUTH = {"Authorization": "Basic " + base64.b64encode(_pair.encode()).decode()}
INDEX = "marvel"
MODEL_NAME = "workshop-minilm"
CHUNKS = 30  # chunks fetched per search; several can come from the same page
PAGES = 5    # pages shown per search


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(ES + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **AUTH})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"OpenSearch said {e.code}: {e.read().decode()[:300]}")
    except urllib.error.URLError as e:
        raise SystemExit(f"Cannot reach OpenSearch at {ES} ({e.reason}). Is it running?")


def model_id():
    r = call("POST", "/_plugins/_ml/models/_search", {"size": 1, "query": {"bool": {
        "must": [{"match_phrase": {"name": MODEL_NAME}}],
        "must_not": [{"exists": {"field": "chunk_number"}}]}}})
    hits = r["hits"]["hits"]
    if not hits:
        raise SystemExit("The model is not set up yet. Wait for 'workshop: READY' in the logs.")
    return hits[0]["_id"]


def embed(text):
    r = call("POST", f"/_plugins/_ml/_predict/text_embedding/{model_id()}",
             {"text_docs": [text], "target_response": ["sentence_embedding"]})
    return r["inference_results"][0]["output"][0]["data"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question")
    ap.add_argument("--only", choices=["character", "item", "team", "organization", "race"],
                    help="search only this kind of page")
    ap.add_argument("--show-text", action="store_true", help="print the best chunk of each page")
    a = ap.parse_args()

    vector = embed(a.question)
    keep = [{"term": {"group": a.only}}] if a.only else []
    searches = {
        "keyword (BM25)": {"bool": {"must": [{"match": {"text": a.question}}], "filter": keep}},
        "semantic (vector)": {"knn": {"embedding": {"vector": vector, "k": CHUNKS,
                                                    **({"filter": {"bool": {"filter": keep}}} if keep else {})}}},
        "hybrid (both)": {"infino_hybrid": {"text_column": "text", "query": a.question,
                                            "vector_column": "embedding", "vector": vector, "k": CHUNKS}},
    }
    print(f"\nQuestion: {a.question}\n")
    for name, query in searches.items():
        if a.only and name.startswith("hybrid"):
            query = None  # infino_hybrid takes no filter; filter its results below instead
        t0 = time.time()
        r = call("POST", f"/{INDEX}/_search", {"size": CHUNKS, "_source": ["title", "group", "section", "text"],
                                              "query": query or searches[name]})
        ms = (time.time() - t0) * 1000
        print(f"--- {name}  ({ms:.0f} ms)")
        seen = []
        for h in r["hits"]["hits"]:
            s = h["_source"]
            if (a.only and s["group"] != a.only) or s["title"] in [t for t, _ in seen]:
                continue
            seen.append((s["title"], s))
            if len(seen) == PAGES:
                break
        for i, (title, s) in enumerate(seen, 1):
            print(f"  {i}. {title}   [{s['section']}]")
            if a.show_text:
                print("     " + s["text"].split(": ", 1)[-1][:200])
        print()


if __name__ == "__main__":
    main()

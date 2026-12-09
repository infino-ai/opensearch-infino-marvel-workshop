#!/usr/bin/env python3
"""Build the LLM-vs-RAG question set and retrieve context for each question.

Runs next to an OpenSearch node holding the full index (ES below). Writes llm_questions.json.
"""
import json
import random
import re

import requests
from sentence_transformers import SentenceTransformer

ES = "http://localhost:9820"
INDEX = "marvel_v2"
TOP_CHUNKS = 8
PER_TIER = 10
SEED = 11
LIST_CATS = [("Who has been worthy of lifting Mjolnir?", "Worthy of Mjolnir"),
             ("Who has wielded the Infinity Gauntlet?", "Infinity Gauntlet wielders"),
             ("Which characters are symbiotes?", "Symbiotes"),
             ("Which characters are from Wakanda?", "Wakandans")]

pages = [json.loads(l) for l in open("pages.jsonl")]


def size(p):
    return sum(len(t) for t in p["sections"].values())


def usable(p):
    f = p["fields"]
    cr = f.get("Creators", "")
    return (p["group"] == "character" and p["title"].endswith("(Earth-616)")
            and re.search(r"Vol \d+ \d+", f.get("First", "")) and cr and "nknown" not in cr
            and len(cr) < 80)


chars = sorted([p for p in pages if usable(p)], key=size, reverse=True)
n = len(chars)
rnd = random.Random(SEED)
tiers = {"famous": chars[:200], "mid": chars[n // 10: n // 4], "obscure": chars[n // 2:]}
qs = []
for tier, pool in tiers.items():
    for p in rnd.sample(pool, PER_TIER):
        name = p["title"].removesuffix(" (Earth-616)")
        f = p["fields"]
        qs.append({"kind": "first", "tier": tier, "title": p["title"], "truth": f["First"],
                   "q": f"In which comic issue did {name} (Marvel Comics, Earth-616) make their first appearance?"})
        qs.append({"kind": "creators", "tier": tier, "title": p["title"], "truth": f["Creators"],
                   "q": f"Who created the Marvel character {name} (Earth-616)?"})

for q, cat in LIST_CATS:
    truth = sorted(p["title"] for p in pages if cat in p["categories"])
    qs.append({"kind": "list", "tier": "list", "title": cat, "truth": truth, "q": q})

model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
for q in qs:
    v = model.encode(q["q"], normalize_embeddings=True).tolist()
    body = {"size": TOP_CHUNKS, "_source": ["title", "text"], "query": {"infino_hybrid": {
        "text_column": "text", "query": q["q"], "vector_column": "embedding", "vector": v,
        "k": TOP_CHUNKS}}}
    hits = requests.post(f"{ES}/{INDEX}/_search", json=body).json()["hits"]["hits"]
    q["context"] = [h["_source"]["text"] for h in hits]
    q["retrieved_titles"] = [h["_source"]["title"] for h in hits]
    if q["kind"] == "list":
        # Structured retrieval: the category filter gives the exact list.
        r = requests.post(f"{ES}/{INDEX}/_search", json={"size": 0, "query": {
            "term": {"categories": q["title"]}}, "aggs": {"t": {"terms": {"field": "title", "size": 1000}}}}).json()
        q["filter_titles"] = sorted(b["key"] for b in r["aggregations"]["t"]["buckets"])

json.dump(qs, open("llm_questions.json", "w"), indent=1)
hit = sum(q["title"] in q["retrieved_titles"] for q in qs if q["kind"] != "list")
print(len(qs), "questions; retrieval found the right page for", hit, "of", sum(q["kind"] != "list" for q in qs))
for q in qs:
    if q["kind"] == "list":
        print(q["title"], "truth", len(q["truth"]), "filter", len(q["filter_titles"]))

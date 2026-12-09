#!/usr/bin/env python3
"""Scrape Marvel Database (marvel.fandom.com) pages through the MediaWiki API.

Writes one JSON object per page to pages.jsonl:
  {title, url, group, categories, fields{short infobox fields}, sections{name: text}}

Polite by design: one request at a time, 50 pages per request, maxlag, retries.
Resumable: titles already in the output file are skipped.
"""
import argparse
import json
import os
import re
import sys
import time

import mwparserfromhell
import requests

API = "https://marvel.fandom.com/api.php"
WIKI = "https://marvel.fandom.com/wiki/"
UA = "marvel-workshop-scraper/0.1 (search workshop demo)"
BATCH = 50          # MediaWiki's per-request page limit for revision content
PAUSE_S = 0.5       # pause between requests, to stay polite

GROUPS = {
    "character": "Category:Earth-616/Characters",
    "item": "Category:Earth-616/Items",
    "team": "Category:Earth-616/Teams",
    "organization": "Category:Earth-616/Organizations",
    "race": "Category:Earth-616/Races",
}

# Long prose fields become their own sections (chunked + embedded).
LONG_FIELDS = ["Overview", "History", "Personality", "Powers", "Abilities",
               "Weaknesses", "Equipment", "Weapons", "Transportation",
               "Notes", "Trivia", "Dimensions"]
# Short fields become a "Profile" section, and are kept as structured fields.
SHORT_FIELDS = ["Name", "CurrentAlias", "Aliases", "Codenames", "Affiliation",
                "Relatives", "MaritalStatus", "Gender", "Origin", "Reality",
                "PlaceOfBirth", "Identity", "Citizenship", "Occupation",
                "BaseOfOperations", "Creators", "First", "Death",
                "CurrentOwner", "PreviousOwners", "Type", "Material",
                "LeadDesigner", "Leaders", "CurrentMembers", "FormerMembers",
                "Quotation"]

S = requests.Session()
S.headers["User-Agent"] = UA


def api(params):
    params = {**params, "format": "json", "formatversion": "2", "maxlag": "5"}
    for attempt in range(6):
        try:
            r = S.get(API, params=params, timeout=60)
            if r.status_code == 200:
                j = r.json()
                if j.get("error", {}).get("code") == "maxlag":
                    time.sleep(5)
                    continue
                return j
        except requests.RequestException as e:
            print("retry:", e, file=sys.stderr)
        time.sleep(2 ** attempt)
    raise RuntimeError(f"API failed: {params}")


def category_pages(cat):
    """Article titles (ns 0) directly in a category."""
    out, cont = [], {}
    while True:
        j = api({"action": "query", "list": "categorymembers", "cmtitle": cat,
                 "cmnamespace": "0", "cmlimit": "500", **cont})
        out += [m["title"] for m in j["query"]["categorymembers"]]
        if "continue" not in j:
            return out
        cont = j["continue"]
        time.sleep(PAUSE_S)


def fetch_batch(titles):
    """Wikitext + visible categories for up to 50 titles (follows continuation)."""
    pages, cont = {}, {}
    while True:
        j = api({"action": "query", "titles": "|".join(titles),
                 "prop": "revisions|categories", "rvprop": "content",
                 "rvslots": "main", "clshow": "!hidden", "cllimit": "max",
                 **cont})
        for p in j["query"].get("pages", []):
            d = pages.setdefault(p["title"], {"text": None, "cats": []})
            if p.get("revisions"):
                d["text"] = p["revisions"][0]["slots"]["main"]["content"]
            d["cats"] += [c["title"].removeprefix("Category:")
                          for c in p.get("categories", [])]
        if "continue" not in j:
            return pages
        cont = j["continue"]
        time.sleep(PAUSE_S)


def clean(wikicode):
    for link in wikicode.filter_wikilinks():
        if re.match(r"\s*(File|Image):", str(link.title), re.I):
            try:
                wikicode.remove(link)
            except ValueError:
                pass  # already removed with a parent node
    text = wikicode.strip_code(normalize=True, collapse=True)
    text = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", text)
    text = re.sub(r"={2,}\s*([^=]+?)\s*={2,}", r"\n\1:\n", text)  # headings
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def parse(title, wikitext):
    code = mwparserfromhell.parse(wikitext)
    tpl = next((t for t in code.filter_templates(recursive=False)
                if str(t.name).strip().startswith("Marvel Database:")), None)
    fields, sections = {}, {}
    if tpl is not None:
        for p in tpl.params:
            name = str(p.name).strip()
            if name in SHORT_FIELDS:
                v = clean(p.value)
                if v:
                    fields[name] = v
            elif name in LONG_FIELDS:
                v = clean(p.value)
                if len(v) > 20:
                    sections[name] = v
    else:  # non-template page: whole text as one section
        v = clean(code)
        if v:
            sections["Text"] = v
    return fields, sections


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="pages.jsonl")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--limit", type=int, default=0, help="max pages per group (0 = all)")
    a = ap.parse_args()

    done = set()
    if os.path.exists(a.out):
        with open(a.out) as f:
            done = {json.loads(l)["title"] for l in f}

    todo = []
    for g in a.groups.split(","):
        titles = category_pages(GROUPS[g])
        if a.limit:
            titles = titles[:a.limit]
        print(f"{g}: {len(titles)} pages", file=sys.stderr)
        todo += [(g, t) for t in titles if t not in done]
    seen = set(done)
    todo = [(g, t) for g, t in todo if not (t in seen or seen.add(t))]
    print(f"to fetch: {len(todo)}", file=sys.stderr)

    t0 = time.time()
    with open(a.out, "a") as out:
        for i in range(0, len(todo), BATCH):
            chunk = todo[i:i + BATCH]
            group_of = dict((t, g) for g, t in chunk)
            got = fetch_batch([t for _, t in chunk])
            for title, d in got.items():
                if not d["text"] or title not in group_of:
                    continue
                if d["text"].lstrip().upper().startswith("#REDIRECT"):
                    continue
                fields, sections = parse(title, d["text"])
                out.write(json.dumps({
                    "title": title, "url": WIKI + title.replace(" ", "_"),
                    "group": group_of[title], "categories": sorted(set(d["cats"])),
                    "fields": fields, "sections": sections}) + "\n")
            out.flush()
            n = i + len(chunk)
            print(f"{n}/{len(todo)}  {n / (time.time() - t0):.1f} pages/s", file=sys.stderr)
            time.sleep(PAUSE_S)


if __name__ == "__main__":
    main()

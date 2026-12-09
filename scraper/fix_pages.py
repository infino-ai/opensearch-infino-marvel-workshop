#!/usr/bin/env python3
"""Re-parse pages whose infobox template the scraper could not parse.

  python fix_pages.py pages.jsonl pages_fixed.jsonl

mwparserfromhell gives up on a few huge pages (unbalanced braces somewhere), and
the scraper then kept the template as one raw "Text" section. Here the template
is split on its "| Key =" lines instead.
"""
import json
import re
import sys

import mwparserfromhell

from scrape import LONG_FIELDS, SHORT_FIELDS, clean

PARAM = re.compile(r"\n\s*\|\s*([A-Za-z0-9]+)\s*=")
MIN_SECTION_CHARS = 20  # same floor as the scraper


def reparse(text):
    parts = PARAM.split("\n" + text)
    fields, sections = {}, {}
    for name, value in zip(parts[1::2], parts[2::2]):
        value = re.sub(r"\n\}\}.*", "", value, flags=re.S)  # the template's end
        v = clean(mwparserfromhell.parse(value))
        if name in SHORT_FIELDS and v:
            fields[name] = v
        elif name in LONG_FIELDS and len(v) > MIN_SECTION_CHARS:
            sections[name] = v
    return fields, sections


src, dst = sys.argv[1], sys.argv[2]
fixed = 0
with open(src) as f, open(dst, "w") as out:
    for line in f:
        p = json.loads(line)
        if list(p["sections"]) == ["Text"] and "Marvel Database:" in p["sections"]["Text"][:300]:
            fields, sections = reparse(p["sections"]["Text"])
            if sections:
                p["fields"], p["sections"] = fields, sections
                fixed += 1
                print(f"{p['title']}: {len(fields)} fields, sections {list(sections)}")
        out.write(json.dumps(p) + "\n")
print("fixed", fixed)

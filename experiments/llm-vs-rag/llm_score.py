#!/usr/bin/env python3
"""Score llm_answers.json against Fandom ground truth."""
import json
import re
from collections import defaultdict

DECLINE = re.compile(r"can.?t confirm|not sure|don.?t know|do not know|not in the context|"
                     r"isn.?t in the context|not (?:provided|mentioned|included|contained)|unable|"
                     r"don.?t have|won.?t guess|cannot (?:confirm|determine|find)|no information|"
                     r"not (?:certain|aware)|unclear|doesn.?t (?:say|mention|include)", re.I)
RUNS = ["haiku-closed", "sonnet-closed", "haiku-rag", "haiku-rag+profile"]
SERIES_SHARE = 0.6  # share of series-title words the answer must contain


def norm(s):
    return re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&", "and"))


def score_first(truth, ans):
    m = re.match(r"(.*?) Vol (\d+) (\S+)", truth)
    series, issue = norm(m.group(1)).split(), m.group(3)
    a = norm(ans)
    words = [w for w in series if w not in ("the", "of", "and")]
    series_ok = sum(w in a.split() for w in words) >= SERIES_SHARE * len(words)
    issue_ok = re.search(rf"(?<![0-9]){re.escape(issue)}(?![0-9])", ans) is not None
    return series_ok and issue_ok


def score_creators(truth, ans):
    names = [n.strip() for n in re.split(r";|,| and ", truth) if n.strip()]
    sur = [norm(n).split()[-1] for n in names if norm(n).split()]
    a = norm(ans).split()
    return all(s in a for s in sur)


def outcome(kind, truth, ans):
    ok = score_first(truth, ans) if kind == "first" else score_creators(truth, ans)
    if ok:
        return "correct"
    return "declined" if DECLINE.search(ans) else "wrong"


def score_list(truth, ans, aliases):
    lines = [re.sub(r"^[\s\-*\d.)]+", "", l).strip() for l in ans.splitlines()]
    lines = [l for l in lines if l and len(l) < 80 and not l.endswith(":")]
    found, good = set(), 0
    for l in lines:
        ll = l.lower()
        hit = [t for t in truth if any(re.search(rf"\b{re.escape(x.lower())}\b", ll)
                                       for x in aliases.get(t, [t.split(" (")[0]]))]
        if hit:
            good += 1
            found.update(hit)
    return len(lines), good, len(found), len(truth)


if __name__ == "__main__":
    qs = json.load(open("llm_questions.json"))
    ans = json.load(open("llm_answers.json"))
    aliases = json.load(open("list_aliases.json"))
    table = defaultdict(lambda: defaultdict(int))
    rows = []
    for i, q in enumerate(qs):
        a = ans[str(i)]
        if q["kind"] == "list":
            for r in RUNS[:3]:
                n, good, found, tot = score_list(q["truth"], a[r], aliases)
                print(f"LIST {q['title']:<28} {r:<14} named {n:>3}, {good:>3} right, covers {found}/{tot}")
            print(f"LIST {q['title']:<28} {'category filter':<14} covers {len(q['filter_titles'])}/{len(q['truth'])} (exact)")
            continue
        res = {r: outcome(q["kind"], q["truth"], a[r]) for r in RUNS}
        for r, o in res.items():
            table[(q["tier"], r)][o] += 1
            table[("all", r)][o] += 1
        rows.append((q, res, a))
    print()
    print(f"{'tier':<8} {'run':<14} correct wrong declined")
    for tier in ("famous", "mid", "obscure", "all"):
        for r in RUNS:
            c = table[(tier, r)]
            print(f"{tier:<8} {r:<14} {c['correct']:>7} {c['wrong']:>5} {c['declined']:>8}")
    json.dump([{"q": q["q"], "truth": q["truth"], "tier": q["tier"], "result": res,
                "answers": a} for q, res, a in rows], open("llm_scored.json", "w"), indent=1)

#!/usr/bin/env python3
"""Ask each question closed-book and with retrieved context; save raw answers to llm_answers.json."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

PARALLEL = 8
SYSTEM = "You answer questions about Marvel Comics (Earth-616). Be concise."
RAG_RULE = ("Answer using only the context below, taken from the Marvel Database wiki. "
            "If the answer is not in the context, say so.")
LIST_RULE = "List every one you can, one name per line, names only."
RUNS = [("haiku", "closed"), ("sonnet", "closed"), ("haiku", "rag")]


def prompt(q, mode):
    ask = q["q"] + ("\n" + LIST_RULE if q["kind"] == "list" else "\nAnswer in one line.")
    if mode == "closed":
        return ask
    ctx = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(q["context"]))
    return f"{RAG_RULE}\n\nContext:\n{ctx}\n\nQuestion: {ask}"


def ask(job):
    i, model, mode, text = job
    r = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                        "--system-prompt", SYSTEM, text], capture_output=True, text=True, timeout=300)
    return i, model, mode, (r.stdout or r.stderr).strip()


qs = json.load(open("llm_questions.json"))
jobs = [(i, m, mode, prompt(q, mode)) for i, q in enumerate(qs) for m, mode in RUNS]
out = {}
with ThreadPoolExecutor(PARALLEL) as ex:
    for n, (i, m, mode, ans) in enumerate(ex.map(ask, jobs), 1):
        out.setdefault(str(i), {})[f"{m}-{mode}"] = ans
        if n % 24 == 0:
            print(n, "/", len(jobs), flush=True)
json.dump(out, open("llm_answers.json", "w"), indent=1)
print("done")

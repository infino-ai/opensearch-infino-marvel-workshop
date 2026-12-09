# How the dataset was made

Python 3.10+ with `pip install requests mwparserfromhell pyarrow` (and `sentence-transformers` for the vectors).

1. `python scrape.py` collects every Earth-616 character, item, team, organization and race page from the
   Marvel Database's MediaWiki API into `pages.jsonl` (about 2 hours at a polite rate; it resumes if stopped).
2. `python fix_pages.py pages.jsonl pages_fixed.jsonl` re-reads the few huge pages whose infobox the
   wiki parser could not read (Thor, Wolverine, Iron Fist, ...).
3. `python make_dataset.py pages_fixed.jsonl out/` writes `pages.jsonl`, `chunks.parquet` (90-word chunks)
   and the workshop subset in `_bulk` format.
4. `python embed_all.py out/chunks.parquet out/chunks_minilm.parquet` adds MiniLM vectors.

The wiki text is CC BY-SA 3.0; keep the credit and the license when you share it.

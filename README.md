# OpenSearch Infino Marvel Workshop

Build a search engine over 2,237 Marvel wiki pages with [OpenSearch](https://opensearch.org) and the [Infino plugin](https://github.com/infino-ai/opensearch-infino), then search it three ways: by keywords, by meaning, and both together.

- [Concepts](#concepts)
- [What you need](#what-you-need)
- [Before the workshop: steps 1 to 4](#step-1-install-docker)
- [During the workshop: steps 5 to 10](#step-5-create-the-index)
- [Troubleshooting](#troubleshooting)
- [If your laptop setup does not work](#if-your-laptop-setup-does-not-work)

## Concepts

> Already familiar with OpenSearch? Skip to [What you need](#what-you-need).

- **Index:** a table of JSON documents. `marvel` has one row per chunk (about 90 words) of a wiki page.
- **Mapping:** the table's schema. `keyword` fields match exact values, `text` is split into words, `knn_vector` holds a vector.
- **Request:** every action is an HTTP call, e.g. `GET marvel/_search`.
- **Ingest pipeline:** steps run on each document before it is stored. `marvel-embed` adds the vector.
- **[Infino plugin](https://github.com/infino-ai/opensearch-infino):** replaces OpenSearch's storage engine (Lucene) for an index, storing it as Parquet files with keyword and vector indexes inside. In **proxy mode**, Infino answers each request over the whole table instead of shard by shard.

**Three ways to search:**

- **Keyword (BM25):** ranks chunks by how often they contain your words, rare words weighing more. `who is Loki's father` returns pages that say "Loki" a lot.
- **Semantic (vector):** a model ([all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)) turns text into 384 numbers, close for similar meanings. The question becomes a vector too, and `knn` returns the nearest chunks. `who is Loki's father` finds Loki's own page.
- **Hybrid:** runs both and merges the rankings.

```
load:   chunk text -> marvel-embed pipeline (model: text -> 384 numbers) -> marvel index
search: question   -> model (text -> 384 numbers) -> nearest chunks
```

## What you need

- macOS or Linux. On Windows, use [WSL2](https://learn.microsoft.com/windows/wsl/install) and run everything in its terminal.
- 8 GB of memory (16 GB recommended) and 10 GB of free disk. A 4 GB / 2-core Linux machine works, but loading takes about 12 minutes instead of 3.
- [Docker](https://docs.docker.com/get-started/get-docker/) with at least 6 GB of memory and 4 CPUs.
- A browser, and optionally Python 3 (standard library only).

> Do steps 1 to 4 **before the workshop**. Step 2 downloads about 2.5 GB.

## Step 1: install Docker

**macOS**, either option:

- [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/). Start it and keep it running. Then set Settings > Resources to **6 GB memory and 4 CPUs** or more.

  ```bash
  brew install --cask docker-desktop
  open -a Docker
  ```

- [Colima](https://github.com/abiosoft/colima), command line only. Needs [Homebrew](https://brew.sh).

  ```bash
  brew install colima docker docker-compose
  mkdir -p ~/.docker/cli-plugins
  ln -sfn "$(brew --prefix)/opt/docker-compose/bin/docker-compose" ~/.docker/cli-plugins/docker-compose
  colima start --cpu 4 --memory 6
  ```

  Run `colima start` again after each reboot.

**Linux** (Ubuntu and Debian; other distributions: [Docker Engine](https://docs.docker.com/engine/install/)):

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker        # or log out and back in
```

**Windows:** install [WSL2](https://learn.microsoft.com/windows/wsl/install) (`wsl --install` in PowerShell as administrator, then reboot). Then either:

- open the Ubuntu terminal and run the Linux commands above. The script prints `WSL DETECTED: We recommend using Docker Desktop` and pauses about 20 s; wait, it continues by itself. Or
- install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL2 backend.

Run every later step in the Ubuntu terminal, and keep that window open: WSL stops when it closes, and OpenSearch stops with it.

Check:

```bash
docker run --rm hello-world     # prints "Hello from Docker!"
docker compose version
```

## Step 2: get the files and images

```bash
git clone https://github.com/infino-ai/opensearch-infino-marvel-workshop.git
cd opensearch-infino-marvel-workshop
docker compose pull
```

This pulls two images (about 2.5 GB, amd64 and arm64):

- `adityasd314/opensearch-infino-marvel-workshop`: OpenSearch 3.9 with the Infino plugin and the MiniLM model built in.
- `opensearchproject/opensearch-dashboards`: the web UI.

## Step 3: start OpenSearch

```bash
docker compose up -d
docker compose logs -f opensearch | grep "workshop:"
```

Wait for the last line (about a minute), then press `Ctrl+C`:

```
workshop: OpenSearch is up, preparing the model (about a minute)
workshop: model registered: ...
workshop: model deployed and answering: ...
workshop: ingest pipeline marvel-embed ready
workshop: READY (model id ...)
```

`curl http://localhost:9200` should return `"cluster_name" : "marvel-workshop"`.

Open Dashboards at **http://localhost:5601**, then ☰ > Management > **Dev Tools**.

## Step 4: download the data

The dataset is on Hugging Face: [adityasd314/marvel-fandom-earth616](https://huggingface.co/datasets/adityasd314/marvel-fandom-earth616). The workshop uses 18,808 chunks from 2,237 pages, in 10 files (35 MB).

```bash
cd opensearch-infino-marvel-workshop      # the folder from step 2
bash scripts/get-data.sh
head -2 data/marvel_core_01.ndjson
```

Each document is two lines: the target (`marvel` index and `_id`), then the fields `title`, `section`, `group` (character, item, team, organization, race), `url`, `categories` and `text`. There are no vectors; OpenSearch makes them on load.

You are ready. `docker compose stop` and `docker compose start` pause and resume; the data stays.

## Step 5: create the index

Paste [`queries/devtools.txt`](queries/devtools.txt) into Dev Tools. Run a request with **Ctrl+Enter** (**Cmd+Enter** on a Mac). Each request has a comment explaining it.

Run `PUT marvel`. Its settings:

- `"index.infino.enabled": true`: store this index with Infino. Other indices stay on Lucene.
- `"index.infino.mode": "proxy"`: Infino answers requests over the whole table.
- `"index.default_pipeline": "marvel-embed"`: every document gets its vector on the way in.
- `"type": "knn_vector"`, `"space_type": "cosinesimil"`: OpenSearch's standard vector field, compared by the angle between vectors. Infino stores it in its own vector index.

Expect `"acknowledged" : true`.

## Step 6: load the data

```bash
cd opensearch-infino-marvel-workshop      # if you opened a new terminal
bash scripts/load.sh
```

Sends each file to the `_bulk` API. The pipeline computes a vector per chunk, which takes about 3 minutes on 4 cores. The script then compacts the index and checks the count:

```
took 178s; sent 18808 chunks, the index holds 18808
All loaded.
```

## Step 7: search

Run the rest of `devtools.txt` in order:

- **7a. Keyword:** `match`, `match_phrase`, and a `bool` with a `filter` on `group`.
- **7b. Exact lists:** "Who is worthy of lifting Mjolnir?" has 30 answers on the wiki, and search ranks by how much a page *talks* about it, so it misses some. A `term` filter on `categories` returns the exact list. Try `Symbiotes`, `Wakandans`, `Telepathy`. When the answer is a list, filter.
- **7c. Vectors:** `_simulate` runs the pipeline on a made-up sentence. Look at the 384 numbers.
- **7d. Semantic:** two agents are set up for you. Run `POST _plugins/_ml/agents/_search` and copy the `_id` of `marvel-semantic` and `marvel-hybrid`. Put the semantic one in place of `SEMANTIC_AGENT_ID` and run it. It turns your question into a vector and returns the 5 nearest chunks. Change the question and run it again.
- **7e. Hybrid:** the same with `HYBRID_AGENT_ID`: keyword and vector search together, rankings merged. Compare it with the plain `match` below it.

From a terminal, `ask.py` prints all three side by side:

```bash
python3 scripts/ask.py "who is Loki's father"
python3 scripts/ask.py "who is Loki's father" --show-text
python3 scripts/ask.py "who is worthy of lifting Mjolnir" --only character
```

| Question | What to notice |
|---|---|
| `who is Loki's father` | Keyword returns pages that mention Loki; semantic finds Loki's own page. |
| `mutant who can read minds and leads the X-Men` | Semantic finds the X-Men and Charles Xavier. |
| `alien symbiote that bonded with Spider-Man` | Keyword wins (Venom, the black suit); hybrid keeps it. |
| `the god of thunder` | All three find Thor. |
| `what is Captain America's shield made of` | None find Steve Rogers. Check which chunks win, and why. |

## Step 8: browse in Discover

1. ☰ > **Dashboards Management** > **Index patterns** > **Create index pattern**. Name: `marvel`. Next, then **Create index pattern** (no time field).
2. ☰ > **Discover**. Pick `marvel`.
3. Type words in the search bar, click a `categories` value in a document to filter by it, and add `title` and `section` as columns.

## Step 9: add your own hero

Run the step 8 requests in `devtools.txt`. `POST marvel/_doc/my-hero` saves your character; the pipeline gives it a vector on the way in. Then search for it by meaning, with words it doesn't contain.

Make it yours: change the `_id` (`my-hero`), the name and the story. Keep `"categories": ["Workshop Heroes"]` so everyone's heroes can be listed together.

## Step 10: search vs. asking an LLM

We asked Claude 60 questions such as "who created Okoye?", once on its own and once with the top 8 chunks from a hybrid search over the full dataset (45,648 pages). Answers were checked against the wiki.

| | Famous characters | Lesser-known | Obscure |
|---|---|---|---|
| Large model, no search | 11 / 20 | 1 / 20 | 0 / 20 |
| Small model + this search | 11 / 20 | 20 / 20 | 20 / 20 |

Without search, the model mostly declines, and sometimes answers wrongly with confidence (e.g. Okoye's creators). With the right chunks, a small model answers correctly. This is retrieval-augmented generation ([RAG](https://en.wikipedia.org/wiki/Retrieval-augmented_generation)).

## Challenges

1. Find a question where keyword search finds the answer and semantic search doesn't. Then the reverse.
2. Write a hero that semantic search returns first for `a villain who controls time`, without the words "villain", "controls" or "time" in its text.
3. Get your hero into the top 3 for `the god of thunder`. Beat Thor.
4. Which Avengers have worn the Venom symbiote? Use a `bool` with two `term` filters on `categories`: `Hosts of Venom Symbiote` and `Avengers (Earth-616)/Members`. Each page has many sections, so names repeat: raise `size` and count the different titles. There are 7.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Requested CPUs are not available - requested 0-3, available: 0-1` | 2-core machine: `WORKSHOP_CPUS=0-1 docker compose up -d`. Loading takes about 12 minutes. |
| `load.sh` prints `Memory Circuit Breaker is open` | Wait 30 s and rerun `load.sh` (safe to rerun). If it repeats, give Docker more memory. |
| Port `9200` or `5601` in use | Stop the other program, or `docker ps` and `docker stop <name>`. |
| `READY` never appears, or the container stops | Docker needs 6 GB or more. Then `docker compose down && docker compose up -d`. Logs: `docker compose logs opensearch \| tail -50`. |
| `load.sh` prints `Model not ready yet` | Wait for `workshop: READY`, then rerun. |
| `load.sh` says the index does not exist | Do step 5 first. |
| `load.sh` says `The numbers differ` | Documents were lost. Tell a helper. |
| `Cannot connect to the Docker daemon` or `failed to connect to the docker API` | Docker is not running. macOS: `open -a Docker` (wait for it to start) or `colima start`. Linux: `sudo systemctl start docker`. |
| `permission denied while trying to connect to the docker API` (Linux) | `sudo usermod -aG docker $USER`, then `newgrp docker` or log out and back in. |
| `docker: unknown command: docker compose` | macOS with Colima: run the `ln -sfn` line from step 1. Linux: `sudo apt install docker-compose-plugin`. |
| Windows: `localhost:5601` stopped answering | You closed the Ubuntu window and WSL stopped. Open Ubuntu, `cd opensearch-infino-marvel-workshop`, run `docker compose start`. |
| `curl: command not found` (Linux, WSL) | `sudo apt install curl` |
| "OpenSearch Dashboards server is not ready yet" | Wait a minute and reload. |
| `[knn] is served as the whole query only` | Put the filter inside `knn`, not `knn` inside a `bool` (see 7d). |
| Start over | `docker compose down -v` deletes all data; go back to step 3. |

## If your laptop setup does not work

Use the shared, read-only server. It already has the data.

- Open **https://marvel-workshop-infino.centralindia.cloudapp.azure.com**, user `marvel`, password shown at the workshop.
- ☰ > Management > **Dev Tools**, paste `queries/devtools.txt`, and skip steps 5, 6 and 9. Requests that change data return `403 read-only`.
- `ask.py`:

  ```bash
  export OPENSEARCH_URL="https://marvel:PASSWORD@marvel-workshop-infino.centralindia.cloudapp.azure.com/os"
  python3 scripts/ask.py "who is Loki's father"
  ```

The server runs only around the workshop day.

## Cleanup

```bash
docker compose down        # stop, keep the data
docker compose down -v     # stop and delete the data
docker image rm adityasd314/opensearch-infino-marvel-workshop opensearchproject/opensearch-dashboards:3.9.0   # free 5.5 GB
```

## How this was built

- **Data:** the [Marvel Database on Fandom](https://marvel.fandom.com), collected through its public API with [`scraper/`](scraper/). Text is [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), credit to the wiki's contributors. The full dataset (45,648 pages, 257,963 chunks, with or without vectors) is on [Hugging Face](https://huggingface.co/datasets/adityasd314/marvel-fandom-earth616).
- **Image:** the [opensearch-infino](https://github.com/infino-ai/opensearch-infino) image plus the model, PyTorch native libraries and a setup script. See [`image/`](image/).
- Marvel and its characters are trademarks of Marvel. This workshop is not affiliated with Marvel or Fandom.

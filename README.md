# OpenSearch Infino Marvel Workshop

**In this workshop you build a search engine over 2,000+ Marvel wiki pages, then ask it questions three ways (by keywords, by meaning, and both together) and see which way finds the right answer.**

You need no OpenSearch experience. Every command is here, ready to copy.

- [New to OpenSearch? Start here](#new-to-opensearch-start-here)
- [What you need](#what-you-need)
- [Before the workshop: steps 1 to 4](#step-1-install-docker)
- [During the workshop: steps 5 to 8](#step-5-create-the-index)
- [Troubleshooting](#troubleshooting)
- [If your laptop setup does not work](#if-your-laptop-setup-does-not-work)

## New to OpenSearch? Start here

> **Already familiar with OpenSearch?** Feel free to skip this section and go to [What you need](#what-you-need).

This section explains the ideas behind the workshop in plain words. Read it once; the steps below will make more sense.

### What OpenSearch does

OpenSearch is an open-source search engine. You give it **documents**, and later you ask it questions; it finds the documents that answer them best. You talk to it by sending web requests (HTTP), the same way a browser talks to a website. A request says what to do (`PUT` to create, `POST` to send data, `GET` to read) and where (`marvel/_search` means "search the `marvel` index").

Think of a library. The **index** is a bookshelf; ours is called `marvel`. Each **document** on it is one card, written as JSON. Our cards are small pieces ("chunks", about 90 words each) of Marvel wiki pages, for example the opening of Thor's page. The **mapping** is the template every card follows: which fields it has (`title`, `categories`, `text`, ...) and what kind each field is.

### Three ways to search

1. **Keyword search** looks for your words in the text. It scores a chunk higher when it contains your words often, and gives rare words more weight than common ones (this scoring method is called BM25). It is fast and exact, but it only sees words: ask "who is Loki's father" and it happily returns any page that says "Loki" many times.

2. **Semantic search** looks for meaning instead of words. A small AI **model** (`all-MiniLM-L6-v2`) reads a piece of text and turns it into a **vector**: a list of 384 numbers that describes what the text is about. Texts with similar meaning get similar numbers, even when they share no words. To search, the model turns your question into a vector too, and OpenSearch returns the chunks whose vectors are closest to it (this is called k-nearest-neighbour search, or **knn**).

3. **Hybrid search** runs both and merges the two ranked lists, so a chunk that does well on words *and* meaning comes first.

You will see each one win on different questions. That's the point of the workshop.

### How a document gets its vector

When you load the data, every chunk passes through an **ingest pipeline**: a short list of steps OpenSearch runs on a document before saving it. Ours, called `marvel-embed`, hands the chunk's text to the model and saves the 384 numbers in a field called `embedding`. The model runs inside OpenSearch, so nothing leaves your laptop.

```
chunk text  ->  ingest pipeline (model makes 384 numbers)  ->  stored in the marvel index
your question  ->  model makes 384 numbers  ->  find the closest chunks
```

### Where Infino comes in

Normally OpenSearch stores and searches each index with a library called Lucene. The **Infino plugin** replaces that part for our index. It keeps the documents as Parquet files (an open file format that many data tools can read), with the keyword index and the vector index built into those files, and it answers the searches from them. Everything else stays the same: the requests you send, Dev Tools and Dashboards.

We create the index in Infino's **proxy mode**. In this mode, Infino answers every request for the index itself, over the whole table at once, instead of OpenSearch splitting the work into pieces ("shards") first.

### The tools you will use

- **Docker** runs OpenSearch for you in a "container": a ready-made box with the program and everything it needs inside, so you don't install OpenSearch yourself.
- **Dashboards** is OpenSearch's web interface, at http://localhost:5601. Its **Dev Tools** page is where you type requests and see the answers.
- **`ask.py`** is a small script that runs all three kinds of search for one question and prints the results side by side.

## What you need

- **A laptop with macOS or Linux.** On Windows, use WSL2 (Windows Subsystem for Linux) and run every command inside the Ubuntu terminal.
- **8 GB of memory or more** (16 GB is more comfortable), and **10 GB of free disk**. A Linux machine with 4 GB and 2 cores also works, but loading the data takes about 12 minutes instead of 3.
- **Docker** (step 1). Docker must be allowed to use **at least 6 GB of memory and 4 CPUs**.
- **A web browser.**
- **Python 3**, optional, for one comparison script. macOS and Linux usually have it already: `python3 --version`. Nothing to install with pip.

> Please do steps 1 to 4 **at home, before the workshop**. Step 2 downloads about 2.5 GB, and 50 people downloading on the venue Wi-Fi at the same time will be slow.

## Step 1: install Docker

Docker runs software in "containers": ready-made boxes that hold a program and everything it needs. You don't have to install OpenSearch yourself.

- **macOS:** install [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/). Pick the Apple Silicon download if your Mac has an M1/M2/M3/M4 chip (Apple menu > About This Mac).
- **Windows:** install [WSL2](https://learn.microsoft.com/windows/wsl/install), then [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the WSL2 option turned on.
- **Linux:** install [Docker Engine](https://docs.docker.com/engine/install/) and the Compose plugin. To run `docker` without `sudo`, follow [these steps](https://docs.docker.com/engine/install/linux-postinstall/), then log out and back in.

**Give Docker enough memory.** In Docker Desktop, open Settings > Resources and set Memory to **6 GB or more** and CPUs to **4 or more**, then click Apply. (Linux needs nothing here.)

Check that it works:

```bash
docker --version
docker compose version
```

Both should print a version. If `docker compose` fails, your Docker is too old: update it.

## Step 2: get the workshop files and the image

Download this repository and go into its folder:

```bash
git clone https://github.com/infino-ai/opensearch-infino-marvel-workshop.git
cd opensearch-infino-marvel-workshop
```

(No git? Click the green **Code** button on GitHub > **Download ZIP**, unzip it, and open a terminal in that folder.)

Download the two images. This is the big download, about 2.5 GB:

```bash
docker compose pull
```

The images are:

- `ghcr.io/infino-ai/opensearch-infino-marvel-workshop`: OpenSearch 3.9 with the Infino plugin and the MiniLM model already inside, so nothing else is downloaded later. It works on Intel/AMD and on Apple Silicon.
- `opensearchproject/opensearch-dashboards`: the web interface.

## Step 3: start OpenSearch

```bash
docker compose up -d
```

`-d` runs it in the background. Now wait until the setup says it is ready (about one minute):

```bash
docker compose logs -f opensearch | grep "workshop:"
```

You should see these lines appear:

```
workshop: OpenSearch is up, preparing the model (about a minute)
workshop: model registered: ...
workshop: model deployed and answering: ...
workshop: ingest pipeline marvel-embed ready
workshop: READY (model id ...)
```

Press `Ctrl+C` to stop watching. OpenSearch keeps running.

Check it yourself:

```bash
curl http://localhost:9200
```

You should get a small JSON answer with `"cluster_name" : "marvel-workshop"`.

Now open **http://localhost:5601** in your browser. That's Dashboards. It can take another minute to start. Open the menu (☰, top left) > **Management** > **Dev Tools**. Leave this tab open: you'll use it in step 5.

## Step 4: download the data

The data is on Hugging Face: [adityasd314/marvel-fandom-earth616](https://huggingface.co/datasets/adityasd314/marvel-fandom-earth616). It holds 18,808 chunks from 2,237 Marvel wiki pages in 10 files (35 MB).

```bash
bash scripts/get-data.sh
```

This saves the files in the `data` folder. Peek at one:

```bash
head -2 data/marvel_core_01.ndjson
```

Each document takes two lines. The first line says *where* to put it (index `marvel`, and an `_id`). The second line is the document itself: `title`, `section`, `group` (character, item, team, organization or race), `url`, `categories` and `text`. There is no vector yet. OpenSearch will make it.

**You are ready for the workshop.** You can stop everything until then with `docker compose stop`, and start it again with `docker compose start`. Your data stays.

## Step 5: create the index

Open Dev Tools (step 3). Copy everything in [`queries/devtools.txt`](queries/devtools.txt) and paste it into the left side of the console. Every request there has a comment above it explaining what it does.

To run a request, click inside it and press **Ctrl+Enter** (**Cmd+Enter** on a Mac), or click the ▶ button next to it. The answer appears on the right.

Run the first request, `PUT marvel`. It creates the index:

- **`mappings`** lists the fields. `keyword` fields are matched exactly (good for names and categories), `text` is split into words for keyword search, and `knn_vector` holds the 384-number vector.
- **`"index.infino.enabled": true`** stores this index with the Infino plugin: as Parquet files with keyword and vector indexes inside. (Other indices on this node stay on OpenSearch's built-in Lucene engine.)
- **`"index.infino.mode": "proxy"`** lets Infino answer every request for this index itself, over its whole table, instead of shard by shard.
- **`"index.default_pipeline": "marvel-embed"`** makes every document pass through the `marvel-embed` ingest pipeline. The pipeline reads `text`, asks the model for its vector, and saves it in `embedding`.
- **`"space_type": "cosinesimil"`** measures how close two vectors are by the angle between them.

The answer should say `"acknowledged" : true`.

## Step 6: load the data

Back in the terminal:

```bash
bash scripts/load.sh
```

The script sends each file to OpenSearch's `_bulk` API, which takes many documents in one request. For every chunk, OpenSearch runs the pipeline: the model reads the text and writes its vector. That's the slow part: about 3 minutes in total (OpenSearch uses 4 cores, so it takes about the same time on every laptop).

At the end the script checks that OpenSearch holds exactly what it sent:

```
took 178s; sent 18808 chunks, the index holds 18808
All loaded.
```

In Dev Tools, run `GET marvel/_count`, then the next request, which shows one document.

## Step 7: search

Run the requests in `devtools.txt` from top to bottom. What to look for:

**7a. Keyword search.** `match` finds chunks that contain your words. Try your own words. `match_phrase` needs the exact phrase. The `bool` + `filter` example only searches items.

**7b. Exact lists.** "Who is worthy of lifting Mjolnir?" has 30 right answers on the wiki. A search ranks pages by how much they *talk* about lifting Mjolnir, so it won't find all 30. The wiki already sorts pages into **categories**, though, so a `term` filter on `categories` returns the exact list. Try `Symbiotes`, `Wakandans` or `Telepathy`. **Lesson: when the answer is a list, filter; don't search.**

**7c. What is a vector?** `GET _ingest/pipeline/marvel-embed` shows the pipeline and the model's id. Copy the `model_id`. `_simulate` runs the pipeline on a made-up document: look at the 384 numbers. `_predict` turns your question into a vector the same way.

**7d. Semantic search.** Copy the `data` list from the `_predict` answer and paste it into the `knn` request. `k: 10` asks for the 10 nearest chunks.

**7e. Hybrid search.** `infino_hybrid` takes your words *and* your vector, runs both searches, and merges the rankings.

### Compare all three at once

Pasting vectors gets tiring. This script does it for you: it asks OpenSearch for the question's vector, runs all three searches, and prints the top pages side by side:

```bash
python3 scripts/ask.py "who is Loki's father"
python3 scripts/ask.py "who is Loki's father" --show-text
python3 scripts/ask.py "who is worthy of lifting Mjolnir" --only character
```

Questions worth trying, and what to notice:

| Question | What happens |
|---|---|
| `who is Loki's father` | Keyword search finds pages that merely mention "Loki". Semantic search finds Loki's own page, which names his father. |
| `mutant who can read minds and leads the X-Men` | Keywords get lost in common words. Semantic search finds the X-Men and Charles Xavier. |
| `alien symbiote that bonded with Spider-Man` | Here keywords win (Spider-Man's suit, Venom), and hybrid keeps the win. |
| `the god of thunder` | All three find Thor. |
| `how did Gwen Stacy die` | All three find Gwen Stacy's page. Read the chunk with `--show-text`. |
| `who forged Mjolnir` | The Mjolnir page itself. |
| `what is Captain America's shield made of` | None find Steve Rogers. Why? Look at which pages win and what their chunks say. |

## Step 8: why not just ask an AI chatbot?

We asked Claude 60 questions such as "who created Okoye?" and "in which issue did C.B. Kalish first appear?", once on its own and once with the top 8 chunks from a hybrid search over the full dataset (all 45,648 pages). Answers were checked against the wiki.

| | Famous characters | Lesser-known | Obscure |
|---|---|---|---|
| Large model, no search | 11 of 20 right | 1 of 20 | 0 of 20 |
| Small model + this search | 11 of 20 | 20 of 20 | 20 of 20 |

Without search, the model mostly says "I don't know", and sometimes answers wrongly with confidence. For example, it named the wrong creators for Okoye. Given the right chunks, even a small model answers correctly. This pattern is called **RAG** (retrieval-augmented generation): search first, then let the model read what the search found.

## Ideas to try next

- Ask your own questions with `ask.py`. Find one where keywords win and one where meaning wins.
- Change `k` in the `knn` request. What changes?
- Filter the semantic search by `group` (try `team` or `item`).
- Find characters in two categories at once: a `bool` with two `term` filters on `categories`.

## Troubleshooting

| Problem | What to do |
|---|---|
| `docker compose up` says `Requested CPUs are not available - requested 0-3, available: 0-1` | Your machine (or Docker) has only 2 cores. Start with `WORKSHOP_CPUS=0-1 docker compose up -d`. Loading takes longer, about 12 minutes. |
| `load.sh` prints `FAILED` and `Memory Circuit Breaker is open` | OpenSearch's memory is nearly full. Wait 30 seconds and run `load.sh` again: it is safe to run twice. If it fails again, give Docker more memory (step 1). |
| `docker compose up` says port `9200` or `5601` is in use | Another program uses that port, often an older OpenSearch. Stop it, or find it with `docker ps` and run `docker stop <name>`. |
| `READY` never appears, or the container stops | Docker probably has too little memory. Set it to 6 GB or more (step 1), then `docker compose down` and `docker compose up -d`. Check with `docker compose ps` and `docker compose logs opensearch \| tail -50`. |
| `load.sh` prints `Model not ready yet` | The model is still starting. Wait for `workshop: READY`, then run `load.sh` again. It is safe to run twice. |
| `load.sh` says the index does not exist | Do step 5 first. |
| `load.sh` says `The numbers differ` | Tell a helper: it means documents were lost. |
| `curl: command not found` (Linux, WSL) | `sudo apt install curl` |
| `Permission denied` with docker (Linux) | Add yourself to the docker group (step 1), or put `sudo` in front. |
| Dashboards shows "OpenSearch Dashboards server is not ready yet" | Wait a minute and reload the page. |
| A search says `[knn] is served as the whole query only` | The Infino plugin wants `knn` as the whole query, not inside a `bool`. Put the filter inside `knn` instead, as in step 7d. |
| Start over completely | `docker compose down -v` deletes the index and all data. Then go back to step 3. |

## If your laptop setup does not work

Follow along on our shared server instead. It already holds the data, and you can only search it, not change it.

- Open **https://marvel-workshop-infino.centralindia.cloudapp.azure.com** and log in with user `marvel` and the password shown on the screen at the workshop.
- Open ☰ > Management > **Dev Tools**, paste `queries/devtools.txt`, and **skip steps 5 and 6**: the index is already loaded. Requests that would change data answer `403 read-only`.
- To use `ask.py` with it, put the password in the address:

  ```bash
  export OPENSEARCH_URL="https://marvel:PASSWORD@marvel-workshop-infino.centralindia.cloudapp.azure.com/os"
  python3 scripts/ask.py "who is Loki's father"
  ```

The server runs only around the workshop day.

## When you are done

```bash
docker compose down        # stop, keep the data
docker compose down -v     # stop and delete the data
docker image rm ghcr.io/infino-ai/opensearch-infino-marvel-workshop opensearchproject/opensearch-dashboards:3.9.0   # free 5.5 GB
```

## How this was built

- **The data** comes from the [Marvel Database on Fandom](https://marvel.fandom.com), collected through its public API with the scraper in [`scraper/`](scraper/). The text is licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/); credit goes to the wiki's contributors. The full dataset (45,648 pages, 257,963 chunks, with or without vectors) is on [Hugging Face](https://huggingface.co/datasets/adityasd314/marvel-fandom-earth616).
- **The image** adds the model, PyTorch's native libraries and a setup script to the [opensearch-infino](https://github.com/infino-ai/opensearch-infino) image. See [`image/`](image/) for how it is built.
- Marvel and its characters are trademarks of Marvel. This workshop is not affiliated with Marvel or Fandom.

# Sổ tay Sinh viên Q&A (Lab 3 application)

A question answering app over the HCMUS student handbook (Sổ tay Sinh viên 2023-2024),
built on RAPTOR collapsed-tree retrieval.

```
backend/     FastAPI + RAPTOR pipeline (Python, uv)
  app/         API (routes.py), contract (schemas.py), services/ (pipeline, retrievers, llm, mock)
  indexing/    offline: extract.py -> chunk.py -> build_tree.py
  eval/        run_eval.py (calls the pipeline directly, no HTTP), prepare_handbook_qa.py
frontend/    Vite + React + TanStack Query, typed client generated from the contract
contracts/   openapi.json (generated), qa.example.jsonl (test-set line format)
```

## Quick start: frontend work, no GPU or API key needed

```powershell
cd backend
uv sync --python 3.12
Copy-Item .env.example .env          # MOCK=true by default
uv run uvicorn app.main:app --reload --port 8000

cd ../frontend
npm install
npm run dev                          # http://localhost:5173, /api is proxied to :8000
```

In mock mode, the question `!refuse` returns a refusal and `!error` returns an error, for testing UI states.

## Real pipeline

```powershell
cd backend
uv sync --python 3.12 --extra ml --extra indexing

# 1. PDF -> pages -> chunks (the PDF goes in backend/data/raw/sotay.pdf)
#    Pages with no usable text layer come from backend/data/overrides/pNNN.md (see the README there)
uv run python -m indexing.extract
uv run python -m indexing.chunk --max-tokens 250

# 2. Index. Full RAPTOR tree: clusters with the official RAPTOR code (indexing/raptor, vendored
#    unchanged), then summarizes each cluster with the LLM in .env (about 130 calls for the first
#    layer over 648 leaves, fewer for each layer above).
#    Needs the indexing extra: uv sync --extra ml --extra indexing
uv run python -m indexing.build_tree
#    Progress is saved in <out>/_checkpoint after every summary. If a run stops (provider
#    error, crash), continue it without repeating finished LLM calls:
# uv run python -m indexing.build_tree --resume
#    Leaves only (no LLM calls), enough for the `flat` mode:
# uv run python -m indexing.build_tree --flat-only

# 3. Serve: in .env set MOCK=false and LLM_API_KEY=...
uv run uvicorn app.main:app --port 8000
```

On Windows, set `$env:PYTHONUTF8=1` if the console fails to print Vietnamese text.

## API contract

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | `{status, mock, index_loaded, index_version, model}` |
| POST | `/api/ask` | `AskRequest` -> `AskResponse` |
| POST | `/api/ask/stream` | SSE: `retrieved` -> `token`* -> `done` (full `AskResponse`) or `error` |
| GET | `/api/nodes/{id}` | node text, children, pages |
| POST | `/api/feedback` | Appends to `backend/data/feedback.jsonl`. Use the last entry per `feedback_id` as the current vote. Rating `0` withdraws it. |
| GET | `/static/sotay.pdf#page=N` | citation links use `citation.pdf_page` |

Interactive docs: http://localhost:8000/docs

**Changing the contract:** edit `backend/app/schemas.py`, then

```powershell
cd backend;  uv run python -m scripts.export_openapi   # -> contracts/openapi.json
cd frontend; npm run gen                                # -> src/client (typed SDK + query hooks)
```

The SSE event types are hand-written in `frontend/src/lib/askStream.ts`, because OpenAPI does not describe them.

**Multi-turn chat.** Send earlier turns of the chat in `AskRequest.history` (oldest first,
`{question, answer}` each). The server keeps the newest turns that fit `HISTORY_MAX_TURNS`
(default 4) and `HISTORY_MAX_TOKENS` (default 1500). With history, an extra LLM call first
rewrites the follow-up into a standalone question for retrieval (`meta.retrieval_query`).
`CONDENSE_WITH_LLM=false` skips that call and searches with the previous question plus the
new one, which is faster but retrieves less precisely.

**Thinking length.** `LLM_REASONING_EFFORT` (default `high`) is sent as `reasoning_effort`.
On Featherless with GLM-5.3-Flash, `high` made the model think on only 5 of 24 test calls, with
answers as complete as the provider default. `low` turned thinking off completely, with
slightly shorter answers. The provider default thought on every call, up to about 6500
characters, which once used up the whole token limit. Leave the variable empty for a provider
that rejects the field. `BRIEF_THINKING=true` adds a "think briefly" rule to the prompt; on top
of `high` it made answers as short as with `low`. To compare settings on your own provider:
`uv run python -m scripts.reasoning_bench --variants none,effort_high,effort_low`.

**Retrieval modes.** `AskRequest.mode` picks the retriever. All four fill the same token budget
from the top of their ranking and stop at the first node that does not fit.

| Mode | Ranking | Nodes searched |
|---|---|---|
| `raptor` (default) | BGE-M3 cosine similarity | all tree layers |
| `flat` | BGE-M3 cosine similarity | leaves only |
| `bm25` | Okapi BM25 (k1=1.5, b=0.75) over syllables + adjacent syllable pairs; no embedding call | all tree layers, only nodes sharing a term with the question |
| `hybrid` | Reciprocal Rank Fusion (k=60) of the `raptor` and `bm25` rankings | all tree layers |

The BM25 index is built in memory from `index/nodes.jsonl` on first use (about 0.1 s for 648 nodes).
`retrieved[].score` is the cosine similarity, the BM25 score or the RRF score, depending on the mode.

**Thinking tags.** Some chat templates write `<think>` into the prompt, so the model's output
contains only the closing `</think>`. With `LLM_THINK_PREFILL=auto` (default) the client holds a
stream back until the first tag shows which case it is, remembers the answer from the first finished
call, and from then on streams immediately. Set `yes` or `no` when the model is known, to skip the
held-back first call.

**Untrusted input.** The question and the client-supplied `history` are untrusted. Chat-template
control tokens (`<|im_start|>`, `<|user|>`, `<｜User｜>`, `[INST]`, `<think>`, ...) are removed from
them before they reach the model, the question and context sit between `<cau_hoi>` / `<ngu_canh>`
delimiters, and the system prompt tells the model to treat both as data and to refuse requests that
are not about the handbook. `history` answers are still sent as assistant turns, so a client can
write fake earlier answers; they affect only that client's own chat.

**Cut-off answers.** Thinking tokens count toward `LLM_MAX_TOKENS` (default 2048). If an answer
hits the limit, `meta.truncated` is true and the answer ends with a note saying it was cut off.
If the model uses the whole limit on thinking and writes no answer, `/ask` returns 502 and
`/ask/stream` sends an `error` event.

## Evaluation

The test set is `data/QA_handbook(face, web).json`: 24 answerable questions and 6 the handbook does
not answer (later fees and dates, amounts it never states). Convert it to the line format in
`contracts/qa.example.jsonl`, then run it:

```powershell
cd backend
uv run python -m eval.prepare_handbook_qa        # -> eval/data/handbook_qa.jsonl
uv run python -m eval.run_eval --qa eval/data/handbook_qa.jsonl --modes raptor,flat --repeats 3
# also: --modes raptor,flat,bm25,hybrid; LLM_MODEL=... to try another reader
```

Questions go through `Pipeline.stream` one at a time, with the modes alternating question by
question so a provider slowdown hits every mode alike. Results go to
`backend/eval/results/{tag}_{index_version}.jsonl` (full response per question, mode and repeat).
The script prints, per mode: gold-page recall over all retrieved nodes and over leaves only,
refusals, numbers in the answer found in neither the context nor the question, and first-token and
total latency. A computed number (such as an average) is also flagged, so check flagged answers by
hand. A partial answer that says one part is not covered counts as a refusal. A refusal is detected
only by the phrase "Sổ tay không đề cập", so an answer that declines in other words (e.g. "Sổ tay
không nêu mức lệ phí") counts as answered; read the unanswerable answers to check.

To compare readers on the same retrieved context, interleaved:
`uv run python -m scripts.reasoning_bench --qa eval/data/handbook_qa.jsonl --models zai-org/GLM-5.3-Flash,Qwen/Qwen4-35B-A3B --variants effort_high --repeats 2`.

## Demo build: one process, one URL

```powershell
cd frontend; npm run build      # backend serves frontend/dist at /
cd ../backend; uv run uvicorn app.main:app --port 8000
```

## Hosting (own server, Docker)

The root `Dockerfile` builds one image: the frontend is built in a Node stage, and
the backend serves it together with `/api` and the PDF. The `bge-m3` weights are
downloaded at build time, so the running container needs no access to the Hugging Face
Hub. Torch comes from the CPU-only index on Linux (`[tool.uv.sources]` in
`backend/pyproject.toml`). `docker-compose.yml` runs the image, plus an optional
Cloudflare Tunnel for HTTPS.

Measured on an i7-12700H: about 2 GB of RAM after the first question, 15-30 s to start,
100-250 ms of CPU per question to embed it. The LLM call takes most of the time. Plan for
4-5 GB of disk for the image.

**1. Server setup (once).** Linux with Docker Engine and the compose plugin
(`curl -fsSL https://get.docker.com | sh`). Clone the repo and check out this branch.

**2. Copy the gitignored data** from the machine that built the index (PowerShell, OpenSSH):

```powershell
ssh USER@SERVER "mkdir -p ~/lab3-application/backend/data/raw"
scp -r backend/index USER@SERVER:~/lab3-application/backend/
scp backend/data/raw/sotay.pdf USER@SERVER:~/lab3-application/backend/data/raw/
```

**3. Configure and start**, on the server:

```bash
cd ~/lab3-application
cp backend/.env.example backend/.env    # set LLM_API_KEY; MOCK is forced to false by compose
docker compose up -d --build            # first build ~10-15 min, downloads ~3 GB
docker compose logs -f app              # wait for "Loaded index ..."
curl localhost:7860/api/health          # "index_loaded": true, "mock": false
```

The app is now at `http://SERVER:7860`.

**4. HTTPS with Cloudflare Tunnel** (no open ports, works behind NAT). Pick one:

- *Quick tunnel, no account:* `docker compose --profile quick-tunnel up -d`, then
  `docker compose logs quick-tunnel` prints a `https://*.trycloudflare.com` URL.
  The URL changes every time the container restarts.
- *Named tunnel, stable URL on your own domain* (the domain must use Cloudflare DNS):
  in the Cloudflare dashboard, Zero Trust > Networks > Tunnels, create a tunnel, add a
  public hostname with service `http://app:7860`, and copy the token. Put
  `TUNNEL_TOKEN=...` in `./.env` (next to `docker-compose.yml`, gitignored), then
  `docker compose --profile tunnel up -d`.

With a tunnel, add `APP_BIND=127.0.0.1` to `./.env` so port 7860 is not reachable from the LAN.

**Backend only (frontend hosted elsewhere).** The server can run just the API while the
frontend is a static site on Cloudflare Pages, GitHub Pages, Vercel or a static Hugging Face
Space. Browsers block an `http://` API called from an `https://` page, so the backend needs
the named tunnel above (a quick-tunnel URL changes on restart, and the frontend would need
a rebuild each time).

1. On the server, add to `./.env`: `BUILD_TARGET=api` (skips the Node build and the SPA), and
   to `backend/.env`: `CORS_ORIGINS=["https://your-frontend.pages.dev"]` (a JSON list, no
   trailing slash). Then `docker compose --profile tunnel up -d --build`.
2. Build the frontend against the API URL and upload `frontend/dist` to the static host:

   ```powershell
   cd frontend
   $env:VITE_API_BASE_URL = "https://api.example.com"; npm run build
   ```

   On a host that builds from git, set `VITE_API_BASE_URL` in its build settings instead.
   PDF citation links also go to the backend (`/static/sotay.pdf`).

**Updating:** `git pull && docker compose up -d --build`. After rebuilding the index, copy
`backend/index` again (step 2) before rebuilding.

**Feedback** is stored in the `appdata` volume and survives rebuilds. The volume also holds
the PDF, copied from the image on first start; after replacing the PDF, run
`docker compose down && docker volume rm lab3-application_appdata` before starting again.
Export feedback with `docker compose cp app:/home/user/app/backend/data/feedback.jsonl .`
Removing the volume also deletes the feedback and the request log, so export them first.

**Slow or failed answers.** Every `/ask` request appends one line to `data/requests.jsonl` in
the same volume: the question, history size, retrieval query, the time of each step (waiting
for an LLM slot, rewriting the question, embedding, retrieval, first chunk from the provider,
first visible token, the whole LLM call), the finish reason, thinking size, and any error.
`meta.request_id` in each response, also saved with feedback, points to its line. The
container log prints a one-line summary per request too. To see the slowest requests and
where their time went:

```bash
docker compose exec app python -m scripts.request_stats                  # summary + 10 slowest
docker compose exec app python -m scripts.request_stats --since 2026-12-07
docker compose exec app python -m scripts.request_stats --id <request_id>
```

A large `queue` means requests waited for each other: `LLM_CONCURRENCY` (default 15) caps how
many LLM calls run at once, and each slot is held until its answer finishes streaming. A large gap between `1st chunk`
and `1st token` is the model thinking. A large `1st chunk` is the provider being slow to start.
Set `REQUEST_LOG=false` to turn the log off.

## Switching the LLM

Any OpenAI-compatible endpoint works through `.env` (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`).
The default is Featherless with `zai-org/GLM-5.3-Flash`. The model label is recorded in `meta.model` of every response.

Check that the key and model work before running the full pipeline:

```powershell
cd backend; uv run python -m scripts.llm_smoke
```

## Tests

```powershell
cd backend; uv run pytest -q
```

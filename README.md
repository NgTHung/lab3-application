# Sổ tay Sinh viên Q&A (Lab 3 application)

A question answering app over the HCMUS student handbook (Sổ tay Sinh viên 2023-2024),
built on RAPTOR collapsed-tree retrieval.

```
backend/     FastAPI + RAPTOR pipeline (Python, uv)
  app/         API (routes.py), contract (schemas.py), services/ (pipeline, retrievers, llm, mock)
  indexing/    offline: extract.py -> chunk.py -> build_tree.py
  eval/        run_eval.py (calls pipeline.answer directly, no HTTP)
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

# 2. Index. --flat-only works today; full RAPTOR needs cluster_layer() in indexing/build_tree.py
uv run python -m indexing.build_tree --flat-only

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

## Evaluation

Put the test set in `backend/eval/data/qa.jsonl` using the format in `contracts/qa.example.jsonl`, then:

```powershell
cd backend
uv run python -m eval.run_eval --modes raptor,flat
```

Results go to `backend/eval/results/{mode}_{index_version}.jsonl`, with the full response per question.
The script prints gold-page recall and refusal accuracy.

## Demo build: one process, one URL

```powershell
cd frontend; npm run build      # backend serves frontend/dist at /
cd ../backend; uv run uvicorn app.main:app --port 8000
```

## Hosting (Hugging Face Space)

The root `Dockerfile` builds one image: the frontend is built in a Node stage, and
the backend serves it together with `/api` and the PDF. The `bge-m3` weights are
downloaded at build time, so the container needs about 3 GB of RAM and no network
access to the Hugging Face Hub at runtime. Torch comes from the CPU-only index on
Linux (`[tool.uv.sources]` in `backend/pyproject.toml`).

A free Hugging Face Docker Space (2 vCPU, 16 GB RAM) is enough. The index and the PDF
are gitignored, so `deploy/push_space.py` uploads them with the code:

```powershell
# once: create a write token at https://huggingface.co/settings/tokens
uvx --from huggingface_hub hf auth login

# build the index first (see Real pipeline), then from the repo root:
uv run --no-project --with huggingface_hub python deploy/push_space.py --space USER/NAME --dry-run
$env:LLM_API_KEY = "..."
uv run --no-project --with huggingface_hub python deploy/push_space.py --space USER/NAME --set-secret
```

Add `--private` to keep the Space (and the handbook PDF) private. To use a model other
than the default, set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_PROVIDER` as variables in
the Space settings. The first build takes about 10 minutes. When it is done,
`/api/health` should report `"index_loaded": true` and `"mock": false`.

Notes:

- The Space disk is reset on every restart, so `/api/feedback` entries do not persist.
- A free Space sleeps after 48 hours without visitors. The next request waits for
  the container to start and load the embedder, about a minute. Open it before a demo.
- The same image runs on any Docker host with at least 3 GB of RAM. Pass the `LLM_*`
  variables with `-e` and set `PORT` if the host does not use 7860.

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

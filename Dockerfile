# FastAPI serves /api and the PDF at /static. Listens on $PORT (default 7860) as uid 1000.
# Run it with docker-compose.yml. Two targets:
#   full (default)  also serves the built SPA at /, so one URL hosts everything
#   api             backend only, for a frontend hosted elsewhere (set CORS_ORIGINS);
#                   skips the Node stage entirely
#
# The build context must contain the gitignored data:
#   backend/index/              (from `indexing.build_tree`)
#   backend/data/raw/sotay.pdf  (citation links)

# ---- frontend ----
FROM node:22-slim AS web
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- backend only ----
FROM python:3.12-slim AS api
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /usr/local/bin/uv

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/home/user/app/backend/.venv/bin:$PATH
WORKDIR /home/user/app/backend

# Dependencies first so code changes don't reinstall torch.
COPY --chown=user backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra ml

# Bake the embedder into the image so a cold start doesn't download ~2 GB.
ARG EMBED_MODEL=BAAI/bge-m3
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBED_MODEL}')"

COPY --chown=user backend/ ./

# Fail the build instead of serving 503s from a container with no index.
RUN test -f index/manifest.json || (echo "ERROR: backend/index/ is missing from the build context" >&2 && exit 1); \
    test -f data/raw/sotay.pdf || echo "WARNING: backend/data/raw/sotay.pdf missing; citation links will 404" >&2

ENV MOCK=false \
    EMBED_MODEL=${EMBED_MODEL} \
    EMBED_DEVICE=cpu \
    HF_HUB_OFFLINE=1 \
    PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]

# ---- backend + SPA ----
FROM api AS full
COPY --chown=user --from=web /fe/dist ../frontend/dist

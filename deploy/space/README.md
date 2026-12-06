---
title: Sổ tay Sinh viên Q&A
emoji: 📘
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
short_description: Q&A over the HCMUS student handbook (RAPTOR retrieval)
---

# Sổ tay Sinh viên Q&A

Question answering over the HCMUS student handbook (Sổ tay Sinh viên 2023-2024),
using RAPTOR collapsed-tree retrieval with `BAAI/bge-m3` embeddings and an
OpenAI-compatible LLM.

This Space is uploaded by `deploy/push_space.py` from the source repository.
Edit the code there, not here: the next push overwrites this Space.

Configuration (Space settings):

- Secret `LLM_API_KEY` (required)
- Variables `LLM_BASE_URL`, `LLM_MODEL`, `LLM_PROVIDER` (optional, default Featherless with `zai-org/GLM-5.3-Flash`)

`GET /api/health` reports whether the index loaded and which model answers.

#!/usr/bin/env bash
# Production start: check config, migrate, refresh the corpus, serve.
# The corpus refresh is best effort: if it fails (e.g. the embeddings API is down or out
# of credit), the API still starts with whatever corpus is already in the database.
set -euo pipefail

python -m scripts.preflight
alembic upgrade head
python -m scripts.ingest_corpus || echo "start: WARNING: corpus ingest failed; serving the existing corpus" >&2
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"

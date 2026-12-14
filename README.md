# Bridge

A private, evidence-grounded RAG communication coach for early-stage dating conversations —
helping users understand their own patterns and communicate authentically, not "win" dates
through manipulation.

Full product/architecture rationale: [`docs/Software-Architecture-Document.md`](docs/Software-Architecture-Document.md).
MVP task breakdown and acceptance criteria: [`TASKS.md`](TASKS.md).

## What this is / isn't

- This is a coaching tool that helps you reflect on your own communication, grounded in cited
  relationship-science sources — not an "attraction score" or pickup-artist scripting engine.
- It does not build a persistent profile of the other person in your conversation; only the
  user's own patterns are retained, with consent.
- It is not therapy or medical advice. If a conversation shows signs of abuse, coercion, or
  involves a minor, the app stops analysis and surfaces safety resources instead.
- Text-only inference of attraction/emotion is low-validity. Outputs are shown as hypotheses
  with confidence bands and counter-evidence, never as certainties.

See SAD §0 and §1.5 for the full ethical rationale.

## Repo layout

```
backend/    FastAPI app (API, agents, RAG pipeline, DB models)
frontend/   Next.js app
corpus/     Seed knowledge sources + licensing ledger (sources.md)
docs/       Architecture document
```

## Backend — local setup

Requires Python >= 3.11.

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash; use .venv\Scripts\Activate.ps1 in PowerShell
pip install -e ".[dev]"
cp .env.example .env
```

Run the API:

```bash
uvicorn app.main:app --reload
curl http://127.0.0.1:8000/health   # {"status": "ok"}
```

Run tests and lint:

```bash
pytest -q
ruff check .
```

Purge expired uploaded target-party data (run on a schedule, e.g. daily cron):

```bash
python -m scripts.purge_expired_uploads
```

## Local infrastructure (Postgres + pgvector, Redis)

```bash
docker compose up -d
```

This starts Postgres 16 with the `vector` extension enabled (via `docker/postgres-init/`) on
`localhost:5432` (db/user/password: `bridge`), and Redis on `localhost:6379`.

**No Docker?** A native Postgres 17 works too (e.g. `winget install PostgreSQL.PostgreSQL.17`),
then create the role/db manually:

```sql
CREATE ROLE bridge LOGIN PASSWORD 'bridge';
CREATE DATABASE bridge OWNER bridge;
```

`pgvector` has no Windows prebuilt package — it must be compiled from source, which requires the
MSVC C++ build tools (Visual Studio "Desktop development with C++" workload) to be installed first,
then follow the [pgvector Windows build instructions](https://github.com/pgvector/pgvector#windows).
Everything except the `knowledge_chunks` table/embeddings (Epic 4+) works without it.

## Embeddings

`app/rag/embeddings.py` picks a provider at runtime: if `OPENAI_API_KEY` is set, it uses OpenAI's
hosted embeddings; otherwise it falls back to a deterministic, dependency-free hashing-trick
bag-of-words embedder (no network/API key needed, but not a real semantic model — fine for
development, not for production quality).

Once the DB is reachable (`docker compose up -d` or a native Postgres, above), apply migrations
and ingest the seed corpus:

```bash
alembic upgrade head
python -m scripts.ingest_corpus
```

## Eval

`python -m scripts.run_eval` prints an offline eval report: retrieval Recall@1/3/5 against a
hand-labeled golden set (`app/rag/golden_set.py`) and a citation-accuracy spot check (does every
citation the Analyst/Strategy agents emit reference a real, licensed corpus source). It's a
report, not a pass/fail gate — it runs as a non-blocking CI step (`continue-on-error`) so a dip in
retrieval quality is visible without blocking merges. Requires the corpus already ingested
(above) against a pgvector-enabled Postgres.

## Agents: Claude API credits

`app/agents/safety.py`, `analyst.py`, `eq.py`, and `strategy.py` each ship a deterministic
heuristic provider and a real Claude-based provider (`Claude*Provider`). With Anthropic API
credits and `USE_LLM_AGENTS=true`, Analyst/EQ/Strategy switch to Claude outright (`generation_model`,
`claude-sonnet-5`) — clearly better reasoning than the heuristics, no safety downside.

Safety is different: measured against the red-team fixture set, `ClaudeSafetyClassifier` alone
has *worse* recall than the rule-based one (misses ~20% of adversarial fixtures — it judges each
message in isolation and is more lenient without an established pattern). So
`USE_LLM_SAFETY_CLASSIFIER=true` doesn't swap the classifier, it adds `ClaudeSafetyClassifier` on
top of `RuleBasedSafetyClassifier` via `EnsembleSafetyClassifier` (`safety_model`,
`claude-haiku-4-5` — cheap, since pre/post-screening every message is high-frequency): the final
decision is the more severe of the two, so the LLM can only add coverage, never soften what the
rules already catch. See `TASKS.md` T6.1 for the actual before/after fixture numbers.

## Frontend — local setup

Requires Node.js (tested on 24.x).

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open **http://localhost:3000** — not `127.0.0.1:3000`. Next.js 16's dev server blocks the
HMR/webpack websocket for origins other than `localhost` by default (`allowedDevOrigins`), and
without it connecting, event handling silently breaks (forms fall back to native, unintercepted
submission). The backend must be running (`uvicorn app.main:app`) with CORS allowing
`http://localhost:3000` (already the default in `app/core/config.py`).

Covers: signup/login, the 18+/jurisdiction/other-party consent screen, pasting a chat, and a
results view with confidence-banded hypotheses, emotional reads (each with a counter-read), and
cited reply options. Manually verified end-to-end in a real browser against the local backend,
including the safety-stop path (red-flag input never reaches analysis) and, once pointed at a
pgvector-enabled Postgres (a free Supabase project works — see Deployment below, since this dev
machine can't compile pgvector locally), the full grounded-results-with-citations path too.

## Deployment

**Backend (Render):** `render.yaml` at the repo root is a Render Blueprint. In the Render
dashboard: New → Blueprint → connect this GitHub repo. It'll create a free web service rooted at
`backend/` that runs migrations, ingests the corpus, and starts the API on every deploy. You'll be
prompted for the `sync: false` env vars: `DATABASE_URL` (a pgvector-enabled Postgres — a free
[Supabase](https://supabase.com) project works, enable the `vector` extension under Database →
Extensions), `CORS_ALLOWED_ORIGINS_RAW` (set this after the frontend is deployed, see below),
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`. `JWT_SECRET` is auto-generated by the blueprint.

The start command is `bash scripts/start.sh` (run from `backend/`). It first runs
`scripts/preflight.py`, which stops the deploy with a one-line reason if `DATABASE_URL` is unset or
the database can't be reached (a paused free Supabase project or an expired free Render Postgres are
the usual causes). Migrations run next; the corpus refresh is best effort, so an embeddings outage
doesn't block startup. `postgres://` URLs are accepted as given. If `JWT_SECRET` is missing or
shorter than 32 characters in production, the API starts with a random per-process secret and logs
an error (sign-ins then reset on every restart until it's set).

**Frontend (Vercel):** import the repo in Vercel with **Root Directory** set to `frontend`, and set
`NEXT_PUBLIC_API_BASE_URL` to the Render backend's URL. Once deployed, copy the Vercel URL back
into the backend's `CORS_ALLOWED_ORIGINS_RAW` env var on Render (comma-separated if you keep
localhost too) and redeploy the backend so CORS allows it.

## Hebrew support

The product is built for a Hebrew-speaking (Israeli) audience first:

- **UI:** Hebrew, right-to-left (`lang="he" dir="rtl"`, Heebo font). Chat text uses `dir="auto"`
  so mixed Hebrew/English lines render correctly.
- **Input:** WhatsApp exports in Hebrew or English locale, Android (`13.12.2026, 22:14 - Name: …`)
  or iOS (`[13/12/2026, 22:14:05] Name: …`). Bidi marks, system notices and "media omitted"
  lines are dropped. The UI accepts a pasted chat or the exported `.txt` file.
- **Redaction:** speaker names are replaced everywhere they appear, including with Hebrew
  prefixes (`ולדנה` → `ולSPEAKER_1`) and first/last name parts.
- **Language:** the conversation's language is detected. Suggested replies are written in the
  conversation's language; explanations follow the `locale` sent to `/analyze` (the UI sends `he`).
- **Safety:** Hebrew red-flag patterns (self-harm, minors, coercion, manipulation), and stop
  messages per category with Israeli resources (ERAN 1201, SAHAR, MDA 101, Police 100, the
  welfare hotline 118, sexual-assault lines 1202/1203).
- **Retrieval:** the corpus is English; Hebrew cues add English concept terms to the retrieval
  query so lexical search still finds relevant guidance.

### API additions

- `GET /auth/me` → `{id, email, has_current_consent}` (the UI uses it to skip sign-in/consent for
  returning users).
- `DELETE /auth/me` → deletes the account with its consents, threads and uploads (audit rows are
  kept with the user reference cleared).
- `GET /consent/notice?lang=he` → the Hebrew notice.
- `POST /analyze` takes an optional `locale` and returns `language`, `safety_category`,
  `total_turns`/`analyzed_turns` (only the latest 150 turns are analyzed) and `sources`
  (id + title of every cited corpus document).
- Login, signup and analyze are rate limited per client (in memory; set
  `RATE_LIMIT_ENABLED=false` to turn it off). Uploads are capped at 100,000 characters.
- In `ENVIRONMENT=production` a missing or short `JWT_SECRET` is never used: the API swaps in a
  random per-process secret and logs an error.

## Before launching to customers

The MVP runs end to end locally. Still needed before real users:

- **Hosting:** deploy backend + Postgres (Render blueprint is ready) and frontend (Vercel), with a
  real domain and HTTPS.
- **Model keys and cost:** an Anthropic API key with `USE_LLM_AGENTS=true` and
  `USE_LLM_SAFETY_CLASSIFIER=true` (without it the app runs on the built-in heuristics, which are
  generic), and an OpenAI key for embeddings. Budget per analysis and a spend cap.
- **Accounts:** email verification, password reset, and moving the token from `localStorage` to an
  httpOnly cookie.
- **Payments:** none yet (e.g. Stripe or an Israeli processor, plus a free tier limit).
- **Legal:** privacy policy and terms in Hebrew, reviewed against the Israeli Privacy Protection
  Law (Amendment 13) and GDPR if serving the EU; a data-processing note for the other party.
- **Ops:** Redis-backed rate limiting for more than one instance, error monitoring (e.g. Sentry),
  a scheduled run of `scripts.purge_expired_uploads`, and backups.
- **Content:** Hebrew-language corpus documents, and an eval set of real (consented) Hebrew chats.

## Status

Under active, incremental development — see [`TASKS.md`](TASKS.md) for what's built vs. planned.

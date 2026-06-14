# Backend — ProfileBoost AI

Local FastAPI service: resume ingestion, profile merge, AI-driven intake, and the recommendation
engine. All model calls go through the `app/llm` provider abstraction (Ollama default, Bedrock for
the hosted product, Fake for tests).

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

For a reproducible, audited install use the pinned lockfile (exact versions,
verified vulnerability-free with `pip-audit`):

```bash
pip install -r requirements.lock
```

## Test

```bash
pytest
```

Tests force `LLM_PROVIDER=fake` and an isolated temp data dir — they never touch a real model or
your real `~/.linkedin-ai-engine` directory.

## Layout

```
app/
  config.py            settings (env-driven; LLM_PROVIDER selects the model)
  main.py              FastAPI app + CORS + Host allowlist + CSRF + routers
  db.py / models.py    SQLite storage (SQLModel)
  schemas.py           domain + API Pydantic models
  llm/                 provider abstraction: base, fake, ollama, bedrock, factory
  ingestion/           PDF/DOCX/image parsing + structuring
  profile/             merge, gap detection, repository
  intake/              conversational gap-filling
  recommendations/     prompts + generation
  routers/             thin HTTP layer
tests/                 pytest suite
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + LLM provider/model |
| POST | `/profile/import` | Store LinkedIn profile extracted by the extension |
| POST | `/ingest/resume` | Upload + parse a resume (multipart) |
| GET | `/profile` | Unified profile + detected gaps |
| POST | `/intake/start` | Begin intake; returns first question |
| POST | `/intake/answer` | Submit answer; returns next question or done |
| POST | `/recommendations/generate` | Generate the report |
| GET | `/recommendations` | Latest report |
| DELETE | `/data` | Delete all local data |

## Observability

The engine records structured events locally so you can see exactly what it did:

- **Event log file:** `~/.linkedin-ai-engine/logs/events-YYYYMMDD.jsonl` (one JSON object per line).
  Each day's file rotates to a `.1` file once it passes `LOG_MAX_BYTES`, and files older than
  `LOG_RETENTION_DAYS` are pruned, so the log can't grow unbounded.
- **Event types:**
  - `llm_call` — task, provider, model, latency, prompt/response sizes, `parse_ok`, retries, and
    (only when `LOG_LLM_BODIES=true`, off by default) the full prompt + raw model response. The
    bodies contain profile/resume PII, so they are excluded from the log and the `/debug` endpoints
    unless you explicitly opt in.
  - `pipeline` — steps like `profile_imported`, `resume_ingested`, `recommendations_generated`.
  - `request` — method, path, status, latency for each API call (health/debug excluded).
- **Live endpoints** (developer-only; unauthenticated, so OFF by default and
  return 404 unless you set `DEBUG_ENDPOINTS_ENABLED=true`):
  - `GET /debug/events?limit=50&type=llm_call` — recent events (newest last), optional type filter.
  - `GET /debug/events/summary` — at-a-glance: call counts, JSON failures, retries, p50/max latency,
    counts by task.

Quick checks (with `DEBUG_ENDPOINTS_ENABLED=true`):

```bash
curl -s localhost:8000/debug/events/summary | python -m json.tool
tail -f ~/.linkedin-ai-engine/logs/events-*.jsonl
```

## Switching the model

All model access goes through `app/llm`, so switching providers is a config-only change in `.env`.

### Local (default) — Ollama

```
LLM_PROVIDER=ollama
LLM_MODEL=llama3.1
```

### Hosted — AWS Bedrock

1. Install the extra: `pip install '.[bedrock]'` (adds `boto3`).
2. In `.env`:
   ```
   LLM_PROVIDER=bedrock
   BEDROCK_REGION=us-east-1
   # On-demand model id, inference profile id, or inference profile ARN:
   BEDROCK_MODEL_ID=us.meta.llama3-1-70b-instruct-v1:0
   # Optional tuning:
   BEDROCK_MAX_TOKENS=2048
   BEDROCK_TEMPERATURE=0.2
   ```
3. **Credentials** come from the standard AWS chain by default (exported env
   vars, `~/.aws` config/credentials, SSO, or an IAM role). If you'd rather keep
   everything in `.env`, set `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`
   (+ `AWS_SESSION_TOKEN` for temporary creds) or `AWS_PROFILE` there.

Your model id/ARN and keys live in `.env` only (gitignored) — never in code, so
the repo is safe to open-source. The Bedrock call uses the
[Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html),
which works across Bedrock model families.

> Newer Bedrock models are often only invocable via an **inference profile**
> (cross-region). If you get a "model not supported for on-demand throughput"
> error, set `BEDROCK_MODEL_ID` to the inference profile id/ARN (e.g. the one
> prefixed with `us.`) instead of the bare model id.

## License

MIT — see the [`LICENSE`](../LICENSE) at the repo root. All dependencies are permissively licensed
(MIT / BSD / Apache-2.0); PDF parsing uses `pdfplumber` (MIT).

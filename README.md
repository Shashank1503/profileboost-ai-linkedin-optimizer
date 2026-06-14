# ProfileBoost AI

![License](https://img.shields.io/badge/license-MIT-3fb950)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Extension](https://img.shields.io/badge/extension-MV3%20%C2%B7%20React-3178c6)
![Local-first](https://img.shields.io/badge/local--first-privacy%20%E2%9C%93-success)
![LLM](https://img.shields.io/badge/LLM-Ollama%20%7C%20Bedrock-orange)

> **A local-first AI LinkedIn profile optimizer** — a private *LinkedIn AI agent* that reviews your
> own LinkedIn profile and resume and gives section-by-section recommendations so recruiters and
> founders discover you. Also useful as an AI resume reviewer, profile keyword/SEO optimizer, and job-
> search assistant. Everything runs on your own machine.

> **Disclaimer:** ProfileBoost AI is an independent, community project. It is **not affiliated with,
> authorized by, endorsed by, or sponsored by LinkedIn Corporation or Microsoft.** "LinkedIn" is a
> registered trademark of LinkedIn Corporation (a Microsoft subsidiary) and is used here only
> descriptively to identify the third-party service this software interoperates with.

A **local-first, privacy-first** AI engine that helps you strengthen your professional presence so
recruiters and founders discover you. It reads your own profile (via a Chrome extension running in
your logged-in session), ingests your resume (PDF / DOCX / image), asks a few AI-driven follow-up
questions, and produces **structured, section-by-section recommendations** optimized for recruiter
discoverability.

> Your data never leaves your machine. The model runs locally (Llama via Ollama). No telemetry.

## Features

| Capability | What it does |
|---|---|
| **Profile import** | Reads your *own* LinkedIn profile (About / Experience / Education / Skills) from a Chrome side panel — no scraping, no auto-edits |
| **Resume ingestion** | Parses PDF / DOCX / image (OCR) resumes to enrich your profile |
| **AI intake** | Asks short, AI-driven follow-up questions to fill the gaps |
| **Recommendations** | Section-by-section, copy-pasteable suggestions ranked by recruiter discoverability |
| **Refine** | Chat to refine any single recommendation until it's right |
| **Local & private** | Runs on your machine; pluggable LLM (Ollama now, AWS Bedrock via one config change); no telemetry |

## How it works

```
Chrome extension (your LinkedIn session)  ──►  Local FastAPI backend  ──►  Local Llama (Ollama)
   reads your profile, renders report          parse · merge · analyze        recommendations
```

- **Extension** (`extension/`): reads your profile DOM, side panel UI for intake + report.
- **Backend** (`backend/`): resume parsing, profile merge, AI intake, recommendation engine.
- **LLM**: Ollama/Llama locally now; swappable to AWS Bedrock via one config change for a hosted
  product later.

We **never** scrape other people's profiles or auto-edit your LinkedIn — you copy suggestions in
manually, which keeps everything within LinkedIn's terms.

## Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.10+ | backend |
| Node.js | 18+ | extension build |
| [Ollama](https://ollama.com) | latest | runs the local LLM |
| Google Chrome | latest | loads the extension |
| Tesseract OCR | optional | only for image (screenshot) resumes — `brew install tesseract` |

---

## Setup — step by step

### Step 1 · Install Ollama and pull a model

Install Ollama from [ollama.com](https://ollama.com), then pull a model and start the server:

```bash
ollama pull llama3.1      # ~4.7 GB, good quality (default in .env.example)
ollama serve              # runs the local model server on :11434
```

Prefer something lighter/faster? Pull `llama3.2:3b` instead and set `LLM_MODEL=llama3.2:3b` in your
`.env` (Step 2). Bigger models give better, less-summarized output but need more RAM.

> Leave `ollama serve` running in its own terminal.

### Step 2 · Start the backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock        # pinned, audited versions (recommended)
# ...or for development:  pip install -e ".[dev]"
cp .env.example .env                     # defaults to local Ollama + llama3.1
uvicorn app.main:app --reload --port 8000
```

Verify it's up — in another terminal:

```bash
curl -s localhost:8000/health
# {"status":"ok","llm_provider":"ollama","llm_model":"llama3.1"}
```

If you changed the model in Step 1, set `LLM_MODEL` in `.env` to match the model you pulled.

### Step 3 · Build and load the Chrome extension

```bash
cd extension
npm install
npm run build            # outputs dist/
```

Then in Chrome:

1. Open `chrome://extensions`.
2. Toggle **Developer mode** (top right) on.
3. Click **Load unpacked** and select the `extension/dist` folder.
4. Pin the extension and click its icon to open the **side panel**.

> **After any `npm run build`, click the extension's reload ↻ icon** on `chrome://extensions` so
> Chrome picks up the new bundle.

### Step 4 · Use it

1. Open **your own** LinkedIn profile (`linkedin.com/in/your-handle/`) and scroll down once so all
   sections render. *(If you just reloaded the extension, refresh the LinkedIn tab too.)*
2. In the side panel, click **Import profile** — it reads About / Experience / Education / Skills and
   the local model structures them.
3. *(Optional)* **Upload your resume** (PDF / DOCX / image) to fill in any gaps.
4. Answer the short **AI intake** questions.
5. Click **Generate recommendations** to get section-by-section suggestions.

---

## Project layout

```
backend/    FastAPI engine (ingestion, intake, recommendations) + tests  — see backend/README.md
extension/  TypeScript MV3 Chrome extension (content script + React side panel) — see extension/README.md
docs/       Design spec + implementation plan
AGENTS.md   Guardrails for any agent session working in this repo
```

## Testing

```bash
cd backend && pytest          # pytest suite (forces a fake LLM + temp data dir)
cd extension && npm test      # vitest
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Cannot reach the local engine` in the side panel | The backend isn't running. Start it (Step 2) and confirm `curl localhost:8000/health`. |
| `Could not establish connection. Receiving end does not exist.` | The LinkedIn tab predates the extension reload. **Refresh the LinkedIn tab** (Cmd/Ctrl+R). The extension also auto-injects and retries. |
| Import is empty or partial | Make sure you're on **your own** profile page and scroll down once so all sections load, then retry. |
| `About` looks shortened / experience descriptions thin | Small models summarize. `About` is preserved verbatim; for richer experience parsing use a bigger model: `ollama pull llama3.1:8b` and set `LLM_MODEL=llama3.1:8b`. |
| First recommendation call is slow | The local model is generating — expect 15–60s on a laptop depending on model size. |

## Observability (optional, local dev only)

The engine logs structured events locally. The raw-event endpoints and full prompt/response logging
are **off by default** (they contain PII and are unauthenticated). To inspect what the engine did,
start the backend with both flags on:

```bash
DEBUG_ENDPOINTS_ENABLED=true LOG_LLM_BODIES=true uvicorn app.main:app --reload --port 8000
```

Then:

```bash
curl -s localhost:8000/profile | python -m json.tool                 # structured profile + gaps
curl -s "localhost:8000/debug/events?type=llm_call" | python -m json.tool   # LLM calls (prompt/response)
curl -s localhost:8000/debug/events/summary | python -m json.tool    # counts, failures, latency
```

Events are also written to `~/.linkedin-ai-engine/logs/events-YYYYMMDD.jsonl`. See
`backend/README.md` for the full event reference.

## Roadmap

- **Phase 1 (done):** Profile ingestion + AI intake + recommendations.
- **Phase 2:** Content/post generation for reach.
- **Phase 3:** Feed analysis + comment suggestions.

## Using AWS Bedrock instead of local Ollama

The LLM is pluggable — switch from local Ollama to managed AWS Bedrock with a config-only change:

```bash
cd backend
pip install '.[bedrock]'        # adds boto3
```

Then in `backend/.env`:

```
LLM_PROVIDER=bedrock
BEDROCK_REGION=us-east-1
BEDROCK_MODEL_ID=us.meta.llama3-1-70b-instruct-v1:0   # model id, inference profile id, or ARN
```

Credentials use the standard AWS chain by default (env / `~/.aws` / SSO / IAM role); or set
`AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` (+ `AWS_SESSION_TOKEN`) / `AWS_PROFILE` in `.env`.

> **Secrets live in `.env` only** (which is gitignored) — never in code — so the repo is safe to
> open-source. See `backend/README.md` for inference-profile notes and troubleshooting.

All model access goes through `app/llm`, so no service code changes are needed to switch providers.

## Keywords

LinkedIn profile optimizer · LinkedIn AI agent · AI LinkedIn assistant · LinkedIn profile review ·
optimize LinkedIn for recruiters · resume to LinkedIn · profile keyword / SEO optimizer · recruiter
discoverability · AI resume reviewer · job search assistant · Chrome extension · local LLM · Ollama ·
privacy-first · runs offline.

> Searching GitHub? This project is an open-source, local-first alternative to paid LinkedIn profile
> optimizer / LinkedIn AI agent tools. *(Independent project — not affiliated with LinkedIn.)*

## License

Released under the [MIT License](LICENSE) — © 2026 Shashank Gupta. Free to use, modify, and
distribute, including commercially.

All runtime dependencies are permissively licensed (MIT / BSD / Apache-2.0), so there are no
copyleft obligations. PDF parsing uses [`pdfplumber`](https://github.com/jsvine/pdfplumber) (MIT);
the optional image-OCR path relies on the separately-installed [Tesseract](https://github.com/tesseract-ocr/tesseract)
engine (Apache-2.0), and the local LLM runs via [Ollama](https://ollama.com) (MIT).

# Multi-Agent Research Assistant

A collaborative multi-agent system built with **LangChain** + **LangGraph**, wrapped in a **FastAPI**
backend with JWT auth, Postgres-backed history, and a **React** dashboard with live agent status and
PDF export.

**Author:** Mohammed Hazim ([@hazim564-dotcom](https://github.com/hazim564-dotcom))

![LangGraph Architecture](assets/research_graph.png)

## Architecture

**Five agents, one graph:**

```
Start → Supervisor → Researcher → Supervisor → Writer → Fact-Checker ─┐
              ↑                                    ↑                  │
              │                                    └── (unsupported ──┘
              │                                        claim → back to
              │                                        Researcher)
              │                                             │
              │                                     (all claims verified)
              │                                             ↓
              └──────────────── Critiquer ←──────────────────┘
                    (loop until approved) → END
```

1. **Supervisor** - deterministic priority-rule router; decides what runs next.
2. **Researcher** - gathers information from a **free-tier stack**: SerpAPI (100 free
   searches/month), arXiv, and Wikipedia (both free, no key required).
3. **Writer** - drafts/revises the report from the accumulated research.
4. **Fact-Checker** - cross-checks every claim in the draft against the actual source snippets the
   Researcher gathered. Any unsupported claim sends the workflow **back to the Researcher** with a
   targeted follow-up query - a real verification loop, not just a linear pipeline.
5. **Critiquer** - reviews the fact-checked draft for quality and completeness.

**Memory:** the graph is compiled with LangGraph's `MemorySaver`. Every run is tied to a `thread_id`;
follow-up questions on the same thread (e.g. "compare it with classical computing" after asking about
quantum computing) still have the earlier research and report in context.

## Project Structure

```
├── agents.py, graph.py, prompts.py, tools.py   # the LangGraph agent core
├── app.py                                      # legacy Streamlit UI (still works, single-user)
├── backend/                                    # FastAPI product API
│   ├── main.py, database.py, models.py, schemas.py, security.py, deps.py, events.py, pdf.py
│   └── routers/ (auth.py, research.py, history.py)
├── frontend/                                   # React + TypeScript dashboard (Vite)
├── tests/
├── docker-compose.yml, backend/Dockerfile      # local Postgres + backend, one command
├── render.yaml, frontend/vercel.json           # cloud deploy manifests
└── .github/workflows/ci-cd.yml                 # CI (+ optional CD)
```

## Quickstart (local, no Docker)

### 1. Backend

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# fill in TOGETHER_API_KEY (required) and JWT_SECRET_KEY (any random string)
# SERPAPI_API_KEY is optional - arXiv + Wikipedia work without any key

uvicorn backend.main:app --reload
```

This defaults `DATABASE_URL` to a local SQLite file (`research.db`) - zero setup. The API is now at
`http://localhost:8000` (docs at `/docs`).

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env   # VITE_API_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:5173`, register an account, and start a research topic. The dashboard is a
3-panel layout: **left** = topic input (+ "continue this conversation" memory toggle), **center** =
live agent status streamed over WebSocket, **right** = the final report with clickable citations and
a PDF export button. A **History** page lists and re-opens past reports.

### 3. (Optional) Legacy single-user UI

```bash
streamlit run app.py
```

No login/history/PDF - just the agent workflow in a simple UI. Useful for quickly testing prompt or
graph changes without the full product stack.

## Quickstart with Docker (Postgres included)

```bash
cp .env.example .env   # fill in TOGETHER_API_KEY, JWT_SECRET_KEY, etc.
docker compose up --build
```

This starts Postgres + the FastAPI backend on `http://localhost:8000`, wired together automatically
(`DATABASE_URL` is overridden by `docker-compose.yml` to point at the bundled Postgres container - no
code changes needed to go from SQLite dev to Postgres). Run the frontend separately with `npm run dev`
in `frontend/` as above.

## Environment Variables

See `.env.example` (backend) and `frontend/.env.example` (frontend) for the full list. Key ones:

| Variable | Required | Notes |
|---|---|---|
| `TOGETHER_API_KEY` | Yes | LLM calls via [Together AI](https://www.together.ai/) |
| `SERPAPI_API_KEY` | No | [SerpAPI](https://serpapi.com/) free tier (100 searches/mo). Without it, Researcher still works via arXiv + Wikipedia. |
| `JWT_SECRET_KEY` | Yes | Any long random string |
| `DATABASE_URL` | No | Defaults to local SQLite; set to a Postgres URL for production |
| `CORS_ORIGINS` | No | Comma-separated frontend origins allowed to call the API |
| `VITE_API_URL` | Yes (frontend) | Where the frontend finds the backend |

## Testing

```bash
pytest tests/ -v
```

## Deployment

- **Backend → Render**: connect the repo, Render picks up `render.yaml` (a Blueprint) which builds
  `backend/Dockerfile` and provisions a free Postgres database wired via `DATABASE_URL` automatically.
  Set `TOGETHER_API_KEY` / `SERPAPI_API_KEY` in the Render dashboard (marked `sync: false` in the
  blueprint so they aren't committed to git).
- **Backend → AWS EC2** (alternative): provision an instance, install Docker, `git clone` the repo,
  copy `.env.example` to `.env` and fill it in, then `docker compose up -d --build`. Put it behind a
  reverse proxy (nginx / an ALB) for TLS.
- **Frontend → Vercel**: import the repo, set the project root to `frontend/`, set `VITE_API_URL` to
  your deployed backend URL in Vercel's environment variables. `frontend/vercel.json` handles the SPA
  rewrite for React Router.
- **CI/CD**: `.github/workflows/ci-cd.yml` runs backend tests + a frontend typecheck/build on every
  push and PR. The deploy jobs are opt-in (gated behind a `USE_CI_DEPLOY` repo variable) since Render
  already auto-deploys on push once connected - flip that on only if you want deploys driven from CI
  instead, and set the `RENDER_DEPLOY_HOOK_URL` / `VERCEL_TOKEN` / `VERCEL_ORG_ID` / `VERCEL_PROJECT_ID`
  secrets it needs.

## How the pieces fit together

- The **agent core** (`agents.py`, `graph.py`, `tools.py`, `prompts.py`) has no knowledge of FastAPI,
  auth, or the database - it's a plain LangGraph app (`graph.app`) that either entry point (`app.py`
  or `backend/routers/research.py`) imports and drives.
- The **FastAPI backend** runs the graph in a worker thread per research request (agent execution is
  blocking - real LLM/search calls), and relays each node's output live over a WebSocket
  (`/research/ws/{session_id}`) via a small thread-safe pub/sub (`backend/events.py`), so the frontend
  sees "Supervisor thinking... → Researcher searching... → Writer drafting... → Fact-Checker
  verifying... → Critiquer reviewing..." as it happens rather than only at the end.
- Conversational memory (`thread_id`) doubles as the **conversation_id** the frontend passes back on a
  follow-up request - no separate mapping table needed.

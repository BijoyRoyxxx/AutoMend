# AutoMend — Autonomous Multi-Agent Bug Hunter & Auto-PR Engine

AutoMend is an autonomous software engineering system that takes a GitHub issue, locates relevant symbols via Tree-sitter AST parsing, writes a reproduction test, generates a patch, verifies it inside an isolated Docker sandbox, and opens a GitHub Pull Request—streamed live to a Next.js dashboard via Server-Sent Events (SSE).

## Architecture

```text
+-------------------+       POST /jobs/trigger        +-----------------------+
|  Next.js UI       | ------------------------------> |  FastAPI Backend      |
|  (SSE Terminal +  | <------------------------------ |  (Webhooks + SSE)     |
|   Diff Viewer)    |       GET /jobs/{id}/stream     +-----------+-----------+
+-------------------+                                             |
                                                                  v
+-----------------------------------------------------------------------------+
|                        LangGraph Multi-Agent Loop                           |
|                                                                             |
|  +-----------+     +--------------+     +-----------+     +--------------+  |
|  |  Planner  | --> |  Reproducer  | --> |   Coder   | --> |   Verifier   |  |
|  | (AST/LLM) |     | (Write Test) |     |  (Patch)  |     |  (Pytest)    |  |
|  +-----------+     +--------------+     +-----+-----+     +------+-------+  |
|                                               ^                  |          |
|                                               +--- retry < 5 ----+          |
+------------------------------------------------------------------+----------+
                                                                   |
                                  +--------------------------------+
                                  v                                v
                     +-------------------------+      +-----------------------+
                     |  Docker Sandbox         |      |  GitHub Client        |
                     |  - network_mode="none"  |      |  - Clone & Branch     |
                     |  - 512MB RAM / swap cap |      |  - Unified Git Diff   |
                     |  - 30s timeout kill     |      |  - Push & Open PR     |
                     +-------------------------+      +-----------------------+
```

## Tech Stack

- **Agent Orchestration:** LangGraph + LiteLLM (defaults to `gemini/gemini-2.5-flash`, configurable for OpenAI or Ollama)
- **Code Indexing:** Tree-sitter (`tree-sitter-languages`)
- **Sandbox Execution:** Docker SDK (`network_mode="none"`, `512m` memory cap, `pids_limit=128`, 30s timeout)
- **Backend:** FastAPI, Uvicorn, `sse-starlette`, PyGithub, GitPython, Pydantic Settings
- **Frontend:** Next.js 14, TypeScript, Tailwind CSS, Lucide Icons
- **Infrastructure:** Docker Compose (Backend, Frontend, Redis, PostgreSQL)

## Local Setup

1. **Clone & configure environment**
   ```bash
   git clone https://github.com/BijoyRoyxxx/AutoMend.git
   cd AutoMend
   cp .env.example .env
   ```
   Fill in `GEMINI_API_KEY` (or `OPENAI_API_KEY` / `OLLAMA_API_BASE` and `LLM_MODEL`), `GITHUB_TOKEN`, and `GITHUB_WEBHOOK_SECRET` in `.env`.

2. **Run with Docker Compose**
   ```bash
   docker compose up --build
   ```
   - Frontend Dashboard: `http://localhost:3000`
   - FastAPI Backend: `http://localhost:8000` (`GET /health`)

3. **Run Backend Locally (without Docker Compose)**
   ```bash
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```

4. **Run Frontend Locally**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## Running Tests & Benchmarks

Run the sandbox unit tests:
```bash
cd backend
pytest -v
```

Evaluate on a SWE-bench Lite JSON/JSONL file:
```bash
python benchmarks/run_swebench.py --dataset path/to/swebench_lite.jsonl --limit 5
```

## Security Notes

- **Network Isolation:** All untrusted repository code and generated tests execute inside ephemeral Docker containers with `network_mode="none"` to prevent data exfiltration.
- **Resource Limits:** Containers enforce `512m` memory/swap caps, `pids_limit=128`, and a strict 30-second execution timeout with forced kill and `finally` cleanup.
- **Path Traversal Guards:** Both the AST reader and coder edit writer resolve paths against the repository root and reject any path escaping the workspace.
- **Webhook Verification:** `POST /webhook/github` validates `X-Hub-Signature-256` using HMAC-SHA256 when `GITHUB_WEBHOOK_SECRET` is set.

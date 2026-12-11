# AI Tech Consultant

One integrated system for product knowledge, customer email replies, and meeting-to-proposal workflows.

## Run

Prerequisites: Windows PowerShell, Python 3.11+, Node.js 20+, and npm.

```powershell
Copy-Item .env.example .env
npm install
npm run start:all
```

Open:

- Dashboard: http://127.0.0.1:8080
- Knowledge API: http://127.0.0.1:8001/docs
- Inbox API: http://127.0.0.1:8002
- Scope API: http://127.0.0.1:8003/docs

Task 1 uses Ollama locally by default. Install Ollama, then run `ollama pull llama3.2:3b` and `ollama pull nomic-embed-text`; start `ollama serve` before the app. Set `AI_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` to use Claude instead. Task 2 continues to use Claude for inbox drafts and requires an Anthropic API balance; it does not generate canned drafts when Claude is unavailable.

Article screenshot analysis is opt-in. To enable it locally, install a compatible Ollama vision model, set `OLLAMA_VISION_MODEL` and `VISION_ANALYSIS_ENABLED=true`. Vision-derived details are stored with uncertainty and article references; images are not sent to Claude unless Claude is selected, configured, and vision is explicitly enabled.

Task 1 chunks article sections with bounded overlap, stores content hashes and optional Ollama embeddings, combines keyword and vector similarity when embeddings are available, and reranks candidates using title/evidence matches. If a local/Claude model is unavailable or violates the citation contract, the API labels the result `generation_mode: "extractive"` and returns a verbatim retrieved passage with citations and human review indicated. Ingestion history is available at `/api/v1/ingestion/runs`; run-level errors are available at `/api/v1/ingestion/runs/{run_id}`. `SITEMAP_AUTO_INGEST=true` enables the optional in-process daily refresh; it requires one service worker and the free Render filesystem is not durable.

## Render deployment

Deploy Task 1 and Task 3 as Python web services (`pip install .`, then Uvicorn on `$PORT`), Task 2 as a Node web service (`npm ci --include=dev`, then `npx tsx task2-inbox-agent/src/server.ts`), and the dashboard as a static site published from `apps/web`. Set `TASK1_BASE_URL` on Tasks 2 and 3, `CORS_ORIGINS` on all APIs, and `TASK1_API_URL`, `TASK2_API_URL`, and `TASK3_API_URL` on the static site; use `node scripts/build_render_web.js` as its build command.

The free Render plan spins services down when idle and uses ephemeral filesystems. SQLite databases and Task 2 JSON state are therefore reset after a spin-down or redeploy. Render config keeps Task 1's Claude integration available as the production provider; set `ANTHROPIC_API_KEY` through the service's secret environment-variable settings when API access is funded. Never commit the key to the repository.

## Test

```powershell
python -m pytest
npm test
npm run build:task2
python scripts/run_evaluations.py
```

Task 2 uses strict TypeScript. Task 1 and Task 3 use Python/FastAPI. Task 2 and Task 3 call Task 1 through REST and do not access its knowledge internals.


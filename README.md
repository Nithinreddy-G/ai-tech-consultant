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

Set `ANTHROPIC_API_KEY` on Task 1 to enable Claude-assisted knowledge answers. Task 2 also requires this key to create inbox drafts; without it, draft generation returns a clear configuration error instead of a canned reply.

## Render deployment

Deploy Task 1 and Task 3 as Python web services (`pip install .`, then Uvicorn on `$PORT`), Task 2 as a Node web service (`npm ci --include=dev`, then `npx tsx task2-inbox-agent/src/server.ts`), and the dashboard as a static site published from `apps/web`. Set `TASK1_BASE_URL` on Tasks 2 and 3, `CORS_ORIGINS` on all APIs, and `TASK1_API_URL`, `TASK2_API_URL`, and `TASK3_API_URL` on the static site; use `node scripts/build_render_web.js` as its build command.

The free Render plan spins services down when idle and uses ephemeral filesystems. SQLite databases and Task 2 JSON state are therefore reset after a spin-down or redeploy. Add `ANTHROPIC_API_KEY` through the secret environment-variable settings for Task 1 and Task 2; never commit the key to the repository.

## Test

```powershell
python -m pytest
npm test
npm run build:task2
python scripts/run_evaluations.py
```

Task 2 uses strict TypeScript. Task 1 and Task 3 use Python/FastAPI. Task 2 and Task 3 call Task 1 through REST and do not access its knowledge internals.


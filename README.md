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

Set `ANTHROPIC_API_KEY` for Claude. Without a key, the system uses clearly marked local evidence and fallback behavior.

## Test

```powershell
python -m pytest
npm test
npm run build:task2
python scripts/run_evaluations.py
```

Task 2 uses strict TypeScript. Task 1 and Task 3 use Python/FastAPI. Task 2 and Task 3 call Task 1 through REST and do not access its knowledge internals.


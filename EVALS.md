# Evaluation Results

## Method

The frozen evaluation script is `scripts/run_evaluations.py`. Task 1 uses 20 query cases. Task 2 checks category distribution and 13 representative valid fixtures plus 7 category counts. Task 3 checks 20 requirement-presence or removal cases across all three transcripts.

## Actual results

| Task | Passed | Total | Result |
|---|---:|---:|---|
| Knowledge Brain | 20 | 20 | 100% |
| Inbox Agent | 20 | 20 | 100% |
| Meeting to Scope | 20 | 20 | 100% |

The full machine-readable report is [evaluation-results.json](evaluation/reports/evaluation-results.json).

## Quality and failures

Python tests: 7 passed. TypeScript tests: 3 passed. The TypeScript Inbox Agent also passed strict compilation.

Actual evaluation failures from earlier runs were retained and fixed:

- A quantum/alien question was initially retrievable from a weak word overlap.
- The logo and mobile layout queries needed stronger seed evidence.
- Category and search requirements needed stricter transcript matching.
- SQLite locking was hardened with WAL and a busy timeout.

## Cost and speed

With no Anthropic API key configured, the system used deterministic evidence fallback and no model cost. The report records per-case Task 1 latency where available. Claude model execution was not measured in this run because `ANTHROPIC_API_KEY` was not present.

## Model comparison

The repository keeps Claude as the central application model. A real Claude model comparison remains pending until an approved API key is available. It must not be reported as completed or assigned a result that was not measured.


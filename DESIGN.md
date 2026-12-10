# AI Tech Consultant Design

## Problem

Software businesses lose time finding product facts, drafting repetitive emails, and converting loose meeting discussions into reliable scopes. The system separates these jobs but shares one evidence service.

## Architecture

The Brilliant Directories sitemap feeds Task 1. Task 1 extracts articles and images, stores grounded evidence, and exposes an HTTP API. Task 2 calls that API for email drafts. Task 3 calls the same API for product feasibility. A unified dashboard demonstrates all workflows.

```text
Sitemap -> Task 1 Knowledge Brain -> REST API
                                   -> Task 2 Inbox Agent
                                   -> Task 3 Scope Builder
                                           |
                                    Human Approval
```

## Feature choices

Task 1 uses resumable ingestion, article metadata, screenshot context, hybrid-ready chunk storage, grounded answers, citations, abstention, and expert escalation. Local SQLite is used instead of PostgreSQL for a reproducible single-machine prototype; the schema is designed for an easy PostgreSQL migration.

Task 2 supports the required seven email categories, 50 synthetic fixtures, structured drafting, human review, edit/rejection/audit feedback, and a guarded 20-consecutive-unchanged-draft counter. High-risk and insufficient-evidence cases remain human-controlled.

Task 3 supports staged transcript analysis, source-linked requirements, feasibility checks through Task 1, low/likely/high estimates, proposal generation, version history, approval, and follow-up change comparison.

## Model choices

Claude is the primary application model through the Anthropic API. The default model is configurable. Local deterministic fallback is used only when no API key is configured or an API call fails. This makes the demo run without secrets while keeping Claude central in normal operation.

## Dropped features

The prototype does not implement live mailbox OAuth or real proposal delivery. These actions are auditable simulations. It uses SQLite rather than a deployed PostgreSQL/pgvector cluster, and image embedding is prepared as metadata rather than a hosted vector index.

## Failure behavior

Task 1 shows insufficient evidence instead of inventing facts. Task 2 shows a knowledge-service unavailable state and keeps approval required. Task 3 marks missing evidence as needing clarification. Idempotency keys prevent duplicate inbox action records.

## Limitations and next steps

The next release should add production PostgreSQL/pgvector, real mailbox integration, vision embeddings, production authentication, scheduled APScheduler jobs, retrieval reranking, and stronger model-evaluation datasets.


# Cloud Advisor — Spec-Driven Development (SDD) Suite

This `specs/` directory is the **complete engineering specification** for building **Cloud Advisor** (Multi-Cloud FinOps & Cost Optimization Platform across AWS, Azure, and GCP).

Any developer or AI coding agent should be able to build the entire system **from scratch** using only these specs—without prior chat history.

---

## Specification Index

| Order | Spec File | Scope |
|---|---|---|
| 01 | [01-architecture-and-data-pipeline.md](./01-architecture-and-data-pipeline.md) | Tech stack, Bronze → Silver → Gold pipeline, MongoDB collections & indexes, cloud connectors, and incremental daily sync |
| 02 | [02-synthetic-data-spec.md](./02-synthetic-data-spec.md) | Provider-shaped synthetic JSON generation (300 resources × 365 days = 109,500 daily rows), spiky curves, SKU catalog, and validation |
| 03 | [03-rule-engine-and-scoring-spec.md](./03-rule-engine-and-scoring-spec.md) | All 18 deterministic FinOps rules, type aliases, evidence formatting, non-double-counting deduplication, rank/confidence/risk |
| 04 | [04-ai-advisor-spec.md](./04-ai-advisor-spec.md) | Pluggable LLM failover chain (`Groq` → `Gemini` → `OpenRouter` → `OpenAI` → `Mock`), guardrails, CLI commands, and approval tracking |
| 05 | [05-backend-api-contract.md](./05-backend-api-contract.md) | FastAPI routers, JWT auth, request/response schemas, and query parameters |
| 06 | [06-frontend-dashboard-and-ui-spec.md](./06-frontend-dashboard-and-ui-spec.md) | Executive Dashboard, drill-down views, real `dailyTrend` charts, Option-1 Action-First AI cards, and plain-English UI rules |
| 07 | [07-verification-and-acceptance-tests.md](./07-verification-and-acceptance-tests.md) | Unit tests, MongoDB seed verification, API checks, and production build acceptance criteria |

---

## Recommended Build Order for a Fresh Agent
1. Read `01-architecture-and-data-pipeline.md` → set up FastAPI, Motor/MongoDB, collections, and indexes.
2. Read `02-synthetic-data-spec.md` → implement the synthetic data generator and provider-shaped loader.
3. Read `03-rule-engine-and-scoring-spec.md` → implement `rules.json` seeding, `RuleEvaluator`, `SavingsCalculator`, and `RuleEngine` deduplication.
4. Read `04-ai-advisor-spec.md` → implement the pluggable LLM failover chain and `RecommendationValidator`.
5. Read `05-backend-api-contract.md` → expose all `/api/*` routers and `AnalyticsService`.
6. Read `06-frontend-dashboard-and-ui-spec.md` → build the React / TanStack Router / Tailwind / Recharts UI.
7. Run all checks in `07-verification-and-acceptance-tests.md`.

---

## Global Engineering Constraints
- **Monitoring-only FinOps platform**: Approvals (`APPROVED`) and dismissals are **tracking-only** in MongoDB; the app never mutates live cloud infrastructure directly (it provides copyable CLI commands instead).
- **No fake/hardcoded production data**: Dashboard KPIs, charts (`trend`, `dailyTrend`), findings, and savings must come from MongoDB (`resources`, `daily_telemetry`, `findings`, `ai_recommendations`).
- **Simple, user-friendly English in UI**: Avoid internal jargon (`fleet`, `telemetry`, `autonomous`, `synthesis`, `runbook`, `satisfied rule criteria`) in user-facing labels.
- **Windows compatibility**: Backend `google.cloud.*` imports must be guarded lazily so `grpc._cython.cygrpc` DLL blocks under Windows Application Control do not prevent Uvicorn from starting.

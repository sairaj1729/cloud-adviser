# 05 — Backend API Contract Specification

Base prefix: `/api` (`settings.API_V1_STR`). All protected routes require `Authorization: Bearer <JWT>`.

---

## 1. Authentication (`/api/auth`)
- `POST /api/auth/register` → `{ email, password, name }` → returns `{ access_token, token_type, user }`.
- `POST /api/auth/login` → `{ email, password }` → returns `{ access_token, token_type, user }`.
- `GET /api/auth/me` → returns current user profile (`id`, `email`, `name`).

---

## 2. Cloud Accounts & Sync (`/api/accounts`)
- `GET /api/accounts` → list connected cloud accounts for current user.
- `POST /api/accounts` → create/connect AWS, Azure, or GCP account (`provider`, `display_name`, `account_identifier`, `region`, `provider_config`).
- `GET /api/accounts/{account_id}` → fetch single account details.
- `POST /api/accounts/{account_id}/verify` → run connector `verify_connection()`.
- `POST /api/accounts/{account_id}/scan` → trigger `ScanService.execute_scan` (Bronze → Silver → RuleEngine) and return `ScanSummarySchema`:
  `{ status, resources_scanned, rules_evaluated, findings_created, findings_stored, rule_matches_detected, estimated_monthly_savings }`.
- `DELETE /api/accounts/{account_id}` → remove connected account.
- `POST /api/accounts/aws/initiate` & `POST /api/accounts/aws/verify` → guided AWS AssumeRole onboarding.

---

## 3. Executive Dashboard & Analytics (`/api/dashboard`)
- `GET /api/dashboard/datasets` → list registered datasets (`retail_2900` → `Multi-Cloud Environment`, `300` resources).
- `POST /api/dashboard/datasets/switch` → `{ dataset_id }` → switch active dataset and return analytics.
- `GET /api/dashboard/analytics`
  - Query params: `refresh: bool = True`, `dataset: Optional[str]`, `start_date: Optional[str]` (`YYYY-MM-DD`), `end_date: Optional[str]` (`YYYY-MM-DD`).
  - Response payload:
    - `scenario`: `{ id, name, domain, tagline, synthetic, item_count }`
    - `providerMeta`: `{ AWS, Azure, GCP }` (`name`, `short`, `color`, `total`, `average`, `serviceCount`, `change`)
    - `services`: `{ AWS: Service[], Azure: Service[], GCP: Service[] }`
    - `trend`: `[{ month, monthKey, AWS, Azure, GCP }]` (aggregated from `daily_telemetry` by `YYYY-MM`)
    - `dailyTrend`: `[{ date, AWS, Azure, GCP }]` (aggregated from `daily_telemetry` by `YYYY-MM-DD`)
    - `unused`: unused/cleanup service items
    - `resources`: utilization records across all CPU/RAM bands
    - `recommendations`: deduplicated per-resource recommendations with `triggered_rules[]` and optional `ai_recommendation`
    - `executiveSummary`: `{ totalMonthlySpend, annualizedSpend, totalPotentialSavings, wasteRatePct, totalResources, flaggedResources, highPriorityCount, unusedCount, unusedCost, utilizationCount, aiRecommendationsCount, anomalyCount, anomalies, lastSyncedAt, providerSavings, categoryBreakdown }`
- `POST /api/dashboard/refresh` → force rule re-evaluation and return fresh analytics.
- `GET /api/dashboard/summary` → lightweight executive summary KPIs.

---

## 4. Resources, Rules & Findings
- `GET /api/resources` → list normalized resources from `db.resources`.
- `GET /api/rules` & `GET /api/rules/{rule_id}` → list/inspect active FinOps rules from `db.rules`.
- `POST /api/findings/generate` → run `RuleEngine` across user accounts.
- `GET /api/findings` & `GET /api/findings/{finding_id}` → list/inspect findings.
- `PATCH /api/findings/{finding_id}` → update finding status (`open`, `accepted`, `dismissed`).

---

## 5. AI Recommendations (`/api/ai-recommendations`)
- `POST /api/ai-recommendations/recommend` (and `/recommend/{resource_id:path}`) → generate/fetch AI recommendation for a single resource (`provider_override` optional).
- `POST /api/ai-recommendations/batch-generate` → batch generate AI recommendations (`limit`, `provider`, `dataset_id`).
- `GET /api/ai-recommendations/recommendations` → list persisted AI recommendations (`provider`, `action`, `risk_level` filters).
- `GET /api/ai-recommendations/recommendations/detail` (and `/{resource_id:path}`) → fetch single AI recommendation.
- `PATCH /api/ai-recommendations/recommendations/status` (and `/{resource_id:path}/status`) → update approval status (`PENDING`, `APPROVED`, `DISMISSED`).

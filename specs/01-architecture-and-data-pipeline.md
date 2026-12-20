# 01 — Architecture & Data Pipeline Specification

## 1. Tech Stack
- **Backend**: Python 3.11+, FastAPI, Uvicorn, Motor (async MongoDB driver), Pydantic v2, PyJWT / Passlib, Boto3 (AWS), Azure SDK, Google Cloud SDK (lazy-imported).
- **Database**: MongoDB (`cloud_advisor` database), with `AsyncMongoMockClient` fallback only when MongoDB is unreachable.
- **Frontend**: React 19, TypeScript, Vite, TanStack Router, Tailwind CSS, Recharts, Lucide Icons.

---

## 2. Medallion Data Architecture (Bronze → Silver → Gold)

```
Cloud APIs / Synthetic JSONs (aws, azure, gcp)
   │
   ▼  [Ingestion: ScanService / DatasetService]
┌───────────────────────────────────────────────────────────┐
│ BRONZE (Raw Provider-Shaped Storage)                      │
│  • raw_inventory      (user_id, provider, resource_id)    │
│  • raw_daily_costs    (user_id, provider, resource_id, dt)│
│  • raw_daily_metrics  (user_id, provider, resource_id, dt)│
└───────────────────────────────────────────────────────────┘
   │
   ▼  [Normalization: pipeline.py]
┌───────────────────────────────────────────────────────────┐
│ SILVER (Unified Multi-Cloud Schema)                       │
│  • daily_telemetry    (1 doc per resource per day)        │
│  • resources          (14-day metrics + 30-day cost rollup│
└───────────────────────────────────────────────────────────┘
   │
   ▼  [Analytics & Intelligence]
┌───────────────────────────────────────────────────────────┐
│ GOLD (Findings, AI Recommendations & Dashboard Aggs)      │
│  • findings           (evaluated from 18 rules in db.rules│
│  • ai_recommendations (LLM SKU sizing & CLI commands)     │
│  • AnalyticsService   (real dailyTrend, trend, KPIs)      │
└───────────────────────────────────────────────────────────┘
```

---

## 3. MongoDB Collections & Required Indexes

| Collection | Purpose | Required Indexes |
|---|---|---|
| `users` | Registered user accounts (`email`, `password_hash`, `name`) | `email` (unique) |
| `cloud_accounts` | Connected AWS/Azure/GCP accounts & `is_synthetic` flag | `(user_id, provider, account_identifier)` (unique) |
| `raw_inventory` | Raw provider-native inventory payload per resource | `(user_id, provider, resource_id)` (unique) |
| `raw_daily_costs` | Raw daily billing row per resource & date | `(user_id, provider, resource_id, date)` (unique), `(user_id, date)` |
| `raw_daily_metrics` | Raw daily metric row per resource & date | `(user_id, provider, resource_id, date)` (unique), `(user_id, date)` |
| `daily_telemetry` | Unified daily record (`cost`, `currency`, `cpu_percent`, `memory_percent`, `network_in_mb`, `network_out_mb`, `disk_read_ops`, `disk_write_ops`) | `(user_id, provider, resource_id, date)` (unique), `(user_id, date)`, `(user_id, provider, date)` |
| `resources` | Normalized resource summary (`configuration`, `tags`, `metrics`, `cost.monthly`, `last_synced_at`) | `(user_id, provider, resource_id)` |
| `rules` | Active FinOps rules (18 rules seeded from `rules.json`) | `rule_id` (unique) |
| `findings` | Rule engine findings per resource & rule | `(user_id, dataset_id, resource_id, rule_id)` (unique) |
| `ai_recommendations` | Cached LLM rightsizing recommendations & approval status | `(user_id, resource_id)` |
| `active_datasets` | Active dataset selection per user | `(user_id)` |

---

## 4. Normalization & Aggregation Rules (`pipeline.py`)

### 4.1 Unified `daily_telemetry` Document Schema
```json
{
  "user_id": "string",
  "cloud_account_id": "string",
  "provider": "aws | azure | gcp",
  "account_id": "string",
  "resource_id": "string",
  "resource_name": "string",
  "date": "YYYY-MM-DD",
  "cost": 0.0,
  "currency": "USD",
  "cpu_percent": 0.0,
  "memory_percent": 0.0,
  "network_in_mb": 0.0,
  "network_out_mb": 0.0,
  "disk_read_ops": 0.0,
  "disk_write_ops": 0.0,
  "synced_at": "ISODate"
}
```

### 4.2 Resource Summary Rollup (`db.resources`)
For each resource in `raw_inventory`:
1. Fetch its sorted `daily_telemetry` rows by `date` ascending.
2. **Metrics Window (`daily_docs[-14:]`, last 14 days)**:
   - `cpu_average`: arithmetic mean of `cpu_percent`
   - `cpu_p95`: 95th percentile (linear interpolation) of `cpu_percent`
   - `memory_average`: arithmetic mean of `memory_percent`
   - `memory_p95`: 95th percentile of `memory_percent`
   - `network_in_mb`, `network_out_mb`, `disk_read_ops`, `disk_write_ops`: 14-day averages
3. **Cost Window (`daily_docs[-30:]`, last 30 days)**:
   - `cost.monthly`: sum of `cost` across the last 30 days
   - `cost.currency`: `"USD"` (from latest record)

### 4.3 Resource Type Classification
- **AWS**: `SyntheticConfiguration.resource_type` (defaults to `"compute_instance"`). Supports `"compute_instance"`, `"block_storage"`, `"database"`.
- **Azure**: Derived from `type`: contains `"disks"` → `"storage_volume"`; contains `"sql"` or `"dbfor"` → `"database"`; otherwise `"compute_instance"`.
- **GCP**: `syntheticConfiguration.resource_type` (defaults to `"compute_instance"`). Supports `"compute_instance"`, `"storage_volume"`, `"database"`.

---

## 5. Cloud Connectors & Incremental Daily Sync
1. Each connector (`AWSConnector`, `AzureConnector`, `GCPConnector`) implements `fetch_raw_snapshot(start_date, end_date)` returning:
   `{ provider, synthetic, period: {start, end}, resource_inventory, daily_cost, daily_metrics }`.
2. **Synthetic Mode** (`is_synthetic=True` or `account_identifier` starting with `"synthetic"`): reads `synthetic data/updated/{provider}_synthetic.json` sliced to `[start_date, end_date]`.
3. **Incremental Daily Sync (`ScanService.execute_scan`)**:
   - On first sync (no rows in `daily_telemetry`), fetches full available history.
   - On subsequent syncs (`full_sync=False`), queries the latest `date` in `daily_telemetry` and sets `start_date = latest_date - 3 days` (3-day overlap handles 24–48h cloud billing finalization lag safely via upsert).
   - After ingestion, runs `RuleEngine.evaluate_account(...)` to update `findings`.
4. **Windows GCP SDK Guard**: Wrap `google.cloud.{bigquery, compute_v1, monitoring_v3, storage, container_v1}` imports in `try/except ImportError` so blocked `cygrpc` DLLs do not crash server startup.

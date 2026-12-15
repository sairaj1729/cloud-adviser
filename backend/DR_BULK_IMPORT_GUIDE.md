# Disaster Recovery Bulk JSON Import Guide

**Sample File:** [sample_dr_services.json](file:///d:/Dev/Cloud_v2/cloud-adviser/backend/sample_dr_services.json)  
**Endpoint:** `POST /api/dr/services/import`  
**MongoDB Collection:** `business_services` (scoped by authenticated `user_id`)

---

## Supported JSON Structure

Provide either a JSON array `[ { ... }, ... ]` or `{ "services": [ { ... }, ... ] }`.

Each service object follows the existing `BusinessServiceCreate` schema:

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | `string` | Yes | 1–120 chars; duplicates (case-insensitive) are skipped, not overwritten |
| `description` | `string` | No | Default `""` |
| `infrastructure_type` | `"cloud" \| "on_premises" \| "hybrid"` | No | Default `"cloud"` (`infra_type` alias also accepted on import) |
| `provider` | `string \| null` | No | e.g., `"AWS"`, `"Azure"`, `"GCP"`, or `null` for on-premises |
| `business_impact` | `"low" \| "medium" \| "high" \| "critical"` | No | Default `"medium"` |
| `revenue_contribution_hourly` | `number >= 0` | No | Default `0.0` |
| `dependencies` | `string[]` | No | Service names (in same file or existing DB) or existing MongoDB IDs; order-independent |
| `rto_hours` | `number > 0` | Yes | Recovery Time Objective in hours |
| `expected_restoration_hours` | `number >= 0` | Yes | Baseline expected restoration time in hours |
| `estimated_restoration_cost` | `number >= 0` | No | Default `0.0` |
| `backup_arrangement` | `string` | No | Default `""` |
| `has_backup_replica` | `boolean` | No | Default `false` |

---

## How to Import

### Option 1: Via the Dashboard UI
1. Open **Disaster Recovery → Service Registry**.
2. Click **Import JSON** beside **Register Service**.
3. Select `sample_dr_services.json` (or your own `.json` file).
4. Review the parsed service preview, then click **Confirm Import**.
5. Review the import summary (imported, skipped duplicates, failed records, and validation errors).

### Option 2: Via `curl`
```powershell
curl -X POST http://localhost:8000/api/dr/services/import -F "file=@sample_dr_services.json"
```

---

## Future Cloud Integration Compatibility

Cloud APIs (AWS, Azure, GCP, Cloudflare) can supply technical infrastructure metadata (`name`, `infrastructure_type`, `provider`, `has_backup_replica`, `backup_arrangement`), while business metadata (`business_impact`, `revenue_contribution_hourly`, `rto_hours`) and on-premises services can be supplied manually or via JSON import using this same normalized schema.

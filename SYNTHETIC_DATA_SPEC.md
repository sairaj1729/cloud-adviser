# Multi-Cloud Synthetic Data Generation Specification

This document defines the data model, generation rules, statistical distributions, and validation checks for the multi-cloud synthetic datasets in `synthetic data/updated/`:
- `aws_synthetic.json`
- `azure_synthetic.json`
- `gcp_synthetic.json`

---

## 1. Purpose & API Fidelity
Each file simulates **365 days** (`2026-01-01` to `2027-01-01`) of realistic multi-cloud compute inventory, daily billing, and daily utilization telemetry across **AWS**, **Azure**, and **GCP**, matching the response shapes of each provider's native APIs:

| Provider | Inventory API Shape | Daily Cost API Shape | Daily Metrics API Shape |
|---|---|---|---|
| **AWS** | `EC2 DescribeInstances` (`Reservations[].Instances[]`) | `Cost Explorer GetCostAndUsage` (`ResultsByTime[].Groups[]`) | `CloudWatch GetMetricData` (`data[]`) |
| **Azure** | `Azure Resource Manager Resources List` (`value[]`) | `Azure Cost Management Query` (`columns`, `rows[]`) | `Azure Monitor Metrics` (`data[]`) |
| **GCP** | `Compute Engine instances.aggregatedList` (`items["zones/..."].instances[]`) | `Cloud Billing BigQuery Export` (`rows[]`) | `Cloud Monitoring timeSeries.list` (`data[]`) |

---

## 2. Scope & Scale Parameters
| Parameter | Current Value | Configurable? |
|---|---|---|
| Providers | `aws`, `azure`, `gcp` | Yes |
| Resources per provider | `10` compute instances (`30` total) | Yes |
| Time period | `2026-01-01` to `2027-01-01` (`365` days) | Yes |
| Granularity | `1` record per resource per day (`3,650` cost + `3,650` metric rows per cloud; `10,950` total) | Yes |
| Currency | `USD` | Yes |
| Regions / Zones | AWS: `ap-south-1a` · Azure: `centralindia` · GCP: `asia-south1-a` | Yes |

---

## 3. Inventory & SKU Catalog
Each provider deploys an identical **10-instance workload mix** (`2` production web, `2` production database, `2` production API, `2` development web, `2` testing worker):

| Slot | Name Pattern | Environment | Workload | Team | AWS SKU (vCPU / RAM) | Azure SKU | GCP SKU (vCPU / RAM) |
|---|---|---|---|---|---|---|---|
| 001, 006 | `production-web-*` | `production` | `web` | `platform` | `t3.small` (2 / 2 GB) | `Standard_B2s` | `e2-small` (2 / 2 GB) |
| 002, 007 | `production-database-*` | `production` | `database` | `platform` | `m5.large` (2 / 8 GB) | `Standard_D4s_v5` | `e2-standard-4` (4 / 16 GB) |
| 003, 008 | `production-api-*` | `production` | `api` | `platform` | `t3.medium` (2 / 4 GB) | `Standard_D2s_v5` | `e2-medium` (2 / 4 GB) |
| 004, 009 | `development-web-*` | `development` | `web` | `platform` | `t3.small` (2 / 2 GB) | `Standard_B2s` | `e2-small` (2 / 2 GB) |
| 005, 010 | `testing-worker-*` | `testing` | `worker` | `platform` | `t3.small` (2 / 2 GB) | `Standard_B2s` | `e2-small` (2 / 2 GB) |

---

## 4. Daily Cost & Utilization Profiles

### 4.1 Daily Cost Distribution (`USD/day`)
Daily costs are generated around a workload/SKU baseline with **±4% daily variance**:

| Workload Profile | Target Daily Avg | Observed Daily Range | 30-Day Monthly Total | 365-Day Annual Total |
|---|---|---|---|---|
| `production / web` | `~$0.60` | `$0.576 – $0.624` | `~$18.00` | `~$219.00` |
| `production / api` | `~$1.20` | `$1.152 – $1.248` | `~$36.00` | `~$438.00` |
| `production / database` | `~$2.40` | `$2.304 – $2.496` | `~$72.00` | `~$876.00` |
| `development / web` | `~$0.27` | `$0.259 – $0.281` | `~$8.10` | `~$98.50` |
| `testing / worker` | `~$0.27` | `$0.259 – $0.281` | `~$8.10` | `~$98.50` |

### 4.2 Daily Utilization Metrics
Each daily metric record (`12:00:00Z`) includes **6 signals**:
- `cpu_percent` / `CPUUtilizationPercent` (`1.0% – 100.0%`)
- `memory_percent` / `MemoryUtilizationPercent` (`5.0% – 100.0%`)
- `network_in_mb` / `NetworkInMB`
- `network_out_mb` / `NetworkOutMB`
- `disk_read_ops` / `DiskReadOps`
- `disk_write_ops` / `DiskWriteOps`

Observed workload profiles across all 3 clouds:

| Workload Profile | Avg CPU | CPU Range | Avg Memory | Memory Range | FinOps Role |
|---|---|---|---|---|---|
| `testing / worker` | `~7.6% – 8.8%` | `1.0% – 31.6%` | `~22.0% – 23.0%` | `5.0% – 44.8%` | Low-utilization / rightsize candidate |
| `development / web` | `~10.3% – 11.0%` | `1.0% – 34.1%` | `~24.6% – 25.4%` | `5.0% – 46.2%` | Underutilized non-prod candidate |
| `production / web` | `~20.4% – 21.9%` | `1.0% – 44.2%` | `~36.0% – 36.3%` | `14.6% – 58.8%` | Moderate / rightsize candidate |
| `production / api` | `~31.2% – 31.6%` | `1.9% – 56.8%` | `~45.7% – 46.8%` | `23.8% – 70.1%` | Optimal baseline workload |
| `production / database` | `~49.5% – 50.5%` | `18.6% – 76.6%` | `~64.3% – 65.3%` | `36.5% – 87.5%` | High-utilization stateful DB |

---

## 5. Output Schema Reference

### Top-Level Wrapper (All 3 Providers)
```json
{
  "provider": "aws | azure | gcp",
  "synthetic": true,
  "period": { "start": "2026-01-01", "end": "2027-01-01" },
  "resource_inventory": { ... },
  "daily_cost": { ... },
  "daily_metrics": { ... }
}
```

### Provider-Specific Field Mapping
| Concept | AWS | Azure | GCP |
|---|---|---|---|
| Resource ID | `InstanceId` (`i-000...001`) | `id` (`/subscriptions/.../virtualMachines/...`) | `selfLink` (`projects/.../instances/...`) |
| SKU / Size | `InstanceType` | `properties.hardwareProfile.vmSize` | `machineType` |
| Tags / Labels | `Tags[{Key, Value}]` | `tags{}` | `labels{}` |
| Daily Cost Date | `TimePeriod.Start` (`YYYY-MM-DD`) | `date` (`YYYY-MM-DD`) | `usage_start_time` (`ISO-8601`) |
| Daily Cost Value | `Metrics.UnblendedCost.Amount` (string) | `cost` (float) | `cost` (float) |
| Metric Timestamp | `Timestamp` (`ISO-8601`) | `timestamp` (`ISO-8601`) | `timestamp` (`ISO-8601`) |
| CPU / Memory Keys | `CPUUtilizationPercent`, `MemoryUtilizationPercent` | `cpu_percent`, `memory_percent` | `cpu_percent`, `memory_percent` |

---

## 6. Validation & Quality Rules
Any newly generated dataset must satisfy these checks before ingestion:
1. **Referential Integrity**: Every `resource_id` in `daily_cost` and `daily_metrics` must exist in `resource_inventory`.
2. **Date Completeness**: Every resource must have all `N` contiguous daily records (`365` days for a 1-year window) with zero missing dates or duplicate `(resource_id, date)` pairs.
3. **Bounds**: `0.0 <= cpu <= 100.0`, `0.0 <= memory <= 100.0`, `cost >= 0.0`, and network/disk counters `>= 0.0`.
4. **Pipeline Compatibility**: Data must pass through the Bronze (`raw_inventory`, `raw_daily_costs`, `raw_daily_metrics`) → Silver (`daily_telemetry` + 14-day/30-day `resources` rollup) pipeline cleanly.

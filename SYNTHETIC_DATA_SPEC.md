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
| Resources per provider | `100` (`60` compute, `20` storage, `20` database; `300` total) | Yes |
| Time period | `2026-01-01` to `2027-01-01` (`365` days) | Yes |
| Granularity | `1` record per resource per day (`36,500` cost + `36,500` metric rows per cloud; `109,500` total) | Yes |
| Currency | `USD` | Yes |
| Regions / Zones | AWS: `ap-south-1a` · Azure: `centralindia` · GCP: `asia-south1-a` | Yes |
| Generator Script | [generate_updated_synthetic.py](file:///d:/Internship/Cloud/backend/scripts/generate_updated_synthetic.py) (`seed = 42`) | Yes |

---

## 3. Inventory & SKU Catalog (100 Resources per Cloud)
Each provider deploys an identical **100-resource mix** covering all **18 FinOps rules** in `backend/rules.json`:

| Resource Type | Count / Cloud | Band / Profile | AWS SKU | Azure SKU | GCP SKU |
|---|---|---|---|---|---|
| `compute_instance` | `10` | Idle (`1.5% – 4.2%` base CPU) | `t3.small` | `Standard_B2s` | `e2-small` |
| `compute_instance` | `20` | Underutilized (`8% – 21%` base CPU) | `t3.small` | `Standard_B2s` | `e2-small` |
| `compute_instance` | `20` | Optimal (`35% – 62%` base CPU) | `t3.medium` | `Standard_D2s_v5` | `e2-medium` |
| `compute_instance` | `10` | High-load (`72% – 88%` base CPU) | `m5.large` | `Standard_D4s_v5` | `e2-standard-4` |
| `storage` (`block_storage` / `storage_volume`) | `8` | Unattached snapshot (`volume_type: snapshot`) | `ebs-snapshot` | `Standard_LRS` | `pd-standard` |
| `storage` (`block_storage` / `storage_volume`) | `12` | Active volume (`gp3` / `Premium_LRS` / `pd-ssd`) | `gp3` | `Premium_LRS` | `pd-ssd` |
| `database` | `10` | Underutilized DB (`10% – 29%` base CPU) | `db.t3.medium` | `GP_Gen5_2` | `db-n1-standard-2` |
| `database` | `10` | Optimal / Active DB (`44% – 74%` base CPU) | `db.r5.large` | `GP_Gen5_4` | `db-n1-standard-4` |

---

## 4. Daily Cost & Spiky Utilization Profiles

### 4.1 Daily Cost Distribution (`USD/day`)
Daily costs use a workload/SKU baseline with 90-day seasonality (`±8%`), daily jitter (`0.92x–1.08x`), and **cost spikes (`1.35x–2.10x`)** on spike days (storage volumes stay steady at `±4%`):

| Profile | Base Daily Cost | Approximate Monthly Cost |
|---|---|---|
| Compute — Idle (`testing / worker`) | `~$0.24 – $0.35` | `~$7 – $11/mo` |
| Compute — Underutilized (`development / web`) | `~$0.55 – $0.81` | `~$17 – $25/mo` |
| Compute — Optimal (`production / api`) | `~$1.15 – $1.69` | `~$35 – $51/mo` |
| Compute — High-load (`production / web`) | `~$2.04 – $3.00` | `~$61 – $90/mo` |
| Storage — Snapshot / Active Volume | `~$0.15 – $1.40` | `~$4.50 – $42/mo` |
| Database — Underutilized / Active (`>$100/mo`) | `~$3.60 – $7.50` | `~$108 – $225/mo` |

### 4.2 Daily Utilization Metrics & Spiky Behavior
Each daily metric record (`12:00:00Z`) includes **6 signals**:
- `cpu_percent` / `CPUUtilizationPercent` (`0.0% – 97.5%`)
- `memory_percent` / `MemoryUtilizationPercent` (`0.0% – 96.0%`)
- `network_in_mb` / `NetworkInMB`
- `network_out_mb` / `NetworkOutMB`
- `disk_read_ops` / `DiskReadOps`
- `disk_write_ops` / `DiskWriteOps`

**Spiky & Seasonal Modeling**:
- **Weekday vs Weekend**: `0.72x` on weekends, `1.06x` on weekdays (for compute & databases).
- **Seasonal Drift**: `±8%` sinusoidal 90-day wave across the year.
- **Traffic & Cost Spikes**: `10–16` random spike days per resource per year with `1.65x–2.75x` CPU/network/disk bursts (plus a recent spike in the last 14 days on `~15%` of resources for anomaly detection). Idle VMs are clamped to `0.8% – 4.8%` so they still trigger idle rules reliably.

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

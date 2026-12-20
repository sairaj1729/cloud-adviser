# 02 — Synthetic Data Specification

## 1. Purpose & Provider API Fidelity
The synthetic dataset simulates **365 days** (`2026-01-01` to `2027-01-01`) of multi-cloud inventory, daily billing, and daily utilization across **AWS**, **Azure**, and **GCP**, matching native API shapes:

| Provider | Output File | Inventory Shape | Daily Cost Shape | Daily Metrics Shape |
|---|---|---|---|---|
| **AWS** | `synthetic data/updated/aws_synthetic.json` | `EC2 DescribeInstances` (`Reservations[].Instances[]`) | `Cost Explorer GetCostAndUsage` (`ResultsByTime[].Groups[]`) | `CloudWatch GetMetricData` (`data[]`) |
| **Azure** | `synthetic data/updated/azure_synthetic.json` | `ARM Resources List` (`value[]`) | `Azure Cost Management Query` (`columns`, `rows[]`) | `Azure Monitor Metrics` (`data[]`) |
| **GCP** | `synthetic data/updated/gcp_synthetic.json` | `Compute Engine instances.aggregatedList` (`items["zones/..."].instances[]`) | `Cloud Billing BigQuery Export` (`rows[]`) | `Cloud Monitoring timeSeries.list` (`data[]`) |

---

## 2. Scale & Configuration Parameters
- **Resources per cloud**: `100` (`300` total across AWS, Azure, GCP)
- **Days per resource**: `365` (`36,500` cost + `36,500` metric rows per cloud; `109,500` total)
- **Currency**: `USD`
- **Regions / Zones**: AWS `ap-south-1a` · Azure `centralindia` · GCP `asia-south1-a`
- **Generator Script**: `backend/scripts/generate_updated_synthetic.py` (`seed = 42`)

---

## 3. Workload & SKU Mix (100 Resources per Cloud)

| Resource Type | Count / Cloud | Profile / Band | AWS SKU | Azure SKU | GCP SKU |
|---|---|---|---|---|---|
| `compute_instance` | `10` | Idle (`1.5% – 4.2%` base CPU) | `t3.small` | `Standard_B2s` | `e2-small` |
| `compute_instance` | `20` | Underutilized (`8% – 21%` base CPU) | `t3.small` | `Standard_B2s` | `e2-small` |
| `compute_instance` | `20` | Optimal (`35% – 62%` base CPU) | `t3.medium` | `Standard_D2s_v5` | `e2-medium` |
| `compute_instance` | `10` | High-load (`72% – 88%` base CPU) | `m5.large` | `Standard_D4s_v5` | `e2-standard-4` |
| `storage` | `8` | Unattached snapshot (`volume_type: snapshot`) | `ebs-snapshot` | `Standard_LRS` | `pd-standard` |
| `storage` | `12` | Active volume (`gp3` / `Premium_LRS` / `pd-ssd`) | `gp3` | `Premium_LRS` | `pd-ssd` |
| `database` | `10` | Underutilized DB (`10% – 29%` base CPU) | `db.t3.medium` | `GP_Gen5_2` | `db-n1-standard-2` |
| `database` | `10` | Optimal DB (`44% – 74%` base CPU) | `db.r5.large` | `GP_Gen5_4` | `db-n1-standard-4` |

---

## 4. Spiky Time-Series & Cost Modeling
Each day (`12:00:00Z`) includes `cpu`, `memory`, `network_in_mb`, `network_out_mb`, `disk_read_ops`, `disk_write_ops`, and `cost`:
- **Seasonality**: `±8%` 90-day sinusoidal wave (`1 + 0.08 * sin(2π * day / 90)`).
- **Weekday vs Weekend**: `0.72x` on weekends, `1.06x` on weekdays (compute & databases).
- **Spikes**: `10–16` random spike days per resource per year (`1.65x–2.75x` metric burst, `1.35x–2.10x` cost burst), plus a recent spike in the last 14 days on `~15%` of resources.
- **Idle Guardrail**: Idle compute instances are clamped to `0.8% – 4.8%` CPU so idle rules trigger consistently.
- **Database Cost Floor**: Databases use `$3.60 – $7.50/day` (`~$108 – $225/mo`) so `AZURE-SQL-002` (`>$50`) and `GCP-SQL-002` (`>$100`) trigger reliably.

---

## 5. Validation Rules
1. Every `resource_id` in `daily_cost` and `daily_metrics` must exist in `resource_inventory`.
2. Every resource must have all `365` contiguous dates with zero gaps or duplicates.
3. Bounds: `0.0 <= cpu, memory <= 100.0`, `cost >= 0.0`, network/disk counters `>= 0.0`.
4. All 18 rules in `backend/rules.json` must trigger on the generated dataset.

# 03 — Rule Engine & Scoring Specification

## 1. Overview
The Rule Engine evaluates normalized resources in `db.resources` against **18 active rules** stored in `db.rules` (seeded from `backend/rules.json`) and writes findings into `db.findings`.

---

## 2. All 18 Rules

### AWS (6 Rules)
| Rule ID | Name | Resource Type | Condition | Savings % | Severity |
|---|---|---|---|---|---|
| `AWS-EC2-001` | Underutilized EC2 Instance | `compute_instance` | `0 < metrics.cpu_average < 25.0` | `45%` | `medium` |
| `AWS-EC2-002` | Idle EC2 Instance | `compute_instance` | `0 < metrics.cpu_average < 5.0` | `100%` | `high` |
| `AWS-EBS-001` | Unattached EBS Volume | `block_storage` | `configuration.volume_type == "snapshot"` | `100%` | `high` |
| `AWS-EBS-002` | Low-I/O EBS Volume | `block_storage` | `cost.monthly > 1.0` | `30%` | `low` |
| `AWS-RDS-001` | Underutilized RDS Database | `database` | `0 < metrics.cpu_average < 35.0` | `40%` | `medium` |
| `AWS-RDS-002` | High-Cost RDS Database | `database` | `cost.monthly > 0.0 AND cost.currency == "USD"` | `25%` | `medium` |

### Azure (6 Rules)
| Rule ID | Name | Resource Type | Condition | Savings % | Severity |
|---|---|---|---|---|---|
| `AZURE-VM-001` | Underutilized Azure Virtual Machine | `compute_instance` | `0 < metrics.cpu_average < 25.0` | `45%` | `medium` |
| `AZURE-VM-002` | Idle Azure Virtual Machine | `compute_instance` | `0 < metrics.cpu_average < 5.0` | `100%` | `high` |
| `AZURE-DISK-001` | Unattached Azure Managed Disk | `storage_volume` | `cost.monthly > 0.0` | `100%` | `medium` |
| `AZURE-DISK-002` | Low-I/O Azure Managed Disk | `storage_volume` | `cost.monthly > 2.0` | `30%` | `low` |
| `AZURE-SQL-001` | Underutilized Azure SQL Database | `database` | `0 < metrics.cpu_average < 35.0` | `40%` | `medium` |
| `AZURE-SQL-002` | High-Cost Azure SQL Database | `database` | `cost.monthly > 50.0 AND cost.currency == "USD"` | `25%` | `medium` |

### GCP (6 Rules)
| Rule ID | Name | Resource Type | Condition | Savings % | Severity |
|---|---|---|---|---|---|
| `GCP-VM-001` | Underutilized Compute Engine VM | `compute_instance` | `0 < metrics.cpu_average < 25.0` | `45%` | `medium` |
| `GCP-VM-002` | Idle Compute Engine VM | `compute_instance` | `0 < metrics.cpu_average < 10.0` | `100%` | `high` |
| `GCP-DISK-001` | Unattached Persistent Disk | `storage_volume` | `cost.monthly > 0.0` | `100%` | `medium` |
| `GCP-DISK-002` | Low-I/O Persistent Disk | `storage_volume` | `cost.monthly > 2.0` | `30%` | `low` |
| `GCP-SQL-001` | Underutilized Cloud SQL Instance | `database` | `0 < metrics.cpu_average < 35.0` | `40%` | `medium` |
| `GCP-SQL-002` | High-Cost Cloud SQL Instance | `database` | `cost.monthly > 100.0 AND cost.currency == "USD"` | `25%` | `medium` |

---

## 3. Resource Type Aliases
`RuleEngine.evaluate_account` matches rule `resource_type` against normalized resources using alias sets:
- Compute: `{"virtual_machine", "compute_instance", "kubernetes_cluster"}`
- Database: `{"database_instance", "database", "cloud_sql_instance"}`
- Storage: `{"storage_volume", "block_storage", "object_storage", "persistent_disk", "storage_bucket"}`

---

## 4. Non-Double-Counting Consolidation
A single resource can match multiple rules (e.g., an idle EC2 matches both `AWS-EC2-001` at 45% and `AWS-EC2-002` at 100%; a staging DB matches `AWS-RDS-001` at 40% and `AWS-RDS-002` at 25%).
In `AnalyticsService`:
- Findings are grouped by `resource_id`.
- The **highest monthly savings** finding becomes the headline recommendation for that resource.
- All matched rules are preserved in `triggered_rules[]` ("Related Insights") so total portfolio savings are **never double-counted**.

---

## 5. Confidence, Priority, and User-Friendly Evidence
- **Priority**: `"High"` if rule `severity == "high"`, else `"Medium"`.
- **Confidence**: `94` for `"High"` priority, `86` for `"Medium"` priority.
- **Evidence Formatting**: Never expose internal phrases like `"satisfied rule criteria"` in the UI. Format as clear human-readable metrics (`Avg CPU: X% (benchmark: < Y%) · Peak CPU (p95): Z% · RAM Avg: A% · Lookback window: 14 days`).

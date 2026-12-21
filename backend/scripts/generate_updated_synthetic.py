"""
Generate 100 resources per cloud (AWS, Azure, GCP) with 365 days of spiky daily cost & metrics
covering all 18 FinOps rules (compute_instance, block_storage/storage_volume, database).
Writes directly to synthetic data/updated/{aws,azure,gcp}_synthetic.json.
"""

import argparse
import json
import math
import os
import random
from datetime import date, timedelta
from typing import Any, Dict, List, Tuple

OUT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "synthetic data", "updated")
)

START_DATE = date(2026, 1, 1)
DAYS = 365
END_DATE = date(2027, 1, 1)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _build_resource_specs(rng: random.Random) -> List[Dict[str, Any]]:
    """Build 100 diverse resource specs per cloud covering all 18 rules."""
    specs: List[Dict[str, Any]] = []

    # 1. 60 Compute Instances (10 idle, 20 underutilized, 20 optimal, 10 high-load)
    compute_bands = (
        [("idle", 1.5, 4.2, 8.0, 22.0, 0.28, "testing", "worker")] * 10
        + [("underutilized", 8.0, 21.0, 18.0, 38.0, 0.65, "development", "web")] * 20
        + [("optimal", 35.0, 62.0, 40.0, 68.0, 1.35, "production", "api")] * 20
        + [("high_load", 72.0, 88.0, 65.0, 85.0, 2.40, "production", "web")] * 10
    )
    for idx, (band, c_lo, c_hi, m_lo, m_hi, cost_base, env, wl) in enumerate(compute_bands, start=1):
        specs.append({
            "idx": idx,
            "resource_type": "compute_instance",
            "band": band,
            "name": f"{env}-{wl}-{idx:03d}",
            "env": env,
            "wl": wl,
            "cpu_base": rng.uniform(c_lo, c_hi),
            "mem_base": rng.uniform(m_lo, m_hi),
            "cost_base": cost_base * rng.uniform(0.85, 1.25),
            "volume_type": None,
        })

    # 2. 20 Storage Volumes (8 snapshots + 12 active volumes)
    for j in range(1, 21):
        idx = 60 + j
        is_snap = j <= 8
        specs.append({
            "idx": idx,
            "resource_type": "storage",
            "band": "snapshot" if is_snap else "active_volume",
            "name": f"{'unattached-snap' if is_snap else 'prod-vol'}-{j:03d}",
            "env": "development" if is_snap else "production",
            "wl": "storage",
            "cpu_base": 0.0,
            "mem_base": 0.0,
            "cost_base": rng.uniform(0.18, 0.95) if is_snap else rng.uniform(0.15, 1.40),
            "volume_type": "snapshot" if is_snap else "gp3",
            "size_gb": rng.choice([100, 250, 500, 1000]),
        })

    # 3. 20 Databases (10 underutilized <35% CPU, 10 active 45-75% CPU; all >$100/mo for SQL-002 rules)
    for k in range(1, 21):
        idx = 80 + k
        is_under = k <= 10
        specs.append({
            "idx": idx,
            "resource_type": "database",
            "band": "underutilized_db" if is_under else "optimal_db",
            "name": f"{'staging-db' if is_under else 'prod-db'}-{k:03d}",
            "env": "staging" if is_under else "production",
            "wl": "database",
            "cpu_base": rng.uniform(10.0, 29.0) if is_under else rng.uniform(44.0, 74.0),
            "mem_base": rng.uniform(28.0, 52.0) if is_under else rng.uniform(55.0, 82.0),
            "cost_base": rng.uniform(3.60, 7.50),  # ~$108-$225/mo
            "volume_type": None,
        })

    return specs


def _generate_daily_series(
    rng: random.Random, spec: Dict[str, Any]
) -> Tuple[List[float], List[Dict[str, float]]]:
    """Generate 365 daily cost and metric values with spiky bursts and seasonality."""
    costs: List[float] = []
    metrics: List[Dict[str, float]] = []

    rtype = spec["resource_type"]
    band = spec["band"]
    cpu_base = spec["cpu_base"]
    mem_base = spec["mem_base"]
    cost_base = spec["cost_base"]

    # Pick 10-16 random spike days per resource across the year
    spike_days = set(rng.sample(range(DAYS), k=rng.randint(10, 16)))
    # Inject a recent spike in the last 14 days on ~15% of resources for anomaly variety
    if rng.random() < 0.15:
        spike_days.add(DAYS - rng.randint(2, 10))

    for d_idx in range(DAYS):
        cur_date = START_DATE + timedelta(days=d_idx)
        is_weekend = cur_date.weekday() >= 5
        seasonal = 1.0 + 0.08 * math.sin(2 * math.pi * d_idx / 90.0)
        weekday_mult = 0.72 if (is_weekend and rtype != "storage") else 1.06

        is_spike = d_idx in spike_days
        spike_mult = rng.uniform(1.65, 2.75) if is_spike else 1.0

        # Cost with spiky bursts on compute/db, steady on storage
        if rtype == "storage":
            daily_cost = round(cost_base * rng.uniform(0.96, 1.04), 4)
        else:
            cost_spike = rng.uniform(1.35, 2.10) if is_spike else 1.0
            daily_cost = round(cost_base * seasonal * rng.uniform(0.92, 1.08) * cost_spike, 4)

        costs.append(daily_cost)

        if rtype == "storage":
            metrics.append({
                "cpu": 0.0,
                "mem": 0.0,
                "net_in": 0.0,
                "net_out": 0.0,
                "disk_r": 0.0 if band == "snapshot" else round(rng.uniform(40.0, 260.0) * spike_mult, 2),
                "disk_w": 0.0 if band == "snapshot" else round(rng.uniform(20.0, 140.0) * spike_mult, 2),
            })
        else:
            raw_cpu = cpu_base * seasonal * weekday_mult * rng.uniform(0.75, 1.25) * spike_mult
            # Keep idle instances under 5% average even with spikes
            if band == "idle":
                raw_cpu = _clamp(raw_cpu, 0.8, 4.8)
            else:
                raw_cpu = _clamp(raw_cpu, 1.0, 97.5)

            raw_mem = _clamp(
                mem_base * seasonal * rng.uniform(0.85, 1.15) * (1.2 if is_spike else 1.0),
                5.0,
                96.0,
            )
            net_scale = max(1.0, raw_cpu / 15.0)
            metrics.append({
                "cpu": round(raw_cpu, 2),
                "mem": round(raw_mem, 2),
                "net_in": round(rng.uniform(120.0, 850.0) * net_scale * spike_mult, 2),
                "net_out": round(rng.uniform(100.0, 780.0) * net_scale * spike_mult, 2),
                "disk_r": round(rng.uniform(15.0, 180.0) * net_scale * spike_mult, 2),
                "disk_w": round(rng.uniform(5.0, 95.0) * net_scale * spike_mult, 2),
            })

    return costs, metrics


def generate_aws(rng: random.Random) -> Dict[str, Any]:
    specs = _build_resource_specs(rng)
    instances = []
    daily_costs_by_day: List[Dict[str, Any]] = [
        {
            "TimePeriod": {
                "Start": (START_DATE + timedelta(days=i)).isoformat(),
                "End": (START_DATE + timedelta(days=i + 1)).isoformat(),
            },
            "Groups": [],
        }
        for i in range(DAYS)
    ]
    daily_metrics = []

    for s in specs:
        idx = s["idx"]
        rtype = s["resource_type"]
        if rtype == "compute_instance":
            rid = f"i-{idx:017x}"
            sku = "t3.small" if s["band"] in ("idle", "underutilized") else "t3.medium" if s["wl"] == "api" else "m5.large"
            vcpus, mem_gb = (2, 2) if sku == "t3.small" else (2, 4) if sku == "t3.medium" else (2, 8)
            synth_cfg = {"resource_type": "compute_instance", "instance_type": sku, "vcpus": vcpus, "memory_gb": mem_gb}
        elif rtype == "storage":
            rid = f"vol-{idx:017x}"
            sku = "ebs-snapshot" if s["volume_type"] == "snapshot" else "gp3"
            synth_cfg = {
                "resource_type": "block_storage",
                "volume_type": s["volume_type"],
                "size_gb": s["size_gb"],
            }
        else:
            rid = f"db-{idx:017x}"
            sku = "db.t3.medium" if s["band"] == "underutilized_db" else "db.r5.large"
            synth_cfg = {"resource_type": "database", "instance_type": sku, "engine": "postgres"}

        instances.append({
            "InstanceId": rid,
            "InstanceType": sku,
            "State": {"Name": "running"},
            "Placement": {"AvailabilityZone": "ap-south-1a"},
            "Tags": [
                {"Key": "environment", "Value": s["env"]},
                {"Key": "workload", "Value": s["wl"]},
                {"Key": "team", "Value": "platform"},
                {"Key": "Name", "Value": s["name"]},
            ],
            "SyntheticConfiguration": synth_cfg,
        })

        costs, mets = _generate_daily_series(rng, s)
        for d_idx in range(DAYS):
            dt_str = (START_DATE + timedelta(days=d_idx)).isoformat()
            daily_costs_by_day[d_idx]["Groups"].append({
                "Keys": [rid],
                "Metrics": {"UnblendedCost": {"Amount": f"{costs[d_idx]:.4f}", "Unit": "USD"}},
            })
            m = mets[d_idx]
            daily_metrics.append({
                "ResourceId": rid,
                "Timestamp": f"{dt_str}T12:00:00Z",
                "CPUUtilizationPercent": m["cpu"],
                "MemoryUtilizationPercent": m["mem"],
                "NetworkInMB": m["net_in"],
                "NetworkOutMB": m["net_out"],
                "DiskReadOps": m["disk_r"],
                "DiskWriteOps": m["disk_w"],
            })

    return {
        "provider": "aws",
        "synthetic": True,
        "period": {"start": START_DATE.isoformat(), "end": END_DATE.isoformat()},
        "resource_inventory": {
            "api": "EC2 DescribeInstances (shape-inspired)",
            "response": {"Reservations": [{"Instances": instances}]},
        },
        "daily_cost": {
            "api": "Cost Explorer GetCostAndUsage (resource-level example shape)",
            "note": "Synthetic resource-level daily cost with spiky traffic bursts.",
            "response": {"ResultsByTime": daily_costs_by_day},
        },
        "daily_metrics": {
            "api": "CloudWatch GetMetricData (simplified synthetic representation)",
            "note": "Daily average CPU, memory, network, and disk metrics with spikes.",
            "data": daily_metrics,
        },
    }


def generate_azure(rng: random.Random) -> Dict[str, Any]:
    specs = _build_resource_specs(rng)
    values = []
    daily_cost_rows = []
    daily_metrics = []

    for s in specs:
        rtype = s["resource_type"]
        if rtype == "compute_instance":
            az_type = "Microsoft.Compute/virtualMachines"
            sku = "Standard_B2s" if s["band"] in ("idle", "underutilized") else "Standard_D2s_v5" if s["wl"] == "api" else "Standard_D4s_v5"
        elif rtype == "storage":
            az_type = "Microsoft.Compute/disks"
            sku = "Standard_LRS" if s["volume_type"] == "snapshot" else "Premium_LRS"
        else:
            az_type = "Microsoft.Sql/servers/databases"
            sku = "GP_Gen5_2" if s["band"] == "underutilized_db" else "GP_Gen5_4"

        rid = f"/subscriptions/synthetic-sub/resourceGroups/{s['env']}-rg/providers/{az_type}/{s['name']}"
        values.append({
            "id": rid,
            "name": s["name"],
            "type": az_type,
            "location": "centralindia",
            "tags": {"environment": s["env"], "workload": s["wl"], "team": "platform"},
            "properties": {
                "hardwareProfile": {"vmSize": sku},
                "provisioningState": "Succeeded",
                "powerState": "VM running",
            },
        })

        costs, mets = _generate_daily_series(rng, s)
        for d_idx in range(DAYS):
            dt_str = (START_DATE + timedelta(days=d_idx)).isoformat()
            daily_cost_rows.append({
                "date": dt_str,
                "resourceId": rid,
                "resourceName": s["name"],
                "cost": costs[d_idx],
                "currency": "USD",
            })
            m = mets[d_idx]
            daily_metrics.append({
                "resourceId": rid,
                "timestamp": f"{dt_str}T12:00:00Z",
                "cpu_percent": m["cpu"],
                "memory_percent": m["mem"],
                "network_in_mb": m["net_in"],
                "network_out_mb": m["net_out"],
                "disk_read_ops": m["disk_r"],
                "disk_write_ops": m["disk_w"],
            })

    return {
        "provider": "azure",
        "synthetic": True,
        "period": {"start": START_DATE.isoformat(), "end": END_DATE.isoformat()},
        "resource_inventory": {
            "api": "Azure Resource Manager Resources List (shape-inspired)",
            "response": {"value": values},
        },
        "daily_cost": {
            "api": "Azure Cost Management Query (simplified row representation)",
            "columns": ["date", "resourceId", "resourceName", "cost", "currency"],
            "rows": daily_cost_rows,
        },
        "daily_metrics": {
            "api": "Azure Monitor Metrics (simplified synthetic representation)",
            "data": daily_metrics,
        },
    }


def generate_gcp(rng: random.Random) -> Dict[str, Any]:
    specs = _build_resource_specs(rng)
    instances = []
    daily_cost_rows = []
    daily_metrics = []

    for s in specs:
        rtype = s["resource_type"]
        if rtype == "compute_instance":
            sku = "e2-small" if s["band"] in ("idle", "underutilized") else "e2-medium" if s["wl"] == "api" else "e2-standard-4"
            vcpus, mem_gb = (2, 2) if sku == "e2-small" else (2, 4) if sku == "e2-medium" else (4, 16)
            norm_rtype = "compute_instance"
            svc_desc = "Compute Engine"
        elif rtype == "storage":
            sku = "pd-standard" if s["volume_type"] == "snapshot" else "pd-ssd"
            vcpus, mem_gb = 0, 0
            norm_rtype = "storage_volume"
            svc_desc = "Persistent Disk"
        else:
            sku = "db-n1-standard-2" if s["band"] == "underutilized_db" else "db-n1-standard-4"
            vcpus, mem_gb = (2, 8) if "2" in sku else (4, 15)
            norm_rtype = "database"
            svc_desc = "Cloud SQL"

        self_link = f"projects/synthetic-project/zones/asia-south1-a/instances/{s['name']}"
        instances.append({
            "id": str(rng.randint(10**17, 9 * 10**18)),
            "name": s["name"],
            "machineType": f"zones/asia-south1-a/machineTypes/{sku}",
            "status": "RUNNING",
            "zone": "asia-south1-a",
            "labels": {"environment": s["env"], "workload": s["wl"], "team": "platform"},
            "selfLink": self_link,
            "syntheticConfiguration": {
                "resource_type": norm_rtype,
                "machine_type": sku,
                "vcpus": vcpus,
                "memory_gb": mem_gb,
            },
        })

        costs, mets = _generate_daily_series(rng, s)
        for d_idx in range(DAYS):
            dt_str = (START_DATE + timedelta(days=d_idx)).isoformat()
            next_dt_str = (START_DATE + timedelta(days=d_idx + 1)).isoformat()
            daily_cost_rows.append({
                "usage_start_time": f"{dt_str}T12:00:00Z",
                "usage_end_time": f"{next_dt_str}T12:00:00Z",
                "project_id": "synthetic-project",
                "service_description": svc_desc,
                "resource_name": self_link,
                "cost": costs[d_idx],
                "currency": "USD",
            })
            m = mets[d_idx]
            daily_metrics.append({
                "resource_id": self_link,
                "timestamp": f"{dt_str}T12:00:00Z",
                "cpu_percent": m["cpu"],
                "memory_percent": m["mem"],
                "network_in_mb": m["net_in"],
                "network_out_mb": m["net_out"],
                "disk_read_ops": m["disk_r"],
                "disk_write_ops": m["disk_w"],
            })

    return {
        "provider": "gcp",
        "synthetic": True,
        "period": {"start": START_DATE.isoformat(), "end": END_DATE.isoformat()},
        "resource_inventory": {
            "api": "Compute Engine instances.aggregatedList (shape-inspired)",
            "response": {"items": {"zones/asia-south1-a": {"instances": instances}}},
        },
        "daily_cost": {
            "source": "Cloud Billing BigQuery Export (simplified synthetic representation)",
            "rows": daily_cost_rows,
        },
        "daily_metrics": {
            "api": "Cloud Monitoring timeSeries.list (simplified synthetic representation)",
            "data": daily_metrics,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Generate multi-cloud synthetic/testing JSON datasets.")
    parser.add_argument("--out-dir", default=OUT_DIR, help="Output directory")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--suffix", default="synthetic", help="Filename suffix (e.g. synthetic -> aws_synthetic.json)")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    rng = random.Random(args.seed)

    for prov, fn in [
        ("aws", generate_aws),
        ("azure", generate_azure),
        ("gcp", generate_gcp),
    ]:
        fname = f"{prov}_{args.suffix}.json"
        data = fn(rng)
        out_path = os.path.join(args.out_dir, fname)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()

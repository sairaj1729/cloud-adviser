import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from pymongo import UpdateOne
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.normalization.resource import ResourceNormalizer
from app.normalization.metrics import MetricsNormalizer
from app.normalization.cost import CostNormalizer


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(float(sorted_vals[int(k)]), 2)
    return round(float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)), 2)


def extract_raw_inventory(provider: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract per-resource raw + mapped inventory records from provider-shaped payloads."""
    prov = provider.lower()
    inv = payload.get("resource_inventory", {})
    resp = inv.get("response", {})
    items: List[Dict[str, Any]] = []

    if isinstance(inv.get("items"), list):
        for resource in inv["items"]:
            res_id = resource.get("resource_id")
            if not res_id:
                continue
            native = resource.get("native_api_resource") or {}
            config = dict(resource.get("configuration") or {})
            if "vcpu" in config:
                config.setdefault("vcpus", config["vcpu"])
            if resource.get("sku"):
                config.setdefault("sku", resource["sku"])
            resource_type = resource.get("resource_type", "compute_instance")
            if str(resource_type).lower() == "storage":
                resource_type = "storage_volume"
                if "state" not in config:
                    native_props = native.get("properties") or {}
                    aws_state = native.get("State")
                    if isinstance(aws_state, dict):
                        aws_state = aws_state.get("Name")
                    native_state = (
                        aws_state
                        or native_props.get("diskState")
                        or native.get("status")
                    )
                    config["state"] = (
                        "in-use" if config.get("attached") else "available"
                    ) if config.get("attached") is not None else native_state
            items.append({
                "resource_id": res_id,
                "name": resource.get("resource_name", res_id),
                "resource_type": resource_type,
                "region": resource.get("region", ""),
                "tags": resource.get("tags", {}) or {},
                "configuration": config,
                "raw_payload": resource,
            })

    elif prov == "aws":
        for resv in resp.get("Reservations", []):
            for inst in resv.get("Instances", []):
                res_id = inst.get("InstanceId")
                if not res_id:
                    continue
                tags = {
                    t["Key"]: t["Value"]
                    for t in inst.get("Tags", [])
                    if isinstance(t, dict) and t.get("Key") is not None
                }
                az = inst.get("Placement", {}).get("AvailabilityZone", "us-east-1a")
                region = az[:-1] if len(az) > 1 and az[-1].isalpha() else az
                synth_cfg = inst.get("SyntheticConfiguration", {})
                rtype = synth_cfg.get("resource_type", "compute_instance")
                cfg = {
                    "instance_type": inst.get("InstanceType") or synth_cfg.get("instance_type", "unknown"),
                    "vcpus": synth_cfg.get("vcpus", 0),
                    "memory_gb": synth_cfg.get("memory_gb", 0),
                    "state": inst.get("State", {}).get("Name", "running"),
                    "availability_zone": az,
                }
                if synth_cfg.get("volume_type"):
                    cfg["volume_type"] = synth_cfg["volume_type"]
                if synth_cfg.get("size_gb"):
                    cfg["size_gb"] = synth_cfg["size_gb"]
                if synth_cfg.get("engine"):
                    cfg["engine"] = synth_cfg["engine"]
                items.append({
                    "resource_id": res_id,
                    "name": tags.get("Name", res_id),
                    "resource_type": rtype,
                    "region": region,
                    "tags": tags,
                    "configuration": cfg,
                    "raw_payload": inst,
                })

    elif prov == "azure":
        for vm in resp.get("value", []):
            res_id = vm.get("id")
            if not res_id:
                continue
            props = vm.get("properties", {})
            hw = props.get("hardwareProfile", {})
            az_type = str(vm.get("type", "Microsoft.Compute/virtualMachines"))
            if "disks" in az_type.lower():
                rtype = "storage_volume"
            elif "sql" in az_type.lower() or "dbfor" in az_type.lower():
                rtype = "database"
            else:
                rtype = "compute_instance"
            items.append({
                "resource_id": res_id,
                "name": vm.get("name", res_id),
                "resource_type": rtype,
                "region": vm.get("location", "centralindia"),
                "tags": vm.get("tags", {}) or {},
                "configuration": {
                    "vm_size": hw.get("vmSize", "Standard_B2s"),
                    "power_state": props.get("powerState", "VM running"),
                    "provisioning_state": props.get("provisioningState", "Succeeded"),
                    "azure_type": az_type,
                },
                "raw_payload": vm,
            })

    elif prov == "gcp":
        for zone_key, zone_data in resp.get("items", {}).items():
            for inst in zone_data.get("instances", []):
                res_id = inst.get("selfLink") or inst.get("id")
                if not res_id:
                    continue
                zone = inst.get("zone") or zone_key.replace("zones/", "")
                region = zone.rsplit("-", 1)[0] if "-" in zone else zone
                synth_cfg = inst.get("syntheticConfiguration", {})
                rtype = synth_cfg.get("resource_type", "compute_instance")
                machine_type_full = inst.get("machineType", "")
                machine_type = (
                    machine_type_full.split("/")[-1]
                    if "/" in machine_type_full
                    else synth_cfg.get("machine_type", "e2-medium")
                )
                items.append({
                    "resource_id": res_id,
                    "name": inst.get("name", res_id),
                    "resource_type": rtype,
                    "region": region,
                    "tags": inst.get("labels", {}) or {},
                    "configuration": {
                        "numeric_id": str(inst.get("id", "")),
                        "machine_type": machine_type,
                        "vcpus": synth_cfg.get("vcpus", 0),
                        "memory_gb": synth_cfg.get("memory_gb", 0),
                        "zone": zone,
                        "status": inst.get("status", "RUNNING"),
                    },
                    "raw_payload": inst,
                })

    return items


def extract_raw_daily_costs(provider: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract normalized (resource_id, date, cost, currency, raw_payload) rows from provider daily_cost."""
    prov = provider.lower()
    dc = payload.get("daily_cost", {})
    rows: List[Dict[str, Any]] = []

    if isinstance(dc.get("records"), list):
        for record in dc["records"]:
            res_id = record.get("resource_id")
            date_str = str(record.get("date", ""))[:10]
            if not res_id or not date_str:
                continue
            rows.append({
                "resource_id": res_id,
                "date": date_str,
                "cost": float(record.get("cost", 0.0) or 0.0),
                "currency": str(record.get("currency", "USD")).upper(),
                "raw_payload": record,
            })
    elif prov == "aws":
        for period in dc.get("response", {}).get("ResultsByTime", []):
            date_str = str(period.get("TimePeriod", {}).get("Start", ""))[:10]
            if not date_str:
                continue
            for grp in period.get("Groups", []):
                keys = grp.get("Keys", [])
                if not keys:
                    continue
                res_id = keys[0]
                unblended = grp.get("Metrics", {}).get("UnblendedCost", {})
                rows.append({
                    "resource_id": res_id,
                    "date": date_str,
                    "cost": float(unblended.get("Amount", 0.0) or 0.0),
                    "currency": str(unblended.get("Unit", "USD")).upper(),
                    "raw_payload": {"TimePeriod": period.get("TimePeriod"), **grp},
                })

    elif prov == "azure":
        for r in dc.get("rows", []):
            res_id = r.get("resourceId")
            date_str = str(r.get("date", ""))[:10]
            if not res_id or not date_str:
                continue
            rows.append({
                "resource_id": res_id,
                "date": date_str,
                "cost": float(r.get("cost", 0.0) or 0.0),
                "currency": str(r.get("currency", "USD")).upper(),
                "raw_payload": r,
            })

    elif prov == "gcp":
        for r in dc.get("rows", []):
            res_id = r.get("resource_name")
            date_str = str(r.get("usage_start_time", ""))[:10]
            if not res_id or not date_str:
                continue
            rows.append({
                "resource_id": res_id,
                "date": date_str,
                "cost": float(r.get("cost", 0.0) or 0.0),
                "currency": str(r.get("currency", "USD")).upper(),
                "raw_payload": r,
            })

    return rows


def extract_raw_daily_metrics(provider: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract normalized daily metric rows from provider daily_metrics."""
    prov = provider.lower()
    dm = payload.get("daily_metrics", {}).get("data", [])
    rows: List[Dict[str, Any]] = []

    canonical_metrics = payload.get("daily_metrics", {}).get("records")
    if isinstance(canonical_metrics, list):
        for metric in canonical_metrics:
            res_id = metric.get("resource_id")
            date_str = str(metric.get("timestamp", ""))[:10]
            if not res_id or not date_str:
                continue
            rows.append({
                "resource_id": res_id,
                "date": date_str,
                "cpu_percent": float(metric.get("cpu_percent", 0.0) or 0.0),
                "memory_percent": float(metric.get("memory_percent", 0.0) or 0.0),
                "network_in_mb": float(metric.get("network_in_mb", 0.0) or 0.0),
                "network_out_mb": float(metric.get("network_out_mb", 0.0) or 0.0),
                "disk_read_ops": float(metric.get("disk_read_ops", 0.0) or 0.0),
                "disk_write_ops": float(metric.get("disk_write_ops", 0.0) or 0.0),
                "raw_payload": metric,
            })
    else:
        for m in dm:
            if prov == "aws":
                res_id = m.get("ResourceId")
                date_str = str(m.get("Timestamp", ""))[:10]
                cpu = float(m.get("CPUUtilizationPercent", 0.0) or 0.0)
                mem = float(m.get("MemoryUtilizationPercent", 0.0) or 0.0)
                net_in = float(m.get("NetworkInMB", 0.0) or 0.0)
                net_out = float(m.get("NetworkOutMB", 0.0) or 0.0)
                disk_r = float(m.get("DiskReadOps", 0.0) or 0.0)
                disk_w = float(m.get("DiskWriteOps", 0.0) or 0.0)
            elif prov == "azure":
                res_id = m.get("resourceId")
                date_str = str(m.get("timestamp", ""))[:10]
                cpu = float(m.get("cpu_percent", 0.0) or 0.0)
                mem = float(m.get("memory_percent", 0.0) or 0.0)
                net_in = float(m.get("network_in_mb", 0.0) or 0.0)
                net_out = float(m.get("network_out_mb", 0.0) or 0.0)
                disk_r = float(m.get("disk_read_ops", 0.0) or 0.0)
                disk_w = float(m.get("disk_write_ops", 0.0) or 0.0)
            else:  # gcp
                res_id = m.get("resource_id")
                date_str = str(m.get("timestamp", ""))[:10]
                cpu = float(m.get("cpu_percent", 0.0) or 0.0)
                mem = float(m.get("memory_percent", 0.0) or 0.0)
                net_in = float(m.get("network_in_mb", 0.0) or 0.0)
                net_out = float(m.get("network_out_mb", 0.0) or 0.0)
                disk_r = float(m.get("disk_read_ops", 0.0) or 0.0)
                disk_w = float(m.get("disk_write_ops", 0.0) or 0.0)

            if not res_id or not date_str:
                continue

            rows.append({
                "resource_id": res_id,
                "date": date_str,
                "cpu_percent": cpu,
                "memory_percent": mem,
                "network_in_mb": net_in,
                "network_out_mb": net_out,
                "disk_read_ops": disk_r,
                "disk_write_ops": disk_w,
                "raw_payload": m,
            })

    return rows


async def ingest_and_normalize_snapshot(
    db: AsyncIOMotorDatabase,
    payload: Dict[str, Any],
    user_id: str,
    cloud_account_id: str,
    account_id: str,
    dataset_id: Optional[str] = None,
) -> Dict[str, int]:
    """
    Two-stage Bronze -> Silver pipeline:
    1. Upsert raw payloads into raw_inventory, raw_daily_costs, raw_daily_metrics.
    2. Merge daily cost + metrics into normalized daily_telemetry.
    3. Roll up 14-day metrics & 30-day cost per resource into db.resources.
    """
    provider = str(payload.get("provider", "")).lower()
    now = datetime.now(timezone.utc)

    if dataset_id and payload.get("dashboard_summary"):
        await db.synthetic_dataset_metadata.update_one(
            {"dataset_id": dataset_id, "provider": provider},
            {
                "$set": {
                    "dataset_id": dataset_id,
                    "provider": provider,
                    "business_context": payload.get("business_context", {}),
                    "period": payload.get("period", {}),
                    "dashboard_summary": payload["dashboard_summary"],
                    "updated_at": now,
                }
            },
            upsert=True,
        )

    inv_items = extract_raw_inventory(provider, payload)
    cost_rows = extract_raw_daily_costs(provider, payload)
    metric_rows = extract_raw_daily_metrics(provider, payload)

    # 1. Bronze: raw_inventory
    if inv_items:
        ops = [
            UpdateOne(
                {"user_id": user_id, "provider": provider, "resource_id": item["resource_id"]},
                {
                    "$set": {
                        "user_id": user_id,
                        "cloud_account_id": cloud_account_id,
                        "provider": provider,
                        "account_id": account_id,
                        "resource_id": item["resource_id"],
                        "payload": item["raw_payload"],
                        "synced_at": now,
                    }
                },
                upsert=True,
            )
            for item in inv_items
        ]
        await db.raw_inventory.bulk_write(ops, ordered=False)

    # 1b. Bronze: raw_daily_costs
    if cost_rows:
        ops = [
            UpdateOne(
                {
                    "user_id": user_id,
                    "provider": provider,
                    "resource_id": r["resource_id"],
                    "date": r["date"],
                },
                {
                    "$set": {
                        "user_id": user_id,
                        "cloud_account_id": cloud_account_id,
                        "provider": provider,
                        "resource_id": r["resource_id"],
                        "date": r["date"],
                        "payload": r["raw_payload"],
                        "synced_at": now,
                    }
                },
                upsert=True,
            )
            for r in cost_rows
        ]
        await db.raw_daily_costs.bulk_write(ops, ordered=False)

    # 1c. Bronze: raw_daily_metrics
    if metric_rows:
        ops = [
            UpdateOne(
                {
                    "user_id": user_id,
                    "provider": provider,
                    "resource_id": m["resource_id"],
                    "date": m["date"],
                },
                {
                    "$set": {
                        "user_id": user_id,
                        "cloud_account_id": cloud_account_id,
                        "provider": provider,
                        "resource_id": m["resource_id"],
                        "date": m["date"],
                        "payload": m["raw_payload"],
                        "synced_at": now,
                    }
                },
                upsert=True,
            )
            for m in metric_rows
        ]
        await db.raw_daily_metrics.bulk_write(ops, ordered=False)

    # 2. Silver: merge daily cost + daily metrics into daily_telemetry
    inv_name_map = {i["resource_id"]: i["name"] for i in inv_items}
    merged: Dict[Tuple[str, str], Dict[str, Any]] = {}

    for c in cost_rows:
        key = (c["resource_id"], c["date"])
        entry = merged.setdefault(key, {
            "user_id": user_id,
            "cloud_account_id": cloud_account_id,
            "provider": provider,
            "account_id": account_id,
            **({"dataset_id": dataset_id} if dataset_id else {}),
            "resource_id": c["resource_id"],
            "resource_name": inv_name_map.get(c["resource_id"], c["resource_id"]),
            "date": c["date"],
            "cost": 0.0,
            "currency": "USD",
            "cpu_percent": 0.0,
            "memory_percent": 0.0,
            "network_in_mb": 0.0,
            "network_out_mb": 0.0,
            "disk_read_ops": 0.0,
            "disk_write_ops": 0.0,
            "synced_at": now,
        })
        entry["cost"] = round(float(c["cost"]), 4)
        entry["currency"] = c["currency"]

    for m in metric_rows:
        key = (m["resource_id"], m["date"])
        entry = merged.setdefault(key, {
            "user_id": user_id,
            "cloud_account_id": cloud_account_id,
            "provider": provider,
            "account_id": account_id,
            **({"dataset_id": dataset_id} if dataset_id else {}),
            "resource_id": m["resource_id"],
            "resource_name": inv_name_map.get(m["resource_id"], m["resource_id"]),
            "date": m["date"],
            "cost": 0.0,
            "currency": "USD",
            "cpu_percent": 0.0,
            "memory_percent": 0.0,
            "network_in_mb": 0.0,
            "network_out_mb": 0.0,
            "disk_read_ops": 0.0,
            "disk_write_ops": 0.0,
            "synced_at": now,
        })
        entry["cpu_percent"] = round(float(m["cpu_percent"]), 2)
        entry["memory_percent"] = round(float(m["memory_percent"]), 2)
        entry["network_in_mb"] = round(float(m["network_in_mb"]), 2)
        entry["network_out_mb"] = round(float(m["network_out_mb"]), 2)
        entry["disk_read_ops"] = round(float(m["disk_read_ops"]), 2)
        entry["disk_write_ops"] = round(float(m["disk_write_ops"]), 2)

    if merged:
        tel_ops = [
            UpdateOne(
                {
                    "user_id": user_id,
                    "provider": provider,
                    "resource_id": doc["resource_id"],
                    "date": doc["date"],
                },
                {"$set": doc},
                upsert=True,
            )
            for doc in merged.values()
        ]
        await db.daily_telemetry.bulk_write(tel_ops, ordered=False)

    # 3. Silver Summary: roll up 14-day metrics & 30-day cost from daily_telemetry into db.resources
    telemetry_query = {
        "user_id": user_id,
        "provider": provider,
        "resource_id": {"$in": [item["resource_id"] for item in inv_items]},
    }
    if dataset_id:
        telemetry_query["dataset_id"] = dataset_id

    telemetry_cursor = db.daily_telemetry.find(
        telemetry_query,
        {
            "resource_id": 1,
            "date": 1,
            "cost": 1,
            "currency": 1,
            "cpu_percent": 1,
            "memory_percent": 1,
            "network_in_mb": 1,
            "network_out_mb": 1,
            "disk_read_ops": 1,
            "disk_write_ops": 1,
        },
    ).sort([("resource_id", 1), ("date", 1)])
    telemetry_by_resource: Dict[str, List[Dict[str, Any]]] = {}
    for doc in await telemetry_cursor.to_list(length=None):
        telemetry_by_resource.setdefault(doc["resource_id"], []).append(doc)

    res_ops = []
    for item in inv_items:
        res_id = item["resource_id"]
        daily_docs = telemetry_by_resource.get(res_id, [])

        metrics_window = daily_docs[-14:] if daily_docs else []
        cost_window = daily_docs[-30:] if daily_docs else []

        cpus = [float(d.get("cpu_percent", 0.0)) for d in metrics_window]
        mems = [float(d.get("memory_percent", 0.0)) for d in metrics_window]
        net_ins = [float(d.get("network_in_mb", 0.0)) for d in metrics_window]
        net_outs = [float(d.get("network_out_mb", 0.0)) for d in metrics_window]
        disk_rs = [float(d.get("disk_read_ops", 0.0)) for d in metrics_window]
        disk_ws = [float(d.get("disk_write_ops", 0.0)) for d in metrics_window]

        norm_metrics = MetricsNormalizer.normalize_metrics({
            "cpu_average": (sum(cpus) / len(cpus)) if cpus else 0.0,
            "cpu_p95": _percentile(cpus, 95.0),
            "memory_average": (sum(mems) / len(mems)) if mems else 0.0,
            "memory_p95": _percentile(mems, 95.0),
            "network_in_mb": (sum(net_ins) / len(net_ins)) if net_ins else 0.0,
            "network_out_mb": (sum(net_outs) / len(net_outs)) if net_outs else 0.0,
            "disk_read_ops": (sum(disk_rs) / len(disk_rs)) if disk_rs else 0.0,
            "disk_write_ops": (sum(disk_ws) / len(disk_ws)) if disk_ws else 0.0,
        })

        monthly_cost = sum(float(d.get("cost", 0.0)) for d in cost_window)
        currency = cost_window[-1].get("currency", "USD") if cost_window else "USD"
        norm_cost = CostNormalizer.normalize_cost({
            "monthly": monthly_cost,
            "currency": currency,
        })

        normalized_doc = ResourceNormalizer.normalize_resource(
            raw_resource=item,
            user_id=user_id,
            cloud_account_id=cloud_account_id,
            provider=provider,
            account_id=account_id,
            metrics=norm_metrics,
            cost=norm_cost,
        )
        normalized_doc["last_synced_at"] = now
        if dataset_id:
            normalized_doc["dataset_id"] = dataset_id

        res_ops.append(
            UpdateOne(
                {"user_id": user_id, "provider": provider, "resource_id": res_id},
                {"$set": normalized_doc},
                upsert=True,
            )
        )

    if res_ops:
        await db.resources.bulk_write(res_ops, ordered=False)

    return {
        "inventory_count": len(inv_items),
        "daily_cost_count": len(cost_rows),
        "daily_metrics_count": len(metric_rows),
        "daily_telemetry_count": len(merged),
        "resources_normalized": len(res_ops),
    }

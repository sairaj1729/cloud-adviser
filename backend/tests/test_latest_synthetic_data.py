import json

import pytest

from app.normalization.pipeline import (
    extract_raw_daily_costs,
    extract_raw_daily_metrics,
    extract_raw_inventory,
)
from app.providers import synthetic_loader


@pytest.mark.parametrize("provider", ["aws", "azure", "gcp"])
def test_extracts_latest_synthetic_schema(provider):
    payload = {
        "provider": provider,
        "resource_inventory": {
            "count": 1,
            "items": [
                {
                    "resource_id": "resource-1",
                    "resource_name": "retail-storage",
                    "resource_type": "storage",
                    "region": "centralindia",
                    "sku": "standard",
                    "tags": {"workload": "retail"},
                    "configuration": {
                        "volume_type": "snapshot",
                        "size_gb": 100,
                        "attached": False,
                    },
                    "native_api_resource": {"status": "READY"},
                }
            ],
        },
        "daily_cost": {
            "records": [
                {
                    "resource_id": "resource-1",
                    "date": "2026-01-02",
                    "cost": 1.25,
                    "currency": "USD",
                }
            ]
        },
        "daily_metrics": {
            "records": [
                {
                    "resource_id": "resource-1",
                    "timestamp": "2026-01-02T12:00:00Z",
                    "cpu_percent": 12.5,
                    "memory_percent": 25.0,
                    "network_in_mb": 10.0,
                    "network_out_mb": 5.0,
                    "disk_read_ops": 2.0,
                    "disk_write_ops": 3.0,
                }
            ]
        },
    }

    inventory = extract_raw_inventory(provider, payload)
    costs = extract_raw_daily_costs(provider, payload)
    metrics = extract_raw_daily_metrics(provider, payload)

    assert len(inventory) == len(costs) == len(metrics) == 1
    assert inventory[0]["resource_type"] == "storage_volume"
    assert inventory[0]["configuration"]["state"] == "available"
    assert inventory[0]["configuration"]["size_gb"] == 100
    assert costs[0]["cost"] == 1.25
    assert metrics[0]["date"] == "2026-01-02"
    assert metrics[0]["cpu_percent"] == 12.5


def test_loader_filters_latest_record_lists(tmp_path, monkeypatch):
    payload = {
        "provider": "aws",
        "period": {"start": "2026-01-01", "end": "2026-01-03"},
        "daily_cost": {
            "records": [
                {"date": "2026-01-01", "resource_id": "one"},
                {"date": "2026-01-03", "resource_id": "three"},
            ]
        },
        "daily_metrics": {
            "records": [
                {"timestamp": "2026-01-01T12:00:00Z", "resource_id": "one"},
                {"timestamp": "2026-01-03T12:00:00Z", "resource_id": "three"},
            ]
        },
    }
    (tmp_path / "aws_retail_synthetic_2026.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )
    monkeypatch.setattr(synthetic_loader, "BASE_DIR", str(tmp_path))

    sliced = synthetic_loader.load_synthetic_provider_snapshot(
        "aws", start_date="2026-01-02", end_date="2026-01-03"
    )

    assert [row["resource_id"] for row in sliced["daily_cost"]["records"]] == ["three"]
    assert [row["resource_id"] for row in sliced["daily_metrics"]["records"]] == ["three"]
    assert sliced["period"] == {"start": "2026-01-02", "end": "2026-01-03"}

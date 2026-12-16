import json
import os
from typing import Any, Dict, Optional

BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "synthetic data", "latest data")
)

PROVIDER_FILES = {
    "aws": "aws_retail_synthetic_2026.json",
    "azure": "azure_retail_synthetic_2026.json",
    "gcp": "gcp_retail_synthetic_2026.json",
}


def load_synthetic_provider_snapshot(
    provider: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Load provider-shaped synthetic JSON and optionally slice daily records to [start_date, end_date]."""
    prov = provider.lower()
    filename = PROVIDER_FILES.get(prov)
    if not filename:
        raise ValueError(f"No synthetic file configured for provider '{provider}'")

    path = os.path.join(BASE_DIR, filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Synthetic data file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    if not start_date and not end_date:
        return payload

    def in_range(date_str: str) -> bool:
        d = str(date_str or "")[:10]
        if start_date and d < start_date:
            return False
        if end_date and d > end_date:
            return False
        return True

    # Filter daily_cost by date range
    daily_cost = payload.get("daily_cost", {})
    if "records" in daily_cost:
        daily_cost = {
            **daily_cost,
            "records": [r for r in daily_cost.get("records", []) if in_range(r.get("date", ""))],
        }
    elif prov == "aws":
        results = daily_cost.get("response", {}).get("ResultsByTime", [])
        daily_cost = {
            **daily_cost,
            "response": {
                **daily_cost.get("response", {}),
                "ResultsByTime": [
                    r for r in results if in_range(r.get("TimePeriod", {}).get("Start", ""))
                ],
            },
        }
    elif prov == "azure":
        rows = daily_cost.get("rows", [])
        daily_cost = {
            **daily_cost,
            "rows": [r for r in rows if in_range(r.get("date", ""))],
        }
    elif prov == "gcp":
        rows = daily_cost.get("rows", [])
        daily_cost = {
            **daily_cost,
            "rows": [r for r in rows if in_range(r.get("usage_start_time", ""))],
        }

    # Filter daily_metrics by date range
    daily_metrics = payload.get("daily_metrics", {})
    if "records" in daily_metrics:
        daily_metrics = {
            **daily_metrics,
            "records": [m for m in daily_metrics.get("records", []) if in_range(m.get("timestamp", ""))],
        }
    else:
        metric_rows = daily_metrics.get("data", [])
        ts_key = "Timestamp" if prov == "aws" else "timestamp"
        daily_metrics = {
            **daily_metrics,
            "data": [m for m in metric_rows if in_range(m.get(ts_key, ""))],
        }

    return {
        **payload,
        "period": {
            "start": start_date or payload.get("period", {}).get("start"),
            "end": end_date or payload.get("period", {}).get("end"),
        },
        "daily_cost": daily_cost,
        "daily_metrics": daily_metrics,
    }

from typing import Dict, Any

class MetricsNormalizer:

    @staticmethod
    def normalize_metrics(raw_metrics: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "cpu_average": round(float(raw_metrics.get("cpu_average", 0.0)), 2),
            "cpu_p95": round(float(raw_metrics.get("cpu_p95", 0.0)), 2),
            "memory_average": round(float(raw_metrics.get("memory_average", 0.0)), 2),
            "memory_p95": round(float(raw_metrics.get("memory_p95", 0.0)), 2),
            "network_in_mb": round(float(raw_metrics.get("network_in_mb", 0.0)), 2),
            "network_out_mb": round(float(raw_metrics.get("network_out_mb", 0.0)), 2),
            "disk_read_ops": round(float(raw_metrics.get("disk_read_ops", 0.0)), 2),
            "disk_write_ops": round(float(raw_metrics.get("disk_write_ops", 0.0)), 2),
        }

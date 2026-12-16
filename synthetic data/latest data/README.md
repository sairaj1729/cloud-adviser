# OmniMart Retail Multi-Cloud Synthetic Dataset (2026)

This archive contains three provider-specific JSON datasets:
- aws_retail_synthetic_2026.json
- azure_retail_synthetic_2026.json
- gcp_retail_synthetic_2026.json

## Coverage
- Business: OmniMart Retail (omnichannel retail / e-commerce)
- Period: 2026-01-01 through 2026-12-31 (365 daily dates; exclusive end 2027-01-01)
- Providers: AWS, Azure, GCP
- Per provider: 100 resources (60 compute, 20 storage, 20 database)
- Per provider: 36,500 daily cost records + 36,500 daily metric records
- Currency: USD
- Region: AWS ap-south-1, Azure centralindia, GCP asia-south1

## Retail demand patterns
The data models weekday/weekend variation, quarterly promotions, seasonal drift, promotional dips/maintenance windows, and retail campaign peaks including Black Friday, Cyber Monday, festive campaigns, Christmas shopping and year-end sales. Event metadata is attached to daily cost and metric records so dashboard charts can annotate peaks.

## JSON structure
Each provider file contains:
- resource_inventory.items: stable resource IDs, retail workload, environment, SKU/configuration, tags and provider-shaped inventory record.
- daily_cost.records: one record per resource per day, normalized fields plus provider-shaped sample API record.
- daily_metrics.records: one record per resource per day, CPU, memory, network and disk signals plus provider-shaped sample API record.
- dashboard_summary.monthly_cost: precomputed monthly totals and workload/service breakdowns for dashboard charts.
- dashboard_summary.event_calendar: sale/event dates and demand multipliers.

## Important integration note
The `native_api_resource` and `native_api_record` fields are API-inspired synthetic examples, not captured live API responses. Real provider APIs can differ by account configuration, permissions, API version and billing export settings. Normalize the common fields (`resource_id`, `date`/`timestamp`, `cost`, metrics and tags) into your existing Cloud Advisor schema before applying recommendation rules.

## Suggested UI charts
1. Monthly total cost by provider (compare the three monthly_cost arrays).
2. Daily cost trend with event markers (aggregate daily_cost.records by date).
3. Cost by workload and service (dashboard_summary.monthly_cost).
4. CPU and memory trend by workload.
5. Top 10 resources by 2026 cost.
6. Idle / underutilized resource counts.
7. Cost versus CPU scatter plot to reveal waste.
8. Event-day versus baseline cost comparison.

All data is synthetic and deterministic for seed 42.

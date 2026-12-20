# 07 — Verification & Acceptance Tests Specification

Every implementation built from `specs/` must pass all checks below before release.

---

## 1. Synthetic Data & Pipeline Verification
1. Run generator:
   ```powershell
   cd backend
   .\venv\Scripts\python.exe scripts\generate_updated_synthetic.py
   ```
   - Verify `aws_synthetic.json`, `azure_synthetic.json`, `gcp_synthetic.json` each contain `100` resources and `36,500` daily cost + `36,500` daily metric records.
2. Seed & normalize into MongoDB:
   ```powershell
   .\venv\Scripts\python.exe -m app.db.seed
   ```
   - Expected MongoDB collection counts:
     - `raw_inventory`: `300`
     - `raw_daily_costs`: `109,500`
     - `raw_daily_metrics`: `109,500`
     - `daily_telemetry`: `109,500`
     - `resources`: `300`
     - `rules`: `18`
     - `findings`: `> 0` with **18 / 18** distinct `rule_id`s triggered.

---

## 2. Backend Unit & Integration Tests
```powershell
cd backend
.\venv\Scripts\python.exe -m pytest tests -q
```
- **Required**: `0` failed tests (`9 passed` baseline).
- Verify `app.main` imports cleanly even if `grpc._cython.cygrpc` is blocked by Windows Application Control:
  ```powershell
  .\venv\Scripts\python.exe -c "import app.main; print('app.main OK')"
  ```

---

## 3. Analytics & LLM Failover Checks
1. **Analytics**:
   - `AnalyticsService.get_dashboard_analytics(...)` returns `12` monthly buckets in `trend`, `365` daily points in `dailyTrend`, `300` resources, and deduplicated `recommendations` (each resource counted once for savings).
2. **LLM Failover**:
   - At least one live provider (`Groq` or `Gemini`) returns valid JSON through `RecommendationValidator` (`0 <= savings <= current_monthly_cost`).
   - If all live providers are unavailable, `MockLLMProvider` prevents crashes.

---

## 4. Frontend Build & UI Acceptance Checks
```powershell
npm --prefix frontend run build
```
- **Required**: Client, SSR, and Nitro production builds all exit with code `0`.
- **UI Checks**:
  - `/` (Executive Dashboard) combines AWS, Azure, and GCP, hides the single-provider dropdown, and renders real `trend` / `dailyTrend` charts.
  - `/cost-usage` `Daily` and `Custom` periods render real `dailyTrend` points.
  - `/ai-recommendations` renders Option-1 Action-First cards (`Downsize <name>`, `Before → After | Save $XX/mo`, `Copy ID`, `Copy CLI`, `View Steps`, `Approve`).
  - Zero occurrences of `fleet`, `telemetry`, `autonomous`, or `satisfied rule criteria` in visible UI text.

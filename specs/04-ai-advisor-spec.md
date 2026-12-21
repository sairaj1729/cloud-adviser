# 04 — AI FinOps Advisor Specification

## 1. Purpose
The AI Advisor enriches rule-engine findings with:
- Exact **target SKU** transitions (e.g., `db-n1-standard-2 → db-n1-standard-1`)
- Technical justification grounded in 14-day CPU, memory, network, and disk metrics
- Operational risk level (`LOW`, `MEDIUM`, `HIGH`)
- Step-by-step implementation sequence
- Copyable CLI command (`aws`, `az`, or `gcloud`)

---

## 2. Pluggable LLM Failover Chain (`LLMProviderFactory`)
When `LLM_PROVIDER=auto`, providers are tried in priority order until one returns valid JSON:
1. **Groq** (`GROQ_API_KEY`, default model `qwen/qwen3.8-27b`)
2. **Google Gemini Direct** (`GEMINI_API_KEY`, default model `gemini-3.5-flash-lite`)
3. **OpenRouter** (`OPENROUTER_API_KEY`, default model `google/gemini-2.5-flash`)
4. **OpenAI** (`OPENAI_API_KEY`, default model `gpt-4o-mini`)
5. **MockLLMProvider** (`mock-finops-v1`, offline deterministic fallback)

Users can also override the provider per request in the modal (`auto`, `groq`, `gemini`, `openrouter`, `mock`).

---

## 3. Deterministic Guardrails (`RecommendationValidator`)
All LLM responses must pass `RecommendationValidator.validate_and_sanitize(raw, context)` before persistence:
1. **Valid Actions**: `{"RIGHTSIZE", "STOP", "TERMINATE", "STORAGE_DOWNGRADE", "NO_ACTION"}` (defaults to `"RIGHTSIZE"`).
2. **Financial Guardrail**: `0.0 <= estimated_monthly_savings <= current_monthly_cost`.
3. **Savings Percentage**: Computed deterministically as `round((savings / monthly_cost) * 100.0, 1)`.
4. **Valid Risk**: `{"LOW", "MEDIUM", "HIGH"}`.
5. **Service & Category Mapping**: Enriched from `resource_type` + `provider` (`Amazon EC2` / `Compute`, `Cloud SQL` / `Databases`, etc.).

---

## 4. Persistence & Approval Tracking
- Stored in `db.ai_recommendations` keyed by `(user_id, resource_id)` (or `resource_id`).
- `status` starts as `"PENDING"` and transitions to `"APPROVED"` or `"DISMISSED"` via `PATCH /api/ai-recommendations/recommendations/status`.
- Approval is **tracking-only** (does not execute cloud mutations).

---

## 5. Rule Engine vs. AI Advisor Savings Difference
- **Rule Engine** applies a conservative rule-level percentage (e.g., `40%` for databases because disk/backup costs stay fixed).
- **AI Advisor** estimates savings based on the specific target SKU transition (e.g., `50%` for halving compute vCPUs from `db-n1-standard-2` to `db-n1-standard-1`).
Both values are valid and intentionally transparent to the user.

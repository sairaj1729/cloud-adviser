import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import ValidationError

from app.ai.providers.factory import LLMProviderFactory
from app.schemas.disaster_recovery import (
    BusinessServiceCreate,
    BusinessServiceUpdate,
    DisasterAssessmentUpsert,
    DisasterScenarioCreate,
    DisasterScenarioUpdate,
)
from app.services.dr_prioritizer import DEFAULT_PRIORITY_WEIGHTS, DRPrioritizer, DependencyCycleError

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _oid_filter(doc_id: str, user_id: str) -> Dict[str, Any]:
    try:
        return {"_id": ObjectId(doc_id), "user_id": user_id}
    except Exception:
        return {"_id": doc_id, "user_id": user_id}


def _serialize(doc: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(doc)
    out["id"] = str(out.pop("_id"))
    return out


class DisasterRecoveryService:
    """
    User-isolated Disaster Recovery service managing:
    - business_services
    - disaster_scenarios
    - disaster_assessments
    - recovery_recommendations
    """

    # ------------------------------------------------------------------
    # 1. Business Services
    # ------------------------------------------------------------------

    @staticmethod
    async def list_services(db: AsyncIOMotorDatabase, user_id: str) -> List[Dict[str, Any]]:
        docs = await db.business_services.find({"user_id": user_id}).sort("name", 1).to_list(length=500)
        return [_serialize(d) for d in docs]

    @staticmethod
    async def get_service(db: AsyncIOMotorDatabase, user_id: str, service_id: str) -> Dict[str, Any]:
        doc = await db.business_services.find_one(_oid_filter(service_id, user_id))
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business service not found.")
        return _serialize(doc)

    @staticmethod
    async def create_service(
        db: AsyncIOMotorDatabase, user_id: str, payload: BusinessServiceCreate
    ) -> Dict[str, Any]:
        existing = await DisasterRecoveryService.list_services(db, user_id)
        by_id = {s["id"]: s for s in existing}
        deps = list(dict.fromkeys(payload.dependencies))

        try:
            DRPrioritizer.validate_dependencies(None, deps, by_id)
        except (DependencyCycleError, ValueError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        now = _utc_now()
        doc = {
            **payload.model_dump(),
            "dependencies": deps,
            "user_id": user_id,
            "created_at": now,
            "updated_at": now,
        }
        res = await db.business_services.insert_one(doc)
        doc["_id"] = res.inserted_id
        return _serialize(doc)

    @staticmethod
    async def import_services(
        db: AsyncIOMotorDatabase, user_id: str, raw_items: List[Any]
    ) -> Dict[str, Any]:
        """
        Validates and bulk-imports business services from JSON records into `business_services`.
        - Preserves user/tenant isolation and existing services (skips duplicates).
        - Resolves dependencies by service name or existing MongoDB ID regardless of JSON order.
        - Rejects missing, self, or circular dependencies without discarding unrelated valid records.
        """
        existing = await DisasterRecoveryService.list_services(db, user_id)
        existing_by_id = {s["id"]: s for s in existing}
        existing_name_to_id = {s["name"].strip().lower(): s["id"] for s in existing}

        errors: List[Dict[str, Any]] = []
        candidates: List[Dict[str, Any]] = []
        seen_batch_names: set[str] = set()
        skipped_duplicates = 0
        failed_count = 0

        # 1. Per-record schema validation and duplicate detection
        for idx, raw in enumerate(raw_items):
            if not isinstance(raw, dict):
                failed_count += 1
                errors.append({
                    "index": idx,
                    "name": None,
                    "status": "failed",
                    "reasons": ["Record must be a JSON object."],
                })
                continue

            normalized = dict(raw)
            if "infrastructure_type" not in normalized and "infra_type" in normalized:
                normalized["infrastructure_type"] = normalized.pop("infra_type")

            rec_name = str(normalized.get("name") or "").strip()
            try:
                validated = BusinessServiceCreate(**normalized)
            except ValidationError as exc:
                failed_count += 1
                reasons = [
                    f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                    for err in exc.errors()
                ]
                errors.append({
                    "index": idx,
                    "name": rec_name or None,
                    "status": "failed",
                    "reasons": reasons,
                })
                continue

            norm_key = validated.name.strip().lower()
            if norm_key in existing_name_to_id or norm_key in seen_batch_names:
                skipped_duplicates += 1
                errors.append({
                    "index": idx,
                    "name": validated.name,
                    "status": "duplicate",
                    "reasons": [f"Service '{validated.name}' already exists or is duplicated in the import file."],
                })
                continue

            seen_batch_names.add(norm_key)
            oid = ObjectId()
            candidates.append({
                "index": idx,
                "oid": oid,
                "id": str(oid),
                "norm_key": norm_key,
                "model": validated,
                "raw_deps": list(dict.fromkeys(validated.dependencies)),
                "resolved_deps": [],
            })

        # 2. Order-independent dependency resolution (by existing ID, existing name, or batch name)
        batch_name_to_id = {c["norm_key"]: c["id"] for c in candidates}
        cand_by_id = {c["id"]: c for c in candidates}
        invalid_cand_ids: set[str] = set()

        for c in candidates:
            resolved: List[str] = []
            dep_errors: List[str] = []
            for ref in c["raw_deps"]:
                ref_str = str(ref).strip()
                ref_key = ref_str.lower()
                if ref_str in existing_by_id:
                    target_id = ref_str
                elif ref_key in existing_name_to_id:
                    target_id = existing_name_to_id[ref_key]
                elif ref_key in batch_name_to_id:
                    target_id = batch_name_to_id[ref_key]
                else:
                    dep_errors.append(f"Missing or unknown dependency '{ref_str}'.")
                    continue

                if target_id == c["id"]:
                    dep_errors.append("Self-dependency is not allowed.")
                    continue
                resolved.append(target_id)

            if dep_errors:
                invalid_cand_ids.add(c["id"])
                failed_count += 1
                errors.append({
                    "index": c["index"],
                    "name": c["model"].name,
                    "status": "failed",
                    "reasons": dep_errors,
                })
            else:
                c["resolved_deps"] = list(dict.fromkeys(resolved))

        # 3. Propagate dependency failures transitively (if B depends on failed A, B also fails)
        changed = True
        while changed:
            changed = False
            for c in candidates:
                if c["id"] in invalid_cand_ids:
                    continue
                bad_deps = [d for d in c["resolved_deps"] if d in invalid_cand_ids]
                if bad_deps:
                    invalid_cand_ids.add(c["id"])
                    failed_count += 1
                    bad_names = [cand_by_id[d]["model"].name for d in bad_deps if d in cand_by_id]
                    errors.append({
                        "index": c["index"],
                        "name": c["model"].name,
                        "status": "failed",
                        "reasons": [f"Depends on invalid service(s): {', '.join(bad_names)}."],
                    })
                    changed = True

        # 4. Cycle detection across combined graph (existing DB services + remaining candidates)
        surviving = [c for c in candidates if c["id"] not in invalid_cand_ids]
        adj: Dict[str, List[str]] = {
            sid: list(svc.get("dependencies") or []) for sid, svc in existing_by_id.items()
        }
        for c in surviving:
            adj[c["id"]] = list(c["resolved_deps"])

        visiting: set[str] = set()
        visited: set[str] = set()
        cyclic_ids: set[str] = set()

        def detect_cycle(node: str, stack: List[str]) -> None:
            if node in visiting:
                cycle_start = stack.index(node)
                cyclic_ids.update(stack[cycle_start:])
                return
            if node in visited:
                return
            visiting.add(node)
            stack.append(node)
            for upstream in adj.get(node, []):
                if upstream in adj:
                    detect_cycle(upstream, stack)
            stack.pop()
            visiting.remove(node)
            visited.add(node)

        for c in surviving:
            if c["id"] not in visited:
                detect_cycle(c["id"], [])

        for c in surviving:
            if c["id"] in cyclic_ids:
                invalid_cand_ids.add(c["id"])
                failed_count += 1
                errors.append({
                    "index": c["index"],
                    "name": c["model"].name,
                    "status": "failed",
                    "reasons": ["Circular dependency detected involving this service."],
                })

        # 5. Persist valid services into MongoDB `business_services`
        now = _utc_now()
        imported_services: List[Dict[str, Any]] = []
        for c in candidates:
            if c["id"] in invalid_cand_ids:
                continue
            doc = {
                "_id": c["oid"],
                **c["model"].model_dump(),
                "dependencies": c["resolved_deps"],
                "user_id": user_id,
                "created_at": now,
                "updated_at": now,
            }
            try:
                await db.business_services.insert_one(doc)
                imported_services.append(_serialize(doc))
            except Exception as exc:
                failed_count += 1
                errors.append({
                    "index": c["index"],
                    "name": c["model"].name,
                    "status": "failed",
                    "reasons": [f"Database persistence failed: {exc}"],
                })

        errors.sort(key=lambda e: e["index"])
        return {
            "total_received": len(raw_items),
            "imported_count": len(imported_services),
            "skipped_duplicates": skipped_duplicates,
            "failed_count": failed_count,
            "imported_services": imported_services,
            "errors": errors,
        }

    @staticmethod
    async def update_service(
        db: AsyncIOMotorDatabase, user_id: str, service_id: str, payload: BusinessServiceUpdate
    ) -> Dict[str, Any]:
        existing = await DisasterRecoveryService.list_services(db, user_id)
        by_id = {s["id"]: s for s in existing}
        if service_id not in by_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business service not found.")

        updates = payload.model_dump(exclude_unset=True)
        if "dependencies" in updates and updates["dependencies"] is not None:
            deps = list(dict.fromkeys(updates["dependencies"]))
            try:
                DRPrioritizer.validate_dependencies(service_id, deps, by_id)
            except (DependencyCycleError, ValueError) as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
            updates["dependencies"] = deps

        updates["updated_at"] = _utc_now()
        updated = await db.business_services.find_one_and_update(
            _oid_filter(service_id, user_id),
            {"$set": updates},
            return_document=True,
        )
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business service not found.")

        # Recalculate active scenarios referencing this service
        scenarios = await db.disaster_scenarios.find(
            {"user_id": user_id, "affected_service_ids": service_id, "status": {"$ne": "resolved"}}
        ).to_list(length=100)
        for sc in scenarios:
            await DisasterRecoveryService.recalculate_recommendations(db, user_id, str(sc["_id"]))

        return _serialize(updated)

    @staticmethod
    async def delete_service(db: AsyncIOMotorDatabase, user_id: str, service_id: str) -> Dict[str, Any]:
        # Identify scenarios referencing this service before modifying them
        referencing_scenarios = await db.disaster_scenarios.find(
            {"user_id": user_id, "affected_service_ids": service_id}
        ).to_list(length=200)

        res = await db.business_services.delete_one(_oid_filter(service_id, user_id))
        if res.deleted_count == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business service not found.")

        now = _utc_now()
        # Clean up dangling dependency references in remaining user services
        await db.business_services.update_many(
            {"user_id": user_id, "dependencies": service_id},
            {"$pull": {"dependencies": service_id}, "$set": {"updated_at": now}},
        )
        # Clean up scenario affected_service_ids & assessments for this deleted service
        await db.disaster_scenarios.update_many(
            {"user_id": user_id, "affected_service_ids": service_id},
            {"$pull": {"affected_service_ids": service_id}, "$set": {"updated_at": now}},
        )
        await db.disaster_assessments.delete_many({"user_id": user_id, "service_id": service_id})

        # Archive any active recommendations directly referencing the deleted service
        await db.recovery_recommendations.update_many(
            {"user_id": user_id, "service_id": service_id, "is_historical": False},
            {"$set": {"is_historical": True, "updated_at": now}},
        )

        # Recalculate affected active scenarios so remaining services get updated dependency/sequence plans
        for sc in referencing_scenarios:
            if sc.get("status") == "resolved":
                continue
            sc_id = str(sc["_id"])
            remaining_ids = [sid for sid in (sc.get("affected_service_ids") or []) if sid != service_id]
            if remaining_ids:
                await DisasterRecoveryService.recalculate_recommendations(db, user_id, sc_id)

        return {"status": "deleted", "service_id": service_id}

    # ------------------------------------------------------------------
    # 2. Disaster Scenarios
    # ------------------------------------------------------------------

    @staticmethod
    async def list_scenarios(db: AsyncIOMotorDatabase, user_id: str) -> List[Dict[str, Any]]:
        docs = await db.disaster_scenarios.find({"user_id": user_id}).sort("created_at", -1).to_list(length=200)
        return [_serialize(d) for d in docs]

    @staticmethod
    async def get_scenario(db: AsyncIOMotorDatabase, user_id: str, scenario_id: str) -> Dict[str, Any]:
        doc = await db.disaster_scenarios.find_one(_oid_filter(scenario_id, user_id))
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Disaster scenario not found.")
        return _serialize(doc)

    @staticmethod
    async def create_scenario(
        db: AsyncIOMotorDatabase, user_id: str, payload: DisasterScenarioCreate
    ) -> Dict[str, Any]:
        services = await DisasterRecoveryService.list_services(db, user_id)
        valid_ids = {s["id"] for s in services}
        affected = list(dict.fromkeys(payload.affected_service_ids))
        missing = [sid for sid in affected if sid not in valid_ids]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown affected service ID(s): {', '.join(missing)}",
            )

        now = _utc_now()
        doc = {
            **payload.model_dump(),
            "affected_service_ids": affected,
            "incident_start_time": payload.incident_start_time or now,
            "user_id": user_id,
            "created_at": now,
            "updated_at": now,
        }
        res = await db.disaster_scenarios.insert_one(doc)
        scenario_id = str(res.inserted_id)
        doc["_id"] = res.inserted_id

        await DisasterRecoveryService.recalculate_recommendations(db, user_id, scenario_id)
        return _serialize(doc)

    @staticmethod
    async def update_scenario(
        db: AsyncIOMotorDatabase, user_id: str, scenario_id: str, payload: DisasterScenarioUpdate
    ) -> Dict[str, Any]:
        existing = await DisasterRecoveryService.get_scenario(db, user_id, scenario_id)
        updates = payload.model_dump(exclude_unset=True)
        if "affected_service_ids" in updates and updates["affected_service_ids"] is not None:
            services = await DisasterRecoveryService.list_services(db, user_id)
            valid_ids = {s["id"] for s in services}
            affected = list(dict.fromkeys(updates["affected_service_ids"]))
            missing = [sid for sid in affected if sid not in valid_ids]
            if missing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unknown affected service ID(s): {', '.join(missing)}",
                )
            updates["affected_service_ids"] = affected

        updates["updated_at"] = _utc_now()
        updated = await db.disaster_scenarios.find_one_and_update(
            _oid_filter(scenario_id, user_id),
            {"$set": updates},
            return_document=True,
        )
        await DisasterRecoveryService.recalculate_recommendations(db, user_id, scenario_id)
        return _serialize(updated or existing)

    # ------------------------------------------------------------------
    # 3. Disaster Assessments (idempotent per scenario + service)
    # ------------------------------------------------------------------

    @staticmethod
    async def list_assessments(
        db: AsyncIOMotorDatabase, user_id: str, scenario_id: str
    ) -> List[Dict[str, Any]]:
        await DisasterRecoveryService.get_scenario(db, user_id, scenario_id)
        docs = await db.disaster_assessments.find(
            {"user_id": user_id, "scenario_id": scenario_id}
        ).sort("updated_at", -1).to_list(length=500)
        return [_serialize(d) for d in docs]

    @staticmethod
    async def upsert_assessment(
        db: AsyncIOMotorDatabase,
        user_id: str,
        scenario_id: str,
        payload: DisasterAssessmentUpsert,
    ) -> Dict[str, Any]:
        scenario = await DisasterRecoveryService.get_scenario(db, user_id, scenario_id)
        await DisasterRecoveryService.get_service(db, user_id, payload.service_id)

        if payload.service_id not in scenario.get("affected_service_ids", []):
            await db.disaster_scenarios.update_one(
                _oid_filter(scenario_id, user_id),
                {"$addToSet": {"affected_service_ids": payload.service_id}, "$set": {"updated_at": _utc_now()}},
            )

        now = _utc_now()
        set_doc = {
            **payload.model_dump(),
            "scenario_id": scenario_id,
            "user_id": user_id,
            "updated_at": now,
        }
        await db.disaster_assessments.update_one(
            {"user_id": user_id, "scenario_id": scenario_id, "service_id": payload.service_id},
            {"$set": set_doc, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        saved = await db.disaster_assessments.find_one(
            {"user_id": user_id, "scenario_id": scenario_id, "service_id": payload.service_id}
        )

        await DisasterRecoveryService.recalculate_recommendations(db, user_id, scenario_id)
        return _serialize(saved)

    # ------------------------------------------------------------------
    # 4. Priority Calculation & Recommendations
    # ------------------------------------------------------------------

    @staticmethod
    async def recalculate_recommendations(
        db: AsyncIOMotorDatabase,
        user_id: str,
        scenario_id: str,
        weights: Optional[Dict[str, float]] = None,
    ) -> List[Dict[str, Any]]:
        scenario = await DisasterRecoveryService.get_scenario(db, user_id, scenario_id)
        all_services = await DisasterRecoveryService.list_services(db, user_id)
        by_id = {s["id"]: s for s in all_services}

        affected_services = [by_id[sid] for sid in scenario.get("affected_service_ids", []) if sid in by_id]
        assessments = await DisasterRecoveryService.list_assessments(db, user_id, scenario_id)
        assessments_by_sid = {a["service_id"]: a for a in assessments}

        prioritizer = DRPrioritizer(weights=weights)
        sequenced = prioritizer.score_and_sequence(affected_services, by_id, assessments_by_sid)

        # Preserve prior recommendations as historical instead of deleting audit trail
        await db.recovery_recommendations.update_many(
            {"user_id": user_id, "scenario_id": scenario_id, "is_historical": False},
            {"$set": {"is_historical": True, "updated_at": _utc_now()}},
        )

        now = _utc_now()
        created_docs: List[Dict[str, Any]] = []
        for item in sequenced:
            rec_doc = {
                **item,
                "scenario_id": scenario_id,
                "user_id": user_id,
                "ai_evaluation": None,
                "decision_status": "pending",
                "decision_notes": None,
                "decided_by": None,
                "decided_at": None,
                "tracking_only": True,
                "is_historical": False,
                "created_at": now,
                "updated_at": now,
            }
            res = await db.recovery_recommendations.insert_one(rec_doc)
            rec_doc["_id"] = res.inserted_id
            created_docs.append(_serialize(rec_doc))

        return created_docs

    @staticmethod
    async def list_recommendations(
        db: AsyncIOMotorDatabase,
        user_id: str,
        scenario_id: Optional[str] = None,
        include_historical: bool = False,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"user_id": user_id}
        if scenario_id:
            query["scenario_id"] = scenario_id
        if not include_historical:
            query["is_historical"] = False
        docs = await db.recovery_recommendations.find(query).sort("recovery_sequence", 1).to_list(length=500)
        return [_serialize(d) for d in docs]

    @staticmethod
    async def decide_recommendation(
        db: AsyncIOMotorDatabase,
        user_id: str,
        recommendation_id: str,
        decision: str,
        notes: Optional[str],
        current_user: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Tracking-only approval or rejection. Never executes cloud/on-prem changes."""
        existing = await db.recovery_recommendations.find_one(_oid_filter(recommendation_id, user_id))
        if not existing:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery recommendation not found.")
        if existing.get("is_historical") is True:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve or reject a historical recommendation. Decide on the current active recommendation.",
            )

        now = _utc_now()
        updated = await db.recovery_recommendations.find_one_and_update(
            _oid_filter(recommendation_id, user_id),
            {
                "$set": {
                    "decision_status": decision,
                    "decision_notes": notes,
                    "decided_by": {
                        "user_id": current_user["id"],
                        "email": current_user.get("email"),
                        "name": current_user.get("name"),
                    },
                    "decided_at": now,
                    "tracking_only": True,
                    "updated_at": now,
                }
            },
            return_document=True,
        )
        return _serialize(updated)

    # ------------------------------------------------------------------
    # 5. AI-Assisted Recovery Evaluation (Grounded, Advisory Only)
    # ------------------------------------------------------------------

    @staticmethod
    async def evaluate_scenario_with_ai(
        db: AsyncIOMotorDatabase,
        user_id: str,
        scenario_id: str,
        provider_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        scenario = await DisasterRecoveryService.get_scenario(db, user_id, scenario_id)
        recs = await DisasterRecoveryService.list_recommendations(db, user_id, scenario_id=scenario_id)
        if not recs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active recovery recommendations found for this scenario.",
            )

        services = await DisasterRecoveryService.list_services(db, user_id)
        services_by_id = {s["id"]: s for s in services}

        grounded_context = [
            {
                "service_id": r["service_id"],
                "service_name": r["service_name"],
                "recovery_sequence": r["recovery_sequence"],
                "priority_category": r["priority_category"],
                "priority_score": r["priority_score"],
                "infrastructure_type": services_by_id.get(r["service_id"], {}).get("infrastructure_type"),
                "provider": services_by_id.get(r["service_id"], {}).get("provider"),
                "dependencies": r["dependency_names"],
                "rto_hours": r["rto_hours"],
                "estimated_restoration_hours": r["estimated_restoration_hours"],
                "estimated_restoration_cost": r["estimated_restoration_cost"],
                "has_backup_replica": services_by_id.get(r["service_id"], {}).get("has_backup_replica", False),
                "backup_info": r["backup_info"],
                "backup_availability": r["backup_availability"],
            }
            for r in recs
        ]

        system_instruction = (
            "You are a Disaster Recovery advisor. Output ONLY valid JSON. "
            "CRITICAL: Never invent backups, replicas, regions, or infrastructure not present in the input. "
            "If has_backup_replica is false or backup_availability is unavailable, explicitly state that no replica exists. "
            "Return JSON with keys: overall_strategy (string), service_guidance (list of {service_id, sequence_rationale, "
            "continuity_workaround, replica_note})."
        )
        prompt = (
            f"Scenario: {scenario['name']} ({scenario['disaster_type']} at {scenario['location']})\n"
            f"Description: {scenario.get('description', '')}\n"
            f"Verified Affected Services & Rule-Based Recovery Sequence:\n"
            f"{json.dumps(grounded_context, indent=2)}"
        )

        try:
            raw_ai, llm = await LLMProviderFactory.generate_with_failover(
                prompt=prompt,
                system_instruction=system_instruction,
                preferred_provider=provider_override,
            )
            provider_used = llm.provider_name
            model_used = llm.model_name
        except Exception as exc:
            logger.warning(f"AI-assisted DR evaluation failed: {exc}")
            raw_ai = {
                "overall_strategy": "Follow deterministic dependency-ordered recovery sequence; AI provider unavailable.",
                "service_guidance": [],
            }
            provider_used = "rule_fallback"
            model_used = "deterministic"

        # If MockLLMProvider returned a FinOps schema instead of DR schema, normalize safely without inventing backups
        if "service_guidance" not in raw_ai:
            raw_ai = {
                "overall_strategy": (
                    f"Prioritize upstream dependencies first across {len(recs)} affected service(s), "
                    "using only registered backups/replicas where backup_availability is 'available'."
                ),
                "service_guidance": [
                    {
                        "service_id": item["service_id"],
                        "sequence_rationale": f"Step {item['recovery_sequence']} ({item['priority_category']}).",
                        "continuity_workaround": (
                            f"Use registered backup: {item['backup_info']}"
                            if item["backup_availability"] == "available"
                            else "No replica available; maintain degraded/queued operations until upstream recovery."
                        ),
                        "replica_note": item["backup_availability"],
                    }
                    for item in grounded_context
                ],
            }

        guidance_by_sid = {
            g.get("service_id"): g
            for g in (raw_ai.get("service_guidance") or [])
            if isinstance(g, dict) and g.get("service_id")
        }
        ctx_by_sid = {item["service_id"]: item for item in grounded_context}

        sanitized_strategy, strategy_sanitized, strategy_reason = DisasterRecoveryService._sanitize_overall_strategy(
            raw_ai.get("overall_strategy"), grounded_context
        )

        now = _utc_now()
        for r in recs:
            sid = r["service_id"]
            ctx = ctx_by_sid[sid]
            raw_guidance = guidance_by_sid.get(sid)
            sanitized_guidance, was_sanitized, sanitize_reason = DisasterRecoveryService._sanitize_ai_guidance(
                raw_guidance, ctx
            )
            combined_sanitized = bool(was_sanitized or strategy_sanitized)
            reasons = [x for x in [strategy_reason, sanitize_reason] if x]
            eval_payload = {
                "provider_used": provider_used,
                "model_used": model_used,
                "overall_strategy": sanitized_strategy,
                "guidance": sanitized_guidance,
                "sanitized": combined_sanitized,
                "sanitization_reason": "; ".join(reasons) if reasons else None,
                "advisory_only": True,
                "evaluated_at": now.isoformat(),
            }
            await db.recovery_recommendations.update_one(
                _oid_filter(r["id"], user_id),
                {"$set": {"ai_evaluation": eval_payload, "updated_at": now}},
            )

        return {
            "scenario_id": scenario_id,
            "provider_used": provider_used,
            "model_used": model_used,
            "overall_strategy": sanitized_strategy,
            "sanitized": strategy_sanitized,
            "sanitization_reason": strategy_reason,
            "recommendations": await DisasterRecoveryService.list_recommendations(db, user_id, scenario_id=scenario_id),
        }

    @staticmethod
    def _sanitize_overall_strategy(
        overall_strategy: Optional[str], grounded_context: List[Dict[str, Any]]
    ) -> tuple[str, bool, Optional[str]]:
        """
        Deterministically validates overall_strategy against registered/verified backup
        availability across all affected services.
        """
        text = str(overall_strategy or "").strip()
        backed_up = [
            c["service_name"]
            for c in grounded_context
            if c.get("backup_availability") in {"available", "partial"}
        ]
        unbacked = [
            c["service_name"]
            for c in grounded_context
            if c.get("backup_availability") not in {"available", "partial"}
        ]

        claim_pattern = re.compile(
            r"\b(fail\s*over|failover|replicas?|hot\s+standby|warm\s+standby|standby\s+instances?|restore\s+from\s+backups?|snapshots?)\b",
            re.IGNORECASE,
        )
        negation_pattern = re.compile(
            r"\b(no|without|not|unavailable|none|missing|lacks?)\s+(verified\s+)?(available\s+)?(backups?|replicas?|standby|snapshots?)\b",
            re.IGNORECASE,
        )

        # Case 1: No affected service has verified backup/replica availability
        if not backed_up:
            has_claim = bool(claim_pattern.search(text))
            is_negated = bool(negation_pattern.search(text))
            if not text or (has_claim and not is_negated):
                reason = (
                    "Replaced unsupported overall_strategy: no affected service has verified backup or replica availability."
                    if has_claim and not is_negated
                    else None
                )
                return (
                    "Follow the dependency-ordered recovery sequence; no verified backups or replicas are available for the affected services.",
                    bool(reason),
                    reason,
                )
            return text, False, None

        # Case 2: Mixed backup availability — block universal claims ("all services", "every service", etc.)
        if unbacked:
            universal_pattern = re.compile(
                r"\b(all\s+(affected\s+)?services|every\s+service|all\s+applications|entire\s+(fleet|stack))\b",
                re.IGNORECASE,
            )
            if universal_pattern.search(text) and claim_pattern.search(text) and not negation_pattern.search(text):
                reason = (
                    f"Replaced universal replica claim in overall_strategy: {', '.join(unbacked)} lack verified backups."
                )
                return (
                    f"Follow the dependency-ordered recovery sequence. Verified backups/replicas are available only for: "
                    f"{', '.join(backed_up)}. No verified backup/replica is available for: {', '.join(unbacked)}.",
                    True,
                    reason,
                )

        return (
            text or "Follow the dependency-ordered recovery sequence based on verified service metadata.",
            False,
            None,
        )

    @staticmethod
    def _sanitize_ai_guidance(
        guidance: Optional[Dict[str, Any]], ctx: Dict[str, Any]
    ) -> tuple[Dict[str, Any], bool, Optional[str]]:
        """
        Deterministically post-validates LLM recovery guidance against registered service
        capabilities and verified backup/replica availability.
        """
        backup_avail = str(ctx.get("backup_availability") or "unavailable").lower()
        has_replica = bool(ctx.get("has_backup_replica", False))
        g = dict(guidance) if isinstance(guidance, dict) else {}

        seq_rationale = str(
            g.get("sequence_rationale")
            or f"Step {ctx['recovery_sequence']} ({ctx['priority_category']})."
        )
        workaround = str(g.get("continuity_workaround") or "").strip()

        if not has_replica or backup_avail == "unavailable":
            # Detect affirmative claims of replicas, backups, standbys, or snapshots
            # unless explicitly negated ("no replica", "no backup", "no standby", "unavailable").
            claim_pattern = re.compile(
                r"\b(fail\s*over|failover|replica|hot\s+standby|warm\s+standby|standby\s+instance|restore\s+from\s+backup|snapshot)\b",
                re.IGNORECASE,
            )
            negation_pattern = re.compile(
                r"\b(no|without|not|unavailable|none|missing|lacks?)\s+(verified\s+)?(available\s+)?(backup|replica|standby|snapshot)\b",
                re.IGNORECASE,
            )
            has_claim = bool(claim_pattern.search(workaround))
            is_negated = bool(negation_pattern.search(workaround))
            if not workaround or (has_claim and not is_negated):
                reason = (
                    "Replaced unsupported AI recovery claim: service has no verified backup or replica available."
                    if has_claim and not is_negated
                    else None
                )
                return (
                    {
                        "service_id": ctx["service_id"],
                        "sequence_rationale": seq_rationale,
                        "continuity_workaround": (
                            "No verified backup or replica is registered/available; "
                            "maintain degraded or queued operations until upstream recovery completes."
                        ),
                        "replica_note": backup_avail,
                    },
                    bool(reason),
                    reason,
                )

        if not workaround:
            workaround = (
                f"Use registered backup: {ctx['backup_info']}"
                if backup_avail == "available"
                else "Use partial backup with manual validation."
            )

        return (
            {
                "service_id": ctx["service_id"],
                "sequence_rationale": seq_rationale,
                "continuity_workaround": workaround,
                "replica_note": backup_avail,
            },
            False,
            None,
        )

    # ------------------------------------------------------------------
    # 6. Overview Dashboard Summary
    # ------------------------------------------------------------------

    @staticmethod
    async def get_overview(db: AsyncIOMotorDatabase, user_id: str) -> Dict[str, Any]:
        services = await DisasterRecoveryService.list_services(db, user_id)
        scenarios = await DisasterRecoveryService.list_scenarios(db, user_id)
        active_scenarios = [s for s in scenarios if s.get("status") in {"active", "monitoring"}]
        active_scenario_ids = [s["id"] for s in active_scenarios]
        affected_ids = set()
        for sc in active_scenarios:
            affected_ids.update(sc.get("affected_service_ids", []))
        critical_services = [s for s in services if s.get("business_impact") == "critical"]

        if active_scenario_ids:
            latest_recs = await db.recovery_recommendations.find(
                {
                    "user_id": user_id,
                    "is_historical": False,
                    "scenario_id": {"$in": active_scenario_ids},
                }
            ).sort("updated_at", -1).limit(10).to_list(length=10)
        else:
            latest_recs = []

        return {
            "total_services": len(services),
            "affected_services": len(affected_ids),
            "critical_services": len(critical_services),
            "active_scenarios": len(active_scenarios),
            "latest_recommendations": [_serialize(r) for r in latest_recs],
            "weights_config": dict(DEFAULT_PRIORITY_WEIGHTS),
        }

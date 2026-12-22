from collections import defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple


# Provisional configurable weights (single source of truth).
# These are initial assumptions, not validated business values, and can be adjusted here or via override.
DEFAULT_PRIORITY_WEIGHTS: Dict[str, float] = {
    "business_impact": 0.35,
    "dependency_impact": 0.25,
    "restoration_urgency": 0.20,
    "disaster_impact": 0.10,
    "recovery_feasibility": 0.10,
}


class DependencyCycleError(ValueError):
    """Raised when service dependencies form a cycle or self-dependency."""


class DRPrioritizer:
    """
    Explainable, rule-based weighted scoring and dependency-aware recovery sequencer.
    """

    def __init__(self, weights: Optional[Dict[str, float]] = None):
        self.weights = dict(weights or DEFAULT_PRIORITY_WEIGHTS)
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Priority weights must sum to 1.0, got {total:.4f}")

    @staticmethod
    def validate_dependencies(
        service_id: Optional[str],
        dependencies: List[str],
        all_services_by_id: Dict[str, Dict[str, Any]],
    ) -> None:
        """
        Validates that:
        1. No self-dependency exists.
        2. Every referenced dependency exists in the user's registry.
        3. Adding/updating these dependencies does not create a directed cycle.
        """
        if service_id and service_id in dependencies:
            raise DependencyCycleError("A service cannot depend on itself.")

        for dep_id in dependencies:
            if dep_id not in all_services_by_id:
                raise ValueError(f"Referenced dependency '{dep_id}' does not exist in your service registry.")

        if not service_id:
            return

        # Build adjacency list: upstream -> [dependents] or service -> [upstream_dependencies]
        adj: Dict[str, List[str]] = {
            sid: list(svc.get("dependencies") or [])
            for sid, svc in all_services_by_id.items()
        }
        adj[service_id] = list(dependencies)

        # Detect cycle reachable from service_id via DFS
        visiting: set[str] = set()
        visited: set[str] = set()

        def dfs(node: str) -> None:
            if node in visiting:
                raise DependencyCycleError(
                    f"Circular dependency detected involving service '{node}'."
                )
            if node in visited:
                return
            visiting.add(node)
            for upstream in adj.get(node, []):
                dfs(upstream)
            visiting.remove(node)
            visited.add(node)

        dfs(service_id)

    @staticmethod
    def compute_downstream_counts(services_by_id: Dict[str, Dict[str, Any]]) -> Dict[str, int]:
        """Counts how many distinct services directly or transitively depend on each service."""
        dependents_map: Dict[str, List[str]] = defaultdict(list)
        for sid, svc in services_by_id.items():
            for upstream in svc.get("dependencies") or []:
                if upstream in services_by_id:
                    dependents_map[upstream].append(sid)

        counts: Dict[str, int] = {}
        for sid in services_by_id:
            seen: set[str] = set()
            queue = deque(dependents_map.get(sid, []))
            while queue:
                cur = queue.popleft()
                if cur not in seen and cur != sid:
                    seen.add(cur)
                    queue.extend(dependents_map.get(cur, []))
            counts[sid] = len(seen)
        return counts

    @staticmethod
    def score_business_impact(service: Dict[str, Any]) -> Tuple[int, str]:
        impact = str(service.get("business_impact", "medium")).lower()
        rev = float(service.get("revenue_contribution_hourly") or 0.0)
        base_map = {"low": 1, "medium": 3, "high": 4, "critical": 5}
        score = base_map.get(impact, 3)
        if rev >= 10000 and score < 5:
            score = 5
        elif rev >= 2500 and score < 4:
            score = 4
        return score, f"Business impact '{impact}' with hourly revenue contribution ${rev:,.2f}/hr."

    @staticmethod
    def _safe_float(value: Any, default: float) -> float:
        """Safely coerce numeric fields from DB documents, handling None or malformed values."""
        if value is None:
            return default
        try:
            num = float(value)
            if num != num:  # NaN check
                return default
            return num
        except (TypeError, ValueError):
            return default

    @staticmethod
    def score_dependency_impact(downstream_count: int, service: Dict[str, Any]) -> Tuple[int, str]:
        if downstream_count >= 4:
            score = 5
        elif downstream_count >= 2:
            score = 4
        elif downstream_count == 1:
            score = 3
        else:
            score = 1
        return score, f"{downstream_count} downstream service(s) depend on this service."

    @staticmethod
    def score_restoration_urgency(rto_hours: Optional[float], est_hours: float) -> Tuple[int, str]:
        if rto_hours is not None and rto_hours <= 0.0:
            return 5, "RTO is 0.0h (zero-downtime target); immediate restoration required."
        if est_hours <= 0.0:
            return 1, f"Estimated restoration is {est_hours:.1f}h (instant failover); no RTO breach risk."

        rto_missing = rto_hours is None
        effective_rto = 4.0 if rto_missing else float(rto_hours)
        ratio = est_hours / effective_rto

        if ratio >= 1.25 or (effective_rto <= 1.0 and ratio >= 0.5):
            score = 5
        elif ratio >= 1.0 or (effective_rto <= 4.0 and ratio >= 0.25):
            score = 4
        elif ratio >= 0.75 or effective_rto <= 12.0:
            score = 3
        elif effective_rto <= 24.0:
            score = 2
        else:
            score = 1

        prefix = "RTO missing (using 4.0h baseline)" if rto_missing else f"RTO {effective_rto:.1f}h"
        return score, f"{prefix} vs estimated restoration {est_hours:.1f}h (ratio {ratio:.2f}x)."

    @staticmethod
    def score_disaster_impact(assessment: Optional[Dict[str, Any]]) -> Tuple[int, str]:
        if not assessment:
            return 3, "No specific assessment recorded yet; defaulting to moderate disaster impact."
        sev = str(assessment.get("damage_severity", "moderate")).lower()
        avail = str(assessment.get("availability", "down")).lower()
        sev_map = {"none": 1, "minor": 2, "moderate": 3, "severe": 4, "catastrophic": 5}
        score = sev_map.get(sev, 3)
        if avail == "down" and score < 4:
            score = min(5, score + 1)
        elif avail == "operational":
            score = 1
        return score, f"Damage severity '{sev}' with current availability '{avail}'."

    @staticmethod
    def score_recovery_feasibility(
        service: Dict[str, Any],
        assessment: Optional[Dict[str, Any]],
        est_cost: float,
    ) -> Tuple[int, str]:
        """
        Higher restoration cost does NOT automatically lower business priority;
        feasibility primarily reflects backup/replica readiness and practical recoverability.
        """
        has_backup = bool(service.get("has_backup_replica", False))
        backup_avail = str(
            (assessment or {}).get("backup_availability")
            or ("available" if has_backup else "unavailable")
        ).lower()

        if backup_avail == "available":
            score = 5
            reason = "Verified backup/replica is available for rapid restoration"
        elif backup_avail == "partial":
            score = 3
            reason = "Partial backup/replica available; manual reconciliation needed"
        else:
            score = 1
            reason = "No usable backup/replica available; full rebuild required"

        if est_cost > 0:
            reason += f" (estimated restoration cost ${est_cost:,.2f})."
        else:
            reason += "."
        return score, reason

    @staticmethod
    def priority_category(score: float) -> str:
        if score >= 4.2:
            return "Critical"
        if score >= 3.2:
            return "High"
        if score >= 2.2:
            return "Medium"
        return "Low"

    @staticmethod
    def build_temporary_alternatives(
        service: Dict[str, Any],
        backup_avail: str,
        rto_breach: bool,
    ) -> List[str]:
        alternatives: List[str] = []
        backup_text = (service.get("backup_arrangement") or "").strip()
        infra = str(service.get("infrastructure_type", "cloud"))
        if backup_avail == "available" and backup_text:
            alternatives.append(f"Fail over using registered backup arrangement: {backup_text}.")
        elif backup_avail == "partial":
            alternatives.append("Restore latest available partial backup in read-only or degraded mode while full recovery runs.")
        else:
            alternatives.append("No verified backup/replica registered; enable maintenance/queueing mode to buffer incoming requests.")

        if rto_breach:
            alternatives.append("Estimated restoration exceeds RTO: activate manual/degraded continuity workaround for dependent services.")
        if infra == "on_premises":
            alternatives.append("Evaluate temporary traffic redirection only if a pre-approved standby environment exists.")
        return alternatives

    def score_and_sequence(
        self,
        affected_services: List[Dict[str, Any]],
        all_services_by_id: Dict[str, Dict[str, Any]],
        assessments_by_service_id: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Computes weighted priority scores for all affected services, then orders them
        using dependency-aware topological prioritization (prerequisites before dependents,
        breaking ties by highest priority score).
        """
        downstream_counts = self.compute_downstream_counts(all_services_by_id)
        affected_ids = {s["id"] for s in affected_services}
        scored: Dict[str, Dict[str, Any]] = {}

        for svc in affected_services:
            sid = svc["id"]
            assessment = assessments_by_service_id.get(sid)
            raw_est_hours = (
                assessment.get("updated_restoration_hours")
                if assessment and assessment.get("updated_restoration_hours") is not None
                else svc.get("expected_restoration_hours")
            )
            raw_est_cost = (
                assessment.get("updated_restoration_cost")
                if assessment and assessment.get("updated_restoration_cost") is not None
                else svc.get("estimated_restoration_cost")
            )
            # Safe defaults for malformed/legacy DB records: 1.0h restore, $0 cost; distinguish missing RTO from explicit 0.0
            est_hours = max(0.0, self._safe_float(raw_est_hours, 1.0))
            est_cost = max(0.0, self._safe_float(raw_est_cost, 0.0))
            raw_rto = svc.get("rto_hours")
            rto_for_urgency: Optional[float] = None if raw_rto is None else max(0.0, self._safe_float(raw_rto, 4.0))
            rto_hours = 4.0 if rto_for_urgency is None else rto_for_urgency

            b_score, b_reason = self.score_business_impact(svc)
            d_score, d_reason = self.score_dependency_impact(downstream_counts.get(sid, 0), svc)
            u_score, u_reason = self.score_restoration_urgency(rto_for_urgency, est_hours)
            i_score, i_reason = self.score_disaster_impact(assessment)
            f_score, f_reason = self.score_recovery_feasibility(svc, assessment, est_cost)

            factor_details = [
                {
                    "factor": "business_impact",
                    "score": b_score,
                    "weight": self.weights["business_impact"],
                    "weighted_contribution": round(b_score * self.weights["business_impact"], 3),
                    "reason": b_reason,
                },
                {
                    "factor": "dependency_impact",
                    "score": d_score,
                    "weight": self.weights["dependency_impact"],
                    "weighted_contribution": round(d_score * self.weights["dependency_impact"], 3),
                    "reason": d_reason,
                },
                {
                    "factor": "restoration_urgency",
                    "score": u_score,
                    "weight": self.weights["restoration_urgency"],
                    "weighted_contribution": round(u_score * self.weights["restoration_urgency"], 3),
                    "reason": u_reason,
                },
                {
                    "factor": "disaster_impact",
                    "score": i_score,
                    "weight": self.weights["disaster_impact"],
                    "weighted_contribution": round(i_score * self.weights["disaster_impact"], 3),
                    "reason": i_reason,
                },
                {
                    "factor": "recovery_feasibility",
                    "score": f_score,
                    "weight": self.weights["recovery_feasibility"],
                    "weighted_contribution": round(f_score * self.weights["recovery_feasibility"], 3),
                    "reason": f_reason,
                },
            ]

            priority_score = round(sum(f["weighted_contribution"] for f in factor_details), 3)
            category = self.priority_category(priority_score)

            deps = [dep for dep in (svc.get("dependencies") or []) if dep in all_services_by_id]
            dep_names = [all_services_by_id[dep]["name"] for dep in deps]
            affected_upstreams = [dep for dep in deps if dep in affected_ids]
            backup_avail = str(
                (assessment or {}).get("backup_availability")
                or ("available" if svc.get("has_backup_replica") else "unavailable")
            ).lower()
            rto_breach = est_hours > rto_hours

            explanation = (
                f"{svc['name']} scored {priority_score:.2f}/5.00 ({category}). "
                f"Business impact {b_score}/5, dependency impact {d_score}/5 "
                f"({downstream_counts.get(sid, 0)} downstream), urgency {u_score}/5."
            )
            if affected_upstreams:
                up_names = ", ".join(all_services_by_id[u]["name"] for u in affected_upstreams)
                explanation += f" Must wait for affected upstream dependency: {up_names}."

            scored[sid] = {
                "service_id": sid,
                "service_name": svc["name"],
                "priority_category": category,
                "priority_score": priority_score,
                "factor_scores": factor_details,
                "priority_explanation": explanation,
                "dependencies": deps,
                "dependency_names": dep_names,
                "blocked_by_dependencies": len(affected_upstreams) > 0,
                "estimated_restoration_hours": round(est_hours, 2),
                "rto_hours": round(rto_hours, 2),
                "rto_breach_risk": rto_breach,
                "estimated_restoration_cost": round(est_cost, 2),
                "backup_info": svc.get("backup_arrangement") or "No backup arrangement registered",
                "backup_availability": backup_avail,
                "temporary_alternatives": self.build_temporary_alternatives(svc, backup_avail, rto_breach),
                "_affected_upstreams": set(affected_upstreams),
            }

        # Dependency-aware topological sequencing:
        # At each step, pick the ready service (all affected upstreams already scheduled)
        # with the highest priority_score.
        ordered: List[Dict[str, Any]] = []
        remaining = set(scored.keys())
        scheduled: set[str] = set()

        while remaining:
            ready = [
                sid for sid in remaining
                if scored[sid]["_affected_upstreams"].issubset(scheduled)
            ]
            if not ready:
                # Defensive fallback if pre-existing data had a cycle
                ready = list(remaining)

            ready.sort(
                key=lambda sid: (
                    -scored[sid]["priority_score"],
                    -downstream_counts.get(sid, 0),
                    scored[sid]["service_name"].lower(),
                )
            )
            chosen_id = ready[0]
            remaining.remove(chosen_id)
            scheduled.add(chosen_id)

            item = dict(scored[chosen_id])
            item.pop("_affected_upstreams", None)
            item["recovery_sequence"] = len(ordered) + 1
            ordered.append(item)

        return ordered

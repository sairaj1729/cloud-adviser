import pytest
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from mongomock_motor import AsyncMongoMockClient

from app.schemas.disaster_recovery import (
    BusinessServiceCreate,
    BusinessServiceUpdate,
    DisasterAssessmentUpsert,
    DisasterScenarioCreate,
)
from app.services.dr_prioritizer import DEFAULT_PRIORITY_WEIGHTS, DRPrioritizer
from app.services.dr_service import DisasterRecoveryService


USER_A = {"id": "user_a_001", "email": "alice@example.com", "name": "Alice"}
USER_B = {"id": "user_b_002", "email": "bob@example.com", "name": "Bob"}


@pytest.mark.anyio
async def test_service_registration_update_and_dependency_validation():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    db_svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Inventory Database",
            description="Primary PostgreSQL cluster",
            infrastructure_type="cloud",
            provider="AWS",
            business_impact="critical",
            revenue_contribution_hourly=12000.0,
            dependencies=[],
            rto_hours=1.0,
            expected_restoration_hours=0.5,
            estimated_restoration_cost=1200.0,
            backup_arrangement="Multi-region read replica in us-west-2",
            has_backup_replica=True,
        ),
    )
    assert db_svc["name"] == "Inventory Database"
    assert db_svc["created_at"] is not None

    # Update service
    updated = await DisasterRecoveryService.update_service(
        db, USER_A["id"], db_svc["id"], BusinessServiceUpdate(rto_hours=2.0)
    )
    assert updated["rto_hours"] == 2.0

    # Invalid dependency should fail with 400
    with pytest.raises(HTTPException) as exc:
        await DisasterRecoveryService.create_service(
            db,
            USER_A["id"],
            BusinessServiceCreate(
                name="Broken Web",
                infrastructure_type="cloud",
                business_impact="high",
                dependencies=["nonexistent-id"],
                rto_hours=4.0,
                expected_restoration_hours=2.0,
            ),
        )
    assert exc.value.status_code == 400


@pytest.mark.anyio
async def test_circular_and_self_dependency_detection():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc_a = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Service A", rto_hours=2.0, expected_restoration_hours=1.0),
    )
    svc_b = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Service B", dependencies=[svc_a["id"]], rto_hours=2.0, expected_restoration_hours=1.0),
    )

    # Self dependency
    with pytest.raises(HTTPException) as self_exc:
        await DisasterRecoveryService.update_service(
            db, USER_A["id"], svc_a["id"], BusinessServiceUpdate(dependencies=[svc_a["id"]])
        )
    assert self_exc.value.status_code == 400
    assert "itself" in self_exc.value.detail.lower()

    # Cycle A -> B -> A
    with pytest.raises(HTTPException) as cycle_exc:
        await DisasterRecoveryService.update_service(
            db, USER_A["id"], svc_a["id"], BusinessServiceUpdate(dependencies=[svc_b["id"]])
        )
    assert cycle_exc.value.status_code == 400
    assert "circular" in cycle_exc.value.detail.lower()


@pytest.mark.anyio
async def test_dependency_aware_sequencing_and_recalculation():
    """
    Scenario:
    - Inventory Database (critical, backup replica available)
    - Website (depends on Inventory Database)
    - Order Processing (critical, high revenue, depends on Website)
    Even if Order Processing has high business impact, Inventory Database -> Website -> Order Processing
    must be respected in recovery_sequence.
    """
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    inv_db = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Inventory Database",
            infrastructure_type="cloud",
            provider="AWS",
            business_impact="critical",
            revenue_contribution_hourly=8000.0,
            dependencies=[],
            rto_hours=2.0,
            expected_restoration_hours=1.5,
            estimated_restoration_cost=5000.0,
            backup_arrangement="Automated cross-region replica",
            has_backup_replica=True,
        ),
    )
    website = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Website",
            infrastructure_type="cloud",
            provider="AWS",
            business_impact="high",
            revenue_contribution_hourly=5000.0,
            dependencies=[inv_db["id"]],
            rto_hours=4.0,
            expected_restoration_hours=2.0,
            estimated_restoration_cost=800.0,
            has_backup_replica=True,
        ),
    )
    orders = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Order Processing",
            infrastructure_type="on_premises",
            business_impact="critical",
            revenue_contribution_hourly=15000.0,
            dependencies=[website["id"]],
            rto_hours=1.0,
            expected_restoration_hours=1.0,
            estimated_restoration_cost=1200.0,
            has_backup_replica=False,
        ),
    )

    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Primary Region Outage",
            disaster_type="Infrastructure Failure",
            location="us-east-1",
            description="Power and network loss affecting DB, Web, and On-Prem Orders",
            affected_service_ids=[orders["id"], website["id"], inv_db["id"]],
        ),
    )

    recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    assert [r["service_name"] for r in recs] == ["Inventory Database", "Website", "Order Processing"]
    assert [r["recovery_sequence"] for r in recs] == [1, 2, 3]
    assert recs[0]["blocked_by_dependencies"] is False
    assert recs[1]["blocked_by_dependencies"] is True

    # Verify weighted score math on Inventory Database
    db_rec = recs[0]
    expected_score = round(sum(f["score"] * f["weight"] for f in db_rec["factor_scores"]), 3)
    assert db_rec["priority_score"] == expected_score

    # Update assessment: Database restoration time now exceeds RTO (5h > 2h) and backup becomes partial
    await DisasterRecoveryService.upsert_assessment(
        db,
        USER_A["id"],
        scenario["id"],
        DisasterAssessmentUpsert(
            service_id=inv_db["id"],
            damage_severity="catastrophic",
            availability="down",
            backup_availability="partial",
            updated_restoration_hours=5.0,
            updated_restoration_cost=9500.0,
            notes="Primary replica degraded; partial snapshot recovery in progress",
        ),
    )
    # Upserting again for same service must NOT create duplicate assessment
    await DisasterRecoveryService.upsert_assessment(
        db,
        USER_A["id"],
        scenario["id"],
        DisasterAssessmentUpsert(
            service_id=inv_db["id"],
            damage_severity="catastrophic",
            availability="down",
            backup_availability="partial",
            updated_restoration_hours=5.5,
            updated_restoration_cost=9500.0,
            notes="Updated estimate to 5.5h",
        ),
    )
    assessments = await DisasterRecoveryService.list_assessments(db, USER_A["id"], scenario["id"])
    assert len(assessments) == 1

    updated_recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    updated_db_rec = next(r for r in updated_recs if r["service_id"] == inv_db["id"])
    assert updated_db_rec["rto_breach_risk"] is True
    assert updated_db_rec["estimated_restoration_hours"] == 5.5
    assert updated_db_rec["backup_availability"] == "partial"

    # Historical recommendations were preserved
    all_recs = await DisasterRecoveryService.list_recommendations(
        db, USER_A["id"], scenario_id=scenario["id"], include_historical=True
    )
    assert len(all_recs) > len(updated_recs)
    assert any(r["is_historical"] is True for r in all_recs)


def test_weight_configuration_and_cost_does_not_lower_business_priority():
    # Invalid weights must raise ValueError
    with pytest.raises(ValueError):
        DRPrioritizer(weights={**DEFAULT_PRIORITY_WEIGHTS, "business_impact": 0.9})

    # Custom weights work cleanly
    custom = DRPrioritizer(
        weights={
            "business_impact": 0.50,
            "dependency_impact": 0.20,
            "restoration_urgency": 0.10,
            "disaster_impact": 0.10,
            "recovery_feasibility": 0.10,
        }
    )
    svc = {
        "id": "s1",
        "name": "Expensive Critical DB",
        "business_impact": "critical",
        "revenue_contribution_hourly": 20000.0,
        "dependencies": [],
        "rto_hours": 1.0,
        "expected_restoration_hours": 1.0,
        "estimated_restoration_cost": 500000.0,
        "has_backup_replica": True,
        "backup_arrangement": "Hot standby",
    }
    res = custom.score_and_sequence([svc], {"s1": svc}, {})
    # High restoration cost did NOT lower feasibility (backup available -> 5/5) or business priority
    assert res[0]["priority_score"] >= 4.0
    feas = next(f for f in res[0]["factor_scores"] if f["factor"] == "recovery_feasibility")
    assert feas["score"] == 5


@pytest.mark.anyio
async def test_user_isolation_and_recommendation_approval_tracking():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="User A App", rto_hours=4.0, expected_restoration_hours=2.0),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="User A Incident",
            disaster_type="Flood",
            location="DC-1",
            affected_service_ids=[svc["id"]],
        ),
    )

    # User B cannot access User A's service or scenario
    assert await DisasterRecoveryService.list_services(db, USER_B["id"]) == []
    with pytest.raises(HTTPException) as exc:
        await DisasterRecoveryService.get_scenario(db, USER_B["id"], scenario["id"])
    assert exc.value.status_code == 404

    recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    rec_id = recs[0]["id"]

    # User B cannot approve User A's recommendation
    with pytest.raises(HTTPException) as exc_dec:
        await DisasterRecoveryService.decide_recommendation(db, USER_B["id"], rec_id, "approved", "hijack", USER_B)
    assert exc_dec.value.status_code == 404

    # User A approves (tracking only)
    decided = await DisasterRecoveryService.decide_recommendation(
        db, USER_A["id"], rec_id, "approved", "Approved by DR lead", USER_A
    )
    assert decided["decision_status"] == "approved"
    assert decided["tracking_only"] is True
    assert decided["decided_by"]["user_id"] == USER_A["id"]
    assert decided["decided_at"] is not None


@pytest.mark.anyio
async def test_ai_assisted_evaluation_grounded_without_inventing_backups():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="On-Prem Legacy ERP",
            infrastructure_type="on_premises",
            business_impact="high",
            rto_hours=4.0,
            expected_restoration_hours=6.0,
            has_backup_replica=False,
            backup_arrangement="",
        ),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="DC Power Outage",
            disaster_type="Infrastructure Failure",
            location="HQ Server Room",
            affected_service_ids=[svc["id"]],
        ),
    )

    mock_llm = AsyncMock()
    mock_llm.provider_name = "mock"
    mock_llm.model_name = "mock-finops-v1"

    with patch(
        "app.services.dr_service.LLMProviderFactory.generate_with_failover",
        return_value=({"action": "STOP"}, mock_llm),
    ):
        result = await DisasterRecoveryService.evaluate_scenario_with_ai(db, USER_A["id"], scenario["id"])

    rec = result["recommendations"][0]
    assert rec["ai_evaluation"]["advisory_only"] is True
    assert rec["ai_evaluation"]["guidance"]["replica_note"] == "unavailable"
    assert "no replica available" in rec["ai_evaluation"]["guidance"]["continuity_workaround"].lower()


@pytest.mark.anyio
async def test_delete_service_cleans_dependencies_and_stale_recommendations():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    db_svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Core DB", business_impact="critical", rto_hours=1.0, expected_restoration_hours=1.0),
    )
    web_svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Web Frontend",
            business_impact="high",
            dependencies=[db_svc["id"]],
            rto_hours=4.0,
            expected_restoration_hours=2.0,
        ),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Zone Failure",
            disaster_type="Infrastructure Failure",
            location="us-east-1a",
            affected_service_ids=[db_svc["id"], web_svc["id"]],
        ),
    )

    # Delete Core DB
    await DisasterRecoveryService.delete_service(db, USER_A["id"], db_svc["id"])

    # Web Frontend dependency list no longer references deleted Core DB
    updated_web = await DisasterRecoveryService.get_service(db, USER_A["id"], web_svc["id"])
    assert updated_web["dependencies"] == []

    # Active recommendations no longer contain deleted Core DB; only Web Frontend remains
    active_recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    assert [r["service_id"] for r in active_recs] == [web_svc["id"]]
    assert active_recs[0]["recovery_sequence"] == 1

    # Historical recommendations for deleted Core DB are preserved
    all_recs = await DisasterRecoveryService.list_recommendations(
        db, USER_A["id"], scenario_id=scenario["id"], include_historical=True
    )
    assert any(r["service_id"] == db_svc["id"] and r["is_historical"] is True for r in all_recs)


@pytest.mark.anyio
async def test_historical_recommendation_cannot_be_decided():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Checkout API", rto_hours=2.0, expected_restoration_hours=1.0),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="API Outage",
            disaster_type="Infrastructure Failure",
            location="us-east-1",
            affected_service_ids=[svc["id"]],
        ),
    )
    first_recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    old_rec_id = first_recs[0]["id"]

    # Recalculate via assessment update -> marks old_rec_id as historical
    await DisasterRecoveryService.upsert_assessment(
        db,
        USER_A["id"],
        scenario["id"],
        DisasterAssessmentUpsert(
            service_id=svc["id"],
            damage_severity="severe",
            availability="down",
            backup_availability="available",
            updated_restoration_hours=3.0,
        ),
    )

    # Attempting to approve/reject old historical recommendation must return HTTP 400
    with pytest.raises(HTTPException) as exc:
        await DisasterRecoveryService.decide_recommendation(
            db, USER_A["id"], old_rec_id, "approved", "Stale approval", USER_A
        )
    assert exc.value.status_code == 400

    # Active recommendation still works normally
    current_recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=scenario["id"])
    decided = await DisasterRecoveryService.decide_recommendation(
        db, USER_A["id"], current_recs[0]["id"], "approved", "Current plan approved", USER_A
    )
    assert decided["decision_status"] == "approved"


def test_prioritizer_none_values_instant_failover_and_leaf_dependency_scoring():
    prioritizer = DRPrioritizer()

    # 1. Explicit None values in raw DB dict must not crash
    malformed_svc = {
        "id": "malformed-1",
        "name": "Legacy Service",
        "business_impact": "medium",
        "revenue_contribution_hourly": None,
        "dependencies": [],
        "rto_hours": None,
        "expected_restoration_hours": None,
        "estimated_restoration_cost": None,
        "has_backup_replica": False,
    }
    res_malformed = prioritizer.score_and_sequence([malformed_svc], {"malformed-1": malformed_svc}, {})
    assert len(res_malformed) == 1
    assert 1.0 <= res_malformed[0]["priority_score"] <= 5.0

    # 2. Instant failover (est_hours == 0.0) with tight RTO (1.0h) must get urgency 1
    urgency_instant, _ = prioritizer.score_restoration_urgency(rto_hours=1.0, est_hours=0.0)
    assert urgency_instant == 1

    # Comfortable RTO headroom (48h RTO vs 2h restore) -> urgency 1
    urgency_comfortable, _ = prioritizer.score_restoration_urgency(rto_hours=48.0, est_hours=2.0)
    assert urgency_comfortable == 1

    # Tight RTO (1h RTO vs 0.8h restore) -> urgency 5
    urgency_tight, _ = prioritizer.score_restoration_urgency(rto_hours=1.0, est_hours=0.8)
    assert urgency_tight == 5

    # Zero RTO (0.0h) -> urgency 5 even if est_hours is 0.0
    urgency_zero_rto, _ = prioritizer.score_restoration_urgency(rto_hours=0.0, est_hours=0.0)
    assert urgency_zero_rto == 5

    # Missing RTO (None) is distinct from zero RTO and uses 4.0h baseline
    urgency_missing_rto, missing_msg = prioritizer.score_restoration_urgency(rto_hours=None, est_hours=2.0)
    assert urgency_missing_rto == 4
    assert "baseline" in missing_msg.lower()

    # Actual RTO breach still gets urgency 5
    urgency_breach, _ = prioritizer.score_restoration_urgency(rto_hours=1.0, est_hours=2.0)
    assert urgency_breach == 5

    # 3. Leaf service depending on upstream has 0 downstream dependents -> dependency_impact score == 1
    upstream = {"id": "up", "name": "Upstream DB", "dependencies": [], "rto_hours": 2.0, "expected_restoration_hours": 1.0}
    leaf = {"id": "leaf", "name": "Leaf Worker", "dependencies": ["up"], "rto_hours": 4.0, "expected_restoration_hours": 1.0}
    seq = prioritizer.score_and_sequence([leaf, upstream], {"up": upstream, "leaf": leaf}, {})
    leaf_rec = next(r for r in seq if r["service_id"] == "leaf")
    dep_factor = next(f for f in leaf_rec["factor_scores"] if f["factor"] == "dependency_impact")
    assert dep_factor["score"] == 1


@pytest.mark.anyio
async def test_ai_post_validation_sanitizes_hallucinated_replica_claim():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Standalone On-Prem App",
            infrastructure_type="on_premises",
            business_impact="high",
            rto_hours=4.0,
            expected_restoration_hours=6.0,
            has_backup_replica=False,
            backup_arrangement="",
        ),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Server Room Flood",
            disaster_type="Flood",
            location="HQ",
            affected_service_ids=[svc["id"]],
        ),
    )

    # Simulate a live LLM hallucinating an available replica
    mock_llm = AsyncMock()
    mock_llm.provider_name = "openrouter"
    mock_llm.model_name = "google/gemini-2.5-flash"
    hallucinated_response = {
        "overall_strategy": "Restore critical apps first.",
        "service_guidance": [
            {
                "service_id": svc["id"],
                "sequence_rationale": "Step 1",
                "continuity_workaround": "Failover immediately to the hot standby replica in secondary region.",
                "replica_note": "available",
            }
        ],
    }

    with patch(
        "app.services.dr_service.LLMProviderFactory.generate_with_failover",
        return_value=(hallucinated_response, mock_llm),
    ):
        result = await DisasterRecoveryService.evaluate_scenario_with_ai(db, USER_A["id"], scenario["id"])

    rec = result["recommendations"][0]
    assert rec["ai_evaluation"]["sanitized"] is True
    assert "no verified backup or replica" in rec["ai_evaluation"]["guidance"]["continuity_workaround"].lower()
    assert rec["ai_evaluation"]["guidance"]["replica_note"] == "unavailable"


@pytest.mark.anyio
async def test_scenario_status_update_and_recalculation():
    from app.schemas.disaster_recovery import DisasterScenarioUpdate

    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Billing API", rto_hours=2.0, expected_restoration_hours=1.0),
    )
    scenario = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Network Partition",
            disaster_type="Infrastructure Failure",
            location="eu-west-1",
            status="active",
            affected_service_ids=[svc["id"]],
        ),
    )
    assert scenario["status"] == "active"

    contained = await DisasterRecoveryService.update_scenario(
        db, USER_A["id"], scenario["id"], DisasterScenarioUpdate(status="contained")
    )
    assert contained["status"] == "contained"

    resolved = await DisasterRecoveryService.update_scenario(
        db, USER_A["id"], scenario["id"], DisasterScenarioUpdate(status="resolved")
    )
    assert resolved["status"] == "resolved"


@pytest.mark.anyio
async def test_ai_overall_strategy_sanitized_when_no_backups_and_mixed_backups():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    # Case 1: Single service with NO verified backups
    unbacked = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Unbacked Legacy DB",
            infrastructure_type="on_premises",
            business_impact="critical",
            rto_hours=2.0,
            expected_restoration_hours=6.0,
            has_backup_replica=False,
            backup_arrangement="",
        ),
    )
    sc_none = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Unbacked Outage",
            disaster_type="Fire",
            location="DC-1",
            affected_service_ids=[unbacked["id"]],
        ),
    )

    mock_llm = AsyncMock()
    mock_llm.provider_name = "openrouter"
    mock_llm.model_name = "google/gemini-2.5-flash"
    hallucinated = {
        "overall_strategy": "Fail over immediately to cross-region read replicas and restore from snapshots.",
        "service_guidance": [
            {
                "service_id": unbacked["id"],
                "sequence_rationale": "Step 1",
                "continuity_workaround": "Use secondary replica.",
                "replica_note": "available",
            }
        ],
    }
    with patch("app.services.dr_service.LLMProviderFactory.generate_with_failover", return_value=(hallucinated, mock_llm)):
        res_none = await DisasterRecoveryService.evaluate_scenario_with_ai(db, USER_A["id"], sc_none["id"])

    assert res_none["sanitized"] is True
    assert "no verified backups or replicas" in res_none["overall_strategy"].lower()
    assert res_none["recommendations"][0]["ai_evaluation"]["sanitized"] is True

    # Case 2: Mixed backup availability across affected services
    backed = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Backed Cloud API",
            infrastructure_type="cloud",
            provider="AWS",
            business_impact="high",
            rto_hours=2.0,
            expected_restoration_hours=1.0,
            has_backup_replica=True,
            backup_arrangement="Multi-region standby",
        ),
    )
    sc_mixed = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Mixed Outage",
            disaster_type="Infrastructure Failure",
            location="Hybrid",
            affected_service_ids=[unbacked["id"], backed["id"]],
        ),
    )

    # 2a: Universal claim across "all services" should be sanitized
    universal_claim = {
        "overall_strategy": "All affected services can fail over to their replicas immediately.",
        "service_guidance": [
            {"service_id": unbacked["id"], "sequence_rationale": "Step 1", "continuity_workaround": "Queue writes.", "replica_note": "unavailable"},
            {"service_id": backed["id"], "sequence_rationale": "Step 2", "continuity_workaround": "Fail over to Multi-region standby.", "replica_note": "available"},
        ],
    }
    with patch("app.services.dr_service.LLMProviderFactory.generate_with_failover", return_value=(universal_claim, mock_llm)):
        res_univ = await DisasterRecoveryService.evaluate_scenario_with_ai(db, USER_A["id"], sc_mixed["id"])
    assert res_univ["sanitized"] is True
    assert "Backed Cloud API" in res_univ["overall_strategy"]
    assert "Unbacked Legacy DB" in res_univ["overall_strategy"]

    # 2b: Nuanced legitimate strategy should be preserved
    nuanced = {
        "overall_strategy": "Use standby for Backed Cloud API while queuing writes for Unbacked Legacy DB.",
        "service_guidance": [
            {"service_id": unbacked["id"], "sequence_rationale": "Step 1", "continuity_workaround": "Queue writes.", "replica_note": "unavailable"},
            {"service_id": backed["id"], "sequence_rationale": "Step 2", "continuity_workaround": "Use Multi-region standby.", "replica_note": "available"},
        ],
    }
    with patch("app.services.dr_service.LLMProviderFactory.generate_with_failover", return_value=(nuanced, mock_llm)):
        res_nuanced = await DisasterRecoveryService.evaluate_scenario_with_ai(db, USER_A["id"], sc_mixed["id"])
    assert res_nuanced["sanitized"] is False
    assert res_nuanced["overall_strategy"] == nuanced["overall_strategy"]


@pytest.mark.anyio
async def test_resolved_scenarios_excluded_from_overview_and_reopening_works():
    from app.schemas.disaster_recovery import DisasterScenarioUpdate

    client = AsyncMongoMockClient()
    db = client["test_dr"]

    svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Auth Service", business_impact="critical", rto_hours=1.0, expected_restoration_hours=1.0),
    )
    sc = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Auth Outage",
            disaster_type="Infrastructure Failure",
            location="us-east-1",
            status="active",
            affected_service_ids=[svc["id"]],
        ),
    )

    ov_active = await DisasterRecoveryService.get_overview(db, USER_A["id"])
    assert ov_active["active_scenarios"] == 1
    assert len(ov_active["latest_recommendations"]) == 1

    # Resolve scenario -> excluded from overview active_scenarios and latest_recommendations
    await DisasterRecoveryService.update_scenario(
        db, USER_A["id"], sc["id"], DisasterScenarioUpdate(status="resolved")
    )
    ov_resolved = await DisasterRecoveryService.get_overview(db, USER_A["id"])
    assert ov_resolved["active_scenarios"] == 0
    assert ov_resolved["latest_recommendations"] == []

    # Historical records preserved in MongoDB
    hist = await DisasterRecoveryService.list_recommendations(
        db, USER_A["id"], scenario_id=sc["id"], include_historical=True
    )
    assert any(r["is_historical"] is True for r in hist)

    # Reopen resolved scenario -> generates fresh active recommendations visible in overview
    await DisasterRecoveryService.update_scenario(
        db, USER_A["id"], sc["id"], DisasterScenarioUpdate(status="active")
    )
    ov_reopened = await DisasterRecoveryService.get_overview(db, USER_A["id"])
    assert ov_reopened["active_scenarios"] == 1
    assert len(ov_reopened["latest_recommendations"]) == 1
    assert ov_reopened["latest_recommendations"][0]["is_historical"] is False


@pytest.mark.anyio
async def test_delete_prerequisite_used_by_two_downstream_services():
    client = AsyncMongoMockClient()
    db = client["test_dr"]

    prereq = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Shared DB (P)", business_impact="critical", rto_hours=1.0, expected_restoration_hours=1.0),
    )
    d1 = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Service D1", dependencies=[prereq["id"]], business_impact="high", rto_hours=2.0, expected_restoration_hours=1.0),
    )
    d2 = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="Service D2", dependencies=[prereq["id"]], business_impact="medium", rto_hours=4.0, expected_restoration_hours=2.0),
    )
    sc = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Shared DB Outage",
            disaster_type="Infrastructure Failure",
            location="us-east-1",
            affected_service_ids=[prereq["id"], d1["id"], d2["id"]],
        ),
    )
    await DisasterRecoveryService.upsert_assessment(
        db,
        USER_A["id"],
        sc["id"],
        DisasterAssessmentUpsert(service_id=prereq["id"], damage_severity="severe", availability="down"),
    )

    await DisasterRecoveryService.delete_service(db, USER_A["id"], prereq["id"])

    # Both downstream services have clean dependencies
    d1_after = await DisasterRecoveryService.get_service(db, USER_A["id"], d1["id"])
    d2_after = await DisasterRecoveryService.get_service(db, USER_A["id"], d2["id"])
    assert d1_after["dependencies"] == []
    assert d2_after["dependencies"] == []

    # Scenario affected_service_ids and assessments are clean
    sc_after = await DisasterRecoveryService.get_scenario(db, USER_A["id"], sc["id"])
    assert set(sc_after["affected_service_ids"]) == {d1["id"], d2["id"]}
    assmts = await DisasterRecoveryService.list_assessments(db, USER_A["id"], sc["id"])
    assert all(a["service_id"] != prereq["id"] for a in assmts)

    # Active recommendations only include D1 and D2, re-sequenced 1 and 2
    active_recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=sc["id"])
    assert [r["service_id"] for r in active_recs] == [d1["id"], d2["id"]]
    assert [r["recovery_sequence"] for r in active_recs] == [1, 2]
    assert all(r["blocked_by_dependencies"] is False for r in active_recs)

    # Historical recommendations for P preserved
    all_recs = await DisasterRecoveryService.list_recommendations(
        db, USER_A["id"], scenario_id=sc["id"], include_historical=True
    )
    assert any(r["service_id"] == prereq["id"] and r["is_historical"] is True for r in all_recs)

import json
import os
import pytest
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.core.dependencies import get_current_user
from app.db.mongodb import get_database
from app.main import app
from app.schemas.disaster_recovery import BusinessServiceCreate, DisasterScenarioCreate
from app.services.dr_service import DisasterRecoveryService


USER_A = {"id": "bulk_user_a", "email": "a@example.com", "name": "User A"}
USER_B = {"id": "bulk_user_b", "email": "b@example.com", "name": "User B"}


@pytest.mark.anyio
async def test_valid_sample_json_import_order_independent_and_scenario_compatible():
    client = AsyncMongoMockClient()
    db = client["test_dr_bulk"]

    sample_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "sample_dr_services.json")
    )
    with open(sample_path, "r", encoding="utf-8") as f:
        items = json.load(f)

    summary = await DisasterRecoveryService.import_services(db, USER_A["id"], items)
    assert summary["total_received"] == 4
    assert summary["imported_count"] == 4
    assert summary["skipped_duplicates"] == 0
    assert summary["failed_count"] == 0

    services = await DisasterRecoveryService.list_services(db, USER_A["id"])
    assert len(services) == 4
    by_name = {s["name"]: s for s in services}

    # Customer Website appeared first in sample_dr_services.json, yet resolved Inventory Management & Payment Gateway IDs
    assert set(by_name["Customer Website"]["dependencies"]) == {
        by_name["Inventory Management"]["id"],
        by_name["Payment Gateway"]["id"],
    }
    assert by_name["Call Center"]["dependencies"] == [by_name["Customer Website"]["id"]]

    # Verify imported services work in scenario & prioritization engine
    sc = await DisasterRecoveryService.create_scenario(
        db,
        USER_A["id"],
        DisasterScenarioCreate(
            name="Imported Fleet Outage",
            disaster_type="Infrastructure Failure",
            location="Multi-Region",
            affected_service_ids=[s["id"] for s in services],
        ),
    )
    recs = await DisasterRecoveryService.list_recommendations(db, USER_A["id"], scenario_id=sc["id"])
    seq_names = [r["service_name"] for r in recs]
    assert seq_names.index("Inventory Management") < seq_names.index("Payment Gateway")
    assert seq_names.index("Payment Gateway") < seq_names.index("Customer Website")
    assert seq_names.index("Customer Website") < seq_names.index("Call Center")


@pytest.mark.anyio
async def test_duplicates_missing_fields_and_existing_db_dependencies():
    client = AsyncMongoMockClient()
    db = client["test_dr_bulk"]

    existing_db = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(
            name="Core Auth DB",
            infrastructure_type="cloud",
            provider="AWS",
            business_impact="critical",
            rto_hours=1.0,
            expected_restoration_hours=1.0,
        ),
    )

    batch = [
        # Valid, depends on existing DB service by name
        {
            "name": "Portal API",
            "infrastructure_type": "cloud",
            "provider": "AWS",
            "business_impact": "high",
            "dependencies": ["Core Auth DB"],
            "rto_hours": 2.0,
            "expected_restoration_hours": 1.0,
        },
        # Duplicate of existing DB service -> skipped, existing must NOT be overwritten
        {
            "name": "core auth db",
            "infrastructure_type": "on_premises",
            "business_impact": "low",
            "rto_hours": 99.0,
            "expected_restoration_hours": 10.0,
        },
        # Duplicate inside same batch -> skipped
        {
            "name": "Portal API",
            "infrastructure_type": "cloud",
            "rto_hours": 5.0,
            "expected_restoration_hours": 2.0,
        },
        # Missing required rto_hours & invalid business_impact -> failed
        {
            "name": "Broken Service",
            "business_impact": "extreme",
            "expected_restoration_hours": 1.0,
        },
        # Missing dependency reference -> failed
        {
            "name": "Orphan App",
            "dependencies": ["NonExistent Service"],
            "rto_hours": 4.0,
            "expected_restoration_hours": 2.0,
        },
    ]

    summary = await DisasterRecoveryService.import_services(db, USER_A["id"], batch)
    assert summary["total_received"] == 5
    assert summary["imported_count"] == 1
    assert summary["skipped_duplicates"] == 2
    assert summary["failed_count"] == 2

    # Existing service was NOT overwritten
    unchanged = await DisasterRecoveryService.get_service(db, USER_A["id"], existing_db["id"])
    assert unchanged["rto_hours"] == 1.0
    assert unchanged["infrastructure_type"] == "cloud"

    # Portal API resolved Core Auth DB id
    portal = summary["imported_services"][0]
    assert portal["dependencies"] == [existing_db["id"]]


@pytest.mark.anyio
async def test_circular_dependency_partial_failure_and_user_isolation():
    client = AsyncMongoMockClient()
    db = client["test_dr_bulk"]

    # User A registers a service
    user_a_svc = await DisasterRecoveryService.create_service(
        db,
        USER_A["id"],
        BusinessServiceCreate(name="User A Private DB", rto_hours=1.0, expected_restoration_hours=1.0),
    )

    # User B imports: one valid service, one circular pair (Cycle A <-> Cycle B), and one referencing User A's service
    batch_b = [
        {"name": "User B Standalone", "rto_hours": 3.0, "expected_restoration_hours": 1.0},
        {"name": "Cycle A", "dependencies": ["Cycle B"], "rto_hours": 2.0, "expected_restoration_hours": 1.0},
        {"name": "Cycle B", "dependencies": ["Cycle A"], "rto_hours": 2.0, "expected_restoration_hours": 1.0},
        {"name": "Cross Tenant", "dependencies": [user_a_svc["id"]], "rto_hours": 2.0, "expected_restoration_hours": 1.0},
    ]

    summary = await DisasterRecoveryService.import_services(db, USER_B["id"], batch_b)
    assert summary["total_received"] == 4
    assert summary["imported_count"] == 1
    assert summary["failed_count"] == 3
    assert summary["imported_services"][0]["name"] == "User B Standalone"

    # User A cannot see User B's imported service
    user_a_services = await DisasterRecoveryService.list_services(db, USER_A["id"])
    assert [s["name"] for s in user_a_services] == ["User A Private DB"]


def test_import_endpoint_multipart_file_and_invalid_json():
    mock_client = AsyncMongoMockClient()
    mock_db = mock_client["test_dr_http"]

    async def override_db():
        return mock_db

    async def override_user():
        return USER_A

    app.dependency_overrides[get_database] = override_db
    app.dependency_overrides[get_current_user] = override_user
    try:
        client = TestClient(app)

        # 1. Invalid JSON upload -> 400
        bad_resp = client.post(
            "/api/dr/services/import",
            files={"file": ("bad.json", b"{not valid json", "application/json")},
        )
        assert bad_resp.status_code == 400
        assert "invalid json" in bad_resp.json()["detail"].lower()

        # 2. Valid JSON upload with infra_type alias & partial error -> 200 summary
        payload = [
            {
                "name": "Edge Cache",
                "infra_type": "cloud",
                "provider": "Cloudflare",
                "rto_hours": 1.0,
                "expected_restoration_hours": 0.5,
            },
            {
                "name": "Invalid Item",
                "rto_hours": -5.0,
                "expected_restoration_hours": 1.0,
            },
        ]
        ok_resp = client.post(
            "/api/dr/services/import",
            files={"file": ("services.json", json.dumps(payload).encode("utf-8"), "application/json")},
        )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["total_received"] == 2
        assert body["imported_count"] == 1
        assert body["failed_count"] == 1

        # 3. Verify GET /api/dr/services returns persisted record
        list_resp = client.get("/api/dr/services")
        assert list_resp.status_code == 200
        assert [s["name"] for s in list_resp.json()] == ["Edge Cache"]
    finally:
        app.dependency_overrides.clear()

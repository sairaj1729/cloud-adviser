import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.dependencies import get_current_user
from app.db.mongodb import get_database
from app.schemas.disaster_recovery import (
    BulkServiceImportSummary,
    BusinessServiceCreate,
    BusinessServiceOut,
    BusinessServiceUpdate,
    DROverviewOut,
    DisasterAssessmentOut,
    DisasterAssessmentUpsert,
    DisasterScenarioCreate,
    DisasterScenarioOut,
    DisasterScenarioUpdate,
    RecommendationDecisionRequest,
    RecoveryRecommendationOut,
)
from app.services.dr_service import DisasterRecoveryService

router = APIRouter(prefix="/dr", tags=["Disaster Recovery"])


@router.get("/overview", response_model=DROverviewOut)
async def get_dr_overview(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.get_overview(db, current_user["id"])


# --- Business Services ---

@router.get("/services", response_model=List[BusinessServiceOut])
async def list_business_services(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.list_services(db, current_user["id"])


@router.post("/services", response_model=BusinessServiceOut, status_code=status.HTTP_201_CREATED)
async def create_business_service(
    payload: BusinessServiceCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.create_service(db, current_user["id"], payload)


@router.post("/services/import", response_model=BulkServiceImportSummary)
async def import_business_services(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    """
    Bulk import business services from a `.json` file upload (multipart/form-data)
    or a JSON request body (list of service objects or {"services": [...]}).
    """
    try:
        if file is not None:
            raw_bytes = await file.read()
            parsed = json.loads(raw_bytes.decode("utf-8"))
        else:
            parsed = await request.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON payload: {exc}",
        )

    if isinstance(parsed, dict) and isinstance(parsed.get("services"), list):
        items = parsed["services"]
    elif isinstance(parsed, list):
        items = parsed
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="JSON must be an array of business services or an object with a 'services' array.",
        )

    return await DisasterRecoveryService.import_services(db, current_user["id"], items)


@router.get("/services/{service_id}", response_model=BusinessServiceOut)
async def get_business_service(
    service_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.get_service(db, current_user["id"], service_id)


@router.patch("/services/{service_id}", response_model=BusinessServiceOut)
async def update_business_service(
    service_id: str,
    payload: BusinessServiceUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.update_service(db, current_user["id"], service_id, payload)


@router.delete("/services/{service_id}")
async def delete_business_service(
    service_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.delete_service(db, current_user["id"], service_id)


# --- Disaster Scenarios ---

@router.get("/scenarios", response_model=List[DisasterScenarioOut])
async def list_disaster_scenarios(
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.list_scenarios(db, current_user["id"])


@router.post("/scenarios", response_model=DisasterScenarioOut, status_code=status.HTTP_201_CREATED)
async def create_disaster_scenario(
    payload: DisasterScenarioCreate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.create_scenario(db, current_user["id"], payload)


@router.get("/scenarios/{scenario_id}", response_model=DisasterScenarioOut)
async def get_disaster_scenario(
    scenario_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.get_scenario(db, current_user["id"], scenario_id)


@router.patch("/scenarios/{scenario_id}", response_model=DisasterScenarioOut)
async def update_disaster_scenario(
    scenario_id: str,
    payload: DisasterScenarioUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.update_scenario(db, current_user["id"], scenario_id, payload)


# --- Disaster Assessments ---

@router.get("/scenarios/{scenario_id}/assessments", response_model=List[DisasterAssessmentOut])
async def list_scenario_assessments(
    scenario_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.list_assessments(db, current_user["id"], scenario_id)


@router.put("/scenarios/{scenario_id}/assessments", response_model=DisasterAssessmentOut)
async def upsert_scenario_assessment(
    scenario_id: str,
    payload: DisasterAssessmentUpsert,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.upsert_assessment(db, current_user["id"], scenario_id, payload)


# --- Recovery Recommendations & AI Evaluation ---

@router.get("/recommendations", response_model=List[RecoveryRecommendationOut])
async def list_recovery_recommendations(
    scenario_id: Optional[str] = Query(None),
    include_historical: bool = Query(False),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.list_recommendations(
        db, current_user["id"], scenario_id=scenario_id, include_historical=include_historical
    )


@router.post("/scenarios/{scenario_id}/recalculate", response_model=List[RecoveryRecommendationOut])
async def recalculate_scenario_recommendations(
    scenario_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.recalculate_recommendations(db, current_user["id"], scenario_id)


@router.post("/scenarios/{scenario_id}/ai-evaluate", response_model=Dict[str, Any])
async def ai_evaluate_scenario(
    scenario_id: str,
    provider: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.evaluate_scenario_with_ai(
        db, current_user["id"], scenario_id, provider_override=provider
    )


@router.patch("/recommendations/{recommendation_id}/decision", response_model=RecoveryRecommendationOut)
async def decide_recovery_recommendation(
    recommendation_id: str,
    payload: RecommendationDecisionRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    return await DisasterRecoveryService.decide_recommendation(
        db, current_user["id"], recommendation_id, payload.decision, payload.notes, current_user
    )

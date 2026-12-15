from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


InfrastructureType = Literal["cloud", "on_premises", "hybrid"]
BusinessImpactLevel = Literal["low", "medium", "high", "critical"]
ScenarioStatus = Literal["active", "monitoring", "contained", "resolved"]
DamageSeverity = Literal["none", "minor", "moderate", "severe", "catastrophic"]
ServiceAvailability = Literal["operational", "degraded", "down"]
BackupAvailability = Literal["available", "partial", "unavailable"]
RecommendationDecisionStatus = Literal["pending", "approved", "rejected"]


class BusinessServiceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    infrastructure_type: InfrastructureType = "cloud"
    provider: Optional[str] = Field(default=None, max_length=60)
    business_impact: BusinessImpactLevel = "medium"
    revenue_contribution_hourly: float = Field(default=0.0, ge=0.0)
    dependencies: List[str] = Field(default_factory=list, description="List of upstream service IDs this service depends on")
    rto_hours: float = Field(..., gt=0.0, description="Recovery Time Objective in hours")
    expected_restoration_hours: float = Field(..., ge=0.0, description="Baseline expected restoration time in hours")
    estimated_restoration_cost: float = Field(default=0.0, ge=0.0)
    backup_arrangement: str = Field(default="", max_length=500)
    has_backup_replica: bool = False


class BusinessServiceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    infrastructure_type: Optional[InfrastructureType] = None
    provider: Optional[str] = Field(default=None, max_length=60)
    business_impact: Optional[BusinessImpactLevel] = None
    revenue_contribution_hourly: Optional[float] = Field(default=None, ge=0.0)
    dependencies: Optional[List[str]] = None
    rto_hours: Optional[float] = Field(default=None, gt=0.0)
    expected_restoration_hours: Optional[float] = Field(default=None, ge=0.0)
    estimated_restoration_cost: Optional[float] = Field(default=None, ge=0.0)
    backup_arrangement: Optional[str] = Field(default=None, max_length=500)
    has_backup_replica: Optional[bool] = None


class BusinessServiceOut(BusinessServiceCreate):
    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime


class DisasterScenarioCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    disaster_type: str = Field(..., min_length=1, max_length=80)
    location: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1500)
    incident_start_time: Optional[datetime] = None
    status: ScenarioStatus = "active"
    affected_service_ids: List[str] = Field(..., min_length=1)


class DisasterScenarioUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    disaster_type: Optional[str] = Field(default=None, min_length=1, max_length=80)
    location: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1500)
    status: Optional[ScenarioStatus] = None
    affected_service_ids: Optional[List[str]] = None


class DisasterScenarioOut(DisasterScenarioCreate):
    id: str
    user_id: str
    created_at: datetime
    updated_at: datetime


class DisasterAssessmentUpsert(BaseModel):
    service_id: str
    damage_severity: DamageSeverity = "moderate"
    availability: ServiceAvailability = "down"
    backup_availability: BackupAvailability = "available"
    updated_restoration_hours: Optional[float] = Field(default=None, ge=0.0)
    updated_restoration_cost: Optional[float] = Field(default=None, ge=0.0)
    notes: str = Field(default="", max_length=1500)


class DisasterAssessmentOut(DisasterAssessmentUpsert):
    id: str
    scenario_id: str
    user_id: str
    created_at: datetime
    updated_at: datetime


class FactorScoreDetail(BaseModel):
    factor: str
    score: int = Field(..., ge=1, le=5)
    weight: float
    weighted_contribution: float
    reason: str


class RecoveryRecommendationOut(BaseModel):
    id: str
    scenario_id: str
    service_id: str
    service_name: str
    user_id: str
    recovery_sequence: int
    priority_category: Literal["Critical", "High", "Medium", "Low"]
    priority_score: float
    factor_scores: List[FactorScoreDetail]
    priority_explanation: str
    dependencies: List[str]
    dependency_names: List[str]
    blocked_by_dependencies: bool
    estimated_restoration_hours: float
    rto_hours: float
    rto_breach_risk: bool
    estimated_restoration_cost: float
    backup_info: str
    backup_availability: str
    temporary_alternatives: List[str]
    ai_evaluation: Optional[Dict[str, Any]] = None
    decision_status: RecommendationDecisionStatus = "pending"
    decision_notes: Optional[str] = None
    decided_by: Optional[Dict[str, Any]] = None
    decided_at: Optional[datetime] = None
    tracking_only: bool = True
    is_historical: bool = False
    created_at: datetime
    updated_at: datetime


class RecommendationDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: Optional[str] = Field(default=None, max_length=500)


class DROverviewOut(BaseModel):
    total_services: int
    affected_services: int
    critical_services: int
    active_scenarios: int
    latest_recommendations: List[RecoveryRecommendationOut]
    weights_config: Dict[str, float]


class ImportRecordError(BaseModel):
    index: int
    name: Optional[str] = None
    status: Literal["duplicate", "failed"]
    reasons: List[str]


class BulkServiceImportSummary(BaseModel):
    total_received: int
    imported_count: int
    skipped_duplicates: int
    failed_count: int
    imported_services: List[BusinessServiceOut] = Field(default_factory=list)
    errors: List[ImportRecordError] = Field(default_factory=list)

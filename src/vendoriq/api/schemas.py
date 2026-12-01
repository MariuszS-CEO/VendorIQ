"""Request and response bodies for the HTTP API (the OpenAPI contract)."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from vendoriq.engine.types import (
    AssuranceInput,
    ChangeExplanation,
    ControlStatus,
    CriticalityInput,
    Findings,
    Locations,
    PrivacyInput,
    Rating,
    ReviewStatus,
    ScoreResult,
    VendorProfile,
)

VendorStatus = Literal["onboarding", "active", "offboarding", "terminated"]


class LoginRequest(BaseModel):
    tenant: str = Field(min_length=1, max_length=64)
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    display_name: str
    role: str


class MeResponse(BaseModel):
    user: UserOut
    tenant_name: str
    is_sample: bool
    permissions: list[str]


class LoginResponse(MeResponse):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_at: datetime


class RegisterRow(BaseModel):
    id: uuid.UUID
    ref: str
    name: str
    service: str
    category: str
    business_owner: str
    status: str
    tier: int
    tier_label: str
    rating: Rating
    inherent: float
    residual: float
    residual_change: float | None
    components: dict[str, float]
    hq: str
    hq_name: str
    contract_status: str
    review_status: str
    renewal_date: date | None
    days_to_renewal: int | None
    flags: int
    escalations: int
    assessed_on: date
    next_reassessment: date | None
    reassessment_overdue: bool


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    assessed_on: date
    ruleset_id: str
    ruleset_version: str
    trigger: str
    note: str | None
    inherent: float
    residual: float
    rating: str
    tier: int


class ContractReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    review_status: str
    reviewer: str | None
    reviewed_on: date
    notes: str | None


class VendorDetail(BaseModel):
    id: uuid.UUID
    business_owner: str
    status: str
    profile: VendorProfile
    result: ScoreResult
    change: ChangeExplanation | None
    history: list[AssessmentOut]
    contract_reviews: list[ContractReviewOut]
    jurisdictions: dict[str, str]


class VendorCreate(BaseModel):
    profile: VendorProfile
    business_owner: str = ""
    status: VendorStatus = "active"


class VendorUpdate(BaseModel):
    """Partial update. Fields sent in a section are merged into that section; omitted fields are kept."""

    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    service: str | None = None
    category: str | None = None
    business_owner: str | None = None
    status: VendorStatus | None = None
    criticality: CriticalityInput | None = None
    locations: Locations | None = None
    privacy: PrivacyInput | None = None
    controls: dict[str, ControlStatus] | None = None
    assurance: AssuranceInput | None = None
    findings: Findings | None = None
    note: str | None = Field(default=None, max_length=1000, description="Recorded on the new assessment")


class ContractReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_status: ReviewStatus
    reviewer: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    status: Literal["executed", "in_negotiation", "expired", "none"] | None = None
    renewal_date: date | None = None
    clauses: list[str] | None = None


class HeatCell(BaseModel):
    likelihood: int
    impact: int
    count: int
    vendors: list[dict[str, Any]]


class HeatMap(BaseModel):
    basis: Literal["residual", "inherent"]
    cells: list[HeatCell]
    axis: dict[str, list[str]]
    notice: str


class Envelope(BaseModel):
    """Common wrapper for portfolio views: tenant context, as-of date and the methodology notice."""

    tenant: str
    is_sample: bool
    as_of: date
    ruleset: str
    notice: str
    data: Any

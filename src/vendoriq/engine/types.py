"""Typed inputs and outputs of the scoring framework.

A :class:`VendorProfile` is everything the model needs to know about one vendor at one point in time.
A :class:`ScoreResult` is the explainable output: component scores, the factors behind them, every rule
that fired, inherent and residual risk, tier, rating and heat-map coordinates.
"""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DataClassification = Literal["public", "internal", "confidential", "restricted"]
DataVolume = Literal["none", "lt_10k", "lt_100k", "lt_1m", "gt_1m"]
Integration = Literal["none", "sso", "api", "network"]
Substitutability = Literal["easy", "moderate", "hard"]
DataCategory = Literal[
    "contact", "account", "employee_hr", "location", "financial", "government_id", "health", "biometric", "children"
]
TransferMechanism = Literal["none", "scc", "adequacy", "bcr", "not_required"]
ContractStatus = Literal["executed", "in_negotiation", "expired", "none"]
ReviewStatus = Literal["not_started", "in_review", "changes_requested", "approved"]
ControlStatus = Literal["implemented", "partial", "missing", "not_assessed"]
Clause = Literal[
    "security_requirements",
    "breach_notification",
    "data_protection_addendum",
    "right_to_audit",
    "termination_assistance",
    "subprocessor_approval",
    "liability_cap",
    "cyber_insurance",
]
Rating = Literal["critical", "high", "medium", "low"]

CONTROL_DOMAINS: tuple[str, ...] = (
    "access_control",
    "vulnerability_management",
    "incident_response",
    "encryption",
    "logging_monitoring",
    "business_continuity",
    "secure_development",
    "governance",
    "subprocessor_management",
    "privacy_program",
)
CLAUSES: tuple[str, ...] = Clause.__args__  # type: ignore[attr-defined]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CriticalityInput(_Model):
    business_impact: int = Field(ge=1, le=5, description="1 negligible ... 5 severe / customer-facing outage")
    data_classification: DataClassification
    data_volume: DataVolume = "none"
    integration: Integration = "none"
    substitutability: Substitutability = "easy"


class Locations(_Model):
    hq: str = Field(min_length=2, max_length=8, description="Jurisdiction code from the country table")
    processing: list[str] = Field(default_factory=list)
    subprocessors: list[str] = Field(default_factory=list)


class PrivacyInput(_Model):
    data_categories: list[DataCategory] = Field(default_factory=list)
    has_dpa: bool = False
    transfer_mechanism: TransferMechanism = "not_required"
    retention_defined: bool = False
    breach_notice_hours: int | None = Field(default=None, ge=0)
    subprocessors_disclosed: bool = False
    sells_or_shares: bool = False


class ContractInput(_Model):
    status: ContractStatus = "none"
    effective_date: date | None = None
    renewal_date: date | None = None
    review_status: ReviewStatus = "not_started"
    last_reviewed: date | None = None
    reviewer: str | None = None
    clauses: list[Clause] = Field(default_factory=list, description="Clauses present in the signed contract")
    notes: str | None = None


class AssuranceInput(_Model):
    soc2_type2_date: date | None = Field(default=None, description="End of the most recent SOC 2 Type II period")
    iso27001_valid_until: date | None = None
    pentest_date: date | None = None
    questionnaire_completed: date | None = None


class Findings(_Model):
    critical: int = Field(default=0, ge=0)
    high: int = Field(default=0, ge=0)
    medium: int = Field(default=0, ge=0)
    low: int = Field(default=0, ge=0)


class VendorProfile(_Model):
    ref: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    service: str = ""
    category: str = "Other"
    criticality: CriticalityInput
    locations: Locations
    privacy: PrivacyInput = Field(default_factory=PrivacyInput)
    contract: ContractInput = Field(default_factory=ContractInput)
    controls: dict[str, ControlStatus] = Field(default_factory=dict)
    assurance: AssuranceInput = Field(default_factory=AssuranceInput)
    findings: Findings = Field(default_factory=Findings)


class Factor(BaseModel):
    key: str
    label: str
    value: str
    points: float
    weight: float
    contribution: float


class RuleHit(BaseModel):
    rule_id: str
    title: str
    target: str
    effect: Literal["add", "floor", "cap", "flag"]
    points: float
    before: float
    after: float
    rationale: str
    flag: str | None = None
    escalate: bool = False
    references: list[str] = Field(default_factory=list)

    @property
    def delta(self) -> float:
        return round(self.after - self.before, 1)


class Component(BaseModel):
    key: str
    label: str
    base: float
    score: float
    factors: list[Factor]
    adjustments: list[RuleHit] = Field(default_factory=list)


class HeatPosition(BaseModel):
    likelihood: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)


class ScoreResult(BaseModel):
    vendor_ref: str
    vendor_name: str
    ruleset_id: str
    ruleset_version: str
    as_of: date
    components: dict[str, Component]
    privacy_exposure: float
    privacy_safeguard_gap: float
    inherent: float
    safeguard_gap: float
    control_effectiveness: float
    residual_base: float
    residual: float
    rating: Rating
    tier: int
    tier_label: str
    residual_heat: HeatPosition
    inherent_heat: HeatPosition
    rules_fired: list[RuleHit]
    flags: list[str]
    escalations: list[str]
    next_reassessment: date | None
    summary: str
    facts: dict[str, Any] = Field(default_factory=dict, description="Facts the rules were evaluated against")


class ComponentDelta(BaseModel):
    key: str
    label: str
    before: float
    after: float
    delta: float


class InputChange(BaseModel):
    path: str
    before: Any
    after: Any


class ChangeExplanation(BaseModel):
    residual_before: float
    residual_after: float
    residual_delta: float
    rating_before: Rating
    rating_after: Rating
    components: list[ComponentDelta]
    rules_added: list[str]
    rules_cleared: list[str]
    input_changes: list[InputChange]
    narrative: str

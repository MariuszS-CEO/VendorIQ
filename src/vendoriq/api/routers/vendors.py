"""Vendor risk register: list, create, update, re-assess, contract review decisions and history."""

import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from vendoriq.api.deps import ContractReviewer, DbSession, VendorEditor, Viewer, get_scoped, record_audit
from vendoriq.api.models import Assessment, ContractReview, Vendor
from vendoriq.api.schemas import (
    AssessmentOut,
    ContractReviewIn,
    ContractReviewOut,
    RegisterRow,
    VendorCreate,
    VendorDetail,
    VendorUpdate,
)
from vendoriq.api.services.portfolio import VendorState, assess, engine_config, load_states, register_row
from vendoriq.engine.country import footprint
from vendoriq.engine.types import VendorProfile

router = APIRouter(prefix="/api/v1/vendors", tags=["vendor register"])


def _state(db: DbSession, tenant_id: uuid.UUID, vendor_id: uuid.UUID) -> VendorState:
    get_scoped(db, Vendor, vendor_id, tenant_id)
    states = load_states(db, tenant_id, vendor_id)
    if not states:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vendor has no assessment yet")
    return states[0]


def _detail(db: DbSession, s: VendorState) -> VendorDetail:
    _, table = engine_config()
    reviews = db.scalars(
        select(ContractReview)
        .where(ContractReview.vendor_id == s.vendor.id)
        .order_by(ContractReview.reviewed_on.desc(), ContractReview.created_at.desc())
    )
    return VendorDetail(
        id=s.vendor.id,
        business_owner=s.vendor.business_owner,
        status=s.vendor.status,
        profile=s.profile,
        result=s.result,
        change=s.change(),
        history=[AssessmentOut.model_validate(a) for a in s.history],
        contract_reviews=[ContractReviewOut.model_validate(r) for r in reviews],
        jurisdictions={code: table.get(code).name for code, _ in footprint(s.profile)},
    )


def _validate_jurisdictions(profile: VendorProfile) -> None:
    _, table = engine_config()
    for code, _ in footprint(profile):
        try:
            table.get(code)
        except KeyError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("", response_model=list[RegisterRow])
def list_vendors(
    principal: Viewer,
    db: DbSession,
    rating: Annotated[str | None, Query(pattern="^(critical|high|medium|low)$")] = None,
    tier: Annotated[int | None, Query(ge=1, le=4)] = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
) -> list[dict[str, Any]]:
    today = date.today()
    rows = [register_row(s, today) for s in load_states(db, principal.tenant_id)]
    if rating:
        rows = [r for r in rows if r["rating"] == rating]
    if tier:
        rows = [r for r in rows if r["tier"] == tier]
    if q:
        needle = q.lower()
        rows = [r for r in rows if needle in f"{r['ref']} {r['name']} {r['service']} {r['category']}".lower()]
    return sorted(rows, key=lambda r: -float(r["residual"]))


@router.post("", response_model=VendorDetail, status_code=status.HTTP_201_CREATED)
def create_vendor(body: VendorCreate, principal: VendorEditor, db: DbSession) -> VendorDetail:
    p = body.profile
    _validate_jurisdictions(p)
    if db.scalar(select(Vendor).where(Vendor.tenant_id == principal.tenant_id, Vendor.ref == p.ref)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Vendor {p.ref} already exists")
    vendor = Vendor(
        tenant_id=principal.tenant_id,
        ref=p.ref,
        name=p.name,
        service=p.service,
        category=p.category,
        business_owner=body.business_owner,
        status=body.status,
        profile=p.model_dump(mode="json"),
    )
    db.add(vendor)
    db.flush()
    a = assess(db, vendor, principal.tenant, trigger="created", user_id=principal.user.id)
    record_audit(db, principal, "vendor.created", "vendor", str(vendor.id), {"ref": p.ref, "residual": a.residual})
    db.commit()
    return _detail(db, _state(db, principal.tenant_id, vendor.id))


@router.get("/{vendor_id}", response_model=VendorDetail)
def get_vendor(vendor_id: uuid.UUID, principal: Viewer, db: DbSession) -> VendorDetail:
    return _detail(db, _state(db, principal.tenant_id, vendor_id))


@router.patch("/{vendor_id}", response_model=VendorDetail)
def update_vendor(vendor_id: uuid.UUID, body: VendorUpdate, principal: VendorEditor, db: DbSession) -> VendorDetail:
    """Update profile sections and re-assess. The response includes why the score moved."""
    vendor = get_scoped(db, Vendor, vendor_id, principal.tenant_id)
    changes = body.model_dump(exclude_unset=True, mode="json")
    note = changes.pop("note", None)
    profile = dict(vendor.profile)
    for key in ("name", "service", "category"):
        if key in changes:
            setattr(vendor, key, changes[key])
            profile[key] = changes.pop(key)
    for key in ("business_owner", "status"):
        if key in changes:
            setattr(vendor, key, changes.pop(key))
    for key, value in changes.items():  # merge each section so partial updates keep the other fields
        profile[key] = {**profile.get(key, {}), **value}
    validated = VendorProfile.model_validate(profile)
    _validate_jurisdictions(validated)
    vendor.profile = validated.model_dump(mode="json")
    a = assess(db, vendor, principal.tenant, trigger="profile_update", note=note, user_id=principal.user.id)
    record_audit(
        db,
        principal,
        "vendor.updated",
        "vendor",
        str(vendor.id),
        {"sections": sorted(body.model_fields_set - {"note"}), "residual": a.residual},
    )
    db.commit()
    return _detail(db, _state(db, principal.tenant_id, vendor.id))


@router.post("/{vendor_id}/contract-reviews", response_model=VendorDetail, status_code=status.HTTP_201_CREATED)
def record_contract_review(
    vendor_id: uuid.UUID, body: ContractReviewIn, principal: ContractReviewer, db: DbSession
) -> VendorDetail:
    """Record a contract review decision (and optional contract terms); the vendor is re-assessed."""
    vendor = get_scoped(db, Vendor, vendor_id, principal.tenant_id)
    today = date.today()
    profile = VendorProfile.model_validate(vendor.profile)
    contract = profile.contract.model_copy(
        update={
            "review_status": body.review_status,
            "last_reviewed": today,
            "reviewer": body.reviewer or principal.user.display_name,
        }
    )
    if body.status:
        contract.status = body.status
    if body.renewal_date:
        contract.renewal_date = body.renewal_date
    if body.clauses is not None:
        contract = contract.model_validate({**contract.model_dump(), "clauses": body.clauses})
    profile = profile.model_copy(update={"contract": contract})
    vendor.profile = VendorProfile.model_validate(profile.model_dump()).model_dump(mode="json")
    db.add(
        ContractReview(
            tenant_id=principal.tenant_id,
            vendor_id=vendor.id,
            review_status=body.review_status,
            reviewer=contract.reviewer,
            reviewed_on=today,
            notes=body.notes,
            created_by=principal.user.id,
        )
    )
    a = assess(db, vendor, principal.tenant, trigger="contract_review", note=body.notes, user_id=principal.user.id)
    record_audit(
        db,
        principal,
        "contract.reviewed",
        "vendor",
        str(vendor.id),
        {"review_status": body.review_status, "residual": a.residual},
    )
    db.commit()
    return _detail(db, _state(db, principal.tenant_id, vendor.id))


@router.post("/{vendor_id}/assess", response_model=VendorDetail, status_code=status.HTTP_201_CREATED)
def reassess(vendor_id: uuid.UUID, principal: VendorEditor, db: DbSession) -> VendorDetail:
    """Re-run the current ruleset against the current profile (e.g. after a ruleset upgrade)."""
    vendor = get_scoped(db, Vendor, vendor_id, principal.tenant_id)
    a = assess(db, vendor, principal.tenant, trigger="reassessment", user_id=principal.user.id)
    record_audit(db, principal, "vendor.assessed", "vendor", str(vendor.id), {"residual": a.residual})
    db.commit()
    return _detail(db, _state(db, principal.tenant_id, vendor.id))


@router.get("/{vendor_id}/assessments/{assessment_id}")
def get_assessment(vendor_id: uuid.UUID, assessment_id: uuid.UUID, principal: Viewer, db: DbSession) -> dict[str, Any]:
    """A stored assessment: the exact inputs and explained result at the time."""
    a = get_scoped(db, Assessment, assessment_id, principal.tenant_id)
    if a.vendor_id != vendor_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found")
    return {
        "id": str(a.id),
        "assessed_on": a.assessed_on.isoformat(),
        "trigger": a.trigger,
        "note": a.note,
        "profile": a.profile,
        "result": a.result,
    }

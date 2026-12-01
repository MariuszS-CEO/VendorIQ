"""Load the fictional Brightpath Cloud (sample) tenant: users, vendors and two assessment cycles."""

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from vendoriq.api.models import ContractReview, Tenant, User, Vendor
from vendoriq.api.security import hash_password
from vendoriq.api.services.portfolio import assess
from vendoriq.sample import sample_document, sample_vendors


def load_sample(db: Session, *, replace: bool = False, as_of: date | None = None) -> Tenant:
    doc = sample_document()
    spec = doc["tenant"]
    existing = db.scalar(select(Tenant).where(Tenant.slug == spec["slug"]))
    if existing is not None:
        if not replace:
            raise ValueError(f"Tenant '{spec['slug']}' already exists")
        if not existing.is_sample:
            raise ValueError(f"Tenant '{spec['slug']}' is not a sample tenant; refusing to replace it")
        db.execute(delete(Tenant).where(Tenant.id == existing.id))
        db.flush()
    tenant = Tenant(slug=spec["slug"], name=spec["name"], home_jurisdiction=spec["home_jurisdiction"], is_sample=True)
    db.add(tenant)
    db.flush()
    pw = hash_password(doc["sample_password"])
    for u in doc["users"]:
        db.add(
            User(
                tenant_id=tenant.id, email=u["email"], display_name=u["display_name"], role=u["role"], password_hash=pw
            )
        )
    for s in sample_vendors(as_of):
        p = s.profile
        vendor = Vendor(
            tenant_id=tenant.id,
            ref=p.ref,
            name=p.name,
            service=p.service,
            category=p.category,
            business_owner=s.business_owner,
            status=s.status,
            profile=p.model_dump(mode="json"),
        )
        db.add(vendor)
        db.flush()
        if s.previous is not None:
            assess(
                db,
                vendor,
                tenant,
                as_of=s.previous_assessed_on,
                trigger="sample",
                profile=s.previous,
                note="Prior assessment cycle (sample)",
            )
        assess(db, vendor, tenant, as_of=s.assessed_on, trigger="sample", note=s.previous_note)
        if p.contract.last_reviewed:
            db.add(
                ContractReview(
                    tenant_id=tenant.id,
                    vendor_id=vendor.id,
                    review_status=p.contract.review_status,
                    reviewer=p.contract.reviewer,
                    reviewed_on=p.contract.last_reviewed,
                    notes="Imported with the sample portfolio",
                )
            )
    db.commit()
    return tenant

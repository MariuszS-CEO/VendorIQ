"""Portfolio views (summary, heat map, country, privacy, contracts), the methodology, stateless scoring."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from sqlalchemy import select

from vendoriq.api.deps import AuditViewer, DbSession, Viewer
from vendoriq.api.models import AuditLog
from vendoriq.api.services import portfolio as views
from vendoriq.engine.scoring import COMPONENT_LABELS, DOMAIN_LABELS, score_vendor
from vendoriq.engine.types import ScoreResult, VendorProfile

router = APIRouter(prefix="/api/v1", tags=["portfolio"])


def _envelope(principal: Viewer, data: Any) -> dict[str, Any]:
    rs, _ = views.engine_config()
    return {
        "tenant": principal.tenant.name,
        "is_sample": principal.tenant.is_sample,
        "as_of": date.today(),
        "ruleset": f"{rs.id} {rs.version}",
        "notice": views.notice(),
        "data": data,
    }


@router.get("/portfolio/summary")
def portfolio_summary(principal: Viewer, db: DbSession) -> dict[str, Any]:
    return _envelope(principal, views.summary(views.load_states(db, principal.tenant_id), date.today()))


@router.get("/portfolio/heatmap")
def portfolio_heatmap(
    principal: Viewer, db: DbSession, basis: Annotated[Literal["residual", "inherent"], Query()] = "residual"
) -> dict[str, Any]:
    return _envelope(principal, views.heatmap(views.load_states(db, principal.tenant_id), basis))


@router.get("/portfolio/countries")
def portfolio_countries(principal: Viewer, db: DbSession) -> dict[str, Any]:
    return _envelope(principal, views.country_view(views.load_states(db, principal.tenant_id)))


@router.get("/portfolio/privacy")
def portfolio_privacy(principal: Viewer, db: DbSession) -> dict[str, Any]:
    return _envelope(principal, views.privacy_view(views.load_states(db, principal.tenant_id)))


@router.get("/portfolio/contracts")
def portfolio_contracts(principal: Viewer, db: DbSession) -> dict[str, Any]:
    return _envelope(principal, views.contract_view(views.load_states(db, principal.tenant_id), date.today()))


@router.get("/methodology")
def methodology(principal: Viewer) -> dict[str, Any]:
    """The active ruleset: weights, scales, bands and every rule, so the model is reviewable in the UI."""
    rs, table = views.engine_config()
    return {
        "ruleset": rs.model_dump(mode="json"),
        "components": COMPONENT_LABELS,
        "control_domains": DOMAIN_LABELS,
        "country_table": {"id": table.id, "version": table.version, "notice": table.notice},
        "notice": views.notice(),
    }


@router.post("/score", response_model=ScoreResult, tags=["scoring"])
def score(profile: VendorProfile, principal: Viewer, as_of: date | None = None) -> ScoreResult:
    """Score a vendor profile without storing it: what-if analysis or scoring from another system."""
    rs, table = views.engine_config()
    return score_vendor(profile, as_of or date.today(), rs, table, principal.tenant.home_jurisdiction)


@router.get("/audit-log")
def audit_log(
    principal: AuditViewer, db: DbSession, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.tenant_id == principal.tenant_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    return [
        {
            "at": r.created_at.isoformat(),
            "action": r.action,
            "entity": r.entity,
            "entity_id": r.entity_id,
            "detail": r.detail,
        }
        for r in rows
    ]

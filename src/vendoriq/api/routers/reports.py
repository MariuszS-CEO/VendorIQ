"""Executive report (JSON / Excel / PDF) and the GRC export."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Response

from vendoriq.api.deps import DbSession, Exporter, record_audit
from vendoriq.api.services.portfolio import load_states
from vendoriq.api.services.reporting import excel_report, executive_report, grc_export, pdf_report

router = APIRouter(prefix="/api/v1", tags=["reports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _filename(principal: Exporter, ext: str) -> str:
    return f'attachment; filename="vendoriq-executive-report-{principal.tenant.slug}-{date.today():%Y%m%d}.{ext}"'


@router.get("/reports/executive")
def executive(principal: Exporter, db: DbSession) -> dict[str, Any]:
    return executive_report(load_states(db, principal.tenant_id), principal.tenant, date.today())


@router.get("/reports/executive.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def executive_xlsx(principal: Exporter, db: DbSession) -> Response:
    body = excel_report(load_states(db, principal.tenant_id), principal.tenant, date.today())
    record_audit(db, principal, "report.exported", "report", None, {"format": "xlsx"})
    db.commit()
    return Response(body, media_type=XLSX, headers={"Content-Disposition": _filename(principal, "xlsx")})


@router.get("/reports/executive.pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def executive_pdf(principal: Exporter, db: DbSession) -> Response:
    body = pdf_report(load_states(db, principal.tenant_id), principal.tenant, date.today())
    record_audit(db, principal, "report.exported", "report", None, {"format": "pdf"})
    db.commit()
    return Response(body, media_type="application/pdf", headers={"Content-Disposition": _filename(principal, "pdf")})


@router.get("/exports/grc", tags=["integrations"])
def export_grc(principal: Exporter, db: DbSession) -> dict[str, Any]:
    """Vendor assessments as ``vendoriq.grc-export`` v1 JSON (see docs/grc-integration.md)."""
    data = grc_export(load_states(db, principal.tenant_id), principal.tenant, date.today())
    record_audit(db, principal, "export.grc", "report", None, {"vendors": len(data["vendors"])})
    db.commit()
    return data

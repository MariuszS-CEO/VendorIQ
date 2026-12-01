"""Executive report (JSON, Excel, PDF) and the integration-shaped GRC export.

All text is assembled from computed figures and rule metadata; nothing is free-form generated.
"""

import io
from datetime import UTC, date, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from vendoriq import __version__
from vendoriq.api.models import Tenant
from vendoriq.api.services.portfolio import (
    VendorState,
    contract_view,
    country_view,
    engine_config,
    heatmap,
    notice,
    privacy_view,
    register_row,
    summary,
)
from vendoriq.engine.types import CONTROL_DOMAINS

ACTIONS = {
    "CRY-001": "Obtain CRO sign-off or plan an exit from restricted-jurisdiction processing before renewal.",
    "PRV-001": "Execute a data processing agreement before more special-category data is shared.",
    "CNT-001": "Renew or terminate the contract and confirm return or deletion of our data.",
    "FND-001": "Track the open critical finding to closure against a dated remediation plan.",
    "CNT-002": "Close the contract review before the renewal date.",
    "CTL-002": "Request a current SOC 2 Type II report or ISO/IEC 27001 certificate.",
    "PRV-003": "Put a transfer mechanism (e.g. standard contractual clauses) in place.",
    "CTL-001": "Require MFA and least-privilege access for the integration.",
    "CNT-003": "Negotiate a right-to-audit clause at renewal.",
    "PRV-002": "Confirm consumer opt-out handling and restrict onward sharing in the DPA.",
    "CTL-003": "Issue the reassessment questionnaire for this tier.",
}
RATING_COLORS = {"critical": "B42318", "high": "E8590C", "medium": "F2B705", "low": "2F9E44"}


def actions(states: list[VendorState]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in states:
        r = s.result
        for h in r.rules_fired:
            if h.rule_id in ACTIONS:
                out.append(
                    {
                        "ref": r.vendor_ref,
                        "name": r.vendor_name,
                        "rule_id": h.rule_id,
                        "action": ACTIONS[h.rule_id],
                        "priority": "P1" if h.escalate else ("P2" if r.rating in ("critical", "high") else "P3"),
                        "residual": r.residual,
                        "owner": s.vendor.business_owner,
                    }
                )
    out.sort(key=lambda a: (a["priority"], -a["residual"], a["ref"]))
    return out


def executive_report(states: list[VendorState], tenant: Tenant, today: date) -> dict[str, Any]:
    s = summary(states, today)
    rs, _ = engine_config()
    reduction = round(100 * (1 - s["average_residual"] / s["average_inherent"]), 1) if s["average_inherent"] else 0.0
    r = s["by_rating"]
    headline = (
        f"{tenant.name} manages {s['vendors']} assessed vendors: {r['critical']} critical, {r['high']} high, "
        f"{r['medium']} medium and {r['low']} low residual risk. {len(s['escalations'])} escalation(s) need CRO "
        f"attention. Safeguards reduce average inherent risk from {s['average_inherent']} to {s['average_residual']} "
        f"({reduction}% lower); the tier-weighted residual index is {s['tier_weighted_residual']}. "
        f"{s['renewing_90d']} contract(s) renew within 90 days."
    )
    by_id = {str(st.vendor.id): st for st in states}
    top: list[dict[str, Any]] = []
    for row in s["top"]:
        res = by_id[str(row["id"])].result
        top.append(
            {
                **row,
                "summary": res.summary,
                "drivers": [
                    {"label": c.label, "score": c.score}
                    for c in sorted(res.components.values(), key=lambda c: -c.score)[:3]
                ],
                "rules": [h.rule_id for h in res.rules_fired],
            }
        )
    countries = country_view(states)
    privacy = privacy_view(states)
    contracts = contract_view(states, today)
    return {
        "title": "Third-Party Risk: Executive Report",
        "tenant": tenant.name,
        "is_sample": tenant.is_sample,
        "as_of": today.isoformat(),
        "ruleset": f"{rs.id} {rs.version}",
        "notice": notice(),
        "headline": headline,
        "kpis": {
            k: s[k]
            for k in (
                "vendors",
                "average_inherent",
                "average_residual",
                "tier_weighted_residual",
                "renewing_90d",
                "reassessments_overdue",
            )
        }
        | {"escalations": len(s["escalations"]), "risk_reduction_pct": reduction},
        "by_rating": s["by_rating"],
        "by_tier": s["by_tier"],
        "heatmap": heatmap(states, "residual"),
        "top_vendors": top,
        "escalations": s["escalations"],
        "actions": actions(states)[:10],
        "movers": s["movers"],
        "top_rules": s["top_rules"],
        "jurisdictions": [
            {k: j[k] for k in ("code", "name", "score", "restricted", "regime", "share_pct")}
            for j in countries["jurisdictions"][:4]
        ],
        "privacy_hotspots": privacy["vendors"][:3],
        "renewals": contracts["renewing_90d"],
    }


# --- Excel -------------------------------------------------------------------------------------------------

HEADER_FILL = PatternFill("solid", fgColor="0F2742")


def _sheet(wb: Workbook, title: str, header: list[str], rows: list[list[Any]], widths: list[int] | None = None) -> None:
    ws = wb.create_sheet(title)
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for row in rows:
        ws.append([_cell(v) for v in row])
    ws.freeze_panes = "A2"
    for i, w in enumerate(widths or [18] * len(header), start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _cell(v: Any) -> Any:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, date):
        return v.isoformat()
    return v


def excel_report(states: list[VendorState], tenant: Tenant, today: date) -> bytes:
    rep = executive_report(states, tenant, today)
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Summary"
    ws.append([rep["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    for line in (f"{rep['tenant']} - as of {rep['as_of']} - ruleset {rep['ruleset']}", rep["headline"], rep["notice"]):
        ws.append([line])
    ws.append([])
    ws.append(["Metric", "Value"])
    for k, v in rep["kpis"].items():
        ws.append([k.replace("_", " ").capitalize(), v])
    for rating, n in rep["by_rating"].items():
        ws.append([f"Vendors rated {rating}", n])
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 120
    for row in (2, 3, 4):
        ws.cell(row=row, column=1).alignment = Alignment(wrap_text=False)

    rows = sorted((register_row(s, today) for s in states), key=lambda r: -float(r["residual"]))
    comp = ["criticality", "country", "privacy", "contract", "controls"]
    _sheet(
        wb,
        "Register",
        [
            "Ref",
            "Vendor",
            "Service",
            "Tier",
            "Rating",
            "Inherent",
            "Residual",
            "Change",
            *[c.title() for c in comp],
            "HQ",
            "Contract",
            "Review",
            "Renewal",
            "Days to renewal",
            "Flags",
            "Next reassessment",
        ],
        [
            [
                r["ref"],
                r["name"],
                r["service"],
                r["tier"],
                r["rating"],
                r["inherent"],
                r["residual"],
                r["residual_change"],
                *[r["components"][c] for c in comp],
                r["hq_name"],
                r["contract_status"],
                r["review_status"],
                r["renewal_date"],
                r["days_to_renewal"],
                r["flags"],
                r["next_reassessment"],
            ]
            for r in rows
        ],
        [8, 26, 36, 6, 10, 9, 9, 8, 11, 9, 9, 9, 9, 12, 14, 18, 12, 14, 7, 16],
    )
    reg = wb["Register"]
    for i, r in enumerate(rows, start=2):
        reg.cell(row=i, column=5).fill = PatternFill("solid", fgColor=RATING_COLORS[r["rating"]])
        reg.cell(row=i, column=5).font = Font(color="FFFFFF", bold=True)

    hm = rep["heatmap"]
    ws = wb.create_sheet("Heat map")
    ws.append(["Likelihood \\ Impact", *hm["axis"]["impact"]])
    for lk in range(5, 0, -1):
        cells = {c["impact"]: c for c in hm["cells"] if c["likelihood"] == lk}
        ws.append(
            [hm["axis"]["likelihood"][lk - 1], *[", ".join(v["ref"] for v in cells[i]["vendors"]) for i in range(1, 6)]]
        )
    for col in range(1, 7):
        ws.column_dimensions[get_column_letter(col)].width = 22

    _sheet(
        wb,
        "Rules fired",
        ["Ref", "Vendor", "Rule", "Title", "Target", "Effect", "Before", "After", "Flag"],
        [
            [
                s.result.vendor_ref,
                s.result.vendor_name,
                h.rule_id,
                h.title,
                h.target,
                h.effect,
                h.before,
                h.after,
                h.flag,
            ]
            for s in states
            for h in s.result.rules_fired
        ],
        [8, 26, 9, 52, 12, 8, 8, 8, 60],
    )
    _sheet(
        wb,
        "Actions",
        ["Priority", "Ref", "Vendor", "Rule", "Action", "Owner"],
        [[a["priority"], a["ref"], a["name"], a["rule_id"], a["action"], a["owner"]] for a in actions(states)],
        [8, 8, 26, 9, 80, 30],
    )
    cv = contract_view(states, today)
    _sheet(
        wb,
        "Contracts",
        [
            "Ref",
            "Vendor",
            "Status",
            "Review",
            "Reviewer",
            "Last reviewed",
            "Renewal",
            "Days",
            "Missing clauses",
            "Contract risk",
        ],
        [
            [
                c["ref"],
                c["name"],
                c["status"],
                c["review_status"],
                c["reviewer"],
                c["last_reviewed"],
                c["renewal_date"],
                c["days_to_renewal"],
                c["missing"],
                c["score"],
            ]
            for c in cv["contracts"]
        ],
        [8, 26, 14, 18, 20, 14, 12, 7, 70, 12],
    )
    rs, _ = engine_config()
    _sheet(
        wb,
        "Methodology",
        ["Rule", "Target", "Effect", "Points", "Title", "Rationale"],
        [[r.id, r.target, r.effect.type, r.effect.points, r.title, r.rationale] for r in rs.rules],
        [9, 12, 8, 8, 56, 90],
    )
    buf = io.BytesIO()
    wb.properties.creator = "VendorIQ"
    wb.properties.title = f"{rep['title']} - {rep['tenant']}"
    wb.save(buf)
    return buf.getvalue()


# --- PDF ---------------------------------------------------------------------------------------------------

NAVY = colors.HexColor("#0F2742")


def pdf_report(states: list[VendorState], tenant: Tenant, today: date) -> bytes:
    rep = executive_report(states, tenant, today)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#5B6474"))
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=18, textColor=NAVY, alignment=0, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=10, spaceAfter=4)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"{rep['title']} - {rep['tenant']}",
        author="VendorIQ",
    )

    def grid(data: list[list[Any]], widths: list[float], header: bool = True) -> Table:
        t = Table(
            [[Paragraph(str(c), body) if isinstance(c, str) and len(c) > 28 else c for c in row] for row in data],
            colWidths=[w * mm for w in widths],
            repeatRows=1 if header else 0,
        )
        style = [
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DAE1")),
        ]
        if header:
            style += [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]
        t.setStyle(TableStyle(style))
        return t

    k = rep["kpis"]
    story: list[Any] = [
        Paragraph(rep["title"], h1),
        Paragraph(f"{rep['tenant']} &middot; as of {rep['as_of']} &middot; ruleset {rep['ruleset']}", small),
        Spacer(1, 6),
        Paragraph(rep["headline"], body),
        Spacer(1, 6),
        grid(
            [
                ["Vendors", "Critical", "High", "Escalations", "Avg inherent", "Avg residual", "Renewals <=90d"],
                [
                    k["vendors"],
                    rep["by_rating"]["critical"],
                    rep["by_rating"]["high"],
                    k["escalations"],
                    k["average_inherent"],
                    k["average_residual"],
                    k["renewing_90d"],
                ],
            ],
            [22, 22, 22, 26, 26, 26, 34],
        ),
        Paragraph("Residual risk heat map (likelihood x impact)", h2),
    ]
    hm = rep["heatmap"]
    cells = {(c["likelihood"], c["impact"]): c for c in hm["cells"]}
    data = [["", *hm["axis"]["impact"]]]
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for row_i, lk in enumerate(range(5, 0, -1), start=1):
        data.append(
            [
                hm["axis"]["likelihood"][lk - 1],
                *[" ".join(v["ref"] for v in cells[(lk, im)]["vendors"]) or "-" for im in range(1, 6)],
            ]
        )
        for im in range(1, 6):
            level = lk * im
            shade = "#F8D7D3" if level >= 15 else "#FCE3C4" if level >= 8 else "#FDF3C4" if level >= 4 else "#DDF2E1"
            style.append(("BACKGROUND", (im, row_i), (im, row_i), colors.HexColor(shade)))
    heat = Table(data, colWidths=[30 * mm] + [30 * mm] * 5, rowHeights=[7 * mm] + [10 * mm] * 5)
    heat.setStyle(TableStyle(style))
    story.append(heat)

    story.append(Paragraph("Highest residual risk vendors", h2))
    story.append(
        grid(
            [["Ref", "Vendor", "Tier", "Rating", "Inherent", "Residual", "Main drivers"]]
            + [
                [
                    v["ref"],
                    v["name"],
                    v["tier"],
                    v["rating"].title(),
                    v["inherent"],
                    v["residual"],
                    ", ".join(f"{d['label']} {d['score']:.0f}" for d in v["drivers"]),
                ]
                for v in rep["top_vendors"]
            ],
            [14, 38, 10, 18, 18, 18, 62],
        )
    )
    if rep["escalations"]:
        story.append(Paragraph("Escalations", h2))
        story.append(
            grid(
                [["Ref", "Vendor", "Issue"]] + [[e["ref"], e["name"], e["issue"]] for e in rep["escalations"]],
                [14, 38, 126],
            )
        )
    story.append(Paragraph("Recommended actions", h2))
    story.append(
        grid(
            [["Priority", "Ref", "Action", "Owner"]]
            + [[a["priority"], a["ref"], a["action"], a["owner"]] for a in rep["actions"]],
            [16, 14, 104, 44],
        )
    )
    if rep["movers"]:
        story.append(Paragraph("Why scores moved since the previous assessment", h2))
        story.append(
            grid(
                [["Ref", "Vendor", "Change", "Explanation"]]
                + [[m["ref"], m["name"], f"{m['delta']:+.1f}", m["narrative"]] for m in rep["movers"]],
                [14, 38, 16, 110],
            )
        )
    story.append(Paragraph("Contracts renewing within 90 days", h2))
    story.append(
        grid(
            [["Ref", "Vendor", "Renewal", "Review", "Missing clauses"]]
            + [
                [
                    c["ref"],
                    c["name"],
                    str(c["renewal_date"]),
                    c["review_status"].replace("_", " "),
                    ", ".join(m.replace("_", " ") for m in c["missing"]) or "-",
                ]
                for c in rep["renewals"]
            ],
            [14, 38, 22, 30, 74],
        )
    )
    story += [Spacer(1, 10), Paragraph(rep["notice"], small)]
    if rep["is_sample"]:
        story.append(Paragraph("Sample data: Brightpath Cloud (sample) and all vendors are fictional.", small))
    doc.build(story)
    return buf.getvalue()


# --- GRC export --------------------------------------------------------------------------------------------


def grc_export(states: list[VendorState], tenant: Tenant, today: date) -> dict[str, Any]:
    """Vendor assessments in a flat, documented JSON shape a GRC platform's custom integration can ingest."""
    rs, _ = engine_config()
    vendors = []
    for s in states:
        r, p = s.result, s.profile
        vendors.append(
            {
                "external_id": p.ref,
                "name": p.name,
                "service": p.service,
                "category": p.category,
                "business_owner": s.vendor.business_owner,
                "status": s.vendor.status,
                "tier": r.tier,
                "risk": {
                    "inherent": r.inherent,
                    "residual": r.residual,
                    "rating": r.rating,
                    "control_effectiveness": r.control_effectiveness,
                    "components": {k: c.score for k, c in r.components.items()},
                },
                "assessed_on": r.as_of.isoformat(),
                "next_review_due": r.next_reassessment.isoformat() if r.next_reassessment else None,
                "issues": [
                    {
                        "id": f"{p.ref}:{h.rule_id}",
                        "rule_id": h.rule_id,
                        "title": h.title,
                        "severity": "high" if h.escalate else "medium" if h.effect != "flag" else "low",
                        "description": h.flag or h.rationale,
                        "recommended_action": ACTIONS.get(h.rule_id),
                        "status": "open",
                    }
                    for h in r.rules_fired
                ],
                "controls": [{"domain": d, "status": p.controls.get(d, "not_assessed")} for d in CONTROL_DOMAINS],
                "evidence": p.assurance.model_dump(mode="json"),
                "contract": {
                    "status": p.contract.status,
                    "review_status": p.contract.review_status,
                    "renewal_date": p.contract.renewal_date.isoformat() if p.contract.renewal_date else None,
                    "clauses_present": p.contract.clauses,
                },
                "jurisdictions": {
                    "hq": p.locations.hq,
                    "processing": p.locations.processing,
                    "subprocessors": p.locations.subprocessors,
                },
            }
        )
    return {
        "format": "vendoriq.grc-export",
        "format_version": "1.0",
        "generator": f"VendorIQ {__version__}",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "as_of": today.isoformat(),
        "organisation": tenant.name,
        "ruleset": {"id": rs.id, "version": rs.version},
        "notice": notice(),
        "vendors": vendors,
    }

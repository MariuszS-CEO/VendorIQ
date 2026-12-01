"""Assessment persistence and the portfolio views behind the dashboard and reports.

Every view is computed from the latest stored assessment per vendor, so the register, heat map,
executive report and GRC export always agree with each other.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from statistics import fmean
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vendoriq.api.config import get_settings
from vendoriq.api.models import Assessment, Tenant, Vendor
from vendoriq.engine.contracts import CLAUSE_LABELS, days_to_renewal, missing_clauses, renewal_bucket
from vendoriq.engine.country import CountryTable, load_country_table, portfolio_country_view
from vendoriq.engine.privacy import CATEGORY_LABELS, SAFEGUARD_LABELS
from vendoriq.engine.rules import RuleSet, default_ruleset, load_ruleset
from vendoriq.engine.scoring import explain_change, score_vendor
from vendoriq.engine.types import CLAUSES, ChangeExplanation, ScoreResult, VendorProfile

RATINGS = ("critical", "high", "medium", "low")
LIKELIHOOD_LABELS = ["Rare", "Unlikely", "Possible", "Likely", "Almost certain"]
IMPACT_LABELS = ["Minimal", "Minor", "Moderate", "Major", "Severe"]


@lru_cache
def engine_config() -> tuple[RuleSet, CountryTable]:
    s = get_settings()
    rs = load_ruleset(s.ruleset_path) if s.ruleset_path else default_ruleset()
    return rs, load_country_table(s.country_table)


def notice() -> str:
    rs, table = engine_config()
    text = (
        f"Scores use the VendorIQ internal methodology (ruleset {rs.id} {rs.version}). They are management "
        "estimates for prioritising third-party risk, not an audit opinion, certification or legal advice."
    )
    if table.id == "vendoriq-sample-jurisdictions":
        text += " Country risk uses an illustrative sample table of fictional jurisdictions."
    return text


def assess(
    db: Session,
    vendor: Vendor,
    tenant: Tenant,
    *,
    as_of: date | None = None,
    trigger: str = "manual",
    note: str | None = None,
    user_id: uuid.UUID | None = None,
    profile: VendorProfile | None = None,
) -> Assessment:
    """Score the vendor's current profile and append an immutable assessment row."""
    rs, table = engine_config()
    profile = profile or VendorProfile.model_validate(vendor.profile)
    result = score_vendor(profile, as_of or date.today(), rs, table, tenant.home_jurisdiction)
    row = Assessment(
        tenant_id=tenant.id,
        vendor_id=vendor.id,
        assessed_on=result.as_of,
        ruleset_id=rs.id,
        ruleset_version=rs.version,
        trigger=trigger,
        note=note,
        inherent=result.inherent,
        residual=result.residual,
        rating=result.rating,
        tier=result.tier,
        profile=profile.model_dump(mode="json"),
        result=result.model_dump(mode="json"),
        created_by=user_id,
    )
    db.add(row)
    return row


@dataclass
class VendorState:
    vendor: Vendor
    latest: Assessment
    previous: Assessment | None
    history: list[Assessment]

    @property
    def profile(self) -> VendorProfile:
        return VendorProfile.model_validate(self.vendor.profile)

    @property
    def result(self) -> ScoreResult:
        return ScoreResult.model_validate(self.latest.result)

    def change(self) -> ChangeExplanation | None:
        if self.previous is None:
            return None
        return explain_change(
            ScoreResult.model_validate(self.previous.result),
            self.result,
            VendorProfile.model_validate(self.previous.profile),
            VendorProfile.model_validate(self.latest.profile),
        )


def load_states(db: Session, tenant_id: uuid.UUID, vendor_id: uuid.UUID | None = None) -> list[VendorState]:
    q = select(Vendor).where(Vendor.tenant_id == tenant_id, Vendor.status != "terminated").order_by(Vendor.ref)
    if vendor_id:
        q = q.where(Vendor.id == vendor_id)
    vendors = list(db.scalars(q))
    aq = (
        select(Assessment)
        .where(Assessment.tenant_id == tenant_id, Assessment.vendor_id.in_([v.id for v in vendors]))
        .order_by(Assessment.assessed_on.desc(), Assessment.created_at.desc())
    )
    by_vendor: dict[uuid.UUID, list[Assessment]] = {}
    for a in db.scalars(aq):
        by_vendor.setdefault(a.vendor_id, []).append(a)
    states = []
    for v in vendors:
        hist = by_vendor.get(v.id, [])
        if hist:
            states.append(VendorState(v, hist[0], hist[1] if len(hist) > 1 else None, hist))
    return states


def register_row(s: VendorState, today: date) -> dict[str, Any]:
    r, p = s.result, s.profile
    _, table = engine_config()
    return {
        "id": s.vendor.id,
        "ref": p.ref,
        "name": p.name,
        "service": p.service,
        "category": p.category,
        "business_owner": s.vendor.business_owner,
        "status": s.vendor.status,
        "tier": r.tier,
        "tier_label": r.tier_label,
        "rating": r.rating,
        "inherent": r.inherent,
        "residual": r.residual,
        "residual_change": round(r.residual - s.previous.residual, 1) if s.previous else None,
        "components": {k: c.score for k, c in r.components.items()},
        "hq": p.locations.hq,
        "hq_name": table.get(p.locations.hq).name,
        "contract_status": p.contract.status,
        "review_status": p.contract.review_status,
        "renewal_date": p.contract.renewal_date,
        "days_to_renewal": days_to_renewal(p, today),
        "flags": len(r.flags),
        "escalations": len(r.escalations),
        "assessed_on": r.as_of,
        "next_reassessment": r.next_reassessment,
        "reassessment_overdue": bool(r.next_reassessment and r.next_reassessment < today),
    }


def heatmap(states: list[VendorState], basis: str = "residual") -> dict[str, Any]:
    cells: dict[tuple[int, int], list[dict[str, Any]]] = {(lk, im): [] for lk in range(1, 6) for im in range(1, 6)}
    for s in states:
        r = s.result
        pos = r.residual_heat if basis == "residual" else r.inherent_heat
        cells[(pos.likelihood, pos.impact)].append(
            {
                "id": str(s.vendor.id),
                "ref": r.vendor_ref,
                "name": r.vendor_name,
                "rating": r.rating,
                "score": r.residual if basis == "residual" else r.inherent,
            }
        )
    return {
        "basis": basis,
        "cells": [
            {"likelihood": lk, "impact": im, "count": len(v), "vendors": sorted(v, key=lambda x: -x["score"])}
            for (lk, im), v in sorted(cells.items())
        ],
        "axis": {"likelihood": LIKELIHOOD_LABELS, "impact": IMPACT_LABELS},
    }


def country_view(states: list[VendorState]) -> dict[str, Any]:
    _, table = engine_config()
    rows = portfolio_country_view([s.profile for s in states], table)
    by_ref = {s.result.vendor_ref: s.result for s in states}
    vendor_rows: list[dict[str, Any]] = sorted(
        (
            {
                "ref": ref,
                "name": r.vendor_name,
                "country": r.components["country"].score,
                "footprint": [f.label for f in r.components["country"].factors if ":" in f.key],
                "rules": [h.rule_id for h in r.components["country"].adjustments],
            }
            for ref, r in by_ref.items()
        ),
        key=lambda x: -float(x["country"]),
    )
    return {
        "table": {
            "id": table.id,
            "version": table.version,
            "notice": table.notice,
            "dimensions": {k: d.model_dump() for k, d in table.dimensions.items()},
        },
        "jurisdictions": rows,
        "vendors": vendor_rows,
    }


def privacy_view(states: list[VendorState]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    cat_counts: Counter[str] = Counter()
    gap_counts: Counter[str] = Counter()
    for s in states:
        p, r = s.profile, s.result
        gaps = [f.key for f in r.components["privacy"].factors if f.value == "gap"]
        cat_counts.update(p.privacy.data_categories)
        gap_counts.update(gaps)
        rows.append(
            {
                "id": str(s.vendor.id),
                "ref": p.ref,
                "name": p.name,
                "categories": p.privacy.data_categories,
                "exposure": r.privacy_exposure,
                "safeguard_gap": r.privacy_safeguard_gap,
                "score": r.components["privacy"].score,
                "gaps": gaps,
                "has_dpa": p.privacy.has_dpa,
                "transfer_mechanism": p.privacy.transfer_mechanism,
                "transfer_gap": bool(r.facts.get("privacy.transfer_gap")),
                "special": bool(r.facts.get("privacy.special_categories")),
                "rules": [h.rule_id for h in r.components["privacy"].adjustments],
            }
        )
    rows.sort(key=lambda x: -float(x["score"]))
    return {
        "vendors": rows,
        "categories": [{"key": k, "label": v, "vendors": cat_counts[k]} for k, v in CATEGORY_LABELS.items()],
        "safeguard_gaps": [{"key": k, "label": v, "vendors": gap_counts[k]} for k, v in SAFEGUARD_LABELS.items()],
        "processing_personal_data": sum(1 for r in rows if r["categories"]),
        "without_dpa": sum(1 for r in rows if r["categories"] and not r["has_dpa"]),
    }


def contract_view(states: list[VendorState], today: date) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for s in states:
        p, r = s.profile, s.result
        days = days_to_renewal(p, today)
        rows.append(
            {
                "id": str(s.vendor.id),
                "ref": p.ref,
                "name": p.name,
                "tier": r.tier,
                "status": p.contract.status,
                "review_status": p.contract.review_status,
                "reviewer": p.contract.reviewer,
                "last_reviewed": p.contract.last_reviewed,
                "renewal_date": p.contract.renewal_date,
                "days_to_renewal": days,
                "bucket": renewal_bucket(days),
                "missing": missing_clauses(p),
                "score": r.components["contract"].score,
                "rules": [h.rule_id for h in r.components["contract"].adjustments],
            }
        )
    rows.sort(
        key=lambda x: (x["days_to_renewal"] is None, x["days_to_renewal"] if x["days_to_renewal"] is not None else 0)
    )
    coverage = []
    for clause in CLAUSES:
        applicable = [x for x in rows if clause != "data_protection_addendum" or _has_personal(states, str(x["ref"]))]
        have = sum(1 for x in applicable if clause not in x["missing"])
        coverage.append(
            {
                "clause": clause,
                "label": CLAUSE_LABELS[clause],
                "have": have,
                "applicable": len(applicable),
                "pct": round(100 * have / len(applicable), 1) if applicable else 100.0,
            }
        )
    return {
        "contracts": rows,
        "review_status": dict(Counter(str(x["review_status"]) for x in rows)),
        "renewing_90d": [x for x in rows if x["days_to_renewal"] is not None and 0 <= x["days_to_renewal"] <= 90],
        "clause_coverage": coverage,
    }


def _has_personal(states: list[VendorState], ref: str) -> bool:
    return any(s.profile.ref == ref and s.profile.privacy.data_categories for s in states)


def summary(states: list[VendorState], today: date) -> dict[str, Any]:
    results = [s.result for s in states]
    by_rating: Counter[str] = Counter(r.rating for r in results)
    by_tier = Counter(r.tier for r in results)
    rule_counts = Counter(h.rule_id for r in results for h in r.rules_fired)
    rs, _ = engine_config()
    titles = {rule.id: rule.title for rule in rs.rules}
    movers: list[dict[str, Any]] = []
    for s in states:
        ch = s.change()
        if ch and ch.residual_delta:
            movers.append(
                {
                    "id": str(s.vendor.id),
                    "ref": s.result.vendor_ref,
                    "name": s.result.vendor_name,
                    "before": ch.residual_before,
                    "after": ch.residual_after,
                    "delta": ch.residual_delta,
                    "narrative": ch.narrative,
                }
            )
    movers.sort(key=lambda m: -abs(float(m["delta"])))
    rows = [register_row(s, today) for s in states]
    weights = [6 - r.tier for r in results]  # Tier 1 counts 5x as much as Tier 4 in the weighted index
    weighted = sum(w * r.residual for w, r in zip(weights, results, strict=True)) / sum(weights) if results else 0.0
    return {
        "vendors": len(results),
        "by_rating": {k: by_rating.get(k, 0) for k in RATINGS},
        "by_tier": {str(t): by_tier.get(t, 0) for t in (1, 2, 3, 4)},
        "average_residual": round(fmean(r.residual for r in results), 1) if results else 0.0,
        "average_inherent": round(fmean(r.inherent for r in results), 1) if results else 0.0,
        "tier_weighted_residual": round(weighted, 1),
        "escalations": [
            {"ref": r.vendor_ref, "name": r.vendor_name, "issue": e, "id": str(s.vendor.id)}
            for s, r in zip(states, results, strict=True)
            for e in r.escalations
        ],
        "top": sorted(rows, key=lambda x: -float(x["residual"]))[:5],
        "movers": movers,
        "renewing_90d": sum(1 for x in rows if x["days_to_renewal"] is not None and 0 <= x["days_to_renewal"] <= 90),
        "reassessments_overdue": sum(1 for x in rows if x["reassessment_overdue"]),
        "top_rules": [{"rule_id": k, "title": titles.get(k, k), "vendors": n} for k, n in rule_counts.most_common(6)],
    }

"""Privacy risk evaluation.

Two sub-scores, both 0-100:

* **exposure**: what personal data the vendor processes (most sensitive category plus breadth),
  how much of it, and whether it leaves the home jurisdiction. Feeds *inherent* risk.
* **safeguard gap**: missing processor terms and privacy controls. Feeds *residual* risk.

Category names follow GDPR/CCPA-style groupings so a privacy office can map them to its own record of
processing. This is a risk-scoring ruleset, not legal advice or a compliance determination.
"""

from typing import Any

from vendoriq.engine.types import Factor, VendorProfile

CATEGORY_LABELS = {
    "contact": "Contact details",
    "account": "Account / credentials",
    "employee_hr": "Employee / HR records",
    "location": "Precise location",
    "financial": "Financial / payment",
    "government_id": "Government identifiers",
    "health": "Health (special category)",
    "biometric": "Biometric (special category)",
    "children": "Children's data",
}

SAFEGUARD_LABELS = {
    "no_dpa": "No data processing agreement",
    "no_transfer_mechanism": "Cross-border transfer without a mechanism",
    "breach_notice_over_limit": "Breach notice slower than the limit (or undefined)",
    "retention_undefined": "Retention period not defined",
    "subprocessors_undisclosed": "Sub-processors not disclosed",
    "sells_or_shares": "Sells or shares personal data",
}


def privacy_scores(
    profile: VendorProfile, model: dict[str, Any], volume_points: float, cross_border: bool, transfer_needed: bool
) -> tuple[float, float, list[Factor], list[str]]:
    """Return ``(exposure, safeguard_gap, factors, gaps)``. No personal data means both are zero."""
    p = profile.privacy
    if not p.data_categories:
        return (
            0.0,
            0.0,
            [Factor(key="none", label="No personal data processed", value="-", points=0, weight=1, contribution=0)],
            [],
        )
    cat_scores = model["category_scores"]
    worst = max(cat_scores[c] for c in p.data_categories)
    breadth = model["breadth_points_per_extra_category"] * (len(set(p.data_categories)) - 1)
    categories = min(100.0, worst + breadth)
    w = model["exposure_weights"]
    border = 100.0 if cross_border else 0.0
    exposure = w["categories"] * categories + w["volume"] * volume_points + w["cross_border"] * border
    factors = [
        Factor(
            key="categories",
            label="Data categories",
            value=", ".join(CATEGORY_LABELS[c] for c in p.data_categories),
            points=categories,
            weight=w["categories"],
            contribution=round(w["categories"] * categories, 1),
        ),
        Factor(
            key="volume",
            label="Records processed",
            value=profile.criticality.data_volume,
            points=volume_points,
            weight=w["volume"],
            contribution=round(w["volume"] * volume_points, 1),
        ),
        Factor(
            key="cross_border",
            label="Leaves home jurisdiction",
            value="yes" if cross_border else "no",
            points=border,
            weight=w["cross_border"],
            contribution=round(w["cross_border"] * border, 1),
        ),
    ]

    pts = model["safeguard_points"]
    gaps: list[str] = []
    if not p.has_dpa:
        gaps.append("no_dpa")
    if transfer_needed and p.transfer_mechanism in ("none", "not_required"):
        gaps.append("no_transfer_mechanism")
    if p.breach_notice_hours is None or p.breach_notice_hours > model["breach_notice_limit_hours"]:
        gaps.append("breach_notice_over_limit")
    if not p.retention_defined:
        gaps.append("retention_undefined")
    if not p.subprocessors_disclosed:
        gaps.append("subprocessors_undisclosed")
    if p.sells_or_shares:
        gaps.append("sells_or_shares")
    safeguard = min(100.0, float(sum(pts[g] for g in gaps)))
    for g in gaps:
        factors.append(Factor(key=g, label=SAFEGUARD_LABELS[g], value="gap", points=pts[g], weight=0, contribution=0))
    return round(exposure, 1), safeguard, factors, gaps


def is_special(profile: VendorProfile, model: dict[str, Any]) -> bool:
    return any(c in model["special_categories"] for c in profile.privacy.data_categories)

"""Contract review tracking and contract risk.

Contract risk = status points + points for each required clause that is missing + a penalty when the
last legal / risk review is older than the review interval. Renewal timing is surfaced as a fact
(``contract.days_to_renewal``) so rules can react to it.
"""

from datetime import date
from typing import Any

from vendoriq.engine.types import CLAUSES, Factor, VendorProfile

CLAUSE_LABELS = {
    "security_requirements": "Security requirements schedule",
    "breach_notification": "Breach notification obligation",
    "data_protection_addendum": "Data protection addendum",
    "right_to_audit": "Right to audit",
    "termination_assistance": "Termination / exit assistance",
    "subprocessor_approval": "Sub-processor approval",
    "liability_cap": "Adequate liability cap",
    "cyber_insurance": "Cyber insurance requirement",
}


def required_clauses(profile: VendorProfile) -> list[str]:
    """The DPA is only required when the vendor processes personal data."""
    return [c for c in CLAUSES if c != "data_protection_addendum" or profile.privacy.data_categories]


def missing_clauses(profile: VendorProfile) -> list[str]:
    present = set(profile.contract.clauses)
    return [c for c in required_clauses(profile) if c not in present]


def days_to_renewal(profile: VendorProfile, as_of: date) -> int | None:
    renewal = profile.contract.renewal_date
    return (renewal - as_of).days if renewal else None


def contract_component(profile: VendorProfile, model: dict[str, Any], as_of: date) -> tuple[float, list[Factor]]:
    c = profile.contract
    status_pts = float(model["status_points"][c.status])
    factors = [
        Factor(
            key="status", label="Contract status", value=c.status, points=status_pts, weight=1, contribution=status_pts
        )
    ]
    total = status_pts
    for clause in missing_clauses(profile):
        pts = float(model["clause_points"][clause])
        total += pts
        factors.append(
            Factor(
                key=f"missing:{clause}",
                label=f"Missing: {CLAUSE_LABELS[clause]}",
                value="missing",
                points=pts,
                weight=1,
                contribution=pts,
            )
        )
    overdue = c.last_reviewed is None or (as_of - c.last_reviewed).days > model["review_overdue_days"]
    if overdue:
        pts = float(model["review_overdue_points"])
        total += pts
        factors.append(
            Factor(
                key="review_overdue",
                label="Contract review overdue",
                value=str(c.last_reviewed or "never"),
                points=pts,
                weight=1,
                contribution=pts,
            )
        )
    return min(100.0, total), factors


def renewal_bucket(days: int | None) -> str:
    if days is None:
        return "no_date"
    if days < 0:
        return "lapsed"
    for limit in (30, 60, 90, 180):
        if days <= limit:
            return f"le_{limit}"
    return "later"

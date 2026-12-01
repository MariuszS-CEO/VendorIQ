import re
from datetime import date

import pytest

from vendoriq.engine import score_vendor
from vendoriq.engine.contracts import missing_clauses, renewal_bucket
from vendoriq.engine.country import load_country_table, portfolio_country_view
from vendoriq.engine.types import VendorProfile
from vendoriq.sample import sample_vendors

FIXED = date(2026, 12, 1)


def test_sample_country_table_is_fictional_and_labelled() -> None:
    table = load_country_table()
    assert "Illustrative sample data" in table.notice and "fictional" in table.notice
    assert all(re.fullmatch(r"X[A-Z]", j.code) for j in table.jurisdictions)  # ISO 3166 user-assigned range
    assert [j.code for j in table.jurisdictions if j.restricted] == ["XK"]


def test_country_score_is_weighted_dimensions() -> None:
    table = load_country_table()
    # Galdoria: 0.25 x 60 + 0.30 x 55 + 0.25 x 75 + 0.20 x 55
    assert table.score("XG") == pytest.approx(0.25 * 60 + 0.30 * 55 + 0.25 * 75 + 0.20 * 55, abs=0.05)
    with pytest.raises(KeyError):
        table.get("US")


def test_country_component_uses_worst_and_mean(example_profile: VendorProfile) -> None:
    table = load_country_table()
    c = score_vendor(example_profile, FIXED).components["country"]
    scores = [table.score(x) for x in ("XA", "XC", "XG")]
    assert c.base == pytest.approx(0.7 * max(scores) + 0.3 * sum(scores) / 3, abs=0.06)


def test_restricted_jurisdiction_escalates() -> None:
    drovask = next(s for s in sample_vendors(FIXED) if s.profile.ref == "V-012")
    r = score_vendor(drovask.profile, drovask.assessed_on)
    assert r.components["country"].score >= 90
    assert r.rating == "critical"
    assert any("Restricted jurisdiction" in e for e in r.escalations)


def test_portfolio_country_view_concentration() -> None:
    rows = portfolio_country_view([s.profile for s in sample_vendors(FIXED)], load_country_table())
    by_code = {r["code"]: r for r in rows}
    assert rows[0]["code"] == "XK"  # riskiest first
    assert by_code["XA"]["share_pct"] == pytest.approx(100 * len(by_code["XA"]["vendors"]) / 14, abs=0.1)


def test_no_personal_data_means_no_privacy_risk(example_profile: VendorProfile) -> None:
    p = example_profile.model_copy(
        update={"privacy": example_profile.privacy.model_copy(update={"data_categories": []})}
    )
    r = score_vendor(p, FIXED)
    assert (r.privacy_exposure, r.privacy_safeguard_gap, r.components["privacy"].score) == (0.0, 0.0, 0.0)
    assert "data_protection_addendum" not in missing_clauses(p)


def test_special_category_without_dpa_floors_privacy(example_profile: VendorProfile) -> None:
    privacy = example_profile.privacy.model_copy(update={"data_categories": ["health"], "has_dpa": False})
    r = score_vendor(example_profile.model_copy(update={"privacy": privacy}), FIXED)
    hit = next(h for h in r.rules_fired if h.rule_id == "PRV-001")
    assert hit.after == 85.0 and hit.escalate
    assert "GDPR-style" in hit.references[0]


def test_transfer_gap_only_for_non_comprehensive_destinations(example_profile: VendorProfile) -> None:
    eu_like = example_profile.model_copy(
        update={
            "locations": example_profile.locations.model_copy(update={"processing": ["XB"], "subprocessors": []}),
            "privacy": example_profile.privacy.model_copy(update={"transfer_mechanism": "none"}),
        }
    )
    r = score_vendor(eu_like, FIXED)
    assert r.facts["privacy.cross_border"] and not r.facts["privacy.transfer_gap"]
    risky = eu_like.model_copy(update={"locations": eu_like.locations.model_copy(update={"processing": ["XF"]})})
    assert "PRV-003" in [h.rule_id for h in score_vendor(risky, FIXED).rules_fired]


def test_contract_missing_clauses_and_review_overdue(example_profile: VendorProfile) -> None:
    contract = example_profile.contract.model_copy(update={"last_reviewed": date(2025, 1, 1)})
    r = score_vendor(example_profile.model_copy(update={"contract": contract}), FIXED)
    keys = [f.key for f in r.components["contract"].factors]
    assert "review_overdue" in keys
    assert "missing:right_to_audit" in keys and "missing:security_requirements" not in keys


def test_expired_contract_with_sensitive_data() -> None:
    mail = next(s for s in sample_vendors(FIXED) if s.profile.ref == "V-008")
    r = score_vendor(mail.profile, mail.assessed_on)
    assert r.components["contract"].score == 80.0 and r.rating == "high"


@pytest.mark.parametrize(
    ("days", "bucket"), [(None, "no_date"), (-1, "lapsed"), (0, "le_30"), (45, "le_60"), (90, "le_90"), (400, "later")]
)
def test_renewal_buckets(days: int | None, bucket: str) -> None:
    assert renewal_bucket(days) == bucket

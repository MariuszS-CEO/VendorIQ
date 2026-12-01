from datetime import date

import pytest

from vendoriq.engine import explain_change, score_vendor
from vendoriq.engine.scoring import to_scale
from vendoriq.engine.types import VendorProfile
from vendoriq.sample import sample_vendors

FIXED = date(2026, 12, 1)


def test_example_profile_breakdown(example_profile: VendorProfile) -> None:
    r = score_vendor(example_profile, FIXED)
    assert {k: (c.base, c.score) for k, c in r.components.items()} == {
        "criticality": (57.0, 57.0),
        "country": (53.2, 53.2),
        "privacy": (39.9, 39.9),
        "contract": (28.0, 33.0),
        "controls": (27.0, 27.0),
    }
    assert (r.privacy_exposure, r.privacy_safeguard_gap) == (69.8, 10.0)
    # inherent = 0.40 x 57 + 0.35 x 69.8 + 0.25 x 53.2
    assert r.inherent == pytest.approx(0.40 * 57 + 0.35 * 69.75 + 0.25 * 53.2, abs=0.06)
    # safeguard gap = 0.50 x controls + 0.25 x privacy + 0.25 x contract
    assert r.safeguard_gap == 31.7
    assert r.residual == 33.7 and r.rating == "medium"
    assert (r.tier, r.tier_label) == (2, "Tier 2 - High")
    assert [h.rule_id for h in r.rules_fired] == ["CNT-002"]
    assert (r.residual_heat.likelihood, r.residual_heat.impact) == (2, 3)
    assert r.inherent_heat.likelihood == 4  # inherent assumes no safeguards
    assert r.next_reassessment == date(2027, 9, 10)  # Tier 2: 365 days after the questionnaire
    assert r.control_effectiveness == pytest.approx(100 - r.safeguard_gap)


def test_criticality_factors_sum_to_component(example_profile: VendorProfile) -> None:
    c = score_vendor(example_profile, FIXED).components["criticality"]
    assert sum(f.contribution for f in c.factors) == pytest.approx(c.base, abs=0.1)
    assert [f.key for f in c.factors] == [
        "business_impact",
        "data_classification",
        "integration",
        "substitutability",
        "data_volume",
    ]


def test_residual_never_exceeds_inherent_without_rules(example_profile: VendorProfile) -> None:
    perfect = example_profile.model_copy(update={"controls": dict.fromkeys(example_profile.controls, "implemented")})
    r = score_vendor(perfect, FIXED)
    assert r.residual < score_vendor(example_profile, FIXED).residual
    assert r.residual >= 0.35 * r.inherent - 0.1  # floor ratio: safeguards never remove all risk


def test_restricted_network_vendor_is_tier_one(example_profile: VendorProfile) -> None:
    crit = example_profile.criticality.model_copy(
        update={"data_classification": "restricted", "integration": "network", "business_impact": 1}
    )
    r = score_vendor(example_profile.model_copy(update={"criticality": crit}), FIXED)
    hit = next(h for h in r.rules_fired if h.rule_id == "CRI-001")
    assert hit.effect == "floor" and hit.after == 75.0
    assert r.tier == 1


def test_scoring_is_deterministic(example_profile: VendorProfile) -> None:
    assert score_vendor(example_profile, FIXED) == score_vendor(example_profile, FIXED)


@pytest.mark.parametrize(("value", "scale"), [(0, 1), (19.9, 1), (20, 2), (59.9, 3), (79.99, 4), (80, 5), (100, 5)])
def test_heat_scale(value: float, scale: int) -> None:
    assert to_scale(value) == scale


SAMPLE_EXPECTED = {
    "V-012": (
        67.7,
        "critical",
        ["CRY-002", "CRY-001", "PRV-003", "CNT-002", "CTL-001", "CTL-002", "FND-001", "RES-002"],
    ),
    "V-003": (49.6, "high", ["PRV-001", "PRV-003", "CNT-002", "CTL-002", "CTL-003"]),
    "V-006": (45.6, "high", ["CRY-002", "PRV-002", "CTL-001"]),
    "V-008": (45.0, "high", ["CNT-001", "RES-003"]),
    "V-007": (18.4, "low", []),
}


def test_sample_portfolio_figures() -> None:
    results = {s.profile.ref: score_vendor(s.profile, s.assessed_on) for s in sample_vendors(FIXED)}
    assert len(results) == 14
    for ref, (residual, rating, rules) in SAMPLE_EXPECTED.items():
        r = results[ref]
        assert (r.residual, r.rating, [h.rule_id for h in r.rules_fired]) == (residual, rating, rules), ref
    ratings = sorted(r.rating for r in results.values())
    assert ratings.count("critical") == 1 and ratings.count("high") == 3 and ratings.count("low") == 3


def test_explain_change_traces_inputs_components_and_rules() -> None:
    corvale = next(s for s in sample_vendors(FIXED) if s.profile.ref == "V-009")
    assert corvale.previous is not None and corvale.previous_assessed_on is not None
    before = score_vendor(corvale.previous, corvale.previous_assessed_on)
    after = score_vendor(corvale.profile, corvale.assessed_on)
    ch = explain_change(before, after, corvale.previous, corvale.profile)
    assert ch.residual_delta == pytest.approx(after.residual - before.residual, abs=0.05) and ch.residual_delta > 0
    assert ch.rules_added == ["FND-001"] and ch.rules_cleared == []
    assert {c.path for c in ch.input_changes} >= {"findings.critical", "controls.vulnerability_management"}
    assert ch.components[0].key == "residual_rules" and ch.components[0].delta == 8.0
    assert ch.narrative.startswith("Residual risk rose")


def test_unchanged_profile_explains_no_movement(example_profile: VendorProfile) -> None:
    r = score_vendor(example_profile, FIXED)
    ch = explain_change(r, r, example_profile, example_profile)
    assert ch.residual_delta == 0 and ch.input_changes == []
    assert ch.narrative == "Residual risk did not change."

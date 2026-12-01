import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from vendoriq.engine.rules import (
    RuleError,
    RuleSet,
    apply_rules,
    default_ruleset,
    evaluate,
    load_ruleset,
    validate_condition,
)

FACTS = {"a": 5, "b": "restricted", "c": ["right_to_audit"], "d": None, "e": True}


@pytest.mark.parametrize(
    ("cond", "expected"),
    [
        ({"fact": "a", "op": "eq", "value": 5}, True),
        ({"fact": "a", "op": "ne", "value": 5}, False),
        ({"fact": "a", "op": "gt", "value": 4}, True),
        ({"fact": "a", "op": "gte", "value": 5}, True),
        ({"fact": "a", "op": "lt", "value": 5}, False),
        ({"fact": "a", "op": "lte", "value": 5}, True),
        ({"fact": "b", "op": "in", "value": ["confidential", "restricted"]}, True),
        ({"fact": "b", "op": "not_in", "value": ["public"]}, True),
        ({"fact": "c", "op": "contains", "value": "right_to_audit"}, True),
        ({"fact": "e", "op": "truthy"}, True),
        ({"fact": "d", "op": "lte", "value": 90}, False),  # missing facts never satisfy comparisons
        ({"fact": "zzz", "op": "eq", "value": None}, False),
        ({"all": [{"fact": "a", "op": "eq", "value": 5}, {"fact": "e", "op": "eq", "value": True}]}, True),
        ({"any": [{"fact": "a", "op": "eq", "value": 1}, {"fact": "e", "op": "eq", "value": True}]}, True),
        ({"not": {"fact": "a", "op": "eq", "value": 5}}, False),
    ],
)
def test_operators(cond: dict, expected: bool) -> None:
    validate_condition(cond)
    assert evaluate(cond, FACTS) is expected


@pytest.mark.parametrize(
    "cond",
    [{}, {"all": []}, {"fact": "a"}, {"fact": "a", "op": "regex", "value": ".*"}, {"fact": "a", "op": "eq", "x": 1}],
)
def test_invalid_conditions_rejected(cond: dict) -> None:
    with pytest.raises(RuleError):
        validate_condition(cond)


def test_default_ruleset_is_versioned_and_consistent() -> None:
    rs = default_ruleset()
    assert (rs.id, rs.version) == ("vendoriq-core", "2026.1")
    assert len(rs.rules) == 16
    assert {r.target for r in rs.rules} == {"criticality", "country", "privacy", "contract", "controls", "residual"}
    assert "not an official standard" in rs.description


def _raw() -> dict:
    return default_ruleset().model_dump(mode="json")


def test_weights_must_sum_to_one() -> None:
    raw = _raw()
    raw["model"]["inherent"]["country"] = 0.5
    with pytest.raises(ValidationError, match="inherent weights"):
        RuleSet.model_validate(raw)


def test_duplicate_rule_ids_rejected() -> None:
    raw = _raw()
    raw["rules"].append(raw["rules"][0])
    with pytest.raises(ValidationError, match="unique"):
        RuleSet.model_validate(raw)


def test_flag_effect_needs_text() -> None:
    raw = _raw()
    raw["rules"][0]["effect"] = {"type": "flag"}
    with pytest.raises(ValidationError):
        RuleSet.model_validate(raw)


def test_effects_apply_add_then_floor_then_cap_with_trace() -> None:
    raw = _raw()
    always = {"fact": "x", "op": "eq", "value": 1}
    raw["rules"] = [
        {
            "id": "TST-003",
            "title": "cap",
            "target": "controls",
            "when": always,
            "effect": {"type": "cap", "points": 70},
            "rationale": "t",
        },
        {
            "id": "TST-002",
            "title": "floor",
            "target": "controls",
            "when": always,
            "effect": {"type": "floor", "points": 60},
            "rationale": "t",
        },
        {
            "id": "TST-001",
            "title": "add",
            "target": "controls",
            "when": always,
            "effect": {"type": "add", "points": 15},
            "rationale": "t",
        },
        {
            "id": "TST-004",
            "title": "flag",
            "target": "controls",
            "when": always,
            "effect": {"type": "flag", "flag": "look"},
            "rationale": "t",
        },
        {
            "id": "TST-005",
            "title": "never",
            "target": "controls",
            "when": {"fact": "x", "op": "eq", "value": 2},
            "effect": {"type": "add", "points": 50},
            "rationale": "t",
        },
    ]
    rs = RuleSet.model_validate(raw)
    score, hits = apply_rules(rs, "controls", 40, {"x": 1})
    assert [h.rule_id for h in hits] == ["TST-001", "TST-002", "TST-003", "TST-004"]
    assert [(h.before, h.after) for h in hits] == [(40, 55), (55, 60), (60, 60), (60, 60)]
    assert score == 60
    assert hits[3].flag == "look"
    assert apply_rules(rs, "controls", 95, {"x": 1})[0] == 70  # add clamps at 100, cap brings it to 70


def test_disabled_rules_are_skipped_and_custom_ruleset_loads(tmp_path: Path) -> None:
    raw = _raw()
    for r in raw["rules"]:
        r["enabled"] = r["id"] != "CRI-001"
    raw["version"] = "2026.1-local"
    path = tmp_path / "rs.json"
    path.write_text(json.dumps(raw))
    rs = load_ruleset(path)
    assert rs.version == "2026.1-local"
    assert "CRI-001" not in [r.id for r in rs.rules_for("criticality")]

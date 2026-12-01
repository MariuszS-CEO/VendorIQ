"""A small, explicit rules engine.

Rules are data (``data/ruleset-<version>.json``), not code: each one names a target (a component or
``residual``), a condition over *facts*, and an effect. Conditions use a closed set of operators and
are never ``eval``-ed, so a ruleset can be reviewed, diffed and versioned by a risk committee.

Effects are applied per target in a fixed order: every matching ``add`` (summed), then the highest
``floor``, then the lowest ``cap``, then clamped to 0..100. ``flag`` changes no score; it raises an issue.
Every applied rule is returned as a :class:`~vendoriq.engine.types.RuleHit` with before/after values.
"""

import json
from collections.abc import Mapping
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from vendoriq.engine.types import RuleHit

TARGETS: tuple[str, ...] = ("criticality", "country", "privacy", "contract", "controls", "residual")
OPERATORS = frozenset({"eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "contains", "truthy"})
DEFAULT_RULESET = "ruleset-2026.1.json"


class RuleError(ValueError):
    """Raised when a ruleset is malformed."""


class Effect(BaseModel):
    type: Literal["add", "floor", "cap", "flag"]
    points: float = Field(default=0, ge=-100, le=100)
    flag: str | None = None
    escalate: bool = False

    @model_validator(mode="after")
    def _flag_has_text(self) -> "Effect":
        if self.type == "flag" and not self.flag:
            raise ValueError("flag effects need flag text")
        return self


class Rule(BaseModel):
    id: str = Field(pattern=r"^[A-Z]{3}-\d{3}$")
    title: str
    target: Literal["criticality", "country", "privacy", "contract", "controls", "residual"]
    when: dict[str, Any]
    effect: Effect
    rationale: str
    references: list[str] = Field(default_factory=list)
    enabled: bool = True

    @field_validator("when")
    @classmethod
    def _valid_condition(cls, value: dict[str, Any]) -> dict[str, Any]:
        validate_condition(value)
        return value


class RuleSet(BaseModel):
    id: str
    version: str
    effective: str
    description: str
    defaults: dict[str, Any] = Field(default_factory=dict)
    model: dict[str, Any]
    rules: list[Rule]

    @model_validator(mode="after")
    def _check(self) -> "RuleSet":
        ids = [r.id for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("rule ids must be unique")
        for section in ("inherent", "safeguard_gap", "likelihood"):
            _weights_sum_to_one(section, self.model[section])
        _weights_sum_to_one("criticality.weights", self.model["criticality"]["weights"])
        if sum(self.model["controls"]["domain_weights"].values()) != 100:
            raise ValueError("controls.domain_weights must sum to 100")
        return self

    def rules_for(self, target: str) -> list[Rule]:
        return [r for r in self.rules if r.enabled and r.target == target]


def _weights_sum_to_one(name: str, weights: Mapping[str, float]) -> None:
    if abs(sum(weights.values()) - 1.0) > 1e-6:
        raise ValueError(f"{name} weights must sum to 1.0")


def validate_condition(cond: Any) -> None:
    if not isinstance(cond, dict) or not cond:
        raise RuleError("condition must be a non-empty object")
    if "all" in cond or "any" in cond:
        key = "all" if "all" in cond else "any"
        items = cond[key]
        if not isinstance(items, list) or not items:
            raise RuleError(f"'{key}' needs a non-empty list")
        for item in items:
            validate_condition(item)
        return
    if "not" in cond:
        validate_condition(cond["not"])
        return
    if set(cond) - {"fact", "op", "value"} or "fact" not in cond or "op" not in cond:
        raise RuleError(f"leaf condition needs fact/op[/value]: {cond}")
    if cond["op"] not in OPERATORS:
        raise RuleError(f"unknown operator {cond['op']!r}")


def evaluate(cond: Mapping[str, Any], facts: Mapping[str, Any]) -> bool:
    """Evaluate a condition tree. A missing fact (or ``None``) never satisfies a comparison."""
    if "all" in cond:
        return all(evaluate(c, facts) for c in cond["all"])
    if "any" in cond:
        return any(evaluate(c, facts) for c in cond["any"])
    if "not" in cond:
        return not evaluate(cond["not"], facts)
    actual = facts.get(cond["fact"])
    op, expected = cond["op"], cond.get("value")
    if op == "truthy":
        return bool(actual)
    if actual is None:
        return False
    match op:
        case "eq":
            return bool(actual == expected)
        case "ne":
            return bool(actual != expected)
        case "gt":
            return bool(actual > expected)
        case "gte":
            return bool(actual >= expected)
        case "lt":
            return bool(actual < expected)
        case "lte":
            return bool(actual <= expected)
        case "in":
            return actual in (expected or ())
        case "not_in":
            return actual not in (expected or ())
        case "contains":
            return expected in actual
    raise RuleError(f"unknown operator {op!r}")  # pragma: no cover - validated at load


def apply_rules(ruleset: RuleSet, target: str, base: float, facts: Mapping[str, Any]) -> tuple[float, list[RuleHit]]:
    """Apply every matching rule for ``target`` to ``base``; return the new score and the trace."""
    matched = [r for r in ruleset.rules_for(target) if evaluate(r.when, facts)]
    order = {"add": 0, "floor": 1, "cap": 2, "flag": 3}
    score, hits = base, []
    for rule in sorted(matched, key=lambda r: (order[r.effect.type], r.id)):
        before = score
        if rule.effect.type == "add":
            score = score + rule.effect.points
        elif rule.effect.type == "floor":
            score = max(score, rule.effect.points)
        elif rule.effect.type == "cap":
            score = min(score, rule.effect.points)
        score = clamp(score)
        hits.append(
            RuleHit(
                rule_id=rule.id,
                title=rule.title,
                target=target,
                effect=rule.effect.type,
                points=rule.effect.points,
                before=round(before, 1),
                after=round(score, 1),
                rationale=rule.rationale,
                flag=rule.effect.flag,
                escalate=rule.effect.escalate,
                references=rule.references,
            )
        )
    return score, hits


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def load_ruleset(path: str | Path | None = None) -> RuleSet:
    """Load and validate a ruleset. ``None`` loads the bundled default."""
    if path is None:
        return default_ruleset()
    return RuleSet.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))


@lru_cache
def default_ruleset() -> RuleSet:
    raw = resources.files("vendoriq").joinpath("data", DEFAULT_RULESET).read_text(encoding="utf-8")
    return RuleSet.model_validate(json.loads(raw))

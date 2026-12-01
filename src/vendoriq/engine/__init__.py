"""Scoring framework and rules engine (no web or database dependencies)."""

from vendoriq.engine.country import CountryTable, load_country_table
from vendoriq.engine.rules import RuleSet, default_ruleset, load_ruleset
from vendoriq.engine.scoring import explain_change, score_vendor
from vendoriq.engine.types import ChangeExplanation, ScoreResult, VendorProfile

__all__ = [
    "ChangeExplanation",
    "CountryTable",
    "RuleSet",
    "ScoreResult",
    "VendorProfile",
    "default_ruleset",
    "explain_change",
    "load_country_table",
    "load_ruleset",
    "score_vendor",
]

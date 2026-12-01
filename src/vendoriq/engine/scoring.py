"""The VendorIQ scoring framework.

``score_vendor`` turns a :class:`VendorProfile` into a fully explained :class:`ScoreResult`:

1. Component base scores (0-100, higher is riskier): criticality, country, privacy, contract, controls.
2. Rules adjust each component, in that order, so later rules can use the adjusted tier.
3. Inherent risk  = weighted criticality, privacy exposure and country (exposure before safeguards).
4. Safeguard gap  = weighted control gaps, privacy and contract scores.
5. Residual risk  = inherent x (floor_ratio + (1 - floor_ratio) x safeguard_gap / 100), then residual rules.

Weights, scales and rules all come from the versioned ruleset, so the same inputs always reproduce the
same score and every point can be traced to a factor or a rule.
"""

from datetime import date, timedelta
from typing import Any

from vendoriq.engine.contracts import contract_component, days_to_renewal, missing_clauses
from vendoriq.engine.country import CountryTable, country_component, crosses_border, footprint, load_country_table
from vendoriq.engine.privacy import is_special, privacy_scores
from vendoriq.engine.rules import RuleSet, apply_rules, clamp, default_ruleset
from vendoriq.engine.types import (
    CONTROL_DOMAINS,
    ChangeExplanation,
    Component,
    ComponentDelta,
    Factor,
    HeatPosition,
    InputChange,
    RuleHit,
    ScoreResult,
    VendorProfile,
)

COMPONENT_LABELS = {
    "criticality": "Criticality",
    "country": "Country risk",
    "privacy": "Privacy risk",
    "contract": "Contract risk",
    "controls": "Control gaps",
}
DOMAIN_LABELS = {
    "access_control": "Access control & MFA",
    "vulnerability_management": "Vulnerability management",
    "incident_response": "Incident response",
    "encryption": "Encryption",
    "logging_monitoring": "Logging & monitoring",
    "business_continuity": "Business continuity / DR",
    "secure_development": "Secure development",
    "governance": "Security governance",
    "subprocessor_management": "Sub-processor management",
    "privacy_program": "Privacy program",
}
CRITICALITY_LABELS = {
    "business_impact": "Business impact (1-5)",
    "data_classification": "Data classification",
    "integration": "Integration depth",
    "substitutability": "Substitutability",
    "data_volume": "Records processed",
}


def _criticality(profile: VendorProfile, model: dict[str, Any]) -> tuple[float, list[Factor]]:
    weights, scales = model["weights"], model["scales"]
    factors = []
    for key, weight in weights.items():
        value = str(getattr(profile.criticality, key))
        points = float(scales[key][value])
        factors.append(
            Factor(
                key=key,
                label=CRITICALITY_LABELS[key],
                value=value,
                points=points,
                weight=weight,
                contribution=round(weight * points, 1),
            )
        )
    return round(sum(f.weight * f.points for f in factors), 1), factors


def _controls(profile: VendorProfile, model: dict[str, Any]) -> tuple[float, list[Factor]]:
    weights, gap = model["domain_weights"], model["status_gap"]
    factors = []
    for domain in CONTROL_DOMAINS:
        status = profile.controls.get(domain, "not_assessed")
        w = float(weights[domain])
        factors.append(
            Factor(
                key=domain,
                label=DOMAIN_LABELS[domain],
                value=status,
                points=100 * gap[status],
                weight=w / 100,
                contribution=round(w * gap[status], 1),
            )
        )
    return round(sum(f.contribution for f in factors), 1), factors


def _band(value: float, bands: list[dict[str, Any]], key: str) -> Any:
    for band in bands:
        if value >= band["min"]:
            return band[key]
    return bands[-1][key]  # pragma: no cover - last band has min 0


def _tier(value: float, model: dict[str, Any]) -> tuple[int, str]:
    for band in model["tiers"]:
        if value >= band["min"]:
            return int(band["tier"]), str(band["label"])
    raise ValueError("tiers must end with min 0")  # pragma: no cover


def to_scale(value: float) -> int:
    """Map 0-100 to a 1-5 heat-map axis: 0-19 -> 1, 20-39 -> 2, ... 80-100 -> 5."""
    return min(5, int(clamp(value) // 20) + 1)


def _age(as_of: date, d: date | None) -> int | None:
    return (as_of - d).days if d else None


def build_facts(profile: VendorProfile, as_of: date, table: CountryTable, home: str) -> dict[str, Any]:
    """Flatten the profile into the fact namespace the rules use (documented in docs/methodology.md)."""
    a = profile.assurance
    soc2_current = a.soc2_type2_date is not None and (as_of - a.soc2_type2_date).days <= 456  # 15 months
    iso_current = a.iso27001_valid_until is not None and a.iso27001_valid_until >= as_of
    transfer_needed = any(
        code != home.upper() and table.get(code).regime != "comprehensive" for code, _ in footprint(profile)
    )
    facts: dict[str, Any] = {
        **{f"criticality.{k}": v for k, v in profile.criticality.model_dump().items()},
        "privacy.categories": list(profile.privacy.data_categories),
        "privacy.processes_personal_data": bool(profile.privacy.data_categories),
        "privacy.has_dpa": profile.privacy.has_dpa,
        "privacy.sells_or_shares": profile.privacy.sells_or_shares,
        "privacy.transfer_mechanism": profile.privacy.transfer_mechanism,
        "privacy.cross_border": crosses_border(profile, home),
        "privacy.transfer_needed": transfer_needed,
        "privacy.transfer_gap": transfer_needed and profile.privacy.transfer_mechanism in ("none", "not_required"),
        "contract.status": profile.contract.status,
        "contract.review_status": profile.contract.review_status,
        "contract.days_to_renewal": days_to_renewal(profile, as_of),
        "contract.missing_clauses": missing_clauses(profile),
        **{f"controls.{d}": profile.controls.get(d, "not_assessed") for d in CONTROL_DOMAINS},
        "assurance.has_current_report": soc2_current or iso_current,
        "assurance.questionnaire_age_days": _age(as_of, a.questionnaire_completed),
        **{f"findings.{k}": v for k, v in profile.findings.model_dump().items()},
    }
    return facts


def score_vendor(
    profile: VendorProfile,
    as_of: date | None = None,
    ruleset: RuleSet | None = None,
    table: CountryTable | None = None,
    home_jurisdiction: str | None = None,
) -> ScoreResult:
    as_of = as_of or date.today()
    rs = ruleset or default_ruleset()
    table = table or load_country_table()
    m = rs.model
    home = (home_jurisdiction or rs.defaults.get("home_jurisdiction", "XA")).upper()
    facts = build_facts(profile, as_of, table, home)

    hits: list[RuleHit] = []
    components: dict[str, Component] = {}

    def finish(key: str, base: float, factors: list[Factor]) -> float:
        score, adj = apply_rules(rs, key, base, facts)
        hits.extend(adj)
        components[key] = Component(
            key=key,
            label=COMPONENT_LABELS[key],
            base=round(base, 1),
            score=round(score, 1),
            factors=factors,
            adjustments=adj,
        )
        facts[f"score.{key}"] = round(score, 1)
        return score

    crit = finish("criticality", *_criticality(profile, m["criticality"]))
    tier, tier_label = _tier(crit, m)
    facts["tier"] = tier
    interval = int(m["reassessment_days"][str(tier)])
    q_age = facts["assurance.questionnaire_age_days"]
    facts["assurance.reassessment_overdue"] = q_age is None or q_age > interval

    c_base, c_factors, c_flags = country_component(profile, table, m["country"])
    facts.update({f"country.{k}": v for k, v in c_flags.items()})
    country = finish("country", c_base, c_factors)

    volume_pts = float(m["criticality"]["scales"]["data_volume"][profile.criticality.data_volume])
    exposure, safeguard, p_factors, _ = privacy_scores(
        profile, m["privacy"], volume_pts, facts["privacy.cross_border"], facts["privacy.transfer_needed"]
    )
    facts["privacy.special_categories"] = is_special(profile, m["privacy"])
    combine = m["privacy"]["combine"]
    privacy = finish("privacy", combine["exposure"] * exposure + combine["safeguards"] * safeguard, p_factors)
    contract = finish("contract", *contract_component(profile, m["contract"], as_of))
    controls = finish("controls", *_controls(profile, m["controls"]))

    w_inh, w_gap = m["inherent"], m["safeguard_gap"]
    inherent = w_inh["criticality"] * crit + w_inh["privacy_exposure"] * exposure + w_inh["country"] * country
    gap = w_gap["controls"] * controls + w_gap["privacy"] * privacy + w_gap["contract"] * contract
    floor_ratio = m["residual"]["floor_ratio"]
    residual_base = inherent * (floor_ratio + (1 - floor_ratio) * gap / 100)
    facts["score.inherent"] = round(inherent, 1)
    facts["score.safeguard_gap"] = round(gap, 1)
    residual, res_hits = apply_rules(rs, "residual", residual_base, facts)
    hits.extend(res_hits)
    residual = round(residual, 1)
    facts["score.residual"] = residual

    pressure_w = m["findings_pressure"]
    pressure = min(100.0, sum(pressure_w[k] * v for k, v in profile.findings.model_dump().items()))
    lw = m["likelihood"]
    likelihood = lw["safeguard_gap"] * gap + lw["country"] * country + lw["findings"] * pressure
    inherent_likelihood = lw["safeguard_gap"] * 100 + lw["country"] * country + lw["findings"] * pressure

    rating = _band(residual, m["ratings"], "rating")
    flags = [h.flag for h in hits if h.flag]
    escalations = [h.flag for h in hits if h.flag and h.escalate]
    last_q = profile.assurance.questionnaire_completed
    result = ScoreResult(
        vendor_ref=profile.ref,
        vendor_name=profile.name,
        ruleset_id=rs.id,
        ruleset_version=rs.version,
        as_of=as_of,
        components=components,
        privacy_exposure=exposure,
        privacy_safeguard_gap=safeguard,
        inherent=round(inherent, 1),
        safeguard_gap=round(gap, 1),
        control_effectiveness=round(100 - gap, 1),
        residual_base=round(residual_base, 1),
        residual=residual,
        rating=rating,
        tier=tier,
        tier_label=tier_label,
        residual_heat=HeatPosition(likelihood=to_scale(likelihood), impact=to_scale(crit)),
        inherent_heat=HeatPosition(likelihood=to_scale(inherent_likelihood), impact=to_scale(crit)),
        rules_fired=hits,
        flags=flags,
        escalations=escalations,
        next_reassessment=(last_q + timedelta(days=interval)) if last_q else as_of,
        summary="",
        facts=facts,
    )
    result.summary = summarize(result)
    return result


def summarize(r: ScoreResult) -> str:
    """One-paragraph executive narrative built only from the computed figures."""
    drivers = sorted((c for k, c in r.components.items() if k != "criticality"), key=lambda c: c.score, reverse=True)
    top = [f"{c.label.lower()} {c.score:.0f}" for c in drivers if c.score >= 40][:2]
    text = (
        f"{r.vendor_name} is a {r.tier_label} vendor with {r.rating} residual risk "
        f"({r.residual:.1f}/100; inherent {r.inherent:.1f})."
    )
    crit = r.components["criticality"].score
    text += (
        f" Main drivers: {' and '.join(top)}."
        if top
        else f" Exposure and safeguard components are all below 40; criticality ({crit:.0f}) drives the rating."
    )
    if r.escalations:
        text += f" {len(r.escalations)} escalation(s) require CRO attention."
    return text


def explain_change(
    before: ScoreResult,
    after: ScoreResult,
    before_profile: VendorProfile | None = None,
    after_profile: VendorProfile | None = None,
) -> ChangeExplanation:
    """Explain why the residual score moved between two assessments: components, rules and inputs."""
    comps = []
    for key, label in COMPONENT_LABELS.items():
        b, a = before.components[key].score, after.components[key].score
        comps.append(ComponentDelta(key=key, label=label, before=b, after=a, delta=round(a - b, 1)))
    for key, label in (("inherent", "Inherent risk"), ("safeguard_gap", "Safeguard gap")):
        b, a = getattr(before, key), getattr(after, key)
        comps.append(ComponentDelta(key=key, label=label, before=b, after=a, delta=round(a - b, 1)))
    b_adj, a_adj = before.residual - before.residual_base, after.residual - after.residual_base
    comps.append(
        ComponentDelta(
            key="residual_rules",
            label="Residual rules",
            before=round(b_adj, 1),
            after=round(a_adj, 1),
            delta=round(a_adj - b_adj, 1),
        )
    )
    comps.sort(key=lambda c: abs(c.delta), reverse=True)
    b_rules = {h.rule_id for h in before.rules_fired}
    a_rules = {h.rule_id for h in after.rules_fired}
    changes = (
        _diff(before_profile.model_dump(mode="json"), after_profile.model_dump(mode="json"))
        if (before_profile and after_profile)
        else []
    )
    delta = round(after.residual - before.residual, 1)
    moved = [c for c in comps if abs(c.delta) >= 0.5 and c.key not in ("inherent", "safeguard_gap")][:3]
    direction = "rose" if delta > 0 else "fell" if delta < 0 else "did not change"
    narrative = f"Residual risk {direction}"
    if delta:
        narrative += f" {abs(delta):.1f} points ({before.residual:.1f} -> {after.residual:.1f})"
    if moved:
        narrative += ", driven by " + ", ".join(f"{c.label.lower()} {c.delta:+.1f}" for c in moved)
    narrative += "."
    if a_rules - b_rules:
        narrative += f" New rules: {', '.join(sorted(a_rules - b_rules))}."
    if b_rules - a_rules:
        narrative += f" Cleared: {', '.join(sorted(b_rules - a_rules))}."
    return ChangeExplanation(
        residual_before=before.residual,
        residual_after=after.residual,
        residual_delta=delta,
        rating_before=before.rating,
        rating_after=after.rating,
        components=comps,
        rules_added=sorted(a_rules - b_rules),
        rules_cleared=sorted(b_rules - a_rules),
        input_changes=changes,
        narrative=narrative,
    )


def _diff(a: Any, b: Any, path: str = "") -> list[InputChange]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[InputChange] = []
        for key in sorted(set(a) | set(b)):
            out.extend(_diff(a.get(key), b.get(key), f"{path}.{key}" if path else key))
        return out
    return [] if a == b else [InputChange(path=path, before=a, after=b)]

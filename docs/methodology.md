# VendorIQ risk methodology

> **Status of this document.** This is the scoring model that ships with VendorIQ (ruleset `vendoriq-core`
> version `2026.1`, effective 2026-10-01). It is the product's own internal methodology, written so that a GRC
> program can adopt, tune or replace it. It is **not** an official standard, an audit opinion, a certification
> scheme or legal advice. Privacy rules are modelled on GDPR/CCPA-style data categories and safeguards as a
> ruleset; they do not determine legal compliance. Country risk uses an illustrative sample table of fictional
> jurisdictions.

Every number below lives in [`src/vendoriq/data/ruleset-2026.1.json`](../src/vendoriq/data/ruleset-2026.1.json).
Change the file (or point `VIQ_RULESET_PATH` at your own copy with a new `version`) and every score, report and
export follows. Assessments store the ruleset version they were scored with, so history stays explainable.

## 1. Scale and direction

All components are scored **0-100, higher is riskier**. Scores are rounded to one decimal place for display;
the engine keeps full precision until the end of each step.

| Output | Meaning |
|---|---|
| **Component scores** | Criticality, country, privacy, contract, control gaps |
| **Inherent risk** | Exposure before any safeguards: what the relationship *could* do to you |
| **Safeguard gap** | How much of the expected safeguard set is missing (0 = everything in place) |
| **Residual risk** | Inherent risk after safeguards, plus residual rules. This is the executive score |
| **Control effectiveness** | `100 - safeguard gap` |
| **Tier** | Business criticality tier (drives review cadence) |
| **Rating** | Residual rating band (drives escalation and reporting) |

## 2. Criticality (inherent impact)

Weighted sum of five profile factors. Criticality also sets the **tier**.

| Factor | Weight | Scale (points) |
|---|---:|---|
| Business impact (1-5) | 0.30 | 1 → 0, 2 → 25, 3 → 50, 4 → 75, 5 → 100 |
| Data classification | 0.30 | public 0, internal 25, confidential 60, restricted 100 |
| Integration depth | 0.15 | none 0, sso 30, api 60, network 100 |
| Substitutability | 0.15 | easy 0, moderate 50, hard 100 |
| Records processed | 0.10 | none 0, <10k 25, <100k 50, <1M 75, >1M 100 |

| Tier | Criticality | Reassessment interval |
|---|---|---|
| Tier 1 - Critical | ≥ 70 | 180 days |
| Tier 2 - High | ≥ 50 | 365 days |
| Tier 3 - Moderate | ≥ 30 | 730 days |
| Tier 4 - Low | < 30 | 1095 days |

## 3. Country risk

Each jurisdiction in the country table has four dimension scores (0-100):

| Dimension | Weight |
|---|---:|
| Rule of law and contract enforceability | 0.25 |
| Data protection regime gap | 0.30 |
| Government access to data | 0.25 |
| Political and operational stability | 0.20 |

A jurisdiction also carries a `regime` (`comprehensive`, `partial`, `none`) and a `restricted` flag.

The vendor's footprint is its headquarters, processing locations and sub-processor locations.

```
country = 0.7 × (riskiest jurisdiction in footprint) + 0.3 × (mean of distinct footprint jurisdictions)
```

The max term keeps one high-risk location from being averaged away; the mean rewards a smaller, cleaner footprint.

**The bundled table is sample data.** [`country-risk-sample.json`](../src/vendoriq/data/country-risk-sample.json)
contains eight fictional jurisdictions (codes XA-XK from the ISO 3166 user-assigned range, e.g. *Aurelia*,
*Korvath*). The scores are stylised for the demo. They are not a live feed, they are not copied from any
commercial index, and they make no claim about any real country. Replace the file with your organisation's
approved source through `VIQ_COUNTRY_TABLE`, using the same JSON shape.

## 4. Privacy risk

Privacy combines **exposure** (what is processed) and **safeguards** (how it is protected).

**Exposure** (0-100):

```
exposure = 0.6 × min(100, highest category + 5 × each extra category)
         + 0.25 × records-processed points (criticality volume scale)
         + 0.15 × (100 if any footprint location is outside the tenant's home jurisdiction, else 0)
```

| Data category | Points | | Data category | Points |
|---|---:|---|---|---:|
| Contact details | 20 | | Financial | 60 |
| Account / credentials | 40 | | Government identifiers | 75 |
| Employee / HR records | 50 | | Health *(special)* | 90 |
| Location | 55 | | Biometric *(special)* | 95 |
| | | | Children's data *(special)* | 95 |

**Safeguard gap** points (summed, capped at 100):

| Gap | Points |
|---|---:|
| No data processing agreement (DPA) | 30 |
| Transfer to a jurisdiction without a comprehensive regime and no transfer mechanism | 25 |
| Breach notification slower than 72 h, or undefined | 15 |
| Retention period not defined | 10 |
| Sub-processors not disclosed | 10 |
| Vendor sells or shares personal data | 10 |

```
privacy = 0.5 × exposure + 0.5 × safeguard gap         (0 when no personal data is processed)
```

Exposure feeds **inherent** risk; the full privacy component feeds the **safeguard gap**.

## 5. Contract risk

| Item | Points |
|---|---:|
| Status: executed / in negotiation / expired / none | 0 / 30 / 60 / 80 |
| Missing security requirements schedule | 12 |
| Missing breach notification obligation | 12 |
| Missing data protection addendum (only when personal data is processed) | 12 |
| Missing right to audit | 10 |
| Missing termination / exit assistance | 8 |
| Missing sub-processor approval | 6 |
| Missing liability cap | 6 |
| Missing cyber insurance requirement | 4 |
| Contract review older than 365 days, or never reviewed | 10 |

Summed and capped at 100. Contract **review tracking** (`not_started`, `in_review`, `changes_requested`,
`approved`) is recorded with reviewer, date and notes; every recorded review triggers a reassessment.

## 6. Control gaps (questionnaire)

Ten control domains, weighted to 100. Status gap: implemented 0, partial 0.5, missing 1, not assessed 1.

| Domain | Weight | | Domain | Weight |
|---|---:|---|---|---:|
| Access control & MFA | 15 | | Business continuity / DR | 10 |
| Vulnerability management | 12 | | Secure development | 8 |
| Incident response | 12 | | Security governance | 8 |
| Encryption | 10 | | Sub-processor management | 8 |
| Logging & monitoring | 10 | | Privacy program | 7 |

```
controls = Σ weight × status gap
```

"Not assessed" counts as missing on purpose: an unanswered questionnaire must not look like a clean one.
Independent assurance counts as **current** when a SOC 2 Type II period ended within 456 days (15 months) or an
ISO/IEC 27001 certificate is still valid on the assessment date.

## 7. Inherent, safeguard gap and residual

```
inherent      = 0.40 × criticality + 0.35 × privacy exposure + 0.25 × country
safeguard gap = 0.50 × controls    + 0.25 × privacy          + 0.25 × contract
residual      = inherent × (0.35 + 0.65 × safeguard gap / 100)      then residual rules
```

**Why a floor ratio.** With perfect safeguards a vendor keeps 35% of its inherent risk: controls reduce
likelihood, not the impact of losing a Tier 1 supplier. With no safeguards (gap 100) residual equals inherent.
Residual rules (section 9) can then add points or set floors, so residual can exceed inherent (for example,
open critical findings).

| Rating | Residual |
|---|---|
| Critical | ≥ 65 |
| High | ≥ 45 |
| Medium | ≥ 25 |
| Low | < 25 |

## 8. Heat map

```
impact     = band(criticality)
likelihood = band(0.6 × safeguard gap + 0.25 × country + 0.15 × findings pressure)
findings pressure = min(100, 25 × open critical + 10 × open high + 3 × open medium findings)
band(x)    = 1 for 0-19, 2 for 20-39, 3 for 40-59, 4 for 60-79, 5 for 80-100
```

The **inherent** view uses a safeguard gap of 100 (no safeguards credited), so vendors move down the likelihood
axis when you switch to the residual view. Cell colour is `likelihood × impact`: ≥ 15 critical, ≥ 8 high,
≥ 4 medium, otherwise low.

## 9. Rules engine

Rules are **data, not code**. Each rule has an `id`, a `target` (a component, or `residual`), a `when` condition
and an `effect`. Conditions use a closed operator set (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `not_in`,
`contains`, `truthy`) combined with `all`, `any` and `not`; nothing is evaluated as code. A missing or null fact
never satisfies a comparison, so incomplete data cannot accidentally trigger (or clear) a rule.

Targets run in a fixed order so later rules can see earlier results:
`criticality → tier → country → privacy → contract → controls → residual`.
Within a target, effects apply in the order `add → floor → cap → flag`, and the result is clamped to 0-100.
Every hit is recorded with the value **before and after** it applied: this is the trace shown in the UI, the
reports and `vendoriq score`.

| Rule | Target | Effect | Condition |
|---|---|---|---|
| CRI-001 | criticality | floor 75 | Restricted data **and** network-level integration |
| CRY-001 | country | floor 90, escalate | Any footprint jurisdiction is restricted (sample table) |
| CRY-002 | country | +10 | Confidential/restricted data in a jurisdiction with no data protection regime |
| PRV-001 | privacy | floor 85, escalate | Special-category data **and** no DPA |
| PRV-002 | privacy | +10, flag | Vendor sells or shares personal data |
| PRV-003 | privacy | flag | Personal data transfer gap (no transfer mechanism to a non-comprehensive regime) |
| CNT-001 | contract | floor 80, escalate | Contract expired **and** confidential/restricted data |
| CNT-002 | contract | +5, flag | Renewal within 0-90 days **and** review not approved |
| CNT-003 | contract | +10 | Tier 1 **and** no right-to-audit clause |
| CTL-001 | controls | +15 | API/network integration **and** access control not fully implemented |
| CTL-002 | controls | +10 | Tier 1-2 **and** no current SOC 2 Type II / ISO 27001 |
| CTL-003 | controls | +5, flag | Questionnaire older than the tier's reassessment interval |
| FND-001 | residual | +8, flag | At least one open critical finding |
| RES-001 | residual | floor 45 | Tier 1 **and** control gaps ≥ 50 |
| RES-002 | residual | floor 65 | Restricted jurisdiction in footprint |
| RES-003 | residual | floor 45 | Expired contract with confidential/restricted data |

### Fact namespace

Rules read flattened facts built from the vendor profile:

| Prefix | Facts |
|---|---|
| `criticality.*` | `business_impact`, `data_classification`, `integration`, `substitutability`, `data_volume` |
| `country.*` | `restricted` (any restricted jurisdiction), `no_regime` (any jurisdiction without a data protection regime) |
| `privacy.*` | `categories`, `processes_personal_data`, `special_categories`, `has_dpa`, `sells_or_shares`, `transfer_mechanism`, `cross_border`, `transfer_needed`, `transfer_gap` |
| `contract.*` | `status`, `review_status`, `days_to_renewal`, `missing_clauses` |
| `controls.*` | one fact per domain, e.g. `controls.access_control` |
| `assurance.*` | `has_current_report`, `questionnaire_age_days`, `reassessment_overdue` |
| `findings.*` | `critical`, `high`, `medium`, `low` |
| `score.*` | component scores, `inherent`, `safeguard_gap`, `residual` (as available at that stage) |
| `tier` | the tier set after the criticality rules |

### Explaining a change

When a vendor is reassessed, VendorIQ compares the two results and reports, in this order: the residual delta,
the components and rule effects that moved it (largest first), rules that newly fired or cleared, and the
profile fields that changed (for example `controls.vulnerability_management: implemented → partial`). The
narrative is generated from that diff, never written by hand.

## 10. Adopting or tuning the model

1. Copy `ruleset-2026.1.json`, change `id`/`version`, and set `VIQ_RULESET_PATH`.
2. Re-weight factors to your risk appetite; keep each weight group summing to 1 (controls to 100).
3. Add rules for your policy (for example "no restricted data with Tier 4 vendors"), using only the facts above.
4. Run `vendoriq rules` to list what is active and `vendoriq score <profile.json>` to see the trace.
5. Add regression tests in `tests/test_rules.py` style for every rule you add.
6. Re-run assessments: stored results keep the old version, new ones record yours.
7. Replace the sample country table with your approved source (`VIQ_COUNTRY_TABLE`).

Model governance remains with your risk function: VendorIQ makes the scoring transparent and repeatable; it does
not decide your risk appetite.

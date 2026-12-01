# Example assessments

Three assessments from the **Brightpath Cloud (sample)** tenant. Brightpath Cloud and every vendor, person and
jurisdiction here are fictional; the figures are VendorIQ internal-methodology scores, not audit opinions.
Sample dates are relative to the day the sample is loaded, so these numbers reproduce exactly on any date:

```bash
vendoriq score --sample V-012          # or V-003, V-009; add --json for the full result
```

The same assessments are in the dashboard (**Risk register → vendor**) after `vendoriq load-sample`, and in the
Excel/PDF executive report. Formulas are in [methodology.md](methodology.md).

---

## 1. V-012 Drovask Dev Studio — critical, escalated

*Outsourced mobile app development. HQ and processing in Korvath (XK), a restricted jurisdiction in the sample
table. Tier 2 - High.*

| Component | Base | After rules | Main inputs |
|---|---:|---:|---|
| Criticality | 65.5 | 65.5 | impact 4, confidential data, network access, moderate substitutability |
| Country | 88.0 | **98.0** | single-jurisdiction footprint in Korvath (88.0, no data protection regime) |
| Privacy | 67.6 | 67.6 | account data only (exposure 45.2) but safeguard gap 90: no DPA, no transfer mechanism, no breach SLA, retention and sub-processors undefined |
| Contract | 74.0 | **79.0** | executed, but 7 of 8 standard clauses missing and never reviewed; renews in 60 days |
| Control gaps | 70.0 | **95.0** | MFA and logging missing, six domains partial, sub-processor management not assessed |

```
inherent      = 0.40 × 65.5 + 0.35 × 45.2 + 0.25 × 98.0 = 66.5
safeguard gap = 0.50 × 95.0 + 0.25 × 67.6 + 0.25 × 79.0 = 84.2     (control effectiveness 15.8)
residual      = 66.5 × (0.35 + 0.65 × 0.842) = 59.7  → FND-001 +8 → 67.7  (RES-002 floor 65 already met)
```

**Rules fired (8):** CRY-002 +10 (confidential data, no regime) · CRY-001 floor 90 + **escalation** ·
PRV-003 transfer-gap flag · CNT-002 +5 (renewal in 60 days, review not started) · CTL-001 +15 (network access
without MFA) · CTL-002 +10 (no current SOC 2 / ISO 27001) · FND-001 +8 (open critical finding) · RES-002 floor 65.

**Result:** residual **67.7, critical**; heat map Almost certain × Major in both views (safeguards credit
almost nothing). **Recommended actions** (from the executive report): CRO sign-off or an exit plan before
renewal; transfer mechanism; close the contract review; MFA and least-privilege access; request a current
SOC 2 Type II or ISO 27001 certificate; dated remediation plan for the critical finding.

---

## 2. V-003 Halverine Health Benefits — high, special-category data without a DPA

*Employee health benefits administration. HQ Borealis (XB, comprehensive regime), processing in Dravenia (XD,
partial regime). Tier 2 - High. Contract in negotiation, review "changes requested", renewal in 30 days.*

| Component | Base | After rules | Main inputs |
|---|---:|---:|---|
| Criticality | 59.5 | 59.5 | impact 3, restricted data, SSO integration, < 10k records |
| Country | 42.2 | 42.2 | riskiest Dravenia 46.8 × 0.7 + footprint mean 31.4 × 0.3 |
| Privacy | 85.6 | 85.6 | HR, **health** and government-ID data (exposure 81.2); safeguard gap 90 |
| Contract | 82.0 | **87.0** | in negotiation (30) + six missing clauses incl. DPA and breach notification |
| Control gaps | 34.0 | **49.0** | business continuity and sub-processor management missing; three partial |

```
inherent      = 0.40 × 59.5 + 0.35 × 81.2 + 0.25 × 42.2 = 62.8
safeguard gap = 0.50 × 49.0 + 0.25 × 85.6 + 0.25 × 87.0 = 67.7     (control effectiveness 32.3)
residual      = 62.8 × (0.35 + 0.65 × 0.677) = 49.6
```

**Rules fired (5):** PRV-001 floor 85 + **escalation** (special-category data without a DPA; privacy was
already 85.6) · PRV-003 transfer-gap flag (XD is not a comprehensive regime and no mechanism is on file) ·
CNT-002 +5 · CTL-002 +10 (SOC 2 period ended more than 15 months ago) · CTL-003 +5 (questionnaire older than the
Tier 2 interval).

**Result:** residual **49.6, high**; heat map moves from Likely × Moderate (inherent) to Possible × Moderate
(residual). Privacy and contract contribute about two thirds of the safeguard gap (43.2 of 67.7), so the fastest risk reduction
is contractual: sign the DPA with standard transfer clauses and a 72-hour breach notice before the renewal date.
Doing only that (DPA, standard contractual clauses, 72-hour breach notice and the two matching contract clauses)
lowers residual from 49.6 to 43.6, which is medium. You can try it without saving through `POST /api/v1/score` (what-if scoring) or apply it with
`PATCH /api/v1/vendors/{id}`, which reassesses and records the change.

---

## 3. V-009 Corvale Identity — why the score moved

*Workforce single sign-on and directory. HQ Eastmarch (XE), processing in Aurelia (XA). Tier 1 - Critical
(criticality 95.0; CRI-001 floor 75 for restricted data with network access). Contract executed and approved.*

Corvale has two assessment cycles in the sample. The latest residual is **35.5 (medium)**, up from 26.2:

| Driver | Before | After | Δ |
|---|---:|---:|---:|
| Residual rules | 0.0 | 8.0 | **+8.0** |
| Control gaps | 0.0 | 6.0 | **+6.0** |
| Safeguard gap | 7.6 | 10.6 | +3.0 |
| Criticality, country, privacy, contract, inherent | — | — | 0.0 |

**Input changes** recorded between the cycles:

- `controls.vulnerability_management`: implemented → partial
- `findings.critical`: 0 → 1
- `findings.high`: 0 → 1

**New rule:** FND-001 (open critical finding, residual +8).

> *Engine narrative:* Residual risk rose 9.3 points (26.2 -> 35.5), driven by residual rules
> +8.0, control gaps +6.0. New rules: FND-001.

**Reading it as a CRO:** inherent risk (65.6) did not change — the relationship is as critical as before. The
increase comes entirely from the vendor's own security posture: one critical and one high finding opened
after a partially remediated vulnerability programme. Controls are still strong (effectiveness 89.4), so the
response is a dated remediation plan, not a sourcing decision; closing the critical finding removes the +8.
On the heat map Corvale stays in **Rare × Severe**: a high-impact vendor whose likelihood is held down by its
controls.

---

### Portfolio context (same sample)

14 vendors: 1 critical, 3 high, 7 medium, 3 low residual. Average inherent 54.3 → residual 33.9 (37.6% lower);
tier-weighted residual index 34.9. 3 escalations (V-003 PRV-001, V-008 CNT-001, V-012 CRY-001), 7 renewals in
the next 90 days and 2 overdue reassessments.

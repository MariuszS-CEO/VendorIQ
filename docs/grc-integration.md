# GRC integration

VendorIQ is built to sit beside an existing GRC program rather than replace it: the engine produces explainable
scores, and the API hands them to whatever system of record your program uses.

> **Unofficial.** The export below is VendorIQ's own documented JSON shape. It is not a certified connector for
> any GRC product, and VendorIQ has no partnership or affiliation with any GRC vendor. Mapping it into a specific
> platform is done with that platform's own custom-integration or import tooling.

## Integration surfaces

| Surface | Endpoint / command | Typical use |
|---|---|---|
| GRC export (JSON) | `GET /api/v1/exports/grc` | Nightly job pushes vendors, scores and issues into the GRC platform |
| What-if scoring | `POST /api/v1/score` | Score a profile without saving (intake forms, procurement workflows) |
| Register | `GET /api/v1/vendors?rating=high&tier=1` | Pull filtered register rows |
| Executive report | `GET /api/v1/reports/executive.xlsx` / `.pdf` | Board pack, risk committee |
| Engine as a library | `from vendoriq.engine import score_vendor` | Embed the methodology in your own pipeline |
| CLI | `vendoriq score profile.json --json` | Batch scoring in CI or a data platform |
| OpenAPI | `/api/openapi.json`, docs at `/api/docs` | Generate a client |

All API calls need a bearer token. For a machine integration create a long-lived, revocable token for a
dedicated user with the `executive` role (view + export only):

```bash
vendoriq issue-token --tenant brightpath --email exec@brightpath.example --label grc-sync --days 90
```

## Export format `vendoriq.grc-export` 1.0

```json
{
  "format": "vendoriq.grc-export",
  "format_version": "1.0",
  "generator": "VendorIQ 0.1.0",
  "generated_at": "2026-12-01T15:53:51+00:00",
  "as_of": "2026-12-01",
  "organisation": "Brightpath Cloud (sample)",
  "ruleset": { "id": "vendoriq-core", "version": "2026.1" },
  "notice": "Scores use the VendorIQ internal methodology ...",
  "vendors": [
    {
      "external_id": "V-001",
      "name": "Lumicrest Hosting",
      "service": "Cloud infrastructure (IaaS) for the production platform",
      "category": "Infrastructure",
      "business_owner": "VP Platform Engineering",
      "status": "active",
      "tier": 1,
      "risk": {
        "inherent": 75.0, "residual": 32.5, "rating": "medium", "control_effectiveness": 87.2,
        "components": { "criticality": 100.0, "country": 25.3, "privacy": 41.0, "contract": 0.0, "controls": 5.0 }
      },
      "assessed_on": "2026-11-29",
      "next_review_due": "2027-04-30",
      "issues": [
        {
          "id": "V-001:CRI-001", "rule_id": "CRI-001", "title": "Restricted data with network-level access",
          "severity": "medium", "description": "...", "recommended_action": null, "status": "open"
        }
      ],
      "controls": [ { "domain": "access_control", "status": "implemented" } ],
      "evidence": {
        "soc2_type2_date": "2026-08-03", "iso27001_valid_until": "2028-01-05",
        "pentest_date": "2026-09-02", "questionnaire_completed": "2026-11-01"
      },
      "contract": {
        "status": "executed", "review_status": "approved", "renewal_date": "2027-09-27",
        "clauses_present": ["security_requirements", "breach_notification", "..."]
      },
      "jurisdictions": { "hq": "XA", "processing": ["XA", "XB"], "subprocessors": ["XE"] }
    }
  ]
}
```

(Abbreviated; `controls` always lists all ten domains.)

### Field reference

| Field | Notes |
|---|---|
| `external_id` | Stable vendor reference (`ref`); use it as the upsert key in the target system |
| `risk.*` | 0-100, higher is riskier; `rating` ∈ critical/high/medium/low; `tier` 1-4 |
| `issues[].id` | `<ref>:<rule_id>`, stable across exports, so an issue can be opened once and closed when it disappears |
| `issues[].severity` | `high` for escalation rules, `medium` for score-changing rules, `low` for flag-only rules |
| `issues[].recommended_action` | Suggested remediation from the executive report (may be null) |
| `controls[].status` | implemented / partial / missing / not_assessed |
| `evidence` | Dates of the vendor's assurance artefacts (ISO 8601 or null) |
| `jurisdictions` | Country-table codes; the bundled table uses fictional XA-XK codes |
| `notice` | Always carry this into the target system next to the score |

### Suggested mapping

| VendorIQ | Typical GRC concept |
|---|---|
| vendor (`external_id`, `name`, `business_owner`, `tier`) | Vendor / third party record |
| `risk.residual`, `risk.rating` | Vendor risk score / risk level (custom fields) |
| `issues[]` | Vendor risks or findings, linked to the vendor |
| `controls[]` | Security review questionnaire result |
| `evidence` | Vendor documents / review dates |
| `contract` | Contract metadata and renewal reminders |
| `next_review_due` | Next review date |

A sync job should: fetch the export, upsert vendors by `external_id`, upsert issues by `issues[].id`, close
issues that are no longer present, and store `ruleset.version` with each score so changes in methodology are
visible to auditors.

## Versioning

`format_version` follows semantic versioning: new optional fields bump the minor version, breaking changes bump
the major version. The ruleset version is independent: the methodology can change without changing the format.

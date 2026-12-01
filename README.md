# VendorIQ

**Third-party vendor risk assessment and executive risk scoring.**
VendorIQ keeps the vendor risk register, scores every vendor with a versioned and testable rules engine
(criticality, country, privacy, contract and control gaps → inherent and residual risk), explains *why* a score
moved, and produces heat maps and board-level Excel/PDF reports.

Built as a component for an existing GRC program: the scoring engine is a plain Python package, the API is
OpenAPI-documented, and assessments can be exported in a documented JSON shape for a GRC platform's custom
integration (for example Vanta or Drata; see [GRC integration](docs/grc-integration.md); the export is
unofficial and implies no partnership or affiliation).

[![CI](https://github.com/MariuszS-CEO/VendorIQ/actions/workflows/ci.yml/badge.svg)](https://github.com/MariuszS-CEO/VendorIQ/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

> **Sample data.** Every screenshot and example uses **Brightpath Cloud (sample)**, a fictional organisation, with
> fictional vendors and fictional jurisdictions. It is not the author's organisation or any real company.
> Scores follow VendorIQ's internal methodology: they are management estimates for prioritising third-party
> risk, **not** an audit opinion, a certification or legal advice.

**Contents:** [Screenshots](#screenshots) · [Risk methodology](#risk-methodology) ·
[Example assessments](#example-assessments) · [Architecture diagrams](#architecture-diagrams) ·
[Demo workflow](#demo-workflow) · [Quick start](#quick-start) · [Sample sign-in](#sample-sign-in) ·
[Testing and CI](#testing-and-ci) · [Repository layout](#repository-layout) · [License](#license)

## Screenshots

Captured with headless Chrome from the running stack with the sample tenant loaded.

**Vendor risk register:** residual rating distribution, escalations and the register with component sparklines.

![Vendor risk register](docs/screenshots/register.png)

**Vendor assessment:** score breakdown per component and factor, the rules-engine trace, and *why the score
moved* since the previous cycle.

![Vendor assessment detail](docs/screenshots/vendor-assessment.png)

**Risk heat map:** likelihood × impact, residual or inherent.

![Risk heat map](docs/screenshots/heatmap.png)

**Executive report:** headline, heat map, escalations, movers and prioritised actions; downloads as PDF, Excel
or GRC JSON.

![Executive report](docs/screenshots/executive-report.png)

<details>
<summary>Country risk, privacy and contract review tracking</summary>

![Country risk](docs/screenshots/country-risk.png)
![Privacy risk](docs/screenshots/privacy.png)
![Contract review tracking](docs/screenshots/contracts.png)

</details>

## Risk methodology

The scoring model is VendorIQ's own methodology (ruleset `vendoriq-core` 2026.1), not an official standard.
It is written so a GRC program can adopt or re-weight it, and every number lives in one JSON ruleset file.
Full detail: **[docs/methodology.md](docs/methodology.md)**.

All components are scored 0-100 (higher is riskier).

| Component | What it measures | How |
|---|---|---|
| **Criticality** | How much the business depends on the vendor | Business impact 30%, data classification 30%, integration depth 15%, substitutability 15%, records processed 10%. Sets the **tier** (T1 ≥ 70, T2 ≥ 50, T3 ≥ 30, T4) and reassessment cadence (180 / 365 / 730 / 1095 days) |
| **Country** | Where the vendor and its data are | 0.7 × riskiest jurisdiction + 0.3 × footprint mean (HQ, processing, sub-processors) over rule of law, data protection, government access and stability |
| **Privacy** | Personal data exposure and safeguards | GDPR/CCPA-style data categories (special categories: health, biometric, children), volume and cross-border flow, plus safeguard gaps (DPA, transfer mechanism, 72 h breach notice, retention, sub-processor disclosure, selling/sharing) |
| **Contract** | Contract status and coverage | Status (executed / in negotiation / expired / none), eight standard clauses, overdue review; review workflow tracked per vendor |
| **Control gaps** | Security questionnaire | Ten weighted domains (access control 15 … privacy program 7); partial = half, not assessed = missing |

```
inherent      = 0.40 × criticality + 0.35 × privacy exposure + 0.25 × country
safeguard gap = 0.50 × controls    + 0.25 × privacy          + 0.25 × contract
residual      = inherent × (0.35 + 0.65 × safeguard gap / 100), then residual rules
rating        = critical ≥ 65 · high ≥ 45 · medium ≥ 25 · low
```

**Inherent vs residual.** Inherent risk is the exposure if no safeguard worked; residual is what is left after
the vendor's controls, privacy safeguards and contract terms. Perfect safeguards keep 35% of inherent risk,
because controls reduce likelihood, not the impact of losing a critical supplier.

**Rules engine.** 16 versioned rules (JSON, closed operator set, nothing evaluated as code) add points, set
floors, raise flags or escalate to the CRO, for example *special-category data without a DPA → privacy floor 85,
escalate* or *restricted jurisdiction → residual floor 65*. Every hit is traced with its before/after value, and
reassessments produce a component-level explanation of the change.

**Country data is a sample.** The bundled table holds eight fictional jurisdictions (ISO user-assigned codes
XA-XK). It is illustrative, not a live feed, not taken from any commercial index, and says nothing about real
countries; point `VIQ_COUNTRY_TABLE` at your approved source.

## Example assessments

Three written assessments from the sample, each also visible in the dashboard and reproducible with
`vendoriq score --sample <ref>`: **[docs/example-assessments.md](docs/example-assessments.md)**.

| Vendor | Tier | Inherent → residual | Rating | Why |
|---|---|---|---|---|
| V-012 Drovask Dev Studio | T2 | 66.5 → **67.7** | critical | Restricted jurisdiction (CRY-001, RES-002), MFA missing on a network integration, no current assurance, open critical finding; 8 rules fired, escalated |
| V-003 Halverine Health Benefits | T2 | 62.8 → **49.6** | high | Health data without a DPA (PRV-001, escalated), transfer gap, contract in negotiation renewing in 30 days |
| V-009 Corvale Identity | T1 | 65.6 → **35.5** | medium | Rose 9.3 points since the last cycle: a new critical finding (FND-001 +8) and vulnerability management slipped to partial |

**Sample portfolio:** 14 vendors: 1 critical, 3 high, 7 medium, 3 low. Average inherent 54.3 → residual 33.9
(safeguards reduce risk by 37.6%); 3 escalations; 7 renewals within 90 days.

## Architecture diagrams

```mermaid
flowchart LR
  subgraph pkg["vendoriq package"]
    engine["Scoring framework<br/>criticality, country, privacy,<br/>contract, controls"]
    rules["Rules engine<br/>ruleset-2026.1.json"]
    cli["CLI: vendoriq score / rules"]
    rules --> engine --> cli
  end
  web["React dashboard"] -->|"REST /api/v1"| api["FastAPI<br/>auth, register, portfolio, reports"]
  api --> engine
  api --> db[("PostgreSQL<br/>SQLAlchemy + Alembic")]
  api -->|"Excel / PDF"| board["Risk committee / board"]
  api -->|"JSON export"| grc["GRC platform"]
```

```mermaid
flowchart LR
  profile["Vendor profile<br/>questionnaire, contract,<br/>privacy, locations, findings"] --> comps["Component scores"]
  comps --> rules["Rules<br/>add / floor / flag / escalate"]
  rules --> inh["Inherent"]
  rules --> gap["Safeguard gap"]
  inh --> res["Residual + rating + tier"]
  gap --> res
  res --> out["Heat map cell · rule trace ·<br/>change explanation · actions"]
```

More diagrams (data model, request flow, security model): [docs/architecture.md](docs/architecture.md).

## Demo workflow

1. **Start and load the sample:** `docker compose up --build -d`, then
   `docker compose run --rm api vendoriq load-sample` (or `make demo dev-api dev-web` without Docker).
2. **Sign in** at http://localhost:8080 as `cro@brightpath.example` (see [Sample sign-in](#sample-sign-in)).
3. **Risk register:** sort by residual, filter to Tier 1, note the three escalations.
4. **Open V-012 Drovask Dev Studio:** read the component breakdown and the 8-rule trace that makes it critical.
5. **Open V-009 Corvale Identity:** *Why the score moved* shows +9.3 from a new critical finding.
6. **Heat map:** switch between **Inherent** and **Residual** to see what safeguards are worth.
7. **Country risk / Privacy:** the restricted jurisdiction (Korvath, sample) and the vendors with DPA or transfer gaps.
8. **Contracts:** record a contract review for Halverine (V-003); the vendor is reassessed automatically.
9. **Executive report:** download the PDF and Excel workbook, or the GRC JSON export.
10. **Score without saving:** `vendoriq score examples/vendor-profile.json` or `POST /api/v1/score`.

## Quick start

**Docker (PostgreSQL + API + dashboard)**

```bash
cp .env.example .env               # set POSTGRES_PASSWORD
docker compose up --build -d
docker compose run --rm api vendoriq load-sample
# dashboard http://localhost:8080 · API docs http://localhost:8000/api/docs
```

**Local development (SQLite)**

```bash
make install                       # .venv with vendoriq[dev] + web dependencies
make demo                          # migrate + load the sample into ./vendoriq.db
make dev-api                       # http://localhost:8000/api/docs
make dev-web                       # http://localhost:5173
```

**Engine only**

```bash
pip install .                      # pydantic is the only dependency
vendoriq score examples/vendor-profile.json
vendoriq score --sample V-012 --json
vendoriq rules
```

```python
from datetime import date
from vendoriq.engine import VendorProfile, score_vendor

result = score_vendor(VendorProfile.model_validate_json(open("examples/vendor-profile.json").read()), date.today())
print(result.residual, result.rating, [hit.rule_id for hit in result.rules_fired])
```

Configuration is via `VIQ_`-prefixed environment variables (database URL, token TTL, lockout, custom ruleset,
country table): see [.env.example](.env.example).

## Sample sign-in

Demo-only accounts, created by `vendoriq load-sample` in the fictional `brightpath` tenant. They use the
`@brightpath.example` reserved domain and one shared demo password, **`VendorIQ-Demo-2026!`**.
`load-sample` refuses to run when `VIQ_ENVIRONMENT=production`.

| Email | Role | Can |
|---|---|---|
| `admin@brightpath.example` | admin | everything |
| `cro@brightpath.example` | risk_manager | everything, including contract review decisions and the audit log |
| `analyst@brightpath.example` | analyst | view, edit vendors, export |
| `exec@brightpath.example` | executive | view and export reports |

## Testing and CI

```bash
make lint                          # ruff, ruff format --check, mypy, tsc
make test                          # pytest on SQLite with coverage
VIQ_TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/vendoriq_test make test-pg
```

The suite covers every rule (fires and does not fire), component formulas, rating and tier bands, change
explanations, the API (auth, lockout, roles, tenant isolation, register CRUD, contract reviews, what-if scoring),
Excel/PDF/GRC exports, migrations and the CLI. The same tests run on SQLite and PostgreSQL.

[CI](.github/workflows/ci.yml) runs ruff and mypy, pytest on SQLite (with coverage) and PostgreSQL 16, Alembic
migrations and the sample load on PostgreSQL, an engine-only install, the web type check and build, and the
Docker image builds.

## Repository layout

```
src/vendoriq/
  engine/            scoring framework + rules engine (types, rules, country, privacy, contracts, scoring)
  data/              ruleset-2026.1.json, country-risk-sample.json, sample-portfolio.json
  api/               FastAPI app: config, db, models, security, routers/, services/ (portfolio, reporting, seed)
  migrations/        Alembic environment and versions
  cli.py             vendoriq score | rules | migrate | load-sample | issue-token | serve
  sample.py          fictional Brightpath Cloud (sample) portfolio loader
tests/               pytest suite (SQLite and PostgreSQL)
web/                 React + TypeScript dashboard (Vite), nginx config, Dockerfile
docs/                methodology, example assessments, architecture, GRC integration, screenshots
examples/            vendor-profile.json for the CLI
Dockerfile           API image · docker-compose.yml · Makefile · .github/workflows/ci.yml
```

## License

[MIT](LICENSE) © 2026 MariuszS-CEO

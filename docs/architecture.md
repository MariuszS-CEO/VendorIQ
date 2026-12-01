# Architecture

VendorIQ is split so the risk logic can be used without the service: the **`vendoriq` package** holds the
scoring framework and rules engine (dependency: pydantic only), the **API** wraps it with persistence,
authentication and reporting, and the **dashboard** is a static React app that only talks to the API.

## Components

```mermaid
flowchart LR
  subgraph pkg["vendoriq package (pip install vendoriq)"]
    types["engine.types<br/>VendorProfile, ScoreResult"]
    rules["engine.rules<br/>JSON rules, closed operators"]
    comp["engine.country / privacy / contracts"]
    scoring["engine.scoring<br/>score_vendor, explain_change"]
    data[("ruleset-2026.1.json<br/>country-risk-sample.json")]
    cli["vendoriq CLI"]
    types --> scoring
    comp --> scoring
    rules --> scoring
    data --> scoring
    scoring --> cli
  end
  subgraph api["API (vendoriq[api])"]
    routers["FastAPI routers<br/>auth, vendors, portfolio, reports"]
    services["services<br/>portfolio views, reporting, seed"]
    orm["SQLAlchemy 2 models"]
    alembic["Alembic migrations"]
  end
  web["React dashboard<br/>(Vite build, nginx)"]
  db[("PostgreSQL")]
  grc["GRC platform<br/>custom integration"]
  web -- "/api/v1 (bearer token)" --> routers
  routers --> services
  services --> scoring
  services --> orm
  orm --> db
  alembic --> db
  routers -- "xlsx / pdf / JSON export" --> grc
```

## Scoring pipeline

```mermaid
flowchart TD
  P["Vendor profile<br/>(questionnaire, contract, privacy, locations, findings)"] --> F["Build facts"]
  F --> C1["Criticality"] --> T["Tier"]
  T --> C2["Country"] --> C3["Privacy"] --> C4["Contract"] --> C5["Control gaps"]
  C1 & C2 & C3 & C4 & C5 --> R1["Rules per target<br/>add, floor, cap, flag"]
  R1 --> I["Inherent = 0.40 crit + 0.35 privacy exposure + 0.25 country"]
  R1 --> G["Safeguard gap = 0.50 controls + 0.25 privacy + 0.25 contract"]
  I & G --> RS["Residual = inherent x (0.35 + 0.65 gap)"]
  RS --> R2["Residual rules"] --> OUT["ScoreResult<br/>rating, tier, heat cell, rule trace, flags"]
```

Rules for a target run immediately after that component is computed, so a later target can read the adjusted
value (for example `score.controls` in RES-001). The trace records the value before and after each rule.

## Data model

```mermaid
erDiagram
  TENANTS ||--o{ USERS : has
  TENANTS ||--o{ VENDORS : owns
  USERS ||--o{ API_TOKENS : holds
  VENDORS ||--o{ ASSESSMENTS : "scored in"
  VENDORS ||--o{ CONTRACT_REVIEWS : "reviewed in"
  TENANTS ||--o{ AUDIT_LOG : records
  TENANTS {
    uuid id
    string slug
    string home_jurisdiction
    bool is_sample
  }
  VENDORS {
    uuid id
    string ref
    string name
    json profile
    string status
  }
  ASSESSMENTS {
    uuid id
    date assessed_on
    string ruleset_version
    float inherent
    float residual
    json profile
    json result
  }
  CONTRACT_REVIEWS {
    uuid id
    string review_status
    string reviewer
    date reviewed_on
  }
  AUDIT_LOG {
    uuid id
    string action
    string entity
    json detail
  }
```

- **Assessments are immutable snapshots** of both the profile and the full result (including the rule trace), so
  any historic score can be explained with the ruleset version that produced it, even after the rules change.
- Vendor `profile` is a JSON document validated by the same pydantic model the engine uses (`extra="forbid"`).
- Every tenant-scoped query goes through one helper that filters on `tenant_id`; cross-tenant ids return 404.

## Request flow: updating a vendor

```mermaid
sequenceDiagram
  participant U as Analyst (dashboard)
  participant A as API
  participant E as vendoriq engine
  participant D as PostgreSQL
  U->>A: PATCH /api/v1/vendors/{id} {privacy: {has_dpa: true}}
  A->>A: check role (vendors:edit), merge section, validate profile
  A->>D: load vendor + latest assessment
  A->>E: score_vendor(new profile, today)
  E-->>A: ScoreResult (components, rules, residual)
  A->>E: explain_change(previous, new)
  A->>D: insert assessment + audit_log entry
  A-->>U: vendor detail with "why the score moved"
```

## Security model

| Concern | Implementation |
|---|---|
| Authentication | Email + password per tenant (bcrypt), opaque bearer tokens (`viq_…`) stored only as SHA-256 digests, configurable TTL, logout revokes |
| Brute force | Per-user failure counter and lockout (`VIQ_LOGIN_MAX_FAILURES`, `VIQ_LOGIN_LOCKOUT_MINUTES`); unknown users still pay the hash cost |
| Authorisation | Roles → permissions: `admin` and `risk_manager` (all), `analyst` (view, edit, export), `executive` (view, export). Contract review decisions need `contracts:review`; the audit log needs `audit:view` |
| Tenant isolation | `tenant_id` on every row; scoped lookups; tests assert cross-tenant access fails |
| Audit | Logins (including failures), vendor create/update/assess, contract reviews and every export are written to `audit_log` |
| Input validation | Pydantic models with `extra="forbid"`; unknown jurisdictions rejected with 422 |
| Rules safety | Rules are JSON with a closed operator set; nothing is evaluated as code |
| Sample data | `vendoriq load-sample` refuses to run when `VIQ_ENVIRONMENT=production`; there is no override flag |
| Containers | Non-root API user, unprivileged nginx for the web image, health checks, ports bound to localhost in compose |

The dashboard keeps its token in `sessionStorage` and sends it as a bearer header; it does not use cookies, so
there is no CSRF surface. Put the stack behind your SSO-aware reverse proxy for production; the bundled login is
deliberately simple.

## Deployment

`docker compose up` runs PostgreSQL, a one-shot `migrate` job (`vendoriq migrate` → Alembic upgrade head), the
API (uvicorn) and the web image (nginx serving the Vite build and proxying `/api`). Configuration is environment
variables with the `VIQ_` prefix; see [`.env.example`](../.env.example).

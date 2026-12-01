from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import login
from vendoriq.api.models import Tenant


def test_health_and_openapi(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}
    spec = client.get("/api/openapi.json").json()
    assert spec["info"]["title"] == "VendorIQ API"
    assert "/api/v1/score" in spec["paths"] and "/api/v1/exports/grc" in spec["paths"]
    res = client.get("/healthz")
    assert res.headers["X-Content-Type-Options"] == "nosniff"


def test_login_failures_and_lockout(client: TestClient, sample: Tenant) -> None:
    bad = {"tenant": "brightpath", "email": "exec@brightpath.example", "password": "wrong"}
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json=bad).status_code == 401
    good = {**bad, "password": "VendorIQ-Demo-2026!"}
    assert client.post("/api/v1/auth/login", json=good).status_code == 429
    assert client.get("/api/v1/vendors").status_code == 401


def test_logout_revokes_token(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    assert client.get("/api/v1/auth/me", headers=h).json()["is_sample"] is True
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_register_sorted_and_filtered(client: TestClient, sample: Tenant) -> None:
    h = login(client, "analyst@brightpath.example")
    rows = client.get("/api/v1/vendors", headers=h).json()
    assert len(rows) == 14
    assert rows[0]["ref"] == "V-012" and rows[0]["rating"] == "critical"
    assert [r["residual"] for r in rows] == sorted((r["residual"] for r in rows), reverse=True)
    assert {r["ref"] for r in client.get("/api/v1/vendors?rating=high", headers=h).json()} == {
        "V-003",
        "V-006",
        "V-008",
    }
    assert len(client.get("/api/v1/vendors?tier=1", headers=h).json()) == 4
    assert [r["ref"] for r in client.get("/api/v1/vendors?q=ardenvale", headers=h).json()] == ["V-002"]
    corvale = next(r for r in rows if r["ref"] == "V-009")
    assert corvale["residual_change"] == 9.3


def test_vendor_detail_has_breakdown_history_and_change(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    vid = next(r["id"] for r in client.get("/api/v1/vendors", headers=h).json() if r["ref"] == "V-001")
    d = client.get(f"/api/v1/vendors/{vid}", headers=h).json()
    assert set(d["result"]["components"]) == {"criticality", "country", "privacy", "contract", "controls"}
    assert len(d["history"]) == 2
    assert d["change"]["rules_cleared"] == ["CTL-001", "FND-001"]
    assert d["jurisdictions"] == {"XA": "Aurelia", "XB": "Borealis", "XE": "Eastmarch"}
    a = client.get(f"/api/v1/vendors/{vid}/assessments/{d['history'][1]['id']}", headers=h).json()
    assert a["profile"]["controls"]["access_control"] == "partial"


def test_rbac(client: TestClient, sample: Tenant) -> None:
    ex = login(client, "exec@brightpath.example")
    an = login(client, "analyst@brightpath.example")
    vid = client.get("/api/v1/vendors", headers=ex).json()[0]["id"]
    assert client.patch(f"/api/v1/vendors/{vid}", json={"findings": {"critical": 0}}, headers=ex).status_code == 403
    review = {"review_status": "approved"}
    assert client.post(f"/api/v1/vendors/{vid}/contract-reviews", json=review, headers=an).status_code == 403
    assert client.get("/api/v1/audit-log", headers=an).status_code == 403
    assert client.get("/api/v1/reports/executive", headers=ex).status_code == 200


def test_update_reassesses_and_explains(client: TestClient, sample: Tenant) -> None:
    h = login(client, "analyst@brightpath.example")
    row = next(r for r in client.get("/api/v1/vendors", headers=h).json() if r["ref"] == "V-012")
    res = client.patch(
        f"/api/v1/vendors/{row['id']}",
        headers=h,
        json={"findings": {"critical": 0, "high": 0}, "note": "Pen test retest passed"},
    )
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["history"][0]["trigger"] == "profile_update" and d["history"][0]["note"] == "Pen test retest passed"
    assert "FND-001" in d["change"]["rules_cleared"]
    assert {c["path"] for c in d["change"]["input_changes"]} == {"findings.critical", "findings.high"}
    assert d["result"]["rating"] == "critical"  # restricted jurisdiction still floors the residual score


def test_contract_review_clears_renewal_rule(client: TestClient, sample: Tenant) -> None:
    h = login(client, "cro@brightpath.example")
    row = next(r for r in client.get("/api/v1/vendors", headers=h).json() if r["ref"] == "V-002")
    before = client.get(f"/api/v1/vendors/{row['id']}", headers=h).json()["result"]
    assert "CNT-002" in [x["rule_id"] for x in before["rules_fired"]]
    res = client.post(
        f"/api/v1/vendors/{row['id']}/contract-reviews",
        headers=h,
        json={
            "review_status": "approved",
            "reviewer": "Legal - Employment",
            "notes": "Audit clause agreed",
            "clauses": [
                *client.get(f"/api/v1/vendors/{row['id']}", headers=h).json()["profile"]["contract"]["clauses"],
                "right_to_audit",
            ],
        },
    )
    assert res.status_code == 201, res.text
    d = res.json()
    assert d["profile"]["contract"]["review_status"] == "approved"
    assert d["profile"]["contract"]["last_reviewed"] == date.today().isoformat()
    assert set(d["change"]["rules_cleared"]) == {"CNT-002", "CNT-003"}
    assert d["result"]["residual"] < before["residual"]
    assert d["contract_reviews"][0]["notes"] == "Audit clause agreed"
    log = client.get("/api/v1/audit-log", headers=h).json()
    assert log[0]["action"] == "contract.reviewed"


def test_create_vendor_and_validation(client: TestClient, sample: Tenant) -> None:
    h = login(client, "analyst@brightpath.example")
    profile = {
        "ref": "V-099",
        "name": "Test Vendor (fictional)",
        "service": "Testing",
        "criticality": {"business_impact": 2, "data_classification": "internal"},
        "locations": {"hq": "XA"},
        "contract": {"status": "executed", "renewal_date": (date.today() + timedelta(days=400)).isoformat()},
    }
    res = client.post("/api/v1/vendors", json={"profile": profile, "business_owner": "IT"}, headers=h)
    assert res.status_code == 201, res.text
    assert res.json()["history"][0]["trigger"] == "created"
    assert client.post("/api/v1/vendors", json={"profile": profile}, headers=h).status_code == 409
    bad = {**profile, "ref": "V-098", "locations": {"hq": "ZZ"}}
    assert client.post("/api/v1/vendors", json={"profile": bad}, headers=h).status_code == 422
    assert (
        client.post("/api/v1/vendors", json={"profile": {**profile, "ref": "V-097", "extra": 1}}, headers=h).status_code
        == 422
    )


def test_stateless_score_endpoint(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    profile = {
        "ref": "WHATIF",
        "name": "What-if",
        "criticality": {"business_impact": 5, "data_classification": "restricted", "integration": "network"},
        "locations": {"hq": "XK"},
    }
    r = client.post("/api/v1/score?as_of=2026-12-01", json=profile, headers=h).json()
    assert r["tier"] == 1 and r["rating"] == "critical"
    assert client.get("/api/v1/vendors", headers=h).json()[0]["ref"] != "WHATIF"


def test_portfolio_views(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    s = client.get("/api/v1/portfolio/summary", headers=h).json()
    assert s["is_sample"] and "not an audit opinion" in s["notice"]
    assert s["data"]["by_rating"] == {"critical": 1, "high": 3, "medium": 7, "low": 3}
    assert len(s["data"]["escalations"]) == 3
    for basis in ("residual", "inherent"):
        hm = client.get(f"/api/v1/portfolio/heatmap?basis={basis}", headers=h).json()["data"]
        assert len(hm["cells"]) == 25 and sum(c["count"] for c in hm["cells"]) == 14
    c = client.get("/api/v1/portfolio/countries", headers=h).json()["data"]
    assert c["jurisdictions"][0]["code"] == "XK" and "fictional" in c["table"]["notice"]
    p = client.get("/api/v1/portfolio/privacy", headers=h).json()["data"]
    assert p["without_dpa"] == 2 and p["vendors"][0]["ref"] == "V-003"
    k = client.get("/api/v1/portfolio/contracts", headers=h).json()["data"]
    assert {x["ref"] for x in k["renewing_90d"]} >= {"V-002", "V-003", "V-005"}
    assert len(k["clause_coverage"]) == 8
    m = client.get("/api/v1/methodology", headers=h).json()
    assert m["ruleset"]["version"] == "2026.1" and len(m["ruleset"]["rules"]) == 16


def test_tenant_isolation(client: TestClient, sample: Tenant, other_tenant: Tenant) -> None:
    mine = login(client, "exec@brightpath.example")
    vid = client.get("/api/v1/vendors", headers=mine).json()[0]["id"]
    theirs = login(client, "admin@otherco.example", tenant="otherco")
    assert client.get("/api/v1/vendors", headers=theirs).json() == []
    assert client.get(f"/api/v1/vendors/{vid}", headers=theirs).status_code == 404
    assert client.patch(f"/api/v1/vendors/{vid}", json={"note": "x"}, headers=theirs).status_code == 404

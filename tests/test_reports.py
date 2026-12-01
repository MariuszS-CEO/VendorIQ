import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.conftest import login
from vendoriq.api.models import Tenant


def test_executive_report_json(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    rep = client.get("/api/v1/reports/executive", headers=h).json()
    assert rep["headline"].startswith("Brightpath Cloud (sample) manages 14 assessed vendors: 1 critical, 3 high")
    assert rep["top_vendors"][0]["ref"] == "V-012"
    assert rep["actions"][0]["priority"] == "P1"
    assert {m["ref"] for m in rep["movers"]} == {"V-001", "V-004", "V-006", "V-009"}
    assert "not an audit opinion" in rep["notice"]


def test_excel_report(client: TestClient, sample: Tenant) -> None:
    h = login(client, "cro@brightpath.example")
    res = client.get("/api/v1/reports/executive.xlsx", headers=h)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Summary", "Register", "Heat map", "Rules fired", "Actions", "Contracts", "Methodology"]
    reg = wb["Register"]
    assert reg.max_row == 15 and reg["A2"].value == "V-012"
    assert wb["Methodology"].max_row == 17


def test_pdf_report(client: TestClient, sample: Tenant) -> None:
    h = login(client, "exec@brightpath.example")
    res = client.get("/api/v1/reports/executive.pdf", headers=h)
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert len(res.content) > 4000


def test_grc_export_shape(client: TestClient, sample: Tenant) -> None:
    h = login(client, "cro@brightpath.example")
    data = client.get("/api/v1/exports/grc", headers=h).json()
    assert (data["format"], data["format_version"]) == ("vendoriq.grc-export", "1.0")
    assert len(data["vendors"]) == 14
    v = next(x for x in data["vendors"] if x["external_id"] == "V-012")
    assert v["risk"]["rating"] == "critical" and len(v["controls"]) == 10
    sev = {i["rule_id"]: i["severity"] for i in v["issues"]}
    assert sev["CRY-001"] == "high" and sev["PRV-003"] == "low"
    assert all(i["status"] == "open" for i in v["issues"])

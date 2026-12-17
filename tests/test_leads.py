import pytest
from fastapi.testclient import TestClient

from app.main import LEADS, app

client = TestClient(app)
VALID = {
    "name": "Ana Pérez",
    "email": "ana@empresa.com",
    "company": "Empresa SA",
    "message": "Quiero una cotización",
}


@pytest.fixture(autouse=True)
def clear():
    LEADS.clear()


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_root_describes_service():
    r = client.get("/")
    assert r.status_code == 200 and "POST /leads" in r.json()["endpoints"]


def test_create_lead_ok():
    r = client.post("/leads", json=VALID)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "ok" and body["id"] and body["receivedAt"].endswith("Z")
    assert len(LEADS) == 1


def test_company_is_optional():
    payload = {k: v for k, v in VALID.items() if k != "company"}
    assert client.post("/leads", json=payload).status_code == 201


def test_list_returns_saved_leads(monkeypatch):
    monkeypatch.setenv("LEADS_READ_KEY", "secreto")
    client.post("/leads", json=VALID)
    r = client.get("/leads", headers={"X-API-Key": "secreto"})
    assert r.json()["count"] == 1 and r.json()["leads"][0]["email"] == VALID["email"]
    assert client.get("/leads?key=secreto").status_code == 200


def test_list_requires_key(monkeypatch):
    monkeypatch.setenv("LEADS_READ_KEY", "secreto")
    assert client.get("/leads").status_code == 401
    assert client.get("/leads?key=mal").status_code == 401


def test_list_disabled_without_configured_key(monkeypatch):
    monkeypatch.delenv("LEADS_READ_KEY", raising=False)
    assert client.get("/leads?key=").status_code == 401


@pytest.mark.parametrize("field", ["name", "email", "message"])
def test_missing_required_field(field):
    payload = {k: v for k, v in VALID.items() if k != field}
    r = client.post("/leads", json=payload)
    assert r.status_code == 422 and r.json()["field"] == field
    assert LEADS == []


def test_blank_name_rejected():
    r = client.post("/leads", json={**VALID, "name": "   "})
    assert r.status_code == 422 and r.json()["field"] == "name"


@pytest.mark.parametrize("email", ["sin-arroba", "a@b", "a b@c.com", "@x.com", "a@@x.com"])
def test_invalid_email(email):
    r = client.post("/leads", json={**VALID, "email": email})
    assert r.status_code == 422 and r.json()["error"] == "Email inválido"


def test_wrong_type():
    r = client.post("/leads", json={**VALID, "name": 123})
    assert r.status_code == 422 and r.json()["field"] == "name"


def test_too_long_message():
    r = client.post("/leads", json={**VALID, "message": "x" * 2001})
    assert r.status_code == 422


def test_malformed_json():
    r = client.post("/leads", content="{no es json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and "error" in r.json()


def test_body_not_object():
    r = client.post("/leads", json=["a", "b"])
    assert r.status_code == 422 and "error" in r.json()

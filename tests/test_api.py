from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_overview_and_pair():
    r = client.get("/api/overview?timeframe=H1")
    assert r.status_code == 200
    body = r.json()
    assert "kpis" in body
    if body.get("best_pair"):
        y, x = body["best_pair"].split("/")
        d = client.get(f"/api/pair/{y}/{x}?timeframe=H1")
        assert d.status_code == 200
        detail = d.json()
        assert "charts" in detail
        assert "trades" in detail


def test_config():
    r = client.get("/api/config")
    assert r.status_code == 200
    assert "highlights" in r.json()

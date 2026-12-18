from app.engine import ENGINE_NAME


def test_health_reports_engine(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "engine": ENGINE_NAME}

"""Rastreio em produção: cada requisição tem um id, que aparece na resposta e em todo log dela."""

from __future__ import annotations

import json
import logging
import re

from app import deps


def _access(caplog) -> list[dict]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "ironrent.access"]


def test_every_response_carries_a_request_id(client):
    r = client.get("/health")
    assert re.fullmatch(r"[0-9a-f]{32}", r.headers["X-Request-ID"])
    assert client.get("/health").headers["X-Request-ID"] != r.headers["X-Request-ID"]


def test_request_id_from_the_caller_is_kept(client):
    r = client.get("/health", headers={"X-Request-ID": "vercel-abc.123_x"})
    assert r.headers["X-Request-ID"] == "vercel-abc.123_x"


def test_unsafe_request_id_is_replaced(client):
    for bad in ("tem espaco", "a" * 65, "quebra\\nlinha", "<script>"):
        r = client.get("/health", headers={"X-Request-ID": bad})
        assert r.headers["X-Request-ID"] != bad
        assert re.fullmatch(r"[0-9a-f]{32}", r.headers["X-Request-ID"])


def test_server_timing_header(client):
    assert re.fullmatch(r"app;dur=\d+(\.\d+)?", client.get("/health").headers["Server-Timing"])


def test_access_log_is_one_json_line_per_request(client, caplog, owner, customer):
    caplog.set_level(logging.INFO, logger="ironrent.access")
    r = client.get("/bookings/999", headers={"Authorization": customer["Authorization"]})
    line = _access(caplog)[-1]
    assert line["request_id"] == r.headers["X-Request-ID"]
    assert line["method"] == "GET"
    assert line["route"] == "/bookings/{booking_id}"  # o modelo da rota, não o id (não explode cardinalidade)
    assert line["status"] == 404
    assert isinstance(line["duration_ms"], float)
    assert "Authorization" not in json.dumps(line) and "Bearer" not in json.dumps(line)


def test_logs_written_during_the_request_get_its_id(client, caplog, monkeypatch):
    from app.config import settings

    caplog.set_level(logging.INFO)
    monkeypatch.setattr(settings, "asaas_webhook_token", "t" * 40)
    r = client.post("/webhooks/asaas", json={"id": "evt_x", "event": "ALGO_NOVO"}, headers={"asaas-access-token": "t" * 40})
    assert r.status_code == 200
    ignored = [rec for rec in caplog.records if rec.name == "ironrent.webhooks"]
    assert ignored and ignored[0].request_id == r.headers["X-Request-ID"]


def test_unexpected_error_answers_500_with_the_id_to_quote(client, caplog):
    def boom():
        raise RuntimeError("falha inesperada")

    client.app.add_api_route("/boom", boom)
    caplog.set_level(logging.INFO)
    r = client.get("/boom")
    assert r.status_code == 500
    rid = r.headers["X-Request-ID"]
    assert r.json() == {"detail": "Erro interno. Informe este código ao suporte.", "request_id": rid}
    errors = [rec for rec in caplog.records if rec.levelno >= logging.ERROR]
    assert errors and errors[0].request_id == rid and errors[0].exc_info
    assert _access(caplog)[-1]["status"] == 500


def test_ready_checks_the_database(client):
    r = client.get("/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready" and body["database"] == "ok" and body["engine"] in ("cpp", "python")


def test_not_ready_when_the_database_is_down(client):
    class Down:
        def execute(self, *_a, **_kw):
            raise ConnectionError("banco fora do ar")

    client.app.dependency_overrides[deps.get_db] = lambda: Down()
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["database"] == "erro"
    assert client.get("/health").status_code == 200  # vivo, mas não pronto


def test_error_500_reaches_the_browser_with_cors(client):
    """O site (outro domínio) precisa ler o código do suporte; sem CORS o navegador esconde a resposta."""
    def boom():
        raise RuntimeError("falha inesperada")

    client.app.add_api_route("/boom-cors", boom)
    r = client.get("/boom-cors", headers={"Origin": "https://ironrent.example"})
    assert r.status_code == 500
    assert r.headers.get("access-control-allow-origin") in ("*", "https://ironrent.example")
    assert r.json()["request_id"] == r.headers["X-Request-ID"]


def test_log_message_cannot_overwrite_the_fixed_fields():
    from app.observability import JsonFormatter

    record = logging.LogRecord("app.x", logging.INFO, __file__, 1, '{"level": "debug", "request_id": "falso", "units": 2}', None, None)
    record.request_id = "verdadeiro"
    out = json.loads(JsonFormatter().format(record))
    assert out["level"] == "info"
    assert out["request_id"] == "verdadeiro"
    assert out["units"] == 2

"""Configuração pública do site: faixas de taxa (simulador), demonstração, WhatsApp e dados da empresa."""

from __future__ import annotations

from app.config import settings


def test_config_exposes_fee_tiers_and_flags(client, monkeypatch):
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.setattr(settings, "whatsapp", "5511987654321")
    body = client.get("/config").json()
    assert body["tiers"] == [
        {"name": "PEQUENO", "max_value_cents": 15_000_000, "fee_bps": 2100},
        {"name": "MEDIO", "max_value_cents": 60_000_000, "fee_bps": 1850},
        {"name": "GRANDE", "max_value_cents": None, "fee_bps": 1600},
    ]
    assert body["demo"] is True and body["whatsapp"] == "5511987654321"
    assert body["payments"] == "simulated" and body["test_payments"] is True
    assert body["upload_mode"] == "multipart"
    assert body["company"] == {"name": None, "cnpj": None, "contact_email": None, "dpo_email": None}


def test_config_says_when_payments_are_real(client, monkeypatch):
    monkeypatch.setattr(settings, "payments", "asaas")
    monkeypatch.setattr(settings, "asaas_env", "production")
    monkeypatch.setattr(settings, "storage", "blob")
    monkeypatch.setattr(settings, "company_name", "IronRent Tecnologia Ltda.")
    body = client.get("/config").json()
    assert body["test_payments"] is False and body["upload_mode"] == "blob"
    assert body["company"]["name"] == "IronRent Tecnologia Ltda."


def test_whatsapp_setting_keeps_only_digits():
    from app.config import Settings

    assert Settings(whatsapp="+55 (11) 98765-4321").whatsapp == "5511987654321"


def test_terms_mention_test_mode_only_while_payments_are_test(client, monkeypatch):
    assert "nenhum valor é cobrado" in client.get("/terms").json()["text"]
    monkeypatch.setattr(settings, "payments", "asaas")
    monkeypatch.setattr(settings, "asaas_env", "production")
    assert "nenhum valor é cobrado" not in client.get("/terms").json()["text"]


def test_demo_login_hint_only_outside_production(client, monkeypatch):
    """No site público a senha das contas de exemplo é própria: a tela de entrar não pode mostrá-la."""
    monkeypatch.setattr(settings, "demo", True)
    monkeypatch.setattr(settings, "env", "development")
    monkeypatch.delenv("IRONRENT_DEMO_PASSWORD", raising=False)
    assert client.get("/config").json()["demo_login"] == {"password": "demo1234"}
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setenv("IRONRENT_DEMO_PASSWORD", "uma-senha-bem-longa")
    assert client.get("/config").json()["demo_login"] is None
    monkeypatch.setattr(settings, "env", "development")
    monkeypatch.setattr(settings, "demo", False)
    assert client.get("/config").json()["demo_login"] is None

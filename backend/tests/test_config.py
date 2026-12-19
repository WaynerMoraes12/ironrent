import pytest

from app.config import DEV_SECRET, Settings, validate_settings


def test_production_requires_real_secret():
    with pytest.raises(RuntimeError):
        validate_settings(Settings(env="production", secret_key=DEV_SECRET))
    with pytest.raises(RuntimeError):
        validate_settings(Settings(env="production", secret_key="curta"))


def test_production_accepts_strong_secret():
    validate_settings(Settings(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.app"], cron_secret="k" * 32))


def test_production_requires_cron_secret():
    with pytest.raises(RuntimeError, match="CRON_SECRET"):
        validate_settings(Settings(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.app"], cron_secret=""))


def test_dev_allows_default_secret():
    validate_settings(Settings(env="development", secret_key=DEV_SECRET))


def _prod(**over) -> Settings:
    base = dict(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.com.br"], cron_secret="k" * 32)
    base.update(over)
    return Settings(**base)


def test_gateway_needs_key_and_strong_webhook_token():
    with pytest.raises(RuntimeError, match="ASAAS_API_KEY"):
        validate_settings(_prod(payments="asaas", asaas_api_key="", asaas_webhook_token="w" * 40))
    with pytest.raises(RuntimeError, match="ASAAS_WEBHOOK_TOKEN"):
        validate_settings(_prod(payments="asaas", asaas_api_key="$aact_hmlg_x", asaas_webhook_token="curto"))
    with pytest.raises(RuntimeError, match="ASAAS_ENV"):
        validate_settings(_prod(payments="asaas", asaas_api_key="k", asaas_webhook_token="w" * 40, asaas_env="homolog"))
    with pytest.raises(RuntimeError, match="IRONRENT_PAYMENTS"):
        validate_settings(_prod(payments="mercadopago"))
    validate_settings(_prod(payments="asaas", asaas_api_key="$aact_hmlg_x", asaas_webhook_token="w" * 40))


@pytest.mark.parametrize("raw, expected", [
    ("postgres://u:p@h.neon.tech/db?sslmode=require", "postgresql+psycopg://u:p@h.neon.tech/db?sslmode=require"),
    ("postgresql://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("postgresql+psycopg://u:p@h/db", "postgresql+psycopg://u:p@h/db"),
    ("sqlite:///x.db", "sqlite:///x.db"),
])
def test_database_url_uses_psycopg_driver(raw, expected):
    from app.config import database_url

    assert database_url(raw) == expected

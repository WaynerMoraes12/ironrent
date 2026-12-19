import pytest

from app.config import DEV_SECRET, Settings, validate_settings


def test_production_requires_real_secret():
    with pytest.raises(RuntimeError):
        validate_settings(Settings(env="production", secret_key=DEV_SECRET))
    with pytest.raises(RuntimeError):
        validate_settings(Settings(env="production", secret_key="curta"))


def test_production_accepts_strong_secret():
    validate_settings(Settings(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.app"]))


def test_dev_allows_default_secret():
    validate_settings(Settings(env="development", secret_key=DEV_SECRET))


def _prod(**over) -> Settings:
    base = dict(env="production", secret_key="x" * 48, cors_origins=["https://ironrent.com.br"])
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

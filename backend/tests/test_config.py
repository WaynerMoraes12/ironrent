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

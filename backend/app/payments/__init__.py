from functools import lru_cache

from ..config import settings
from .provider import Charge, Customer, PaymentProvider, PaymentResult, Transfer
from .simulated import SimulatedProvider


@lru_cache(maxsize=1)
def _build() -> PaymentProvider:
    if settings.payments == "asaas":
        from .asaas import AsaasProvider

        return AsaasProvider(settings.asaas_api_key, settings.asaas_env)
    return SimulatedProvider()


def get_provider() -> PaymentProvider:
    return _build()


__all__ = ["Charge", "Customer", "PaymentProvider", "PaymentResult", "SimulatedProvider", "Transfer", "get_provider"]

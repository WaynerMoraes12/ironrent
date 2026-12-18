from .provider import PaymentProvider, PaymentResult
from .simulated import SimulatedProvider

_provider: PaymentProvider = SimulatedProvider()


def get_provider() -> PaymentProvider:
    return _provider


__all__ = ["PaymentProvider", "PaymentResult", "SimulatedProvider", "get_provider"]

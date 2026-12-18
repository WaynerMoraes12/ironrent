"""Interface do provedor de pagamento. Trocar o simulado por Mercado Pago/Pagar.me = nova implementação."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Method = Literal["PIX", "CARTAO"]


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    id: str
    message: str


class PaymentProvider(Protocol):
    def charge(self, amount_cents: int, method: Method, card_number: str | None) -> PaymentResult: ...

    def refund(self, payment_id: str, amount_cents: int) -> PaymentResult: ...

    def payout(self, user_id: int, amount_cents: int) -> PaymentResult: ...

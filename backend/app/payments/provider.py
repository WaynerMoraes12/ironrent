"""Interface do provedor de pagamento.

Cobrança pode sair paga na hora (simulado) ou ficar pendente com um link de pagamento
(Asaas), e então é confirmada depois pelo webhook. Repasses saem por PIX para a chave da
pessoa e também podem terminar depois (webhook de transferência).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Method = Literal["PIX", "CARTAO"]
ChargeStatus = Literal["PAGA", "PENDENTE", "RECUSADA"]
TransferStatus = Literal["CONCLUIDO", "PENDENTE", "FALHOU"]


@dataclass(frozen=True)
class Customer:
    """Quem paga. `provider_id` é o cadastro já feito no provedor (se houver)."""

    user_id: int
    name: str
    email: str
    cpf_cnpj: str | None
    phone: str | None
    provider_id: str | None = None


@dataclass(frozen=True)
class Charge:
    id: str
    status: ChargeStatus
    url: str | None = None  # página de pagamento do provedor
    message: str = ""
    customer_provider_id: str | None = None  # para guardar e não cadastrar o cliente de novo


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    id: str
    message: str


@dataclass(frozen=True)
class Transfer:
    id: str
    status: TransferStatus
    message: str = ""


class PaymentProvider(Protocol):
    #: True quando a cobrança termina fora da requisição (link de pagamento + webhook).
    is_async: bool

    def create_charge(
        self, *, amount_cents: int, description: str, ref: str, customer: Customer,
        method: Method | None = None, card_number: str | None = None,
    ) -> Charge: ...

    def cancel_charge(self, charge_id: str) -> None: ...

    def refund(self, payment_id: str, amount_cents: int) -> PaymentResult: ...

    def transfer(self, *, amount_cents: int, pix_key: str, pix_key_type: str, ref: str, description: str) -> Transfer: ...

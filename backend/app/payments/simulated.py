"""Provedor simulado: nenhum dinheiro é movimentado e tudo termina na hora."""

from __future__ import annotations

import uuid

from .provider import Charge, Customer, Method, PaymentResult, Transfer

DECLINED_CARD = "4000000000000002"


class SimulatedProvider:
    is_async = False

    def create_charge(
        self, *, amount_cents: int, description: str, ref: str, customer: Customer,
        method: Method | None = None, card_number: str | None = None,
    ) -> Charge:
        if method == "CARTAO" and (card_number or "").replace(" ", "") == DECLINED_CARD:
            return Charge("", "RECUSADA", message="Cartão recusado pelo emissor (simulação).")
        kind = (method or "pix").lower()
        return Charge(f"sim_{kind}_{uuid.uuid4().hex[:16]}", "PAGA", message="Pagamento aprovado (simulação).")

    def cancel_charge(self, charge_id: str) -> None:
        return None

    def refund(self, payment_id: str, amount_cents: int) -> PaymentResult:
        return PaymentResult(True, f"sim_refund_{uuid.uuid4().hex[:16]}", "Reembolso registrado (simulação).")

    def transfer(self, *, amount_cents: int, pix_key: str, pix_key_type: str, ref: str, description: str) -> Transfer:
        return Transfer(f"sim_pix_{uuid.uuid4().hex[:16]}", "CONCLUIDO", "PIX enviado (simulação).")

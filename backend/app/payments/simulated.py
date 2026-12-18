"""Provedor simulado: nenhum dinheiro é movimentado."""

from __future__ import annotations

import uuid

from .provider import Method, PaymentResult

DECLINED_CARD = "4000000000000002"


class SimulatedProvider:
    def charge(self, amount_cents: int, method: Method, card_number: str | None) -> PaymentResult:
        if method == "CARTAO" and (card_number or "").replace(" ", "") == DECLINED_CARD:
            return PaymentResult(False, "", "Cartão recusado pelo emissor (simulação).")
        return PaymentResult(True, f"sim_{method.lower()}_{uuid.uuid4().hex[:16]}", "Pagamento aprovado (simulação).")

    def refund(self, payment_id: str, amount_cents: int) -> PaymentResult:
        return PaymentResult(True, f"sim_refund_{uuid.uuid4().hex[:16]}", "Reembolso registrado (simulação).")

    def payout(self, user_id: int, amount_cents: int) -> PaymentResult:
        return PaymentResult(True, f"sim_payout_{uuid.uuid4().hex[:16]}", "Repasse registrado (simulação).")

"""Provedor Asaas (https://docs.asaas.com).

- O cliente paga na página do Asaas (`invoiceUrl`, PIX, cartão ou boleto): nenhum dado de
  cartão passa pelo nosso servidor.
- O dinheiro fica na conta da plataforma até a locação terminar; o repasse sai por PIX
  para a chave do locador (`/transfers`). O Asaas recomenda transferência, e não split,
  quando o repasse depende de uma aprovação posterior.
- A confirmação do pagamento e o resultado das transferências chegam pelo webhook.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

import httpx

from ..db import utcnow
from ..timeutil import today_br
from .provider import Charge, Customer, Method, PaymentResult, Transfer

log = logging.getLogger("ironrent.asaas")

BASE_URLS = {"sandbox": "https://api-sandbox.asaas.com/v3", "production": "https://api.asaas.com/v3"}
_TRANSFER_STATUS = {"DONE": "CONCLUIDO", "FAILED": "FALHOU", "CANCELLED": "FALHOU"}


_BILLING = {"PIX": "PIX", "CARTAO": "CREDIT_CARD"}


class AsaasError(Exception):
    """definite: o Asaas recusou com clareza (4xx). Sem resposta ou erro do lado deles, não se sabe se valeu."""

    def __init__(self, message: str, definite: bool) -> None:
        super().__init__(message)
        self.definite = definite


def _reais(cents: int) -> float:
    return round(cents / 100, 2)


class AsaasProvider:
    is_async = True

    def __init__(
        self, api_key: str, env: str = "sandbox", *, client: httpx.Client | None = None,
        today: Callable[[], date] | None = None,
    ) -> None:
        if env not in BASE_URLS:
            raise ValueError(f"ASAAS_ENV deve ser sandbox ou production, não {env!r}.")
        self._base = BASE_URLS[env]
        self._client = client or httpx.Client(timeout=20)
        self._headers = {"access_token": api_key, "User-Agent": "IronRent/1.0 (+https://ironrent.com.br)"}
        self._today = today or (lambda: today_br(utcnow()))

    # ---------- HTTP ----------
    def _call(self, method: str, path: str, **kw) -> dict:
        try:
            r = self._client.request(method, self._base + path, headers=self._headers, **kw)
        except httpx.HTTPError as exc:
            log.warning("Asaas sem resposta em %s %s: %s", method, path, exc)
            raise AsaasError("O meio de pagamento está indisponível agora. Tente de novo em instantes.", definite=False) from exc
        if r.status_code >= 400:
            try:
                errors = r.json().get("errors") or []
                message = "; ".join(e.get("description", "") for e in errors) or r.text
            except ValueError:
                message = r.text
            log.warning("Asaas recusou %s %s (%s): %s", method, path, r.status_code, message)
            raise AsaasError(message or f"Erro {r.status_code} no meio de pagamento.", definite=r.status_code < 500)
        return r.json() if r.content else {}

    # ---------- Cliente ----------
    def _customer_id(self, c: Customer) -> str:
        if c.provider_id:
            return c.provider_id
        found = self._call("GET", "/customers", params={"cpfCnpj": c.cpf_cnpj})
        if found.get("data"):
            return found["data"][0]["id"]
        body = {
            "name": c.name, "cpfCnpj": c.cpf_cnpj, "email": c.email, "externalReference": f"user:{c.user_id}",
            "notificationDisabled": True,  # os avisos saem do IronRent, não do Asaas
        }
        if c.phone:
            body["mobilePhone"] = c.phone.removeprefix("+55")
        return self._call("POST", "/customers", json=body)["id"]

    # ---------- Cobrança ----------
    def create_charge(
        self, *, amount_cents: int, description: str, ref: str, customer: Customer,
        method: Method | None = None, card_number: str | None = None,
    ) -> Charge:
        if not customer.cpf_cnpj:
            return Charge("", "RECUSADA", message="Para pagar, informe seu CPF ou CNPJ em Minha conta.")
        try:
            customer_id = self._customer_id(customer)
            p = self._call("POST", "/payments", json={
                # Locação: só Pix ou cartão (boleto leva dias e perde a pré-reserva de 30 min).
                "customer": customer_id, "billingType": _BILLING.get(method or "", "UNDEFINED"), "value": _reais(amount_cents),
                "dueDate": self._today().isoformat(), "description": description[:500], "externalReference": ref,
            })
        except AsaasError as exc:
            return Charge("", "RECUSADA", message=str(exc))
        paid = p.get("status") in ("CONFIRMED", "RECEIVED")
        return Charge(p["id"], "PAGA" if paid else "PENDENTE", url=p.get("invoiceUrl"), customer_provider_id=customer_id)

    def cancel_charge(self, charge_id: str) -> None:
        try:
            self._call("DELETE", f"/payments/{charge_id}")
        except AsaasError:
            log.info("cobrança %s não pôde ser cancelada (já paga ou removida)", charge_id)

    def refund(self, payment_id: str, amount_cents: int) -> PaymentResult:
        try:
            self._call("POST", f"/payments/{payment_id}/refund", json={"value": _reais(amount_cents)})
        except AsaasError as exc:
            return PaymentResult(False, "", str(exc))
        return PaymentResult(True, payment_id, "Reembolso pedido ao meio de pagamento.")

    # ---------- Repasse ----------
    def transfer(self, *, amount_cents: int, pix_key: str, pix_key_type: str, ref: str, description: str) -> Transfer:
        try:
            t = self._call("POST", "/transfers", json={
                "value": _reais(amount_cents), "operationType": "PIX", "pixAddressKey": pix_key,
                "pixAddressKeyType": pix_key_type, "description": description, "externalReference": ref,
            })
        except AsaasError as exc:
            # Sem resposta clara o PIX pode ter saído: fica pendente até o webhook dizer (nunca devolve o saldo antes).
            return Transfer("", "FALHOU" if exc.definite else "PENDENTE", str(exc))
        return Transfer(t["id"], _TRANSFER_STATUS.get(t.get("status", ""), "PENDENTE"), t.get("failReason") or "")

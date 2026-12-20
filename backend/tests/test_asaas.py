import json
from datetime import date

import httpx
import pytest

from app.payments.asaas import AsaasProvider
from app.payments.provider import Customer

CUSTOMER = Customer(user_id=7, name="Construtora Alicerce", email="c@alicerce.com.br", cpf_cnpj="11222333000181", phone="+5511987654321")


class FakeAsaas:
    """Responde como a API do Asaas e guarda o que recebeu."""

    def __init__(self, *, existing_customer: str | None = None, fail: dict | None = None):
        self.calls: list[tuple[str, str, dict | None, dict]] = []
        self.existing_customer = existing_customer
        self.fail = fail or {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        path = request.url.path
        self.calls.append((request.method, path + (f"?{request.url.query.decode()}" if request.url.query else ""), body, dict(request.headers)))
        key = f"{request.method} {path}"
        if key in self.fail:
            return httpx.Response(400, json={"errors": [{"code": "invalid", "description": self.fail[key]}]})
        if key == "GET /v3/customers":
            data = [{"id": self.existing_customer}] if self.existing_customer else []
            return httpx.Response(200, json={"data": data, "totalCount": len(data)})
        if key == "POST /v3/customers":
            return httpx.Response(200, json={"id": "cus_novo"})
        if key == "POST /v3/payments":
            return httpx.Response(200, json={"id": "pay_123", "status": "PENDING", "invoiceUrl": "https://sandbox.asaas.com/i/123"})
        if key == "DELETE /v3/payments/pay_123":
            return httpx.Response(200, json={"deleted": True, "id": "pay_123"})
        if key == "POST /v3/payments/pay_123/refund":
            return httpx.Response(200, json={"id": "pay_123", "status": "REFUNDED"})
        if key == "POST /v3/transfers":
            return httpx.Response(200, json={"id": "tra_1", "status": "PENDING", "authorized": True})
        return httpx.Response(404, json={"errors": [{"code": "not_found", "description": "Não encontrado"}]})


def provider(fake: FakeAsaas, env: str = "sandbox") -> AsaasProvider:
    return AsaasProvider("$aact_hmlg_teste", env, today=lambda: date(2027, 3, 1),
                         client=httpx.Client(transport=httpx.MockTransport(fake)))


def test_charge_creates_customer_then_payment_link():
    fake = FakeAsaas()
    charge = provider(fake).create_charge(amount_cents=123_456, description="Locação #5", ref="booking:5", customer=CUSTOMER)
    assert charge.status == "PENDENTE" and charge.id == "pay_123"
    assert charge.url == "https://sandbox.asaas.com/i/123"
    assert charge.customer_provider_id == "cus_novo"
    (m1, p1, _, h1), (m2, _, b2, _), (m3, _, b3, _) = fake.calls
    assert (m1, p1) == ("GET", "/v3/customers?cpfCnpj=11222333000181")
    assert h1["access_token"] == "$aact_hmlg_teste" and h1["user-agent"].startswith("IronRent")
    assert m2 == "POST" and b2["cpfCnpj"] == "11222333000181" and b2["externalReference"] == "user:7"
    assert b2["notificationDisabled"] is True
    assert m3 == "POST" and b3 == {
        "customer": "cus_novo", "billingType": "UNDEFINED", "value": 1234.56, "dueDate": "2027-03-01",
        "description": "Locação #5", "externalReference": "booking:5",
    }


def test_charge_reuses_existing_customer_and_known_id():
    fake = FakeAsaas(existing_customer="cus_antigo")
    provider(fake).create_charge(amount_cents=100, description="x", ref="booking:1", customer=CUSTOMER)
    assert [c[0] + " " + c[1].split("?")[0] for c in fake.calls] == ["GET /v3/customers", "POST /v3/payments"]
    assert fake.calls[-1][2]["customer"] == "cus_antigo"

    fake2 = FakeAsaas()
    known = Customer(**{**CUSTOMER.__dict__, "provider_id": "cus_guardado"})
    provider(fake2).create_charge(amount_cents=100, description="x", ref="booking:1", customer=known)
    assert [c[1] for c in fake2.calls] == ["/v3/payments"]


def test_charge_without_document_is_refused_before_calling():
    fake = FakeAsaas()
    no_doc = Customer(**{**CUSTOMER.__dict__, "cpf_cnpj": None})
    charge = provider(fake).create_charge(amount_cents=100, description="x", ref="booking:1", customer=no_doc)
    assert charge.status == "RECUSADA" and "CPF ou CNPJ" in charge.message
    assert fake.calls == []


def test_charge_error_is_reported():
    fake = FakeAsaas(existing_customer="cus_1", fail={"POST /v3/payments": "Valor mínimo é R$ 5,00"})
    charge = provider(fake).create_charge(amount_cents=100, description="x", ref="booking:1", customer=CUSTOMER)
    assert charge.status == "RECUSADA" and charge.message == "Valor mínimo é R$ 5,00"


def test_cancel_refund_and_transfer():
    fake = FakeAsaas()
    p = provider(fake)
    p.cancel_charge("pay_123")
    assert fake.calls[-1][:2] == ("DELETE", "/v3/payments/pay_123")
    r = p.refund("pay_123", 5_050)
    assert r.ok and fake.calls[-1][2] == {"value": 50.5}
    t = p.transfer(amount_cents=10_000, pix_key="52998224725", pix_key_type="CPF", ref="payout:3", description="Saque IronRent")
    assert t.status == "PENDENTE" and t.id == "tra_1"
    assert fake.calls[-1][2] == {
        "value": 100.0, "operationType": "PIX", "pixAddressKey": "52998224725", "pixAddressKeyType": "CPF",
        "description": "Saque IronRent", "externalReference": "payout:3",
    }


def test_refund_failure_is_reported():
    fake = FakeAsaas(fail={"POST /v3/payments/pay_123/refund": "Saldo insuficiente"})
    r = provider(fake).refund("pay_123", 100)
    assert not r.ok and r.message == "Saldo insuficiente"


def test_production_url_and_network_error():
    seen = []
    client = httpx.Client(transport=httpx.MockTransport(lambda req: seen.append(str(req.url)) or httpx.Response(200, json={"id": "x"})))
    AsaasProvider("$aact_prod_x", "production", client=client).cancel_charge("pay_1")
    assert seen == ["https://api.asaas.com/v3/payments/pay_1"]

    def boom(request):
        raise httpx.ConnectError("sem rede")

    p = AsaasProvider("k", "sandbox", client=httpx.Client(transport=httpx.MockTransport(boom)))
    assert p.refund("pay_1", 100).ok is False
    charge = p.create_charge(amount_cents=100, description="x", ref="booking:1", customer=CUSTOMER)
    assert charge.status == "RECUSADA" and "indisponível" in charge.message


def test_rejects_unknown_environment():
    with pytest.raises(ValueError):
        AsaasProvider("k", "homolog")


@pytest.mark.parametrize("answer", ["sem rede", 500, 503])
def test_transfer_without_clear_answer_stays_pending(answer):
    """Sem resposta (ou erro do lado deles) o PIX pode ter saído: nunca vira falha, que devolveria o saldo."""
    def handler(request: httpx.Request) -> httpx.Response:
        if answer == "sem rede":
            raise httpx.ConnectError("sem rede")
        return httpx.Response(answer, text="erro interno")

    p = AsaasProvider("$aact_hmlg_teste", "sandbox", today=lambda: date(2027, 3, 1),
                      client=httpx.Client(transport=httpx.MockTransport(handler)))
    t = p.transfer(amount_cents=10_000, pix_key="52998224725", pix_key_type="CPF", ref="payout:3", description="Saque")
    assert t.status == "PENDENTE" and t.id == ""


def test_transfer_refused_by_asaas_fails():
    fake = FakeAsaas(fail={"POST /v3/transfers": "Chave PIX inválida"})
    t = provider(fake).transfer(amount_cents=10_000, pix_key="x", pix_key_type="EVP", ref="payout:3", description="Saque")
    assert t.status == "FALHOU" and "Chave PIX inválida" in t.message


@pytest.mark.parametrize(("method", "billing"), [("PIX", "PIX"), ("CARTAO", "CREDIT_CARD"), (None, "UNDEFINED")])
def test_charge_uses_the_chosen_method(method, billing):
    fake = FakeAsaas(existing_customer="cus_1")
    provider(fake).create_charge(amount_cents=100, description="x", ref="booking:5", customer=CUSTOMER, method=method)
    assert fake.calls[-1][2]["billingType"] == billing

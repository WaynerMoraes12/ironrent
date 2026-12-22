"""Mensagens da locação: cliente e locador combinam entrega e retirada sem sair do site."""

from .booking_helpers import book, paid_booking
from .conftest import auth
from .test_lifecycle import eq, post, started  # noqa: F401 - fixture eq


def send(client, user, booking_id, body):
    return client.post(f"/bookings/{booking_id}/messages", json={"body": body}, headers=auth(user))


def thread(client, user, booking_id):
    r = client.get(f"/bookings/{booking_id}/messages", headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()


def test_customer_and_owner_talk_in_the_rental(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    r = send(client, customer, b["id"], "Bom dia! A obra fica na Rua das Pedras, 120. Pode entregar às 7h?")
    assert r.status_code == 201, r.text
    assert r.json()["mine"] is True
    assert send(client, owner, b["id"], "Combinado, chegamos às 7h com a prancha.").status_code == 201

    seen_by_owner = thread(client, owner, b["id"])
    assert [m["mine"] for m in seen_by_owner] == [False, True]
    assert seen_by_owner[0]["sender_name"] == "Construtora Cliente"
    assert seen_by_owner[0]["body"].startswith("Bom dia!")


def test_only_the_two_sides_write(client, owner, customer, make_user, admin, eq):
    b = paid_booking(client, customer, eq["id"])
    stranger = make_user("Curioso")
    assert send(client, stranger, b["id"], "Oi").status_code == 403
    assert client.get(f"/bookings/{b['id']}/messages", headers=auth(stranger)).status_code == 403
    # a moderação lê (para decidir disputas), mas não escreve
    send(client, customer, b["id"], "Mensagem do cliente")
    assert len(thread(client, admin, b["id"])) == 1
    assert send(client, admin, b["id"], "Oi").status_code == 403


def test_contacts_are_hidden_until_payment(client, owner, customer, eq):
    r = book(client, customer, eq["id"])
    bid = r.json()["id"]
    r = send(client, customer, bid, "Me chama no (11) 98765-4321 ou no zap 11987654321, ou obra@construtora.com.br")
    assert r.status_code == 201, r.text
    body = r.json()["body"]
    assert "98765" not in body and "987654321" not in body and "@" not in body
    assert r.json()["masked"] is True
    assert "contato liberado depois do pagamento" in body


def test_contacts_flow_freely_after_payment(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    r = send(client, owner, b["id"], "Meu celular: (11) 98765-4321")
    assert "98765-4321" in r.json()["body"] and r.json()["masked"] is False


def test_dates_and_prices_are_not_taken_for_phones(client, owner, customer, eq):
    bid = book(client, customer, eq["id"]).json()["id"]
    text = "Retiro dia 10/03/2027 às 7h30, são 3 diárias de R$ 1.000,00. Cabem 2 máquinas de 12.500 kg?"
    assert send(client, customer, bid, text).json()["body"] == text


def test_reading_marks_the_other_side_messages_as_read(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    send(client, customer, b["id"], "Primeira")
    send(client, customer, b["id"], "Segunda")
    unread = client.get("/messages/unread", headers=auth(owner)).json()
    assert unread == {"total": 2, "bookings": [{"booking_id": b["id"], "count": 2}]}
    assert client.get("/messages/unread", headers=auth(customer)).json()["total"] == 0  # as próprias não contam

    thread(client, customer, b["id"])  # quem enviou abrir não marca como lida
    assert client.get("/messages/unread", headers=auth(owner)).json()["total"] == 2
    thread(client, owner, b["id"])
    assert client.get("/messages/unread", headers=auth(owner)).json()["total"] == 0


def test_one_email_per_burst_of_messages(client, owner, customer, eq, outbox):
    b = paid_booking(client, customer, eq["id"])
    outbox.clear()
    send(client, customer, b["id"], "Uma")
    send(client, customer, b["id"], "Duas")
    send(client, customer, b["id"], "Três")
    to_owner = [m for m in outbox if m.to == owner["_email"]]
    assert len(to_owner) == 1
    assert "mensagem" in to_owner[0].subject.lower()
    assert "Uma" in to_owner[0].text
    thread(client, owner, b["id"])  # leu; a próxima volta a avisar
    send(client, customer, b["id"], "Quatro")
    assert len([m for m in outbox if m.to == owner["_email"]]) == 2


def test_empty_or_huge_message_is_refused(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    assert send(client, customer, b["id"], "   ").status_code == 422
    assert send(client, customer, b["id"], "x" * 2001).status_code == 422


def test_thread_closes_thirty_days_after_the_end(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T20:00:00")
    post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-12"})
    assert send(client, customer, b["id"], "Obrigado!").status_code == 201
    clock.set("2027-04-12T12:00:00")
    assert send(client, customer, b["id"], "Ainda aí?").status_code == 409
    assert len(thread(client, customer, b["id"])) == 1  # a conversa continua legível


def test_paid_booking_shows_both_phones(client, owner, customer, eq):
    client.patch("/me", json={"phone": "11987654321"}, headers=auth(owner))
    pre = book(client, customer, eq["id"]).json()
    assert pre["owner_phone"] is None
    b = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-21")
    assert b["owner_phone"] == "+5511987654321"


# --- o que é e o que não é contato ---
import pytest  # noqa: E402

from app.services.messages import mask_contacts  # noqa: E402


@pytest.mark.parametrize("text", [
    "Entrega 2027-03-10 às 7h",
    "Retiro 10-03-2027 ou 10.03.2027",
    "CEP 13010-050, ou 13.010-050",
    "Seguro de R$ 15.000.000,00 e caução de R$ 15.000.000",
    "Unidades 1, 2, 3, 4, 5, 6, 7 e 8",
    "Rua das Pedras, 120, sala 4, bloco 2",
    "Placa ABC1D23, chassi 9BWZZZ377VT004251",
    "Chego às duas e meia com uma máquina e dois operadores",
    "Preciso de três unidades por cinco dias, de um a seis de março",
    "Pode ser às 7h, sete e meia no máximo",
    "Manda foto do horímetro @ 8h",
    "O valor é R$ 850 por dia, e-mail com a nota depois",
    "Retiro 10/03 - 15/03",
    "De 10/03/2027 - 12/03/2027",
    "Entrega 10/03/2027 14h",
    "Av Brasil 1500 01310-100",
])
def test_ordinary_numbers_are_kept(text):
    assert mask_contacts(text) == (text, False)


@pytest.mark.parametrize("text", [
    "(11) 98765-4321",
    "11 9 8765 4321",
    "+55 11 98765-4321",
    "11/98765/4321",
    "11,98765,4321",
    "11_98765_4321",
    "liga 98765-4321",
    "11.98765.4321",
    "1 1 9 8 7 6 5 4 3 2 1",
    "joao@gmail.com",
    "joao @ gmail . com",
    "joao (at) gmail ponto com",
    "joao arroba gmail.com",
    "https://wa.me/5511987654321",
    "11.987.654.321",
    "11/98/7654/321",
    "11 98765 4321 e 2027-03-10",
    "onze nove oito sete seis cinco quatro três dois um",
    "Onze, nove, oito, sete, meia, cinco, quatro, três, dois, um",
    "11 nove oito sete 6 5 quatro 3 2 1",
    "zero onze nove oito 7 6 5 4 3 2 1",
    "me segue no insta @obras.joao987",
    "segue lá: @obrasjoao987",
    "instagram.com/obras.joao987",
    "t.me/obrasjoao987",
    "R$ 11.987.654.321",
    "11 -- 98765 -- 4321",
    "CPF 119.876.543-21",
    "98765-4321 01310-100",
    "1/1 9/8 7/6 5/4 3/2 1",
    "11/3 12/7 9876",
    "CNPJ 11.987.654/3210-54",
])
def test_contact_attempts_are_hidden(text):
    masked, changed = mask_contacts(text)
    assert changed, masked
    assert "987" not in masked and "gmail" not in masked


def test_documents_wait_for_payment_too():
    """CPF e CNPJ não são contato, mas são dado pessoal, e um telefone cabe num CNPJ válido."""
    for text in ("CNPJ 11.222.333/0001-81 para a nota", "CPF 529.982.247-25"):
        masked, changed = mask_contacts(text)
        assert changed and "333" not in masked and "982" not in masked, masked


def test_text_with_control_characters_does_not_break_masking():
    masked, changed = mask_contacts("\x000\x00 e \x005\x00 liga 11 98765-4321")
    assert changed and "98765" not in masked


def test_phone_split_across_two_messages_is_hidden(client, owner, customer, eq):
    """Drible comum: metade do número numa mensagem, o resto na seguinte."""
    bid = book(client, customer, eq["id"]).json()["id"]
    first = send(client, customer, bid, "Meu zap é 11 98765").json()
    second = send(client, customer, bid, "4321").json()
    assert "98765" in first["body"]  # sozinho, ainda não é um telefone
    assert "4321" not in second["body"] and second["masked"] is True


def test_numbers_in_a_row_that_are_not_a_phone_stay(client, owner, customer, eq):
    bid = book(client, customer, eq["id"]).json()["id"]
    send(client, customer, bid, "A diária fica R$ 850")
    r = send(client, customer, bid, "E são 300 km até a obra").json()
    assert "300" in r["body"] and r["masked"] is False
    send(client, customer, bid, "Entrega dia 10/03/2027")
    r = send(client, customer, bid, "Obra 4512 do condomínio").json()
    assert "4512" in r["body"]


def test_split_phone_with_words_around_is_hidden(client, owner, customer, eq):
    bid = book(client, customer, eq["id"]).json()["id"]
    send(client, customer, bid, "Meu zap é 11 98765, ok?")
    r = send(client, customer, bid, "o resto: 4321").json()
    assert "4321" not in r["body"] and r["masked"] is True


def test_split_check_leaves_addresses_years_and_hour_meters(client, owner, customer, eq):
    bid = book(client, customer, eq["id"]).json()["id"]
    send(client, customer, bid, "Rua Sete de Setembro, 1500")
    assert "2027" in send(client, customer, bid, "Preciso a partir de 2027").json()["body"]
    send(client, customer, bid, "Horímetro em 1500")
    assert "3200" in send(client, customer, bid, "3200 horas no total").json()["body"]


def test_split_phone_flows_after_payment(client, owner, customer, eq):
    b = paid_booking(client, customer, eq["id"])
    send(client, owner, b["id"], "Meu celular 11 98765")
    r = send(client, owner, b["id"], "4321").json()
    assert r["body"] == "4321" and r["masked"] is False


def test_other_side_in_between_still_counts_as_a_split(client, clock, owner, customer, eq):
    """Só conta a mensagem anterior de quem escreve, e só se for recente (15 minutos)."""
    from datetime import timedelta

    bid = book(client, customer, eq["id"]).json()["id"]
    send(client, customer, bid, "Anota aí: 11 98765")
    send(client, owner, bid, "Pode mandar")
    assert "4321" not in send(client, customer, bid, "4321").json()["body"]
    send(client, customer, bid, "Chamado 11 98765")
    clock.now = clock.now + timedelta(minutes=20)
    assert "4321" in send(client, customer, bid, "Protocolo 4321").json()["body"]

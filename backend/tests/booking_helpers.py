from app.terms import TERM_VERSION

from .conftest import auth


def book(client, customer, eq_id, start="2027-03-10", end="2027-03-12", units=1, **over):
    payload = {"equipment_id": eq_id, "start_date": start, "end_date": end, "units": units,
               "accept_terms": True, "term_version": TERM_VERSION}
    payload.update(over)
    return client.post("/bookings", json=payload, headers=auth(customer))


def pay(client, customer, booking_id, method="PIX", card_number=None):
    body = {"method": method}
    if card_number:
        body["card_number"] = card_number
    return client.post(f"/bookings/{booking_id}/pay", json=body, headers=auth(customer))


def paid_booking(client, customer, eq_id, **kw) -> dict:
    r = book(client, customer, eq_id, **kw)
    assert r.status_code == 201, r.text
    r = pay(client, customer, r.json()["id"])
    assert r.status_code == 200, r.text
    return r.json()


def balance(client, user) -> dict:
    r = client.get("/me/balance", headers=auth(user))
    assert r.status_code == 200, r.text
    return r.json()

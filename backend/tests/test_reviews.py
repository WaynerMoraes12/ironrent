"""Avaliações: o cliente avalia a locação depois da devolução; o locador responde uma vez."""

from .booking_helpers import paid_booking
from .conftest import auth
from .helpers import approved_equipment, create_equipment
from .test_lifecycle import eq, post, started  # noqa: F401 - fixture eq


def returned(client, clock, owner, customer, eq):
    b = started(client, clock, owner, customer, eq)
    clock.set("2027-03-12T20:00:00")
    r = post(client, owner, f"/bookings/{b['id']}/return", json={"items": [], "returned_date": "2027-03-12"})
    assert r.status_code == 200, r.text
    return r.json()


def review(client, user, booking_id, rating=5, comment="Máquina revisada, entregue no horário."):
    return client.post(f"/bookings/{booking_id}/review", json={"rating": rating, "comment": comment}, headers=auth(user))


def test_customer_reviews_after_return_and_rating_shows_on_listing(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    r = review(client, customer, b["id"], rating=4)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rating"] == 4
    assert body["author_name"] == "Construtora C."
    assert body["equipment_name"] == eq["name"]

    listing = client.get(f"/equipments/{eq['id']}").json()
    assert listing["rating_count"] == 1
    assert listing["rating_avg"] == 4.0

    reviews = client.get(f"/equipments/{eq['id']}/reviews").json()
    assert [x["comment"] for x in reviews] == ["Máquina revisada, entregue no horário."]
    assert "author_id" not in reviews[0]


def test_listing_without_reviews_has_no_average(client, owner, admin):
    e = approved_equipment(client, owner, admin)
    listing = client.get(f"/equipments/{e['id']}").json()
    assert listing["rating_count"] == 0
    assert listing["rating_avg"] is None


def test_cannot_review_before_the_machine_comes_back(client, clock, owner, customer, eq):
    paid = paid_booking(client, customer, eq["id"], start="2027-03-20", end="2027-03-21")
    assert review(client, customer, paid["id"]).status_code == 409
    running = started(client, clock, owner, customer, eq)
    assert review(client, customer, running["id"]).status_code == 409


def test_only_the_customer_reviews(client, clock, owner, customer, make_user, eq):
    b = returned(client, clock, owner, customer, eq)
    assert review(client, owner, b["id"]).status_code == 403
    assert review(client, make_user("Curioso"), b["id"]).status_code == 403


def test_one_review_per_rental(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    assert review(client, customer, b["id"]).status_code == 201
    assert review(client, customer, b["id"], rating=1).status_code == 409


def test_review_window_closes_after_sixty_days(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    clock.set("2027-05-12T21:00:00")
    assert review(client, customer, b["id"]).status_code == 409


def test_rating_goes_from_one_to_five(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    assert review(client, customer, b["id"], rating=0).status_code == 422
    assert review(client, customer, b["id"], rating=6).status_code == 422
    assert review(client, customer, b["id"], rating=3, comment="").status_code == 201


def test_owner_replies_once(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    rid = review(client, customer, b["id"], rating=2, comment="Chegou atrasada.").json()["id"]
    url = f"/reviews/{rid}/reply"
    assert client.post(url, json={"text": "Obrigado"}, headers=auth(customer)).status_code == 403
    r = client.post(url, json={"text": "O caminhão quebrou na estrada; já trocamos de transportadora."}, headers=auth(owner))
    assert r.status_code == 200, r.text
    assert r.json()["owner_reply"].startswith("O caminhão quebrou")
    assert client.post(url, json={"text": "De novo"}, headers=auth(owner)).status_code == 409
    shown = client.get(f"/equipments/{eq['id']}/reviews").json()[0]
    assert shown["owner_reply"].startswith("O caminhão quebrou")


def test_owner_gets_an_email_about_the_review(client, clock, owner, customer, eq, outbox):
    b = returned(client, clock, owner, customer, eq)
    outbox.clear()
    review(client, customer, b["id"], rating=5)
    assert [m.to for m in outbox] == [owner["_email"]]
    assert "avalia" in outbox[0].subject.lower()


def test_admin_hides_a_review_and_the_average_follows(client, clock, owner, customer, admin, eq):
    b = returned(client, clock, owner, customer, eq)
    rid = review(client, customer, b["id"], rating=1, comment="Ofensa ao locador").json()["id"]
    url = f"/admin/reviews/{rid}/hide"
    assert client.post(url, json={"reason": "Linguagem ofensiva"}, headers=auth(owner)).status_code == 403
    r = client.post(url, json={"reason": "Linguagem ofensiva"}, headers=auth(admin))
    assert r.status_code == 200, r.text
    assert client.get(f"/equipments/{eq['id']}/reviews").json() == []
    listing = client.get(f"/equipments/{eq['id']}").json()
    assert listing["rating_count"] == 0 and listing["rating_avg"] is None
    assert client.post(url, json={"reason": "De novo"}, headers=auth(admin)).status_code == 409


def test_owner_public_profile(client, clock, owner, customer, admin, eq):
    create_equipment(client, owner, name="Ainda em análise")
    b = returned(client, clock, owner, customer, eq)
    review(client, customer, b["id"], rating=4)
    r = client.get(f"/owners/{owner['_id']}")
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["name"] == "Locadora Terra"
    assert p["rating_count"] == 1 and p["rating_avg"] == 4.0
    assert p["completed_rentals"] == 1
    assert [e["name"] for e in p["equipments"]] == [eq["name"]]
    assert [x["rating"] for x in p["reviews"]] == [4]
    assert owner["_email"] not in r.text
    assert client.get("/owners/999999").status_code == 404


def test_profile_of_someone_without_listings_is_not_found(client, customer):
    assert client.get(f"/owners/{customer['_id']}").status_code == 404


def test_booking_shows_my_review_and_the_deadline(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    before = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert before["review"] is None
    assert before["review_until"].startswith("2027-05-11")
    review(client, customer, b["id"], rating=5)
    after = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()
    assert after["review"]["rating"] == 5


def test_search_results_carry_the_rating(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    review(client, customer, b["id"], rating=5)
    res = client.get("/search", params={"q": eq["name"]}).json()
    assert res[0]["rating_avg"] == 5.0 and res[0]["rating_count"] == 1


def test_public_review_text_never_carries_a_contact(client, clock, owner, customer, eq):
    b = returned(client, clock, owner, customer, eq)
    rid = review(client, customer, b["id"], comment="Ótimo! Para alugar direto: (11) 98765-4321").json()["id"]
    reply = client.post(f"/reviews/{rid}/reply", json={"text": "Me chama: locadora@terra.com.br"}, headers=auth(owner)).json()
    shown = client.get(f"/equipments/{eq['id']}/reviews").json()[0]
    assert "98765" not in shown["comment"] and "@" not in reply["owner_reply"]


def test_profile_counts_only_listings_still_on_the_air(client, clock, owner, customer, admin, eq):
    b = returned(client, clock, owner, customer, eq)
    review(client, customer, b["id"], rating=1)
    other = approved_equipment(client, owner, admin, name="Outra máquina no ar")
    r = client.post(f"/admin/equipments/{eq['id']}/reject", json={"reason": "Documento vencido"}, headers=auth(admin))
    assert r.status_code == 200, r.text
    p = client.get(f"/owners/{owner['_id']}").json()
    assert [e["id"] for e in p["equipments"]] == [other["id"]]
    assert p["reviews"] == [] and p["rating_count"] == 0 and p["rating_avg"] is None


def test_hidden_review_is_flagged_for_the_parties_and_cannot_be_answered(client, clock, owner, customer, admin, eq):
    b = returned(client, clock, owner, customer, eq)
    rid = review(client, customer, b["id"], rating=1).json()["id"]
    client.post(f"/admin/reviews/{rid}/hide", json={"reason": "Ofensiva"}, headers=auth(admin))
    mine = client.get(f"/bookings/{b['id']}", headers=auth(customer)).json()["review"]
    assert mine["hidden"] is True
    r = client.post(f"/reviews/{rid}/reply", json={"text": "Resposta"}, headers=auth(owner))
    assert r.status_code == 409

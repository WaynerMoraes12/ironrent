"""Moderação de avaliações: o locador denuncia, a equipe decide (manter, esconder ou mostrar de novo).

Caso real: um cliente irritado escreve uma ofensa, ou avalia a máquina errada. O locador não apaga a
avaliação (ninguém confiaria nas notas); ele denuncia, e a moderação decide com o motivo registrado.
"""

from .conftest import auth
from .test_lifecycle import eq  # noqa: F401 - fixture eq
from .test_reviews import returned, review


def _reviewed(client, clock, owner, customer, eq, rating=1, comment="Locador grosso, não recomendo"):
    b = returned(client, clock, owner, customer, eq)
    r = review(client, customer, b["id"], rating=rating, comment=comment)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _report(client, user, rid, reason="Avaliou a máquina errada, nunca alugou esta"):
    return client.post(f"/reviews/{rid}/report", json={"reason": reason}, headers=auth(user))


def _queue(client, admin, view="denunciadas"):
    r = client.get(f"/admin/reviews?view={view}", headers=auth(admin))
    assert r.status_code == 200, r.text
    return r.json()


def test_owner_reports_a_review_and_it_reaches_the_moderation_queue(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq)
    assert _queue(client, admin) == []
    r = _report(client, owner, rid)
    assert r.status_code == 200, r.text
    queue = _queue(client, admin)
    assert [q["id"] for q in queue] == [rid]
    assert queue[0]["report_reason"] == "Avaliou a máquina errada, nunca alugou esta"
    assert queue[0]["owner_name"]
    assert queue[0]["rating"] == 1


def test_only_the_owner_of_the_machine_reports_and_only_once(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq)
    assert _report(client, customer, rid).status_code == 403
    assert _report(client, owner, rid).status_code == 200
    again = _report(client, owner, rid)
    assert again.status_code == 409
    assert "denunciada" in again.json()["detail"]


def test_admin_keeps_the_review_and_it_leaves_the_queue(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq)
    _report(client, owner, rid)
    r = client.post(f"/admin/reviews/{rid}/keep", headers=auth(admin))
    assert r.status_code == 200, r.text
    assert _queue(client, admin) == []
    assert [x["id"] for x in client.get(f"/equipments/{eq['id']}/reviews").json()] == [rid]
    assert _report(client, owner, rid).status_code == 409  # decidido: não volta para a fila


def test_hiding_a_reported_review_closes_the_report(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq)
    _report(client, owner, rid)
    r = client.post(f"/admin/reviews/{rid}/hide", json={"reason": "Linguagem ofensiva"}, headers=auth(admin))
    assert r.status_code == 200, r.text
    assert _queue(client, admin) == []
    hidden = _queue(client, admin, "escondidas")
    assert [h["id"] for h in hidden] == [rid]
    assert hidden[0]["hidden_reason"] == "Linguagem ofensiva"


def test_admin_shows_a_hidden_review_again_and_the_average_returns(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq, rating=4, comment="Boa máquina, chegou no horário")
    client.post(f"/admin/reviews/{rid}/hide", json={"reason": "Escondida por engano"}, headers=auth(admin))
    assert client.get(f"/equipments/{eq['id']}").json()["rating_count"] == 0
    r = client.post(f"/admin/reviews/{rid}/show", headers=auth(admin))
    assert r.status_code == 200, r.text
    assert r.json()["hidden"] is False
    listing = client.get(f"/equipments/{eq['id']}").json()
    assert listing["rating_count"] == 1 and listing["rating_avg"] == 4
    assert client.post(f"/admin/reviews/{rid}/show", headers=auth(admin)).status_code == 409
    assert _queue(client, admin, "escondidas") == []


def test_recent_reviews_list_newest_first_for_the_admin(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq, rating=5, comment="Tudo certo, recomendo")
    recent = _queue(client, admin, "recentes")
    assert recent[0]["id"] == rid
    assert recent[0]["reported_at"] is None


def test_moderation_list_is_only_for_the_team(client, clock, owner, customer, admin, eq):
    rid = _reviewed(client, clock, owner, customer, eq)
    assert client.get("/admin/reviews", headers=auth(owner)).status_code == 403
    assert client.post(f"/admin/reviews/{rid}/keep", headers=auth(owner)).status_code == 403
    assert client.post(f"/admin/reviews/{rid}/show", headers=auth(owner)).status_code == 403


def test_team_gets_an_email_when_a_review_is_reported(client, clock, owner, customer, admin, eq, outbox, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "admin_email", "moderacao@ironrent.com.br")
    rid = _reviewed(client, clock, owner, customer, eq)
    outbox.clear()
    _report(client, owner, rid)
    assert [m.to for m in outbox] == ["moderacao@ironrent.com.br"]
    assert "denúncia" in outbox[0].subject.lower()
    assert "Avaliou a máquina errada" in outbox[0].text


def test_report_arriving_while_the_team_hides_does_not_reopen_later(client, clock, owner, customer, admin, eq, db_sessionmaker):
    """A denúncia leu a avaliação ainda no ar; a moderação escondeu nesse meio-tempo."""
    import pytest
    from fastapi import HTTPException

    from app.models import Review, User
    from app.services import reviews as svc

    rid = _reviewed(client, clock, owner, customer, eq)
    with db_sessionmaker() as s:
        stale = s.get(Review, rid)
        user = s.get(User, owner["_id"])
        assert stale.hidden_at is None
        client.post(f"/admin/reviews/{rid}/hide", json={"reason": "Linguagem ofensiva"}, headers=auth(admin))
        with pytest.raises(HTTPException) as err:
            svc.report(s, stale, user, "Ofensa", clock.now)
        assert err.value.status_code == 409
    client.post(f"/admin/reviews/{rid}/show", headers=auth(admin))
    assert _queue(client, admin) == []

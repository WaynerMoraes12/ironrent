from .conftest import auth
from .helpers import CAMPINAS, CURITIBA, JUNDIAI, SP, approved_equipment, create_equipment
from .test_availability import add_booking


def _three(client, owner, admin):
    a = approved_equipment(client, owner, admin, name="Retroescavadeira SP", lat=SP[0], lon=SP[1])
    b = approved_equipment(client, owner, admin, name="Retroescavadeira Campinas", lat=CAMPINAS[0], lon=CAMPINAS[1])
    c = approved_equipment(client, owner, admin, name="Retroescavadeira Curitiba", lat=CURITIBA[0], lon=CURITIBA[1])
    return a, b, c


def search(client, **params):
    r = client.get("/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_search_orders_by_distance(client, owner, admin):
    a, b, c = _three(client, owner, admin)
    res = search(client, q="retroescavadeira", lat=JUNDIAI[0], lon=JUNDIAI[1], radius_km=1000)
    assert [r["id"] for r in res] == [b["id"], a["id"], c["id"]]
    assert res[0]["distance_km"] < res[1]["distance_km"] < res[2]["distance_km"]


def test_search_radius_excludes(client, owner, admin):
    a, b, c = _three(client, owner, admin)
    res = search(client, q="retro", lat=JUNDIAI[0], lon=JUNDIAI[1])  # raio padrão 300 km
    assert c["id"] not in [r["id"] for r in res]


def test_search_accent_insensitive(client, owner, admin):
    approved_equipment(client, owner, admin, name="Máquina Compactadora", category="Rolo compactador")
    assert len(search(client, q="maquina")) == 1
    assert len(search(client, q="MÁQUINA rolo")) == 1
    assert len(search(client, q="trator")) == 0


def test_search_without_location(client, owner, admin):
    approved_equipment(client, owner, admin, name="Trator B")
    approved_equipment(client, owner, admin, name="Trator A")
    res = search(client, q="trator")
    assert [r["name"] for r in res] == ["Trator A", "Trator B"]
    assert all(r["distance_km"] is None for r in res)


def test_search_hides_unapproved(client, owner, admin):
    create_equipment(client, owner, name="Escavadeira pendente")
    approved_equipment(client, owner, admin, name="Escavadeira ok")
    assert [r["name"] for r in search(client, q="escavadeira")] == ["Escavadeira ok"]


def test_search_with_dates_filters_unavailable(client, db, owner, admin, customer):
    free = approved_equipment(client, owner, admin, name="Mini carregadeira livre")
    busy = approved_equipment(client, owner, admin, name="Mini carregadeira ocupada")
    add_booking(db, busy["id"], customer["_id"], "2027-03-10", "2027-03-12")
    res = search(client, q="mini", start="2027-03-11", end="2027-03-11")
    assert [r["id"] for r in res] == [free["id"]]
    assert res[0]["free_units_in_range"] == 1


def test_search_size_filter(client, owner, admin):
    approved_equipment(client, owner, admin, name="Compactador", declared_value_cents=5_000_000)
    approved_equipment(client, owner, admin, name="Escavadeira grande", declared_value_cents=90_000_000)
    assert [r["name"] for r in search(client, size="GRANDE")] == ["Escavadeira grande"]


def test_search_invalid_dates(client):
    assert client.get("/search", params={"start": "2027-03-12", "end": "2027-03-10"}).status_code == 422
    assert client.get("/search", params={"lat": -23.5}).status_code == 422  # lat sem lon


def test_search_rejects_huge_date_range(client):
    r = client.get("/search", params={"start": "2027-03-01", "end": "2099-03-01"})
    assert r.status_code == 422

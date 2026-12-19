"""Atalhos usados por vários testes."""

from __future__ import annotations

from .conftest import auth
from .media_samples import tiny_video

# Coordenadas de referência
SP = (-23.5505, -46.6333)
CAMPINAS = (-22.9056, -47.0608)
CURITIBA = (-25.4284, -49.2733)
JUNDIAI = (-23.1857, -46.8978)


def equipment_payload(**over) -> dict:
    data = {
        "name": "Retroescavadeira 416F",
        "category": "Retroescavadeira",
        "description": "Cabine fechada, 4x4.",
        "declared_value_cents": 35_000_000,
        "daily_rate_cents": 120_000,
        "units": 1,
        "lat": SP[0],
        "lon": SP[1],
        "city": "São Paulo/SP",
    }
    data.update(over)
    return data


def create_equipment(client, owner, **over) -> dict:
    r = client.post("/equipments", json=equipment_payload(**over), headers=auth(owner))
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, owner, eq_id: int, kind: str = "VIDEO", filename: str = "prova.mp4", content: bytes | None = None):
    if content is None:
        content = tiny_video() if kind == "VIDEO" else b"%PDF-1.4 teste"
    return client.post(
        f"/equipments/{eq_id}/media",
        data={"kind": kind},
        files={"file": (filename, content, "application/octet-stream")},
        headers=auth(owner),
    )


def approved_equipment(client, owner, admin, windows=(("2027-03-01", "2027-06-30"),), **over) -> dict:
    eq = create_equipment(client, owner, **over)
    assert upload(client, owner, eq["id"]).status_code == 201
    r = client.post(f"/admin/equipments/{eq['id']}/approve", headers=auth(admin))
    assert r.status_code == 200, r.text
    for start, end in windows:
        r = client.post(f"/equipments/{eq['id']}/windows", json={"start_date": start, "end_date": end}, headers=auth(owner))
        assert r.status_code == 201, r.text
    return r.json() if windows else eq

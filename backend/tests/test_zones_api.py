"""Zones: districts under a courier, and putting the day's shipments on routes by zone."""

from datetime import date, timedelta
from typing import Any

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, World, world


async def waiting(w: World, **changes: Any) -> dict[str, Any]:
    """A shipment received in the warehouse."""
    shipment = await w.order(**changes)
    assert (await w.admin(f"{shipment['id']}/receive")).status_code == 200
    return shipment


async def test_an_admin_keeps_zones_of_their_country(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    courier = w.users["courier"].id
    created = await client.post(
        "/api/zones",
        json={"name": "Norte", "districts": ["Belgrano", "Núñez", "nuñez "], "courier_id": courier},
        headers=w.h["admin"],
    )
    assert created.status_code == 201, created.text
    zone = created.json()
    assert zone["districts"] == ["Belgrano", "Núñez"]
    assert zone["courier_name"] == w.users["courier"].full_name

    # A district is in one zone only, whatever its case or accents.
    taken = await client.post(
        "/api/zones", json={"name": "Otra", "districts": ["NUNEZ"]}, headers=w.h["admin"]
    )
    assert taken.status_code == 409
    assert taken.json()["detail"] == "district_taken"
    same_name = await client.post(
        "/api/zones", json={"name": "Norte", "districts": ["Colegiales"]}, headers=w.h["admin"]
    )
    assert same_name.json()["detail"] == "zone_name_taken"
    abroad = await client.post(
        "/api/zones",
        json={"name": "Sur", "districts": ["Boedo"], "courier_id": w.users["spain_courier"].id},
        headers=w.h["admin"],
    )
    assert abroad.json()["detail"] == "courier_not_found"

    changed = await client.put(
        f"/api/zones/{zone['id']}",
        json={"name": "Norte", "districts": ["Coghlan"], "courier_id": None},
        headers=w.h["admin"],
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["districts"] == ["Coghlan"]
    assert changed.json()["courier_id"] is None

    # Another country's admin neither sees nor changes it; nobody else reads zones.
    spain = await client.get("/api/zones", headers=w.h["spain_admin"])
    assert spain.json() == []
    gone = await client.delete(f"/api/zones/{zone['id']}", headers=w.h["spain_admin"])
    assert gone.status_code == 404
    assert (await client.get("/api/zones", headers=w.h["courier"])).status_code == 403

    assert (
        await client.delete(f"/api/zones/{zone['id']}", headers=w.h["admin"])
    ).status_code == 204
    assert (await client.get("/api/zones", headers=w.h["admin"])).json() == []


async def test_assigning_by_zone_puts_the_days_shipments_on_routes(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    for name, district, courier in (
        ("Centro", "Balvanera", w.users["courier"].id),
        ("Norte", "Belgrano", w.users["other_courier"].id),
        ("Sin repartidor", "Boedo", None),
    ):
        response = await client.post(
            "/api/zones",
            json={"name": name, "districts": [district], "courier_id": courier},
            headers=w.h["admin"],
        )
        assert response.status_code == 201, response.text

    center = await waiting(w, district="BALVANERA")
    north = await waiting(w, district="Belgrano")
    nobody = await waiting(w, district="Boedo")
    nowhere = await waiting(w, district="Flores")
    later = await waiting(
        w, district="Balvanera", delivery_date=(date.today() + timedelta(days=3)).isoformat()
    )
    not_received = await w.order(district="Balvanera")
    pickup = await w.order(district="Belgrano", kind="pickup")

    response = await client.post("/api/zones/assign", headers=w.h["admin"])
    assert response.status_code == 200, response.text
    body = response.json()
    routes = {s["id"]: (s["courier_id"], s["stop"], s["status"]) for s in body["assigned"]}
    assert routes == {
        center["id"]: (w.users["courier"].id, 1, "assigned"),
        north["id"]: (w.users["other_courier"].id, 1, "assigned"),
        pickup["id"]: (w.users["other_courier"].id, 2, "assigned"),
    }
    assert body["unmatched"] == 2
    assert body["full"] == 0
    for left in (nobody, nowhere, later, not_received):
        assert left["id"] not in routes

    # Nothing left to put on a route.
    again = await client.post("/api/zones/assign", headers=w.h["admin"])
    assert again.json()["assigned"] == []
    assert (await client.post("/api/zones/assign", headers=w.h["courier"])).status_code == 403

"""Optimizing a courier's route: the stops not started get a short order that keeps windows."""

from typing import Any

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, World, world

# Along Av. Rivadavia, west to east, about a kilometer apart.
WEST = {"latitude": -34.6280, "longitude": -58.4630}
MIDDLE = {"latitude": -34.6200, "longitude": -58.4520}
EAST = {"latitude": -34.6090, "longitude": -58.4290}
START = {"latitude": -34.6300, "longitude": -58.4660}


async def placed(w: World, point: dict[str, float] | None, **changes: Any) -> dict[str, Any]:
    shipment = await w.on_route(**changes)
    if point:
        response = await w.client.put(
            f"/api/shipments/{shipment['id']}/point", json=point, headers=w.h["courier"]
        )
        assert response.status_code == 200, response.text
    return shipment


async def test_the_courier_optimizes_their_route(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    delivered = await placed(w, None)
    assert (await w.act(delivered["id"], "start")).status_code == 200
    assert (await w.act(delivered["id"], "deliver", received_by="Lucía")).status_code == 200
    east = await placed(w, EAST, recipient="Este")
    west = await placed(w, WEST, recipient="Oeste")
    nowhere = await placed(w, None, recipient="Sin mapa", window_start="08:00:00")
    middle = await placed(w, MIDDLE, recipient="Medio")

    response = await client.post(
        "/api/routes/optimize", json={"start": START}, headers=w.h["courier"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert [s["id"] for s in body["shipments"]] == [
        delivered["id"],
        west["id"],
        middle["id"],
        east["id"],
        nowhere["id"],
    ]
    assert [s["stop"] for s in body["shipments"]] == [1, 2, 3, 4, 5]
    assert body["meters_after"] < body["meters_before"]
    assert body["unlocated"] == 1
    route = await client.get("/api/shipments", headers=w.h["courier"])
    assert [s["id"] for s in route.json()] == [s["id"] for s in body["shipments"]]


async def test_an_admin_optimizes_a_courier_of_their_country(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    await placed(w, EAST)
    await placed(w, WEST)
    courier_id = w.users["courier"].id
    response = await client.post(
        "/api/routes/optimize", json={"courier_id": courier_id}, headers=w.h["admin"]
    )
    assert response.status_code == 200, response.text
    assert len(response.json()["shipments"]) == 2
    for headers, json in (
        (w.h["admin"], {}),
        (w.h["admin"], {"courier_id": w.users["admin"].id}),
        (w.h["spain_admin"], {"courier_id": courier_id}),
        (w.h["courier"], {"courier_id": w.users["other_courier"].id}),
    ):
        response = await client.post("/api/routes/optimize", json=json, headers=headers)
        assert response.status_code == 404, response.text
        assert response.json()["detail"] == "courier_not_found"
    response = await client.post(
        "/api/routes/optimize", json={"courier_id": courier_id}, headers=w.h["customer"]
    )
    assert response.status_code == 403


async def test_urgent_stops_go_first_and_other_days_keep_their_place(
    client: AsyncClient, create_user: CreateUser
) -> None:
    from datetime import timedelta

    from app.countries import COUNTRIES, CountryCode

    w = await world(client, create_user)
    tomorrow = (COUNTRIES[CountryCode.AR].today() + timedelta(days=1)).isoformat()
    later = await placed(w, WEST, delivery_date=tomorrow)
    west = await placed(w, WEST)
    middle = await placed(w, MIDDLE)
    east = await placed(w, EAST, urgent=True)

    response = await client.post(
        "/api/routes/optimize", json={"start": START}, headers=w.h["courier"]
    )
    assert response.status_code == 200, response.text
    assert [s["id"] for s in response.json()["shipments"]] == [
        east["id"],
        middle["id"],
        west["id"],
        later["id"],
    ]

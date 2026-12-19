"""Public tracking by code: where it stands, and nothing personal."""

from datetime import date, timedelta

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, world


async def test_anyone_with_the_code_sees_where_it_stands_and_nothing_personal(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    first = await w.on_route()
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")

    response = await client.get(f"/api/track/{shipment['tracking_code'].lower()}")

    assert response.status_code == 200, response.text
    read = response.json()
    assert read["tracking_code"] == shipment["tracking_code"]
    assert read["status"] == "out_for_delivery"
    assert read["stops_before"] == 1
    assert [e["status"] for e in read["history"]] == [
        "created",
        "in_warehouse",
        "assigned",
        "out_for_delivery",
    ]
    text = response.text
    for private in (
        "Lucía",
        "Corrientes",
        "5555",
        "Timbre",
        "delivery_pin",
        "customer_id",
        shipment["delivery_pin"],
    ):
        assert private not in text, private
    assert first["id"] not in text


async def test_an_unknown_code_is_not_found(client: AsyncClient) -> None:
    response = await client.get("/api/track/PF-NOPE2345")
    assert response.status_code == 404
    assert response.json()["detail"] == "tracking_not_found"


async def test_the_customer_sees_how_many_stops_come_before_theirs(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    first = await w.on_route()
    second = await w.on_route()
    later = await w.on_route(delivery_date=(date.today() + timedelta(days=3)).isoformat())
    mine = await w.on_route()
    await w.act(first["id"], "start")

    listed = await client.get("/api/shipments", headers=w.h["customer"])
    ahead = {s["id"]: s["stops_before"] for s in listed.json()}
    # The stop set for another day doesn't count before today's.
    assert ahead[mine["id"]] == 2
    assert ahead[first["id"]] == 0
    assert ahead[later["id"]] == 2

    await w.act(first["id"], "deliver", received_by="Lucía")
    listed = await client.get("/api/shipments", headers=w.h["customer"])
    ahead = {s["id"]: s["stops_before"] for s in listed.json()}
    assert ahead[mine["id"]] == 1
    assert ahead[first["id"]] is None
    assert ahead[second["id"]] == 0

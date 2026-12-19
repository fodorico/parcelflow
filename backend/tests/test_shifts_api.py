"""Couriers' shifts: start and end, kilometers, deliveries and the cost of each."""

import uuid

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, world


async def test_a_courier_works_a_shift_and_the_admin_sees_its_cost_per_delivery(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    courier = w.users["courier"]
    costs = await client.put(
        f"/api/users/{courier.id}/costs",
        json={"cost_per_hour_minor": 0, "cost_per_km_minor": 15_000},
        headers=w.h["admin"],
    )
    assert costs.status_code == 200, costs.text
    assert costs.json()["cost_per_km_minor"] == 15_000

    shift_id = str(uuid.uuid4())
    started = await client.post(
        "/api/shifts", json={"id": shift_id, "odometer_km": 1000}, headers=w.h["courier"]
    )
    assert started.status_code == 201, started.text
    # A start sent again after a lost answer is the same shift; a second one isn't allowed.
    again = await client.post("/api/shifts", json={"id": shift_id}, headers=w.h["courier"])
    assert again.json()["id"] == shift_id
    other = await client.post("/api/shifts", json={"id": str(uuid.uuid4())}, headers=w.h["courier"])
    assert other.status_code == 409
    assert other.json()["detail"] == "shift_open"

    first = await w.on_route()
    second = await w.on_route()
    await w.act(first["id"], "start")
    await w.act(first["id"], "deliver", received_by="Lucía")
    await w.act(second["id"], "start")
    await w.act(second["id"], "fail", reason="nobody_home")

    back = await client.post(
        f"/api/shifts/{shift_id}/end", json={"odometer_km": 999}, headers=w.h["courier"]
    )
    assert back.status_code == 422
    assert back.json()["detail"] == "odometer_back"
    ended = await client.post(
        f"/api/shifts/{shift_id}/end", json={"odometer_km": 1042}, headers=w.h["courier"]
    )
    assert ended.status_code == 200, ended.text
    shift = ended.json()
    assert (shift["km"], shift["delivered"], shift["failed"]) == (42, 1, 1)
    assert shift["cost_minor"] == 630_000
    assert shift["cost_per_delivery_minor"] == 630_000
    assert shift["currency"] == "ARS"
    twice = await client.post(f"/api/shifts/{shift_id}/end", json={}, headers=w.h["courier"])
    assert twice.json()["detail"] == "shift_closed"

    listed = await client.get("/api/shifts", headers=w.h["admin"])
    assert [s["id"] for s in listed.json()] == [shift_id]
    assert listed.json()[0]["courier_name"] == courier.full_name
    # Another country's admin and other couriers see none of it; customers have no shifts.
    assert (await client.get("/api/shifts", headers=w.h["spain_admin"])).json() == []
    assert (await client.get("/api/shifts", headers=w.h["other_courier"])).json() == []
    assert (await client.get("/api/shifts", headers=w.h["customer"])).status_code == 403
    nope = await client.post(f"/api/shifts/{shift_id}/end", json={}, headers=w.h["other_courier"])
    assert nope.status_code == 404


async def test_without_rates_there_is_no_cost(client: AsyncClient, create_user: CreateUser) -> None:
    w = await world(client, create_user)
    shift = await client.post("/api/shifts", json={"id": str(uuid.uuid4())}, headers=w.h["courier"])
    body = shift.json()
    assert (body["km"], body["cost_minor"], body["cost_per_delivery_minor"]) == (None, None, None)
    abroad = await client.put(
        f"/api/users/{w.users['spain_courier'].id}/costs",
        json={"cost_per_hour_minor": 1, "cost_per_km_minor": None},
        headers=w.h["admin"],
    )
    assert abroad.status_code == 404

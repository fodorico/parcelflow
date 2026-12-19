"""Messages about a shipment: who can read and write them, and sending one twice."""

import uuid
from typing import Any

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, World, world


def url(shipment_id: str) -> str:
    return f"/api/shipments/{shipment_id}/messages"


async def send(w: World, shipment_id: str, who: str, body: str, id_: str | None = None) -> Any:
    payload: dict[str, Any] = {"body": body}
    if id_:
        payload["id"] = id_
    return await w.client.post(url(shipment_id), json=payload, headers=w.h[who])


async def test_the_customer_the_courier_and_the_admin_talk_about_a_shipment(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()

    first = await send(w, shipment["id"], "customer", "  Tocá el timbre 2B  ")
    assert first.status_code == 201, first.text
    assert first.json()["body"] == "Tocá el timbre 2B"
    assert first.json()["author_role"] == "customer"
    assert first.json()["author_id"] == w.users["customer"].id
    assert (await send(w, shipment["id"], "courier", "Llego en 10 minutos")).status_code == 201
    assert (await send(w, shipment["id"], "admin", "Gracias a los dos")).status_code == 201

    for who in ("customer", "courier", "admin"):
        listed = await client.get(url(shipment["id"]), headers=w.h[who])
        assert listed.status_code == 200
        assert [m["body"] for m in listed.json()] == [
            "Tocá el timbre 2B",
            "Llego en 10 minutos",
            "Gracias a los dos",
        ]
        assert [m["author_role"] for m in listed.json()] == ["customer", "courier", "admin"]

    read = await client.get(f"/api/shipments/{shipment['id']}", headers=w.h["customer"])
    assert read.json()["message_count"] == 3
    assert (
        read.json()["messages_from_others"] == 2
    )  # The customer's own message isn't news to them.
    listed_by_courier = await client.get("/api/shipments", headers=w.h["courier"])
    mine = next(s for s in listed_by_courier.json() if s["id"] == shipment["id"])
    assert mine["messages_from_others"] == 2
    assert read.json()["last_message_at"] == listed.json()[-1]["created_at"]


async def test_people_who_cant_see_the_shipment_cant_see_its_messages(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    assert (await send(w, shipment["id"], "customer", "Hola")).status_code == 201

    for who in ("other_customer", "other_courier", "spain_admin"):
        assert (await client.get(url(shipment["id"]), headers=w.h[who])).status_code == 404
        refused = await send(w, shipment["id"], who, "Hola")
        assert refused.status_code == 404
        assert refused.json()["detail"] == "shipment_not_found"
    assert (await client.get(url(shipment["id"]))).status_code == 401


async def test_a_message_sent_twice_is_saved_once(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    message_id = str(uuid.uuid4())

    first = await send(w, shipment["id"], "courier", "Estoy en la puerta", message_id)
    again = await send(w, shipment["id"], "courier", "Estoy en la puerta", message_id)
    stolen = await send(w, shipment["id"], "customer", "Otra cosa", message_id)

    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json() == first.json()
    assert stolen.status_code == 409
    assert stolen.json()["detail"] == "message_id_taken"
    listed = await client.get(url(shipment["id"]), headers=w.h["admin"])
    assert len(listed.json()) == 1


async def test_an_empty_or_long_message_is_refused(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.order()

    assert (await send(w, shipment["id"], "customer", "   ")).status_code == 422
    assert (await send(w, shipment["id"], "customer", "x" * 1001)).status_code == 422
    assert (await send(w, shipment["id"], "customer", "x" * 1000)).status_code == 201

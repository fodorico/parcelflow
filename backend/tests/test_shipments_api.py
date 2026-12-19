"""Shipments from the customer's order to the door: each role sees its slice and moves it on."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from httpx import AsyncClient

from app.countries import CountryCode
from app.models import Role, User
from tests.conftest import PASSWORD

CreateUser = Callable[..., Awaitable[User]]

ORDER = {
    "recipient": "Lucía Prueba",
    "address": "Av. Corrientes 1234",
    "district": "San Nicolás",
    "city": "Ciudad de Buenos Aires",
    "phone": "+54 11 5555-0000",
    "window_start": "09:00:00",
    "window_end": "13:00:00",
    "packages": 2,
    "notes": "Timbre 4B",
}


async def token(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post("/api/auth/token", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


class World:
    """One customer, two couriers and an admin in Argentina, plus an admin in Spain."""

    def __init__(self, client: AsyncClient, users: dict[str, User], headers: dict[str, Any]):
        self.client = client
        self.users = users
        self.h = headers
        # Each shipment's delivery PIN, as its customer sees it, so deliveries can give it.
        self.pins: dict[str, str] = {}

    async def order(self, **changes: Any) -> dict[str, Any]:
        response = await self.client.post(
            "/api/shipments", json=ORDER | changes, headers=self.h["customer"]
        )
        assert response.status_code == 201, response.text
        self.pins[response.json()["id"]] = response.json()["delivery_pin"]
        return dict(response.json())

    async def admin(self, path: str, json: Any = None) -> Any:
        return await self.client.post(f"/api/shipments/{path}", json=json, headers=self.h["admin"])

    async def act(self, shipment_id: str, action: str, **fields: Any) -> Any:
        if action == "deliver" and "received_by" in fields and shipment_id in self.pins:
            fields = {"pin": self.pins[shipment_id]} | fields
        body = {"id": str(uuid.uuid4()), "action": action} | fields
        return await self.client.post(
            f"/api/shipments/{shipment_id}/events", json=body, headers=self.h["courier"]
        )

    async def on_route(self, **changes: Any) -> dict[str, Any]:
        """A shipment received and assigned to the first courier."""
        shipment = await self.order(**changes)
        assert (await self.admin(f"{shipment['id']}/receive")).status_code == 200
        response = await self.admin(
            f"{shipment['id']}/assign", {"courier_id": self.users["courier"].id}
        )
        assert response.status_code == 200, response.text
        return dict(response.json())


async def world(client: AsyncClient, create_user: CreateUser) -> World:
    users = {
        "customer": await create_user("customer@example.com", Role.CUSTOMER),
        "other_customer": await create_user("other@example.com", Role.CUSTOMER),
        "courier": await create_user("courier@example.com", Role.COURIER),
        "other_courier": await create_user("courier2@example.com", Role.COURIER),
        "admin": await create_user("admin@example.com", Role.ADMIN),
        "spain_admin": await create_user(
            "admin.es@example.com", Role.ADMIN, country_code=CountryCode.ES
        ),
        "spain_courier": await create_user(
            "courier.es@example.com", Role.COURIER, country_code=CountryCode.ES
        ),
    }
    headers = {name: await token(client, user.email) for name, user in users.items()}
    return World(client, users, headers)


async def test_a_customer_creates_a_shipment_in_their_country_currency(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)

    shipment = await w.order()

    assert shipment["status"] == "created"
    assert shipment["country_code"] == "AR"
    assert shipment["currency"] == "ARS"
    assert shipment["tracking_code"].startswith("PF-")
    assert shipment["courier_id"] is None
    assert [e["status"] for e in shipment["history"]] == ["created"]
    assert shipment["history"][0]["by_role"] == "customer"


async def test_creating_twice_with_the_same_id_returns_the_same_shipment(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id = str(uuid.uuid4())

    first = await w.order(id=shipment_id)
    again = await client.post(
        "/api/shipments", json=ORDER | {"id": shipment_id}, headers=w.h["customer"]
    )
    mine = await client.get("/api/shipments", headers=w.h["customer"])

    assert again.status_code == 200
    assert again.json()["tracking_code"] == first["tracking_code"]
    assert len(mine.json()) == 1


async def test_another_customer_cant_reuse_a_shipment_id(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.order()

    response = await client.post(
        "/api/shipments", json=ORDER | {"id": shipment["id"]}, headers=w.h["other_customer"]
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "shipment_id_taken"


async def test_an_order_needs_its_window_in_order(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)

    response = await client.post(
        "/api/shipments",
        json=ORDER | {"window_start": "14:00:00", "window_end": "10:00:00"},
        headers=w.h["customer"],
    )

    assert response.status_code == 422


async def test_only_customers_create_shipments(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)

    response = await client.post("/api/shipments", json=ORDER, headers=w.h["courier"])

    assert response.status_code == 403


async def test_each_role_sees_its_own_slice(client: AsyncClient, create_user: CreateUser) -> None:
    w = await world(client, create_user)
    assigned = await w.on_route()
    waiting = await w.order()

    def ids(response: Any) -> set[str]:
        return {s["id"] for s in response.json()}

    get = client.get
    assert ids(await get("/api/shipments", headers=w.h["customer"])) == {
        assigned["id"],
        waiting["id"],
    }
    assert ids(await get("/api/shipments", headers=w.h["other_customer"])) == set()
    assert ids(await get("/api/shipments", headers=w.h["courier"])) == {assigned["id"]}
    assert ids(await get("/api/shipments", headers=w.h["other_courier"])) == set()
    assert ids(await get("/api/shipments", headers=w.h["admin"])) == {
        assigned["id"],
        waiting["id"],
    }
    assert ids(await get("/api/shipments", headers=w.h["spain_admin"])) == set()
    other = await get(f"/api/shipments/{waiting['id']}", headers=w.h["other_customer"])
    assert other.status_code == 404
    assert other.json()["detail"] == "shipment_not_found"


async def test_the_courier_route_comes_in_stop_order(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    first = await w.on_route(recipient="Primera")
    second = await w.on_route(recipient="Segunda")

    route = (await client.get("/api/shipments", headers=w.h["courier"])).json()

    assert [(s["id"], s["stop"]) for s in route] == [(first["id"], 1), (second["id"], 2)]
    assert first["status"] == "assigned"
    assert [e["status"] for e in first["history"]] == ["created", "in_warehouse", "assigned"]


async def test_the_admin_can_only_assign_from_the_warehouse(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.order()

    response = await w.admin(f"{shipment['id']}/assign", {"courier_id": w.users["courier"].id})

    assert response.status_code == 409
    assert response.json()["detail"] == "invalid_transition"


async def test_the_admin_assigns_only_couriers_of_the_same_country(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.order()
    await w.admin(f"{shipment['id']}/receive")

    for user in ("spain_courier", "customer", "admin"):
        response = await w.admin(f"{shipment['id']}/assign", {"courier_id": w.users[user].id})
        assert response.status_code == 404, user
        assert response.json()["detail"] == "courier_not_found"


async def test_an_admin_of_another_country_cant_touch_the_shipment(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.order()

    response = await client.post(
        f"/api/shipments/{shipment['id']}/receive", headers=w.h["spain_admin"]
    )

    assert response.status_code == 404


async def test_a_courier_delivers_with_proof(client: AsyncClient, create_user: CreateUser) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()

    assert (await w.act(shipment["id"], "start")).json()["status"] == "out_for_delivery"
    response = await w.act(
        shipment["id"],
        "deliver",
        received_by="Lucía Prueba",
        location={"latitude": -34.6037, "longitude": -58.3816, "accuracy_m": 12.5},
    )

    assert response.status_code == 200
    delivered = response.json()
    assert delivered["status"] == "delivered"
    last = delivered["history"][-1]
    assert last["received_by"] == "Lucía Prueba"
    assert last["latitude"] == -34.6037
    assert last["by_role"] == "courier"
    assert last["courier_id"] == w.users["courier"].id
    seen_by_customer = await client.get(f"/api/shipments/{shipment['id']}", headers=w.h["customer"])
    assert seen_by_customer.json()["status"] == "delivered"


async def test_a_retried_action_is_applied_once(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    body = {"id": str(uuid.uuid4()), "action": "start"}
    path = f"/api/shipments/{shipment['id']}/events"

    first = await client.post(path, json=body, headers=w.h["courier"])
    again = await client.post(path, json=body, headers=w.h["courier"])

    assert first.status_code == again.status_code == 200
    assert len(again.json()["history"]) == len(first.json()["history"]) == 4


async def test_an_event_id_cant_be_reused_on_another_shipment(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    one = await w.on_route()
    two = await w.on_route()
    body = {"id": str(uuid.uuid4()), "action": "start"}

    await client.post(f"/api/shipments/{one['id']}/events", json=body, headers=w.h["courier"])
    response = await client.post(
        f"/api/shipments/{two['id']}/events", json=body, headers=w.h["courier"]
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "event_id_taken"


async def test_actions_follow_the_status_machine(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()

    early = await w.act(shipment["id"], "deliver", received_by="Lucía")

    assert early.status_code == 409
    assert early.json()["detail"] == "invalid_transition"


async def test_a_failure_needs_a_reason_and_a_delivery_needs_who_received_it(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")

    assert (await w.act(shipment["id"], "fail")).status_code == 422
    assert (await w.act(shipment["id"], "deliver")).status_code == 422
    located_start = await w.act(shipment["id"], "retry", location={"latitude": 0, "longitude": 0})
    assert located_start.status_code == 422
    # A failed visit keeps where the courier was, as a record that they went.
    located_failure = await w.act(
        shipment["id"],
        "fail",
        reason="nobody_home",
        location={"latitude": -34.6, "longitude": -58.4, "accuracy_m": 8},
    )
    assert located_failure.status_code == 200
    assert located_failure.json()["history"][-1]["latitude"] == -34.6


async def test_a_courier_cant_act_on_another_route(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()

    response = await client.post(
        f"/api/shipments/{shipment['id']}/events",
        json={"id": str(uuid.uuid4()), "action": "start"},
        headers=w.h["other_courier"],
    )

    assert response.status_code == 404


async def test_a_failed_delivery_can_be_retried_or_returned_to_the_warehouse(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")
    failed = await w.act(shipment["id"], "fail", reason="nobody_home")
    assert failed.json()["history"][-1]["reason"] == "nobody_home"

    retried = await w.act(shipment["id"], "retry")
    assert retried.json()["status"] == "out_for_delivery"
    await w.act(shipment["id"], "fail", reason="refused")

    returned = await w.admin(f"{shipment['id']}/return")
    assert returned.status_code == 200
    body = returned.json()
    assert (body["status"], body["courier_id"], body["stop"]) == ("in_warehouse", None, None)
    assert body["history"][-1]["courier_id"] == w.users["courier"].id
    route = await client.get("/api/shipments", headers=w.h["courier"])
    assert route.json() == []


async def test_a_courier_undoes_their_last_mark(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")
    delivered = (await w.act(shipment["id"], "deliver", received_by="Lucía")).json()
    mark = delivered["history"][-1]["id"]
    path = f"/api/shipments/{shipment['id']}/events/{mark}"

    undone = await client.delete(path, headers=w.h["courier"])
    again = await client.delete(path, headers=w.h["courier"])

    assert undone.status_code == again.status_code == 200
    assert undone.json()["status"] == "out_for_delivery"
    assert len(again.json()["history"]) == 4


async def test_only_a_delivered_or_failed_mark_can_be_undone(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    started = (await w.act(shipment["id"], "start")).json()

    response = await client.delete(
        f"/api/shipments/{shipment['id']}/events/{started['history'][-1]['id']}",
        headers=w.h["courier"],
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "cannot_undo"


async def test_the_admin_cant_overload_a_courier(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    small = await create_user("small@example.com", Role.COURIER, capacity=3)
    first = await w.order(packages=2)
    second = await w.order(packages=2)
    for shipment in (first, second):
        await w.admin(f"{shipment['id']}/receive")

    fits = await w.admin(f"{first['id']}/assign", {"courier_id": small.id})
    too_many = await w.admin(f"{second['id']}/assign", {"courier_id": small.id})

    assert fits.status_code == 200
    assert too_many.status_code == 409
    assert too_many.json()["detail"] == "courier_full"


async def test_the_courier_needs_the_recipients_pin(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    pin = w.pins[shipment["id"]]
    assert len(pin) == 4 and pin.isdigit()
    # The customer and the admin see it; the courier, who asks for it, doesn't.
    seen_by = {
        who: (await client.get(f"/api/shipments/{shipment['id']}", headers=w.h[who])).json()
        for who in ("customer", "admin", "courier")
    }
    assert seen_by["customer"]["delivery_pin"] == pin
    assert seen_by["admin"]["delivery_pin"] == pin
    assert seen_by["courier"]["delivery_pin"] is None
    assert all(read["pin_required"] for read in seen_by.values())

    assert (await w.act(shipment["id"], "start")).status_code == 200
    wrong = "0000" if pin != "0000" else "1111"
    for given in ({"pin": wrong}, {"pin": None}):
        refused = await w.act(shipment["id"], "deliver", received_by="Lucía", **given)
        assert refused.status_code == 409
        assert refused.json()["detail"] == "wrong_pin"
    assert (
        await w.act(shipment["id"], "deliver", received_by="Lucía", pin="12a4")
    ).status_code == 422
    assert (await w.act(shipment["id"], "start", pin=pin)).status_code == 422

    delivered = await w.act(shipment["id"], "deliver", received_by="Lucía", pin=pin)
    assert delivered.status_code == 200
    assert delivered.json()["status"] == "delivered"


async def test_the_customer_rates_a_delivered_shipment(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    url = f"/api/shipments/{shipment['id']}/rating"
    early = await client.post(url, json={"stars": 5}, headers=w.h["customer"])
    assert early.status_code == 409
    assert early.json()["detail"] == "not_delivered"

    await w.act(shipment["id"], "start")
    await w.act(shipment["id"], "deliver", received_by="Lucía")
    rated = await client.post(
        url, json={"stars": 4, "comment": " Llegó bien "}, headers=w.h["customer"]
    )
    assert rated.status_code == 200
    assert (rated.json()["rating"], rated.json()["rating_comment"]) == (4, "Llegó bien")
    again = await client.post(url, json={"stars": 5}, headers=w.h["customer"])
    assert (again.json()["rating"], again.json()["rating_comment"]) == (5, None)

    admin = await client.get(f"/api/shipments/{shipment['id']}", headers=w.h["admin"])
    assert admin.json()["rating"] == 5
    for stars in (0, 6):
        bad = await client.post(url, json={"stars": stars}, headers=w.h["customer"])
        assert bad.status_code == 422
    for who in ("other_customer", "courier", "admin"):
        refused = await client.post(url, json={"stars": 1}, headers=w.h[who])
        assert refused.status_code in (403, 404), who


async def failed(w: World, reason: str = "nobody_home", **changes: Any) -> dict[str, Any]:
    shipment = await w.on_route(**changes)
    assert (await w.act(shipment["id"], "start")).status_code == 200
    response = await w.act(shipment["id"], "fail", reason=reason)
    assert response.status_code == 200, response.text
    return dict(response.json())


async def test_the_customer_reschedules_a_failed_visit(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    other = await w.on_route()
    shipment = await failed(w)
    url = f"/api/shipments/{shipment['id']}/reschedule"
    body = {"window_start": "16:00:00", "window_end": "19:00:00", "notes": "Dejalo en portería"}

    for who in ("other_customer", "courier", "admin"):
        refused = await client.post(url, json=body, headers=w.h[who])
        assert refused.status_code in (403, 404), who
    backwards = await client.post(
        url, json={"window_start": "19:00:00", "window_end": "16:00:00"}, headers=w.h["customer"]
    )
    assert backwards.status_code == 422

    again = await client.post(url, json=body, headers=w.h["customer"])
    assert again.status_code == 200, again.text
    read = again.json()
    assert read["status"] == "assigned"
    assert (read["window_start"], read["window_end"]) == ("16:00:00", "19:00:00")
    assert read["notes"] == "Dejalo en portería"
    assert read["courier_id"] == w.users["courier"].id
    assert read["stop"] > other["stop"]
    assert read["history"][-1]["by_role"] == "customer"
    # Only after a failed visit.
    twice = await client.post(url, json=body, headers=w.h["customer"])
    assert twice.status_code == 409
    assert twice.json()["detail"] == "invalid_transition"


async def test_a_refusal_or_three_failed_visits_cant_be_rescheduled(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    body = {"window_start": "16:00:00", "window_end": "19:00:00"}
    refused = await failed(w, reason="refused")
    response = await client.post(
        f"/api/shipments/{refused['id']}/reschedule", json=body, headers=w.h["customer"]
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "cannot_reschedule"

    shipment = await failed(w)
    url = f"/api/shipments/{shipment['id']}/reschedule"
    for _ in range(2):
        assert (await client.post(url, json=body, headers=w.h["customer"])).status_code == 200
        await w.act(shipment["id"], "start")
        await w.act(shipment["id"], "fail", reason="nobody_home")
    third = await client.post(url, json=body, headers=w.h["customer"])
    assert third.status_code == 409
    assert third.json()["detail"] == "cannot_reschedule"


async def test_a_rescheduled_shipment_off_the_route_waits_in_the_warehouse(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await failed(w)
    assert (await w.admin(f"{shipment['id']}/return")).status_code == 200
    # Back in the warehouse it can't be rescheduled; the admin assigns it again.
    response = await client.post(
        f"/api/shipments/{shipment['id']}/reschedule",
        json={"window_start": "16:00:00", "window_end": "19:00:00"},
        headers=w.h["customer"],
    )
    assert response.status_code == 409


async def test_the_customer_changes_the_delivery_instructions_until_delivered(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    url = f"/api/shipments/{shipment['id']}/instructions"

    changed = await client.put(
        url, json={"notes": " Timbre 3B, portón verde "}, headers=w.h["customer"]
    )
    assert changed.status_code == 200
    seen = await client.get(f"/api/shipments/{shipment['id']}", headers=w.h["courier"])
    assert seen.json()["notes"] == "Timbre 3B, portón verde"
    cleared = await client.put(url, json={"notes": None}, headers=w.h["customer"])
    assert cleared.json()["notes"] is None
    for who in ("other_customer", "courier", "admin"):
        refused = await client.put(url, json={"notes": "x"}, headers=w.h[who])
        assert refused.status_code in (403, 404), who

    await w.act(shipment["id"], "start")
    await w.act(shipment["id"], "deliver", received_by="Lucía")
    late = await client.put(url, json={"notes": "x"}, headers=w.h["customer"])
    assert late.status_code == 409


async def test_cash_on_delivery_needs_how_it_was_paid(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    assert (
        await client.post("/api/shipments", json=ORDER | {"cod_minor": 0}, headers=w.h["customer"])
    ).status_code == 422
    shipment = await w.on_route(cod_minor=1_250_000)
    assert shipment["cod_minor"] == 1_250_000
    await w.act(shipment["id"], "start")

    unpaid = await w.act(shipment["id"], "deliver", received_by="Lucía")
    assert unpaid.status_code == 409
    assert unpaid.json()["detail"] == "payment_required"
    assert (
        await w.act(shipment["id"], "fail", reason="other", payment_method="cash")
    ).status_code == 422

    paid = await w.act(shipment["id"], "deliver", received_by="Lucía", payment_method="cash")
    assert paid.status_code == 200, paid.text
    assert paid.json()["history"][-1]["payment_method"] == "cash"


async def test_without_cash_on_delivery_the_payment_method_is_not_kept(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")
    delivered = await w.act(
        shipment["id"], "deliver", received_by="Lucía", payment_method="transfer"
    )
    assert delivered.status_code == 200
    assert delivered.json()["history"][-1]["payment_method"] is None


async def test_the_courier_notes_where_the_package_is_in_the_vehicle(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    url = f"/api/shipments/{shipment['id']}/slot"

    saved = await client.put(
        url, json={"vehicle_slot": " Atrás, estante 2 "}, headers=w.h["courier"]
    )
    assert saved.status_code == 200
    assert saved.json()["vehicle_slot"] == "Atrás, estante 2"
    for who in ("other_courier", "customer", "admin"):
        refused = await client.put(url, json={"vehicle_slot": "x"}, headers=w.h[who])
        assert refused.status_code in (403, 404), who
    assert (
        await client.put(url, json={"vehicle_slot": "x" * 41}, headers=w.h["courier"])
    ).status_code == 422

    returned = await w.admin(f"{shipment['id']}/return")
    assert returned.json()["vehicle_slot"] is None


async def test_whoever_sees_the_shipment_can_place_it_on_the_map(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    point = {"latitude": -34.6037, "longitude": -58.3816}
    for role in ("customer", "courier", "admin"):
        response = await client.put(
            f"/api/shipments/{shipment['id']}/point", json=point, headers=w.h[role]
        )
        assert response.status_code == 200, response.text
        assert (response.json()["latitude"], response.json()["longitude"]) == (-34.6037, -58.3816)
    response = await client.put(
        f"/api/shipments/{shipment['id']}/point", json=point, headers=w.h["other_customer"]
    )
    assert response.status_code == 404
    response = await client.put(
        f"/api/shipments/{shipment['id']}/point",
        json={"latitude": 91, "longitude": 0},
        headers=w.h["admin"],
    )
    assert response.status_code == 422


async def test_the_courier_scans_packages_into_the_vehicle(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    load = f"/api/shipments/{shipment['id']}/load"

    response = await client.put(load, json={"loaded": True}, headers=w.h["courier"])
    assert response.status_code == 200, response.text
    first = response.json()["loaded_at"]
    assert first is not None
    again = await client.put(load, json={"loaded": True}, headers=w.h["courier"])
    assert again.json()["loaded_at"] == first
    assert (
        await client.put(load, json={"loaded": True}, headers=w.h["other_courier"])
    ).status_code == 404
    assert (await client.put(load, json={"loaded": True}, headers=w.h["admin"])).status_code == 403

    out = await client.put(load, json={"loaded": False}, headers=w.h["courier"])
    assert out.json()["loaded_at"] is None
    await client.put(load, json={"loaded": True}, headers=w.h["courier"])
    back = await w.admin(f"{shipment['id']}/return")
    assert back.json()["loaded_at"] is None
    refused = await client.put(load, json={"loaded": True}, headers=w.h["courier"])
    assert refused.status_code == 404


async def test_a_pickup_goes_on_a_route_straight_from_the_order(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    pickup = await w.order(kind="pickup", recipient="Mi local")
    assert pickup["kind"] == "pickup"
    assert pickup["delivery_pin"] is None
    response = await w.admin(f"{pickup['id']}/assign", {"courier_id": w.users["courier"].id})
    assert response.status_code == 200, response.text
    assert (await w.act(pickup["id"], "start")).status_code == 200
    assert (await w.act(pickup["id"], "fail", reason="nobody_home")).status_code == 200
    # Taken off the route, it waits as ordered: it never reached the warehouse.
    back = await w.admin(f"{pickup['id']}/return")
    assert back.json()["status"] == "created"
    response = await client.post(
        "/api/shipments", json=ORDER | {"kind": "pickup", "cod_minor": 100}, headers=w.h["customer"]
    )
    assert response.status_code == 422


async def test_the_customer_asks_to_collect_a_delivered_package_back(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    assert (await w.act(shipment["id"], "start")).status_code == 200
    delivered = await w.act(shipment["id"], "deliver", received_by="Lucía")
    assert delivered.status_code == 200, delivered.text
    hours = {"window_start": "14:00:00", "window_end": "18:00:00", "notes": "Llamar antes"}
    path = f"/api/shipments/{shipment['id']}/return-request"

    response = await client.post(path, json=hours, headers=w.h["customer"])
    assert response.status_code == 201, response.text
    pickup = response.json()
    assert (pickup["kind"], pickup["return_of_id"], pickup["status"]) == (
        "pickup",
        shipment["id"],
        "created",
    )
    assert (pickup["address"], pickup["window_start"]) == (shipment["address"], "14:00:00")
    again = await client.post(path, json=hours, headers=w.h["customer"])
    assert (again.status_code, again.json()["detail"]) == (409, "already_returning")
    other = await client.post(path, json=hours, headers=w.h["other_customer"])
    assert other.status_code == 404
    not_yet = await w.on_route()
    early = await client.post(
        f"/api/shipments/{not_yet['id']}/return-request", json=hours, headers=w.h["customer"]
    )
    assert early.status_code == 409


async def test_a_shipment_is_for_today_or_a_day_up_to_60_days_ahead(
    client: AsyncClient, create_user: CreateUser
) -> None:
    from datetime import timedelta

    from app.countries import COUNTRIES

    w = await world(client, create_user)
    today = COUNTRIES[CountryCode.AR].today()
    assert (await w.order())["delivery_date"] == today.isoformat()
    later = await w.order(delivery_date=(today + timedelta(days=3)).isoformat())
    assert later["delivery_date"] == (today + timedelta(days=3)).isoformat()
    for wrong in (today - timedelta(days=1), today + timedelta(days=61)):
        response = await client.post(
            "/api/shipments",
            json=ORDER | {"delivery_date": wrong.isoformat()},
            headers=w.h["customer"],
        )
        assert (response.status_code, response.json()["detail"]) == (422, "date_out_of_range")
    only_later = await client.get(
        "/api/shipments",
        params={"delivery_date": later["delivery_date"]},
        headers=w.h["customer"],
    )
    assert [s["id"] for s in only_later.json()] == [later["id"]]


async def test_a_delivery_for_adults_needs_the_courier_to_check_their_age(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route(requires_adult=True, requires_photo=True, urgent=True)
    assert (shipment["requires_adult"], shipment["requires_photo"], shipment["urgent"]) == (
        True,
        True,
        True,
    )
    assert (await w.act(shipment["id"], "start")).status_code == 200
    refused = await w.act(shipment["id"], "deliver", received_by="Lucía")
    assert (refused.status_code, refused.json()["detail"]) == (409, "adult_check_required")
    done = await w.act(shipment["id"], "deliver", received_by="Lucía", adult_checked=True)
    assert done.status_code == 200, done.text
    assert done.json()["history"][-1]["adult_checked"] is True
    response = await client.post(
        "/api/shipments",
        json=ORDER | {"kind": "pickup", "requires_adult": True},
        headers=w.h["customer"],
    )
    assert response.status_code == 422


async def test_a_store_imports_its_orders_all_or_none(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    rows = [ORDER | {"recipient": f"Cliente {n}"} for n in range(3)]
    created = await client.post(
        "/api/shipments/import", json={"shipments": rows}, headers=w.h["customer"]
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert [s["recipient"] for s in body] == ["Cliente 0", "Cliente 1", "Cliente 2"]
    assert len({s["tracking_code"] for s in body}) == 3
    assert all(s["status"] == "created" and s["history"][0]["status"] == "created" for s in body)

    # One bad row and nothing is made.
    bad = [*rows, ORDER | {"recipient": ""}]
    refused = await client.post(
        "/api/shipments/import", json={"shipments": bad}, headers=w.h["customer"]
    )
    assert refused.status_code == 422
    mine = await client.get("/api/shipments", headers=w.h["customer"])
    assert len(mine.json()) == 3
    taken = await client.post(
        "/api/shipments/import",
        json={"shipments": [ORDER | {"id": body[0]["id"]}]},
        headers=w.h["customer"],
    )
    assert taken.json()["detail"] == "shipment_id_taken"
    assert (
        await client.post("/api/shipments/import", json={"shipments": rows}, headers=w.h["admin"])
    ).status_code == 403

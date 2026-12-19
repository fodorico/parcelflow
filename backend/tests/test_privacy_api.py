"""Erasing recipients' details some days after the delivery."""

import asyncio

from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.erase_personal_data import Eraser
from tests.conftest import make_client, settings_for
from tests.test_proofs_api import JPEG, delivered, proof_url, put
from tests.test_shipments_api import CreateUser, world


async def test_an_admin_keeps_details_some_days_and_then_they_are_erased(
    client: AsyncClient, create_user: CreateUser, engine: AsyncEngine
) -> None:
    w = await world(client, create_user)
    old_id, old_event = await delivered(w)
    assert (await put(w, proof_url(old_id, old_event), JPEG)).status_code == 200
    await client.post(
        f"/api/shipments/{old_id}/messages",
        json={"id": "00000000-0000-4000-8000-0000000000aa", "body": "Gracias"},
        headers=w.h["customer"],
    )
    recent_id, _ = await delivered(w)
    on_route = await w.on_route()
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE shipment_events SET at = at - interval '40 days' WHERE shipment_id = :id"),
            {"id": old_id},
        )

    # Nothing is erased until the admin says how long to keep it.
    refused = await client.post("/api/privacy/erase", headers=w.h["admin"])
    assert refused.status_code == 409
    assert refused.json()["detail"] == "no_retention"
    kept = await client.put("/api/privacy", json={"retention_days": 30}, headers=w.h["admin"])
    assert kept.json() == {"retention_days": 30, "erasable_now": 1}

    erased = await client.post("/api/privacy/erase", headers=w.h["admin"])
    assert erased.json() == {"erased": 1}

    mine = {
        s["id"]: s for s in (await client.get("/api/shipments", headers=w.h["customer"])).json()
    }
    old = mine[old_id]
    assert (old["recipient"], old["address"], old["phone"], old["notes"]) == ("—", "—", None, None)
    assert old["personal_data_erased_at"] is not None
    assert old["status"] == "delivered"
    assert old["tracking_code"]
    last = old["history"][-1]
    assert (last["received_by"], last["has_photo"], last["latitude"]) == (None, False, None)
    assert (await client.get(proof_url(old_id, old_event), headers=w.h["admin"])).status_code == 404
    messages = await client.get(f"/api/shipments/{old_id}/messages", headers=w.h["customer"])
    assert messages.json() == []
    # Recent deliveries and open shipments keep everything.
    assert mine[recent_id]["recipient"] != "—"
    assert mine[on_route["id"]]["recipient"] != "—"
    assert (await client.post("/api/privacy/erase", headers=w.h["admin"])).json() == {"erased": 0}

    # Other countries keep their own setting; only admins see it.
    assert (await client.get("/api/privacy", headers=w.h["spain_admin"])).json()[
        "retention_days"
    ] is None
    assert (await client.get("/api/privacy", headers=w.h["courier"])).status_code == 403


async def test_the_server_erases_by_itself_once_a_retention_is_set(
    client: AsyncClient, create_user: CreateUser, engine: AsyncEngine, database_url: str
) -> None:
    w = await world(client, create_user)
    old_id, _ = await delivered(w)
    recent_id, _ = await delivered(w)
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE shipment_events SET at = at - interval '40 days' WHERE shipment_id = :id"),
            {"id": old_id},
        )
    await client.put("/api/privacy", json={"retention_days": 30}, headers=w.h["admin"])

    async with make_client(settings_for(database_url, erase_every_minutes=60)) as server:
        transport = server._transport
        assert isinstance(transport, ASGITransport)
        eraser: Eraser = transport.app.state.eraser  # type: ignore[attr-defined]
        await asyncio.wait_for(eraser.ran.wait(), timeout=10)
        assert eraser.runs == 1

    mine = {
        s["id"]: s for s in (await client.get("/api/shipments", headers=w.h["customer"])).json()
    }
    assert mine[old_id]["recipient"] == "—"
    assert mine[recent_id]["recipient"] != "—"

"""Proof of delivery files and the courier's own time on marks sent late."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from tests.test_shipments_api import CreateUser, World, world

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def delivered(w: World) -> tuple[str, str]:
    """A shipment the first courier delivered; its id and the delivery event's id."""
    shipment = await w.on_route()
    assert (await w.act(shipment["id"], "start")).status_code == 200
    response = await w.act(shipment["id"], "deliver", received_by="Lucía")
    assert response.status_code == 200, response.text
    return shipment["id"], response.json()["history"][-1]["id"]


def proof_url(shipment_id: str, event_id: str, kind: str = "photo") -> str:
    return f"/api/shipments/{shipment_id}/events/{event_id}/proofs/{kind}"


async def put(w: World, url: str, data: bytes, who: str = "courier") -> Any:
    headers = w.h[who] | {"Content-Type": "application/octet-stream"}
    return await w.client.put(url, content=data, headers=headers)


async def test_the_courier_attaches_a_photo_and_a_signature_everyone_can_see(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id, event_id = await delivered(w)

    photo = await put(w, proof_url(shipment_id, event_id), JPEG)
    signature = await put(w, proof_url(shipment_id, event_id, "signature"), PNG)

    assert photo.status_code == 200, photo.text
    last = signature.json()["history"][-1]
    assert (last["has_photo"], last["has_signature"]) == (True, True)
    for who in ("customer", "admin", "courier"):
        response = await client.get(proof_url(shipment_id, event_id), headers=w.h[who])
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.content == JPEG
    response = await client.get(proof_url(shipment_id, event_id, "signature"), headers=w.h["admin"])
    assert response.headers["content-type"] == "image/png"


async def test_sending_again_replaces_the_file(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id, event_id = await delivered(w)
    await put(w, proof_url(shipment_id, event_id), JPEG)

    assert (await put(w, proof_url(shipment_id, event_id), PNG)).status_code == 200

    response = await client.get(proof_url(shipment_id, event_id), headers=w.h["customer"])
    assert response.content == PNG


async def test_only_images_of_up_to_5_mb_are_kept(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id, event_id = await delivered(w)

    not_image = await put(w, proof_url(shipment_id, event_id), b"<svg onload=alert(1)>")
    too_large = await put(w, proof_url(shipment_id, event_id), JPEG + b"\x00" * (5 * 1024 * 1024))

    assert (not_image.status_code, not_image.json()["detail"]) == (415, "proof_type")
    assert (too_large.status_code, too_large.json()["detail"]) == (413, "proof_too_large")
    missing = await client.get(proof_url(shipment_id, event_id), headers=w.h["customer"])
    assert (missing.status_code, missing.json()["detail"]) == (404, "proof_not_found")


async def test_proofs_belong_to_the_delivery_and_its_courier(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id, event_id = await delivered(w)
    shipment = (await client.get(f"/api/shipments/{shipment_id}", headers=w.h["admin"])).json()
    started_id = shipment["history"][-2]["id"]

    on_start = await put(w, proof_url(shipment_id, started_id), JPEG)
    other_courier = await put(w, proof_url(shipment_id, event_id), JPEG, who="other_courier")
    customer = await put(w, proof_url(shipment_id, event_id), JPEG, who="customer")
    await put(w, proof_url(shipment_id, event_id), JPEG)
    other_customer = await client.get(
        proof_url(shipment_id, event_id), headers=w.h["other_customer"]
    )

    assert on_start.status_code == 404
    assert other_courier.status_code == 404
    assert customer.status_code == 403
    assert other_customer.status_code == 404


async def test_undoing_the_delivery_removes_its_files(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment_id, event_id = await delivered(w)
    await put(w, proof_url(shipment_id, event_id), JPEG)

    undo = await client.delete(
        f"/api/shipments/{shipment_id}/events/{event_id}", headers=w.h["courier"]
    )

    assert undo.status_code == 200, undo.text
    response = await client.get(proof_url(shipment_id, event_id), headers=w.h["admin"])
    assert response.status_code == 404


async def test_a_mark_sent_late_keeps_the_couriers_time_within_the_history(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    assigned_at = datetime.fromisoformat(shipment["history"][-1]["at"])
    await asyncio.sleep(1)
    now = datetime.now(UTC)
    offline_at = now - timedelta(milliseconds=500)

    started = await w.act(shipment["id"], "start", at=offline_at.isoformat())
    # A clock in the future becomes now; one before the previous event becomes that event's time.
    future = await w.act(
        shipment["id"], "fail", reason="nobody_home", at=(now + timedelta(days=1)).isoformat()
    )
    past = await w.act(shipment["id"], "retry", at=(now - timedelta(days=30)).isoformat())

    times = [datetime.fromisoformat(e["at"]) for e in past.json()["history"]]
    start_at, fail_at, retry_at = times[-3:]
    assert start_at == offline_at
    assert start_at > assigned_at
    assert fail_at <= datetime.now(UTC)
    assert retry_at == fail_at
    assert started.status_code == future.status_code == 200
    naive = await w.act(shipment["id"], "fail", reason="refused", at="2026-12-18T10:00:00")
    assert naive.status_code == 422
    assert str(uuid.UUID(past.json()["id"]))


async def test_a_failed_visit_keeps_a_photo_that_the_courier_went(
    client: AsyncClient, create_user: CreateUser
) -> None:
    w = await world(client, create_user)
    shipment = await w.on_route()
    await w.act(shipment["id"], "start")
    response = await w.act(shipment["id"], "fail", reason="nobody_home")
    event_id = response.json()["history"][-1]["id"]

    photo = await put(w, proof_url(shipment["id"], event_id), JPEG)
    signature = await put(w, proof_url(shipment["id"], event_id, "signature"), PNG)

    assert photo.status_code == 200, photo.text
    assert photo.json()["history"][-1]["has_photo"] is True
    assert signature.status_code == 404
    seen = await client.get(proof_url(shipment["id"], event_id), headers=w.h["customer"])
    assert seen.status_code == 200
    assert seen.content == JPEG

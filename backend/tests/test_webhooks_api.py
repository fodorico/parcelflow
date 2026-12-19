"""Webhooks: an online store hears, signed, when its shipments change."""

import hashlib
import hmac
import json
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.webhooks import RecordingWebhookSender, WebhookDispatcher, signature, url_problem
from tests.test_shipments_api import CreateUser, world


def dispatcher(client: AsyncClient) -> WebhookDispatcher:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    hooks: WebhookDispatcher = transport.app.state.webhooks  # type: ignore[attr-defined]
    return hooks


@pytest.fixture
def store(client: AsyncClient) -> RecordingWebhookSender:
    """Calls go to a recording, with no waiting between retries."""
    sender = RecordingWebhookSender()
    hooks = dispatcher(client)
    hooks.sender = sender
    hooks.retry_delays = (0.0, 0.0)
    return sender


def test_only_https_urls_on_public_hosts_are_taken() -> None:
    assert url_problem("https://tienda.example.com/hooks/parcelflow") is None
    assert url_problem("http://tienda.example.com/hook") == "https"
    assert url_problem("https://user:pw@tienda.example.com/") == "credentials"
    for private in (
        "https://127.0.0.1/",
        "https://10.0.0.5/x",
        "https://[::1]/",
        "https://169.254.169.254/latest",
        "https://localhost/",
        "https://db.internal/",
    ):
        assert url_problem(private) == "private", private


async def test_the_store_hears_each_change_signed_with_its_secret(
    client: AsyncClient, create_user: CreateUser, store: RecordingWebhookSender
) -> None:
    w = await world(client, create_user)
    created = await client.post(
        "/api/webhooks", json={"url": "https://tienda.example.com/hooks"}, headers=w.h["customer"]
    )
    assert created.status_code == 201, created.text
    secret = created.json()["secret"]
    assert len(secret) == 64

    shipment = await w.on_route()
    await w.act(shipment["id"], "start")
    await dispatcher(client).drain()

    statuses = [json.loads(body)["data"]["status"] for _, body, _ in store.calls]
    assert statuses[-2:] == ["assigned", "out_for_delivery"]
    url, body, headers = store.calls[-1]
    assert url == "https://tienda.example.com/hooks"
    data: dict[str, Any] = json.loads(body)
    assert data["type"] == "shipment.status_changed"
    assert data["data"]["tracking_code"] == shipment["tracking_code"]
    # Nothing about the recipient goes out.
    assert "Lucía" not in body.decode() and "Corrientes" not in body.decode()
    t, v1 = (part.split("=", 1)[1] for part in headers["X-ParcelFlow-Signature"].split(","))
    expected = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    assert v1 == expected
    assert headers["X-ParcelFlow-Signature"] == signature(secret, int(t), body)

    listed = await client.get("/api/webhooks", headers=w.h["customer"])
    assert listed.json()[0]["last_status"] == 200


async def test_a_failing_store_is_tried_three_times_and_the_test_says_how_it_answered(
    client: AsyncClient, create_user: CreateUser, store: RecordingWebhookSender
) -> None:
    w = await world(client, create_user)
    hook = (
        await client.post(
            "/api/webhooks", json={"url": "https://tienda.example.com/x"}, headers=w.h["customer"]
        )
    ).json()
    store.status = 500
    shipment = await w.order()
    await w.admin(f"{shipment['id']}/receive")
    await dispatcher(client).drain()
    assert len(store.calls) == 3

    tried = await client.post(f"/api/webhooks/{hook['id']}/test", headers=w.h["customer"])
    assert tried.json() == {"status": 500, "error": None}
    assert json.loads(store.calls[-1][1])["type"] == "ping"
    assert len(store.calls) == 4


async def test_webhooks_belong_to_their_customer(
    client: AsyncClient, create_user: CreateUser, store: RecordingWebhookSender
) -> None:
    w = await world(client, create_user)
    bad = await client.post(
        "/api/webhooks", json={"url": "https://192.168.0.10/hook"}, headers=w.h["customer"]
    )
    assert bad.status_code == 422
    assert bad.json()["detail"] == "webhook_url"
    for n in range(3):
        ok = await client.post(
            "/api/webhooks",
            json={"url": f"https://tienda.example.com/{n}"},
            headers=w.h["customer"],
        )
        assert ok.status_code == 201
    full = await client.post(
        "/api/webhooks", json={"url": "https://tienda.example.com/3"}, headers=w.h["customer"]
    )
    assert full.json()["detail"] == "too_many_webhooks"
    hook_id = (await client.get("/api/webhooks", headers=w.h["customer"])).json()[0]["id"]
    other = await client.delete(f"/api/webhooks/{hook_id}", headers=w.h["other_customer"])
    assert other.status_code == 404
    assert (await client.get("/api/webhooks", headers=w.h["courier"])).status_code == 403
    gone = await client.delete(f"/api/webhooks/{hook_id}", headers=w.h["customer"])
    assert gone.status_code == 204

    # Another customer's shipments tell this store nothing.
    other_shipment = await client.post(
        "/api/shipments",
        json={
            "recipient": "Ana",
            "address": "Perú 1",
            "district": "San Telmo",
            "city": "CABA",
            "window_start": "09:00:00",
            "window_end": "18:00:00",
            "packages": 1,
        },
        headers=w.h["other_customer"],
    )
    assert other_shipment.status_code == 201, other_shipment.text
    await w.admin(f"{other_shipment.json()['id']}/receive")
    await dispatcher(client).drain()
    assert store.calls == []

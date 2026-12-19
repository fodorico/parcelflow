"""Telling online stores when their shipments change, by calling a URL they give (a webhook).

Each call is a POST of JSON signed with the webhook's secret: the header
`X-ParcelFlow-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<body>">` lets the store
check that ParcelFlow sent it and when. Calls go out after the change is saved, in the background,
and are tried three times (now, after 1 s and after 5 s); a restart drops the ones in flight.

Only https URLs whose host resolves to public addresses are called, with no redirects, so a
webhook can't make the server reach its own network.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import socket
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Shipment, ShipmentEvent, Webhook

TIMEOUT_SECONDS = 5.0
RETRY_DELAYS = (1.0, 5.0)


def signature(secret: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


def url_problem(url: str) -> str | None:
    """Why [url] can't be a webhook, judging the text alone; None when it may be one."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return "https"
    if parts.username or parts.password:
        return "credentials"
    host = parts.hostname
    try:
        if not _public(host):
            return "private"
    except ValueError:
        # A name, not an address: it's checked when called, as names can change.
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return "private"
    return None


async def resolves_to_public(host: str, port: int) -> bool:
    """Every address [host] resolves to is public; False if it resolves to nothing."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return False
    addresses = {info[4][0] for info in infos}
    return bool(addresses) and all(_public(str(a)) for a in addresses)


class WebhookSender(Protocol):
    async def send(self, url: str, body: bytes, headers: dict[str, str]) -> int:
        """POSTs [body] and returns the answer's status; raises OSError when nothing answered."""
        ...


class HttpWebhookSender:
    async def send(self, url: str, body: bytes, headers: dict[str, str]) -> int:
        parts = urlsplit(url)
        if url_problem(url) or not await resolves_to_public(
            parts.hostname or "", parts.port or 443
        ):
            raise OSError("the webhook's host isn't a public address")
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False) as client:
            try:
                response = await client.post(url, content=body, headers=headers)
            except httpx.HTTPError as error:
                raise OSError(str(error)) from error
            return response.status_code


@dataclass
class RecordingWebhookSender:
    """For tests: keeps each call and answers [status]."""

    status: int = 200
    calls: list[tuple[str, bytes, dict[str, str]]] = field(default_factory=list)

    async def send(self, url: str, body: bytes, headers: dict[str, str]) -> int:
        self.calls.append((url, body, headers))
        return self.status


def payload(shipment: Shipment, event: ShipmentEvent | None) -> dict[str, object]:
    """What a store hears: which shipment, its new status and when. Nothing about the recipient."""
    return {
        "id": str(uuid.uuid4()),
        "type": "shipment.status_changed",
        "created_at": datetime.now(UTC).isoformat(),
        "data": {
            "shipment_id": str(shipment.id),
            "tracking_code": shipment.tracking_code,
            "kind": shipment.kind.value,
            "status": shipment.status.value,
            "reason": event.reason.value if event and event.reason else None,
            "at": event.at.isoformat() if event else None,
            "delivery_date": shipment.delivery_date.isoformat(),
        },
    }


class WebhookDispatcher:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        sender: WebhookSender,
        retry_delays: Sequence[float] = RETRY_DELAYS,
    ) -> None:
        self.sessions = sessions
        self.sender = sender
        self.retry_delays = retry_delays
        self._tasks: set[asyncio.Task[None]] = set()

    def shipments_changed(self, shipment_ids: Sequence[uuid.UUID]) -> None:
        # Finished tasks are dropped here rather than in a done callback, which isn't always run
        # before a drain looks at the set.
        self._tasks = {task for task in self._tasks if not task.done()}
        for shipment_id in dict.fromkeys(shipment_ids):
            self._tasks.add(asyncio.create_task(self._tell(shipment_id)))

    async def drain(self) -> None:
        """Waits for the calls in flight (tests, and shutdown)."""
        while pending := {task for task in self._tasks if not task.done()}:
            await asyncio.wait(pending)
        self._tasks.clear()

    async def _tell(self, shipment_id: uuid.UUID) -> None:
        async with self.sessions() as db:
            shipment = await db.get(Shipment, shipment_id)
            if shipment is None:
                return
            hooks = list(
                await db.scalars(
                    select(Webhook).where(
                        Webhook.customer_id == shipment.customer_id, Webhook.is_active.is_(True)
                    )
                )
            )
            if not hooks:
                return
            event = await db.scalar(
                select(ShipmentEvent)
                .where(ShipmentEvent.shipment_id == shipment.id)
                .order_by(ShipmentEvent.position.desc())
                .limit(1)
            )
            body = json.dumps(payload(shipment, event), separators=(",", ":")).encode()
            for hook in hooks:
                await self.deliver(hook, body)
            await db.commit()

    async def deliver(self, hook: Webhook, body: bytes, retry: bool = True) -> int | None:
        """Calls one webhook, with retries unless told not to, noting on it how the last try went;
        returns the answer's status."""
        status: int | None = None
        error: str | None = None
        delays = (0.0, *self.retry_delays) if retry else (0.0,)
        for attempt, delay in enumerate(delays):
            if attempt:
                await asyncio.sleep(delay)
            now = int(time.time())
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "ParcelFlow-Webhooks/1",
                "X-ParcelFlow-Signature": signature(hook.secret, now, body),
            }
            try:
                status = await self.sender.send(hook.url, body, headers)
                error = None
            except OSError as failure:
                status, error = None, str(failure)[:200] or "unreachable"
            if status is not None and 200 <= status < 300:
                break
        hook.last_attempt_at = datetime.now(UTC)
        hook.last_status = status
        hook.last_error = error
        return status

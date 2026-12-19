"""A customer's webhooks: URLs of their online store that hear when their shipments change."""

import json
import secrets
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select

from app.auth import CustomerUser, DbSession
from app.models import Webhook
from app.schemas import ErrorRead, WebhookCreate, WebhookRead, WebhookTestRead
from app.webhooks import WebhookDispatcher, url_problem

router = APIRouter(
    prefix="/api/webhooks",
    tags=["webhooks"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorRead}}
MAX_WEBHOOKS = 3


async def _mine(db: DbSession, customer_id: int, webhook_id: uuid.UUID) -> Webhook:
    hook = await db.get(Webhook, webhook_id, with_for_update=True)
    if hook is None or hook.customer_id != customer_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "webhook_not_found")
    return hook


@router.get("")
async def list_webhooks(customer: CustomerUser, db: DbSession) -> list[WebhookRead]:
    hooks = await db.scalars(
        select(Webhook).where(Webhook.customer_id == customer.id).order_by(Webhook.created_at)
    )
    return [WebhookRead.model_validate(h) for h in hooks]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorRead}, 422: {"model": ErrorRead}},
)
async def create_webhook(body: WebhookCreate, customer: CustomerUser, db: DbSession) -> WebhookRead:
    """A new webhook with its own secret. Only https URLs on public hosts; three per customer."""
    if url_problem(body.url):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "webhook_url")
    await db.scalar(select(Webhook.id).where(Webhook.customer_id == customer.id).with_for_update())
    count = await db.scalar(
        select(func.count()).select_from(Webhook).where(Webhook.customer_id == customer.id)
    )
    if (count or 0) >= MAX_WEBHOOKS:
        raise HTTPException(status.HTTP_409_CONFLICT, "too_many_webhooks")
    hook = Webhook(customer_id=customer.id, url=body.url, secret=secrets.token_hex(32))
    db.add(hook)
    await db.commit()
    return WebhookRead.model_validate(hook)


@router.delete("/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_webhook(webhook_id: uuid.UUID, customer: CustomerUser, db: DbSession) -> Response:
    await db.delete(await _mine(db, customer.id, webhook_id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{webhook_id}/test", responses=NOT_FOUND)
async def test_webhook(
    webhook_id: uuid.UUID, customer: CustomerUser, db: DbSession, request: Request
) -> WebhookTestRead:
    """Calls the webhook now with a `ping` and says how it answered, so the store can check it."""
    hook = await _mine(db, customer.id, webhook_id)
    dispatcher: WebhookDispatcher = request.app.state.webhooks
    body = json.dumps({"id": str(uuid.uuid4()), "type": "ping"}, separators=(",", ":")).encode()
    status_code = await dispatcher.deliver(hook, body, retry=False)
    error = hook.last_error
    await db.commit()
    return WebhookTestRead(status=status_code, error=error)

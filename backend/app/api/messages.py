"""Messages about a shipment, between its customer, its courier and the admins of its country.

Whoever can see the shipment can read and write its conversation; to anyone else the shipment
doesn't exist (404), as in the rest of the shipments API.
"""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.shipments import NOT_FOUND, _visible_to
from app.auth import CurrentUser, DbSession
from app.models import Shipment, ShipmentMessage
from app.schemas import ErrorRead, MessageCreate, MessageRead

ERRORS: dict[int | str, dict[str, Any]] = {401: {"model": ErrorRead}, 403: {"model": ErrorRead}}

router = APIRouter(
    prefix="/api/shipments/{shipment_id}/messages",
    tags=["messages"],
    responses=ERRORS | NOT_FOUND,
)

CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": ErrorRead}}

# A conversation about one delivery stays short; this is a ceiling, not a page size.
MAX_MESSAGES = 500


async def _shipment(db: DbSession, user: CurrentUser, shipment_id: uuid.UUID) -> Shipment:
    shipment = await db.scalar(
        _visible_to(select(Shipment).where(Shipment.id == shipment_id), user)
    )
    if shipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shipment_not_found")
    return shipment


@router.get("")
async def list_messages(
    shipment_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[MessageRead]:
    """The shipment's conversation, oldest first."""
    await _shipment(db, user, shipment_id)
    query = (
        select(ShipmentMessage)
        .where(ShipmentMessage.shipment_id == shipment_id)
        .order_by(ShipmentMessage.created_at, ShipmentMessage.id)
        .limit(MAX_MESSAGES)
    )
    return [MessageRead.model_validate(m) for m in await db.scalars(query)]


@router.post("", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def send_message(
    shipment_id: uuid.UUID,
    body: MessageCreate,
    user: CurrentUser,
    db: DbSession,
    response: Response,
) -> MessageRead:
    """Add a message. Sending the same id again by the same person returns the first one (200);
    an id someone else used answers 409 message_id_taken."""
    await _shipment(db, user, shipment_id)
    if body.id is not None:
        existing = await db.get(ShipmentMessage, body.id)
        if existing is not None:
            if existing.shipment_id != shipment_id or existing.author_id != user.id:
                raise HTTPException(status.HTTP_409_CONFLICT, "message_id_taken")
            response.status_code = status.HTTP_200_OK
            return MessageRead.model_validate(existing)
    message = ShipmentMessage(
        id=body.id or uuid.uuid4(),
        shipment_id=shipment_id,
        author_id=user.id,
        author_role=user.role,
        author_name=user.full_name,
        body=body.body,
    )
    db.add(message)
    try:
        await db.commit()
    except IntegrityError:
        # The same id sent twice at once: the first one won; answer like a repeat.
        await db.rollback()
        existing = await db.get(ShipmentMessage, message.id)
        if existing is None or existing.author_id != user.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "message_id_taken") from None
        response.status_code = status.HTTP_200_OK
        return MessageRead.model_validate(existing)
    await db.refresh(message)
    return MessageRead.model_validate(message)

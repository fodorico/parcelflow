"""Shipments: customers create them, admins receive and assign them, couriers deliver them.

Each role sees its own slice: a customer what they sent, a courier their route, an admin every
shipment of their country. A shipment someone can't see answers 404, as if it didn't exist.
"""

import secrets
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import Select, delete, func, select
from sqlalchemy.exc import IntegrityError

from app.auth import AdminUser, CurrentUser, DbSession, require_roles
from app.countries import COUNTRIES, CountryCode
from app.models import (
    FailureReason,
    Role,
    Shipment,
    ShipmentEvent,
    ShipmentKind,
    ShipmentMessage,
    ShipmentStatus,
    User,
)
from app.proofs import MAX_PROOF_BYTES, ProofFiles, ProofKind, media_type, proof_key
from app.schemas import (
    AssignmentCreate,
    CourierActionCreate,
    ErrorRead,
    InstructionsUpdate,
    LoadUpdate,
    PointUpdate,
    RatingCreate,
    RescheduleCreate,
    ReturnCreate,
    ShipmentCreate,
    ShipmentEventRead,
    ShipmentImport,
    ShipmentRead,
    SlotUpdate,
)

router = APIRouter(
    prefix="/api/shipments",
    tags=["shipments"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)

CustomerUser = Annotated[User, Depends(require_roles(Role.CUSTOMER))]
CourierUser = Annotated[User, Depends(require_roles(Role.COURIER))]

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorRead}}
CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": ErrorRead}}

# What a courier action does, from which statuses (the same machine as the Android app).
COURIER_ACTIONS: dict[str, tuple[set[ShipmentStatus], ShipmentStatus]] = {
    "start": ({ShipmentStatus.ASSIGNED}, ShipmentStatus.OUT_FOR_DELIVERY),
    "retry": ({ShipmentStatus.FAILED}, ShipmentStatus.OUT_FOR_DELIVERY),
    "deliver": ({ShipmentStatus.OUT_FOR_DELIVERY}, ShipmentStatus.DELIVERED),
    "fail": ({ShipmentStatus.OUT_FOR_DELIVERY}, ShipmentStatus.FAILED),
}

# No 0/O or 1/I, so a code read over the phone can't be misheard.
_TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _tracking_code() -> str:
    return "PF-" + "".join(secrets.choice(_TRACKING_ALPHABET) for _ in range(8))


def _pin_matches(given: str | None, pin: str) -> bool:
    return given is not None and secrets.compare_digest(given, pin)


def _visible_to(query: Select[Shipment], user: User) -> Select[Shipment]:
    if user.role == Role.CUSTOMER:
        return query.where(Shipment.customer_id == user.id)
    if user.role == Role.COURIER:
        return query.where(Shipment.courier_id == user.id)
    return query.where(Shipment.country_code == user.country_code)


ON_THE_WAY = (ShipmentStatus.ASSIGNED, ShipmentStatus.OUT_FOR_DELIVERY)


async def stops_before(db: DbSession, shipments: Sequence[Shipment]) -> dict[uuid.UUID, int]:
    """For each shipment on a route and not closed: how many of its courier's open stops come
    first. Stops set for a later day than the shipment's don't count: they go out another day."""
    waiting = [
        s
        for s in shipments
        if s.courier_id is not None and s.stop is not None and s.status in ON_THE_WAY
    ]
    if not waiting:
        return {}
    couriers = {s.courier_id for s in waiting}
    rows = (
        await db.execute(
            select(Shipment.id, Shipment.courier_id, Shipment.stop, Shipment.delivery_date).where(
                Shipment.courier_id.in_(couriers), Shipment.status.in_(ON_THE_WAY)
            )
        )
    ).all()
    result: dict[uuid.UUID, int] = {}
    for s in waiting:
        assert s.stop is not None
        result[s.id] = sum(
            1
            for id_, courier, stop, day in rows
            if courier == s.courier_id
            and id_ != s.id
            and stop is not None
            and stop < s.stop
            and day <= s.delivery_date
        )
    return result


async def _read(db: DbSession, user: User, shipments: Sequence[Shipment]) -> list[ShipmentRead]:
    """The shipments as [user] reads them; messages they didn't write count apart, for badges."""
    ids = [shipment.id for shipment in shipments]
    events: dict[uuid.UUID, list[ShipmentEventRead]] = {id_: [] for id_ in ids}
    if ids:
        query = (
            select(ShipmentEvent)
            .where(ShipmentEvent.shipment_id.in_(ids))
            .order_by(ShipmentEvent.shipment_id, ShipmentEvent.position)
        )
        for event in await db.scalars(query):
            events[event.shipment_id].append(ShipmentEventRead.model_validate(event))
    talk: dict[uuid.UUID, tuple[int, int, datetime | None]] = {}
    if ids:
        from_others = ShipmentMessage.author_id.is_distinct_from(user.id)
        counts = (
            select(
                ShipmentMessage.shipment_id,
                func.count(),
                func.count().filter(from_others),
                func.max(ShipmentMessage.created_at),
            )
            .where(ShipmentMessage.shipment_id.in_(ids))
            .group_by(ShipmentMessage.shipment_id)
        )
        for shipment_id, count, others, last in await db.execute(counts):
            talk[shipment_id] = (count, others, last)

    ahead = await stops_before(db, shipments)

    def pin_for(s: Shipment) -> str | None:
        # The courier asks for it, so it's never shown to them.
        return s.delivery_pin if user.role == Role.ADMIN or s.customer_id == user.id else None

    return [
        ShipmentRead.model_validate(
            {
                **{c.key: getattr(s, c.key) for c in Shipment.__table__.columns},
                "delivery_pin": pin_for(s),
                "pin_required": s.delivery_pin is not None,
                "history": events[s.id],
                "message_count": talk.get(s.id, (0, 0, None))[0],
                "messages_from_others": talk.get(s.id, (0, 0, None))[1],
                "last_message_at": talk.get(s.id, (0, 0, None))[2],
                "stops_before": ahead.get(s.id),
            }
        )
        for s in shipments
    ]


async def _get_for_update(db: DbSession, user: User, shipment_id: uuid.UUID) -> Shipment:
    """The shipment, locked until commit, so two changes to it run one after the other."""
    query = _visible_to(select(Shipment).where(Shipment.id == shipment_id), user)
    shipment = await db.scalar(query.with_for_update())
    if shipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shipment_not_found")
    return shipment


async def _last_event(db: DbSession, shipment_id: uuid.UUID) -> ShipmentEvent | None:
    query = (
        select(ShipmentEvent)
        .where(ShipmentEvent.shipment_id == shipment_id)
        .order_by(ShipmentEvent.position.desc())
        .limit(1)
    )
    return await db.scalar(query)


async def _add_event(
    db: DbSession,
    shipment: Shipment,
    new_status: ShipmentStatus,
    user: User,
    event_id: uuid.UUID | None = None,
    **fields: object,
) -> None:
    last = await _last_event(db, shipment.id)
    db.add(
        ShipmentEvent(
            id=event_id or uuid.uuid4(),
            shipment_id=shipment.id,
            position=(last.position if last else 0) + 1,
            status=new_status,
            by_role=user.role,
            by_user_id=user.id,
            **fields,
        )
    )
    shipment.status = new_status
    _changed(db, shipment)


def _changed(db: DbSession, shipment: Shipment) -> None:
    """Notes that the shipment's status changed, for its store's webhooks after the commit."""
    db.info.setdefault("changed", []).append(shipment.id)


async def _commit(db: DbSession) -> None:
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        db.info.pop("changed", None)
        raise HTTPException(status.HTTP_409_CONFLICT, "concurrent_change") from None
    changed = db.info.pop("changed", [])
    webhooks = db.info.get("webhooks")
    if changed and webhooks is not None:
        webhooks.shipments_changed(changed)


# How far ahead a delivery can be booked.
MAX_DAYS_AHEAD = 60


def _delivery_date(requested: date | None, country: CountryCode) -> date:
    """The day asked for, or today; from today up to MAX_DAYS_AHEAD in the country's time zone."""
    today = COUNTRIES[country].today()
    if requested is None:
        return today
    if not today <= requested <= today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "date_out_of_range")
    return requested


def _off_route(shipment: Shipment) -> ShipmentStatus:
    """Where a shipment taken off a route waits: a pickup was never collected, so it waits as
    ordered; anything else waits in the warehouse."""
    if shipment.kind == ShipmentKind.PICKUP:
        return ShipmentStatus.CREATED
    return ShipmentStatus.IN_WAREHOUSE


def _require(shipment: Shipment, *allowed: ShipmentStatus) -> None:
    if shipment.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, "invalid_transition")


@router.get("")
async def list_shipments(
    user: CurrentUser,
    db: DbSession,
    status: ShipmentStatus | None = None,
    delivery_date: date | None = None,
) -> list[ShipmentRead]:
    """The caller's shipments: a courier's route by day and stop order, otherwise newest first.
    `delivery_date` keeps only that day's."""
    query = _visible_to(select(Shipment), user)
    if status:
        query = query.where(Shipment.status == status)
    if delivery_date:
        query = query.where(Shipment.delivery_date == delivery_date)
    if user.role == Role.COURIER:
        query = query.order_by(Shipment.delivery_date, Shipment.stop, Shipment.created_at)
    else:
        query = query.order_by(Shipment.created_at.desc(), Shipment.id)
    return await _read(db, user, list(await db.scalars(query)))


@router.get("/{shipment_id}", responses=NOT_FOUND)
async def get_shipment(shipment_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ShipmentRead:
    shipment = await db.scalar(
        _visible_to(select(Shipment).where(Shipment.id == shipment_id), user)
    )
    if shipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shipment_not_found")
    return (await _read(db, user, [shipment]))[0]


def _new_shipment(body: ShipmentCreate, user: User, shipment_id: uuid.UUID) -> Shipment:
    return Shipment(
        id=shipment_id,
        tracking_code=_tracking_code(),
        customer_id=user.id,
        country_code=user.country_code,
        currency=COUNTRIES[user.country_code].currency,
        status=ShipmentStatus.CREATED,
        # Only a delivery asks the recipient for a PIN: a pickup hands nothing over.
        delivery_pin=f"{secrets.randbelow(10_000):04d}"
        if body.kind == ShipmentKind.DELIVERY
        else None,
        delivery_date=_delivery_date(body.delivery_date, user.country_code),
        **body.model_dump(exclude={"id", "delivery_date"}),
    )


def _created_event(shipment: Shipment, user: User) -> ShipmentEvent:
    return ShipmentEvent(
        id=uuid.uuid4(),
        shipment_id=shipment.id,
        position=1,
        status=ShipmentStatus.CREATED,
        by_role=user.role,
        by_user_id=user.id,
    )


@router.post(
    "/import",
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT | {422: {"model": ErrorRead}},
)
async def import_shipments(
    body: ShipmentImport, user: CustomerUser, db: DbSession
) -> list[ShipmentRead]:
    """A store sends up to 500 shipments at once, e.g. from a spreadsheet of its orders. Either
    all are made or none: a bad row fails the whole import (422, with the row in the error), and
    an id already used refuses it (409)."""
    ids = [s.id for s in body.shipments if s.id is not None]
    if len(ids) != len(set(ids)) or (
        ids and await db.scalar(select(Shipment.id).where(Shipment.id.in_(ids)).limit(1))
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "shipment_id_taken")
    for _ in range(3):
        shipments = [_new_shipment(row, user, row.id or uuid.uuid4()) for row in body.shipments]
        db.add_all(shipments)
        db.add_all([_created_event(s, user) for s in shipments])
        try:
            await db.commit()
        except IntegrityError:
            # A tracking code already in use: make new ones and try again.
            await db.rollback()
            continue
        return await _read(db, user, shipments)
    raise HTTPException(status.HTTP_409_CONFLICT, "concurrent_change")


@router.post("", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def create_shipment(
    body: ShipmentCreate, user: CustomerUser, db: DbSession, response: Response
) -> ShipmentRead:
    """A customer sends a package. Sending the same `id` again returns the same shipment."""
    if body.id is not None:
        existing = await db.get(Shipment, body.id)
        if existing is not None:
            if existing.customer_id != user.id:
                raise HTTPException(status.HTTP_409_CONFLICT, "shipment_id_taken")
            response.status_code = status.HTTP_200_OK
            return (await _read(db, user, [existing]))[0]
    fields = body.model_dump(exclude={"id", "delivery_date"})
    day = _delivery_date(body.delivery_date, user.country_code)
    for _ in range(3):
        shipment = Shipment(
            id=body.id or uuid.uuid4(),
            tracking_code=_tracking_code(),
            customer_id=user.id,
            country_code=user.country_code,
            currency=COUNTRIES[user.country_code].currency,
            status=ShipmentStatus.CREATED,
            # Only a delivery asks the recipient for a PIN: a pickup hands nothing over.
            delivery_pin=f"{secrets.randbelow(10_000):04d}"
            if body.kind == ShipmentKind.DELIVERY
            else None,
            delivery_date=day,
            **fields,
        )
        db.add(shipment)
        db.add(
            ShipmentEvent(
                id=uuid.uuid4(),
                shipment_id=shipment.id,
                position=1,
                status=ShipmentStatus.CREATED,
                by_role=user.role,
                by_user_id=user.id,
            )
        )
        try:
            await db.commit()
        except IntegrityError:
            # A tracking code already in use, or the same id sent twice at once: try again.
            await db.rollback()
            if body.id is not None and await db.get(Shipment, body.id) is not None:
                raise HTTPException(status.HTTP_409_CONFLICT, "concurrent_change") from None
            continue
        return (await _read(db, user, [shipment]))[0]
    raise HTTPException(status.HTTP_409_CONFLICT, "concurrent_change")


@router.post("/{shipment_id}/receive", responses=NOT_FOUND | CONFLICT)
async def receive_shipment(shipment_id: uuid.UUID, user: AdminUser, db: DbSession) -> ShipmentRead:
    """The package reached the warehouse (admins only)."""
    shipment = await _get_for_update(db, user, shipment_id)
    _require(shipment, ShipmentStatus.CREATED)
    await _add_event(db, shipment, ShipmentStatus.IN_WAREHOUSE, user)
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


async def put_on_route(db: DbSession, shipment: Shipment, courier: User, user: User) -> None:
    """Put the shipment last on the courier's route, if its packages fit (every package on the
    route counts until it's delivered); 409 courier_full otherwise. Doesn't commit."""
    # Lock the courier's row too, so two assignments to the same route get different stops.
    await db.scalar(select(User.id).where(User.id == courier.id).with_for_update())
    if courier.capacity is not None:
        on_board = await db.scalar(
            select(func.coalesce(func.sum(Shipment.packages), 0)).where(
                Shipment.courier_id == courier.id, Shipment.status != ShipmentStatus.DELIVERED
            )
        )
        if (on_board or 0) + shipment.packages > courier.capacity:
            raise HTTPException(status.HTTP_409_CONFLICT, "courier_full")
    last_stop = await db.scalar(
        select(func.max(Shipment.stop)).where(Shipment.courier_id == courier.id)
    )
    shipment.courier_id = courier.id
    shipment.stop = (last_stop or 0) + 1
    await _add_event(db, shipment, ShipmentStatus.ASSIGNED, user, courier_id=courier.id)


@router.post("/{shipment_id}/assign", responses=NOT_FOUND | CONFLICT)
async def assign_shipment(
    shipment_id: uuid.UUID, body: AssignmentCreate, user: AdminUser, db: DbSession
) -> ShipmentRead:
    """Put a shipment in the warehouse last on a courier's route (admins only). The courier must
    be an active courier of the same country, with room in the vehicle for its packages (every
    package on the route counts until it's delivered)."""
    shipment = await _get_for_update(db, user, shipment_id)
    # A pickup goes on a route straight from the order: the package is still at the address.
    if shipment.kind == ShipmentKind.PICKUP:
        _require(shipment, ShipmentStatus.CREATED)
    else:
        _require(shipment, ShipmentStatus.IN_WAREHOUSE)
    courier = await db.get(User, body.courier_id)
    if (
        courier is None
        or courier.role != Role.COURIER
        or not courier.is_active
        or courier.country_code != shipment.country_code
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "courier_not_found")
    await put_on_route(db, shipment, courier, user)
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.post("/{shipment_id}/return", responses=NOT_FOUND | CONFLICT)
async def return_shipment(shipment_id: uuid.UUID, user: AdminUser, db: DbSession) -> ShipmentRead:
    """Take a shipment off a route, not started yet or failed, back to the warehouse (admins
    only)."""
    shipment = await _get_for_update(db, user, shipment_id)
    _require(shipment, ShipmentStatus.ASSIGNED, ShipmentStatus.FAILED)
    courier_id = shipment.courier_id
    shipment.courier_id = None
    shipment.stop = None
    # Off the vehicle: where it was there, and that it was loaded, no longer say anything.
    shipment.vehicle_slot = None
    shipment.loaded_at = None
    await _add_event(db, shipment, _off_route(shipment), user, courier_id=courier_id)
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.post("/{shipment_id}/events", responses=NOT_FOUND | CONFLICT)
async def record_courier_action(
    shipment_id: uuid.UUID, body: CourierActionCreate, user: CourierUser, db: DbSession
) -> ShipmentRead:
    """The courier starts, delivers, fails or retries a stop on their route. Sending the same `id`
    again returns the shipment as it is, so a phone can retry after losing the connection."""
    shipment = await _get_for_update(db, user, shipment_id)
    existing = await db.get(ShipmentEvent, body.id)
    if existing is not None:
        if existing.shipment_id != shipment.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "event_id_taken")
        return (await _read(db, user, [shipment]))[0]
    allowed, new_status = COURIER_ACTIONS[body.action]
    _require(shipment, *allowed)
    pin = shipment.delivery_pin
    if body.action == "deliver" and pin is not None and not _pin_matches(body.pin, pin):
        raise HTTPException(status.HTTP_409_CONFLICT, "wrong_pin")
    if body.action == "deliver" and shipment.cod_minor is not None and body.payment_method is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "payment_required")
    if body.action == "deliver" and shipment.requires_adult and not body.adult_checked:
        raise HTTPException(status.HTTP_409_CONFLICT, "adult_check_required")
    location = body.location
    # A phone that was offline sends when the courier did it: kept between the previous event and
    # now, so a wrong clock can't put the history out of order or in the future.
    at = datetime.now(UTC)
    if body.at is not None:
        last = await _last_event(db, shipment.id)
        at = min(body.at, at)
        if last is not None:
            at = max(at, last.at)
    await _add_event(
        db,
        shipment,
        new_status,
        user,
        event_id=body.id,
        courier_id=user.id,
        reason=body.reason,
        received_by=body.received_by,
        # Kept only where there was something to collect.
        payment_method=body.payment_method if shipment.cod_minor is not None else None,
        adult_checked=body.adult_checked and shipment.requires_adult,
        latitude=location.latitude if location else None,
        longitude=location.longitude if location else None,
        accuracy_m=location.accuracy_m if location else None,
        at=at,
    )
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.delete("/{shipment_id}/events/{event_id}", responses=NOT_FOUND | CONFLICT)
async def undo_courier_action(
    shipment_id: uuid.UUID,
    event_id: uuid.UUID,
    user: CourierUser,
    db: DbSession,
    files: ProofFiles,
) -> ShipmentRead:
    """The courier takes back their own last delivered or failed mark, made by mistake. Asking
    again once it's gone returns the shipment as it is."""
    shipment = await _get_for_update(db, user, shipment_id)
    event = await db.get(ShipmentEvent, event_id)
    if event is None or event.shipment_id != shipment.id:
        return (await _read(db, user, [shipment]))[0]
    last = await _last_event(db, shipment.id)
    if (
        last is None
        or last.id != event.id
        or event.by_user_id != user.id
        or event.status not in {ShipmentStatus.DELIVERED, ShipmentStatus.FAILED}
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot_undo")
    kinds: list[ProofKind] = []
    if event.photo_type:
        kinds.append("photo")
    if event.signature_type:
        kinds.append("signature")
    await db.execute(delete(ShipmentEvent).where(ShipmentEvent.id == event.id))
    previous = await _last_event(db, shipment.id)
    shipment.status = previous.status if previous else ShipmentStatus.CREATED
    _changed(db, shipment)
    await _commit(db)
    for kind in kinds:
        await files.delete(proof_key(event.id, kind))
    return (await _read(db, user, [shipment]))[0]


async def _proof_event(
    db: DbSession, user: User, shipment_id: uuid.UUID, event_id: uuid.UUID, *, for_update: bool
) -> ShipmentEvent:
    query = _visible_to(select(Shipment).where(Shipment.id == shipment_id), user)
    shipment = await db.scalar(query.with_for_update() if for_update else query)
    event = await db.get(ShipmentEvent, event_id) if shipment is not None else None
    if (
        event is None
        or event.shipment_id != shipment_id
        or event.status not in {ShipmentStatus.DELIVERED, ShipmentStatus.FAILED}
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "proof_not_found")
    return event


@router.put(
    "/{shipment_id}/events/{event_id}/proofs/{kind}",
    responses=NOT_FOUND | {413: {"model": ErrorRead}, 415: {"model": ErrorRead}},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                t: {"schema": {"type": "string", "format": "binary"}}
                for t in ("image/jpeg", "image/png")
            },
        }
    },
)
async def upload_proof(
    shipment_id: uuid.UUID,
    event_id: uuid.UUID,
    kind: ProofKind,
    request: Request,
    user: CourierUser,
    db: DbSession,
    files: ProofFiles,
) -> ShipmentRead:
    """The courier attaches the photo or the signature to their own delivery, or the photo of a
    failed visit that shows they went: a JPEG or PNG of up to 5 MB, sent as the request body.
    Sending it again replaces it."""
    event = await _proof_event(db, user, shipment_id, event_id, for_update=True)
    if event.by_user_id != user.id or (event.status == ShipmentStatus.FAILED and kind != "photo"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "proof_not_found")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_PROOF_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "proof_too_large")
    kind_type = media_type(bytes(data))
    if kind_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "proof_type")
    await files.save(proof_key(event.id, kind), bytes(data))
    setattr(event, f"{kind}_type", kind_type)
    await _commit(db)
    shipment = await db.get(Shipment, shipment_id)
    assert shipment is not None
    return (await _read(db, user, [shipment]))[0]


@router.get(
    "/{shipment_id}/events/{event_id}/proofs/{kind}",
    response_class=Response,
    responses=NOT_FOUND
    | {
        200: {
            "content": {
                t: {"schema": {"type": "string", "format": "binary"}}
                for t in ("image/jpeg", "image/png")
            }
        }
    },
)
async def get_proof(
    shipment_id: uuid.UUID,
    event_id: uuid.UUID,
    kind: ProofKind,
    user: CurrentUser,
    db: DbSession,
    files: ProofFiles,
) -> Response:
    """The photo or signature of a delivery, or the photo of a failed visit, for anyone who can
    see the shipment."""
    event = await _proof_event(db, user, shipment_id, event_id, for_update=False)
    kind_type = getattr(event, f"{kind}_type")
    data = await files.load(proof_key(event.id, kind)) if kind_type else None
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "proof_not_found")
    return Response(
        data,
        media_type=kind_type,
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{shipment_id}/rating", responses=NOT_FOUND | CONFLICT)
async def rate_shipment(
    shipment_id: uuid.UUID, body: RatingCreate, user: CustomerUser, db: DbSession
) -> ShipmentRead:
    """The customer rates their delivered shipment, 1 to 5 stars; rating again replaces it."""
    shipment = await _get_for_update(db, user, shipment_id)
    if shipment.status != ShipmentStatus.DELIVERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "not_delivered")
    shipment.rating = body.stars
    shipment.rating_comment = body.comment
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


# Three failed visits and the shipment goes back to the warehouse for the admin to decide.
MAX_ATTEMPTS = 3


@router.put("/{shipment_id}/instructions", responses=NOT_FOUND | CONFLICT)
async def update_instructions(
    shipment_id: uuid.UUID, body: InstructionsUpdate, user: CustomerUser, db: DbSession
) -> ShipmentRead:
    """The customer changes what the courier should know to deliver, until it's delivered."""
    shipment = await _get_for_update(db, user, shipment_id)
    if shipment.status == ShipmentStatus.DELIVERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "invalid_transition")
    shipment.notes = body.notes
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.post("/{shipment_id}/reschedule", responses=NOT_FOUND | CONFLICT)
async def reschedule_shipment(
    shipment_id: uuid.UUID, body: RescheduleCreate, user: CustomerUser, db: DbSession
) -> ShipmentRead:
    """After a failed visit, the customer picks new hours (and may leave new instructions). The
    shipment goes back on the same courier's route, last; if the admin already took it off, it
    waits in the warehouse. Not after a refusal, nor after three failed visits."""
    shipment = await _get_for_update(db, user, shipment_id)
    _require(shipment, ShipmentStatus.FAILED)
    last = await _last_event(db, shipment.id)
    failed_visits = await db.scalar(
        select(func.count())
        .select_from(ShipmentEvent)
        .where(
            ShipmentEvent.shipment_id == shipment.id,
            ShipmentEvent.status == ShipmentStatus.FAILED,
        )
    )
    if (last is not None and last.reason == FailureReason.REFUSED) or (
        failed_visits or 0
    ) >= MAX_ATTEMPTS:
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot_reschedule")
    shipment.window_start = body.window_start
    shipment.window_end = body.window_end
    shipment.delivery_date = _delivery_date(body.delivery_date, shipment.country_code)
    if body.notes is not None:
        shipment.notes = body.notes
    if shipment.courier_id is None:
        await _add_event(db, shipment, _off_route(shipment), user)
    else:
        await db.scalar(select(User.id).where(User.id == shipment.courier_id).with_for_update())
        last_stop = await db.scalar(
            select(func.max(Shipment.stop)).where(Shipment.courier_id == shipment.courier_id)
        )
        shipment.stop = (last_stop or 0) + 1
        await _add_event(
            db, shipment, ShipmentStatus.ASSIGNED, user, courier_id=shipment.courier_id
        )
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.put("/{shipment_id}/slot", responses=NOT_FOUND | CONFLICT)
async def update_vehicle_slot(
    shipment_id: uuid.UUID, body: SlotUpdate, user: CourierUser, db: DbSession
) -> ShipmentRead:
    """The courier notes where the package is in their vehicle, while it's on board."""
    shipment = await _get_for_update(db, user, shipment_id)
    if shipment.status not in {
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.FAILED,
    }:
        raise HTTPException(status.HTTP_409_CONFLICT, "not_on_route")
    shipment.vehicle_slot = body.vehicle_slot
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.put("/{shipment_id}/point", responses=NOT_FOUND | CONFLICT)
async def update_point(
    shipment_id: uuid.UUID, body: PointUpdate, user: CurrentUser, db: DbSession
) -> ShipmentRead:
    """Where the address is on the map, as the customer, the courier or an admin geocoded it.
    Not after delivery, when the route no longer needs it."""
    shipment = await _get_for_update(db, user, shipment_id)
    if shipment.status == ShipmentStatus.DELIVERED:
        raise HTTPException(status.HTTP_409_CONFLICT, "invalid_transition")
    shipment.latitude = body.latitude
    shipment.longitude = body.longitude
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.put("/{shipment_id}/load", responses=NOT_FOUND | CONFLICT)
async def update_load(
    shipment_id: uuid.UUID, body: LoadUpdate, user: CourierUser, db: DbSession
) -> ShipmentRead:
    """The courier scans a package of their route into the vehicle at the warehouse, before going
    out, or takes it out again. Loading twice keeps the first time."""
    shipment = await _get_for_update(db, user, shipment_id)
    if shipment.status not in {
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.FAILED,
    }:
        raise HTTPException(status.HTTP_409_CONFLICT, "not_on_route")
    if not body.loaded:
        shipment.loaded_at = None
    elif shipment.loaded_at is None:
        shipment.loaded_at = datetime.now(UTC)
    await _commit(db)
    return (await _read(db, user, [shipment]))[0]


@router.post(
    "/{shipment_id}/return-request",
    status_code=status.HTTP_201_CREATED,
    responses=NOT_FOUND | CONFLICT,
)
async def request_return(
    shipment_id: uuid.UUID, body: ReturnCreate, user: CustomerUser, db: DbSession
) -> ShipmentRead:
    """The customer asks for a delivered package to be collected back from the recipient: a new
    pickup at the same address, linked to the delivery. One return per delivery."""
    original = await _get_for_update(db, user, shipment_id)
    if original.kind != ShipmentKind.DELIVERY:
        raise HTTPException(status.HTTP_409_CONFLICT, "invalid_transition")
    _require(original, ShipmentStatus.DELIVERED)
    if await db.scalar(select(Shipment.id).where(Shipment.return_of_id == original.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "already_returning")
    pickup = Shipment(
        id=uuid.uuid4(),
        tracking_code=_tracking_code(),
        customer_id=user.id,
        country_code=original.country_code,
        currency=original.currency,
        status=ShipmentStatus.CREATED,
        kind=ShipmentKind.PICKUP,
        return_of_id=original.id,
        recipient=original.recipient,
        address=original.address,
        district=original.district,
        city=original.city,
        phone=original.phone,
        packages=original.packages,
        window_start=body.window_start,
        window_end=body.window_end,
        notes=body.notes,
        delivery_date=_delivery_date(body.delivery_date, original.country_code),
        latitude=original.latitude,
        longitude=original.longitude,
    )
    db.add(pickup)
    db.add(
        ShipmentEvent(
            id=uuid.uuid4(),
            shipment_id=pickup.id,
            position=1,
            status=ShipmentStatus.CREATED,
            by_role=user.role,
            by_user_id=user.id,
        )
    )
    # The delivery's row is locked, so a second request waits and then finds this return; a
    # tracking code already taken (one in a billion) answers as a concurrent change.
    await _commit(db)
    return (await _read(db, user, [pickup]))[0]

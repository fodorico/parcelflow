"""Couriers' working days: when they start and end, the kilometers driven, and what each delivery
cost. A courier starts and ends their own; an admin reads those of their country."""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.api.shipments import _commit
from app.auth import CourierUser, CurrentUser, DbSession
from app.countries import COUNTRIES
from app.models import Role, Shift, ShipmentEvent, ShipmentStatus, User
from app.schemas import ErrorRead, ShiftEnd, ShiftRead, ShiftStart

router = APIRouter(
    prefix="/api/shifts",
    tags=["shifts"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorRead}}
CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": ErrorRead}}
INVALID: dict[int | str, dict[str, Any]] = {422: {"model": ErrorRead}}


async def _reads(db: DbSession, shifts: list[Shift]) -> list[ShiftRead]:
    now = datetime.now(UTC)
    couriers = {
        u.id: u
        for u in await db.scalars(select(User).where(User.id.in_({s.courier_id for s in shifts})))
    }
    result = []
    for shift in shifts:
        end = shift.ended_at or now
        counts = dict(
            (
                await db.execute(
                    select(ShipmentEvent.status, func.count())
                    .where(
                        ShipmentEvent.courier_id == shift.courier_id,
                        ShipmentEvent.by_role == Role.COURIER,
                        ShipmentEvent.status.in_((ShipmentStatus.DELIVERED, ShipmentStatus.FAILED)),
                        ShipmentEvent.at >= shift.started_at,
                        ShipmentEvent.at <= end,
                    )
                    .group_by(ShipmentEvent.status)
                )
            ).all()
        )
        delivered = counts.get(ShipmentStatus.DELIVERED, 0)
        minutes = max(0, int((end - shift.started_at).total_seconds() // 60))
        km = (
            shift.end_km - shift.start_km
            if shift.end_km is not None and shift.start_km is not None
            else None
        )
        courier = couriers[shift.courier_id]
        cost = None
        if courier.cost_per_hour_minor is not None or courier.cost_per_km_minor is not None:
            cost = round(
                minutes * (courier.cost_per_hour_minor or 0) / 60
                + (km or 0) * (courier.cost_per_km_minor or 0)
            )
        result.append(
            ShiftRead(
                id=shift.id,
                courier_id=shift.courier_id,
                courier_name=courier.full_name,
                started_at=shift.started_at,
                ended_at=shift.ended_at,
                start_km=shift.start_km,
                end_km=shift.end_km,
                minutes=minutes,
                km=km,
                delivered=delivered,
                failed=counts.get(ShipmentStatus.FAILED, 0),
                currency=COUNTRIES[shift.country_code].currency,
                cost_minor=cost,
                cost_per_delivery_minor=round(cost / delivered)
                if cost is not None and delivered
                else None,
            )
        )
    return result


@router.get("")
async def list_shifts(user: CurrentUser, db: DbSession, day: date | None = None) -> list[ShiftRead]:
    """The shifts started on a day (today where the caller is, if not given): a courier's own,
    or every courier's of the admin's country. Customers have none."""
    if user.role == Role.CUSTOMER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
    country = COUNTRIES[user.country_code]
    zone = ZoneInfo(country.time_zone)
    first = datetime.combine(day or country.today(), time(), zone)
    query = select(Shift).where(
        Shift.country_code == user.country_code,
        Shift.started_at >= first,
        Shift.started_at < first + timedelta(days=1),
    )
    if user.role == Role.COURIER:
        query = query.where(Shift.courier_id == user.id)
    return await _reads(db, list(await db.scalars(query.order_by(Shift.started_at))))


@router.post("", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def start_shift(body: ShiftStart, courier: CourierUser, db: DbSession) -> ShiftRead:
    """The courier starts their day. Sending the same start again returns it; starting while
    another is open is refused, so the day ends before the next one starts."""
    known = await db.get(Shift, body.id)
    if known is not None:
        if known.courier_id != courier.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "shift_open")
        return (await _reads(db, [known]))[0]
    await db.scalar(select(User.id).where(User.id == courier.id).with_for_update())
    open_shift = await db.scalar(
        select(Shift.id).where(Shift.courier_id == courier.id, Shift.ended_at.is_(None))
    )
    if open_shift is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "shift_open")
    shift = Shift(
        id=body.id,
        courier_id=courier.id,
        country_code=courier.country_code,
        started_at=datetime.now(UTC),
        start_km=body.odometer_km,
    )
    db.add(shift)
    await _commit(db)
    return (await _reads(db, [shift]))[0]


@router.post("/{shift_id}/end", responses=NOT_FOUND | CONFLICT | INVALID)
async def end_shift(
    shift_id: uuid.UUID, body: ShiftEnd, courier: CourierUser, db: DbSession
) -> ShiftRead:
    """The courier ends their day, with the odometer if they note it; it can't read less than
    at the start."""
    shift = await db.get(Shift, shift_id, with_for_update=True)
    if shift is None or shift.courier_id != courier.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shift_not_found")
    if shift.ended_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "shift_closed")
    if (
        body.odometer_km is not None
        and shift.start_km is not None
        and body.odometer_km < shift.start_km
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "odometer_back")
    shift.ended_at = max(datetime.now(UTC), shift.started_at)
    shift.end_km = body.odometer_km
    await _commit(db)
    return (await _reads(db, [shift]))[0]

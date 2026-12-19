"""Courier routes as a whole: put the stops that haven't started in the best order."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.shipments import CONFLICT, NOT_FOUND, _commit, _read
from app.auth import CurrentUser, DbSession
from app.models import Role, Shipment, ShipmentStatus, User
from app.routing import Point, Stop, length, optimize
from app.schemas import ErrorRead, RouteOptimizationCreate, RouteOptimizationRead

router = APIRouter(
    prefix="/api/routes",
    tags=["routes"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)


@router.post("/optimize", responses=NOT_FOUND | CONFLICT)
async def optimize_route(
    body: RouteOptimizationCreate, user: CurrentUser, db: DbSession
) -> RouteOptimizationRead:
    """Reorder a route so it's short and keeps each stop's window. Stops already started, failed
    or delivered keep their order and come first; then the ones not started, located ones in the
    optimized order and the rest by window. A courier optimizes their own route; an admin, the
    route of a courier of their country. Customers can't."""
    if user.role == Role.CUSTOMER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
    courier_id = user.id if user.role == Role.COURIER else body.courier_id
    courier = await db.get(User, courier_id) if courier_id is not None else None
    if (
        courier is None
        or courier.role != Role.COURIER
        or courier.country_code != user.country_code
        or (user.role == Role.COURIER and body.courier_id not in (None, user.id))
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "courier_not_found")
    # Lock the courier's row, as assignments do, so a stop assigned meanwhile isn't left out.
    await db.scalar(select(User.id).where(User.id == courier.id).with_for_update())
    route = list(
        await db.scalars(
            select(Shipment)
            .where(Shipment.courier_id == courier.id)
            .order_by(Shipment.stop, Shipment.created_at)
            .with_for_update()
        )
    )
    fixed = [s for s in route if s.status != ShipmentStatus.ASSIGNED]
    pending = [s for s in route if s.status == ShipmentStatus.ASSIGNED]
    located = [s for s in pending if s.latitude is not None and s.longitude is not None]
    unlocated = sorted(
        (s for s in pending if s.latitude is None or s.longitude is None),
        key=lambda s: (s.window_start, s.window_end, s.stop or 0),
    )
    stops = [
        Stop(str(s.id), Point(s.latitude, s.longitude), s.window_start, s.window_end)
        for s in located
        if s.latitude is not None and s.longitude is not None
    ]
    start = Point(body.start.latitude, body.start.longitude) if body.start else None
    # The solver works for up to a second: off the event loop, so other requests go on.
    order = await run_in_threadpool(optimize, stops, start)
    by_id = {str(s.id): s for s in located}
    new_route = fixed + [by_id[stop.key] for stop in order] + unlocated
    for number, shipment in enumerate(new_route, start=1):
        shipment.stop = number
    await _commit(db)
    return RouteOptimizationRead(
        shipments=await _read(db, user, new_route),
        meters_before=length(stops, start),
        meters_after=length(order, start),
        unlocated=len(unlocated),
    )

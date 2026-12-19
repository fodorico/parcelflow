"""Public tracking: anyone with a tracking code sees where that shipment stands, with no account.

The code is the only key, so the answer holds nothing personal: no names, address, phone, PIN
or proof. A code that doesn't exist answers 404 like any other.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.shipments import stops_before
from app.auth import DbSession
from app.models import Shipment, ShipmentEvent
from app.schemas import ErrorRead, TrackingEventRead, TrackingRead

router = APIRouter(prefix="/api/track", tags=["tracking"])

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorRead}}


@router.get("/{tracking_code}", responses=NOT_FOUND)
async def track(tracking_code: str, db: DbSession) -> TrackingRead:
    """Where a shipment stands, by its tracking code (letters in any case)."""
    code = tracking_code.strip().upper()
    shipment = await db.scalar(select(Shipment).where(Shipment.tracking_code == code))
    if shipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "tracking_not_found")
    events = await db.scalars(
        select(ShipmentEvent)
        .where(ShipmentEvent.shipment_id == shipment.id)
        .order_by(ShipmentEvent.position)
    )
    ahead = (await stops_before(db, [shipment])).get(shipment.id)
    return TrackingRead(
        tracking_code=shipment.tracking_code,
        status=shipment.status,
        kind=shipment.kind,
        district=shipment.district,
        city=shipment.city,
        window_start=shipment.window_start,
        window_end=shipment.window_end,
        packages=shipment.packages,
        stops_before=ahead,
        history=[TrackingEventRead(status=e.status, at=e.at, reason=e.reason) for e in events],
    )

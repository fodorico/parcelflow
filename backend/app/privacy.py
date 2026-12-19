"""Erasing recipients' personal details some days after a delivery.

What goes: the recipient's name, address, phone and instructions, where the address was on the
map, the PIN, the rating comment, who received it, where the courier was, the photo and the
signature, and the shipment's messages. What stays: the tracking code, the district and city,
the packages, the dates and statuses and the money, so the history and the numbers still add up.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.countries import CountryCode
from app.models import Shipment, ShipmentEvent, ShipmentMessage, ShipmentStatus
from app.proofs import ProofKind, ProofStorage, proof_key

ERASED = "—"


def _erasable(country: CountryCode, days: int) -> Select[Shipment]:
    """Delivered shipments of [country] not erased yet whose delivery is older than [days]."""
    delivered_at = (
        select(func.max(ShipmentEvent.at))
        .where(
            ShipmentEvent.shipment_id == Shipment.id,
            ShipmentEvent.status == ShipmentStatus.DELIVERED,
        )
        .scalar_subquery()
    )
    return (
        select(Shipment)
        .where(
            Shipment.country_code == country,
            Shipment.status == ShipmentStatus.DELIVERED,
            Shipment.personal_data_erased_at.is_(None),
            delivered_at < datetime.now(UTC) - timedelta(days=days),
        )
        .order_by(Shipment.id)
    )


async def count_erasable(db: AsyncSession, country: CountryCode, days: int) -> int:
    query = _erasable(country, days)
    return await db.scalar(select(func.count()).select_from(query.subquery())) or 0


async def erase(db: AsyncSession, files: ProofStorage, country: CountryCode, days: int) -> int:
    """Erases what [_erasable] finds and commits; then deletes the proof files. Returns how many."""
    shipments: list[Shipment] = list(await db.scalars(_erasable(country, days).with_for_update()))
    now = datetime.now(UTC)
    doomed: list[str] = []
    for shipment in shipments:
        shipment.recipient = ERASED
        shipment.address = ERASED
        shipment.phone = None
        shipment.notes = None
        shipment.latitude = None
        shipment.longitude = None
        shipment.delivery_pin = None
        shipment.rating_comment = None
        shipment.personal_data_erased_at = now
        for event in await db.scalars(
            select(ShipmentEvent).where(ShipmentEvent.shipment_id == shipment.id)
        ):
            kinds: list[ProofKind] = []
            if event.photo_type:
                kinds.append("photo")
            if event.signature_type:
                kinds.append("signature")
            doomed += [proof_key(event.id, kind) for kind in kinds]
            event.received_by = None
            event.latitude = None
            event.longitude = None
            event.accuracy_m = None
            event.photo_type = None
            event.signature_type = None
        await db.execute(delete(ShipmentMessage).where(ShipmentMessage.shipment_id == shipment.id))
    await db.commit()
    for key in doomed:
        await files.delete(key)
    return len(shipments)

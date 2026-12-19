"""Zones: districts grouped under the courier who usually covers them, so the admin puts the day's
shipments on routes in one go. Each admin sees and changes the zones of their own country."""

import unicodedata
from typing import Any

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, select, true

from app.api.shipments import _commit, _read, put_on_route
from app.auth import AdminUser, DbSession
from app.countries import COUNTRIES
from app.models import Role, Shipment, ShipmentKind, ShipmentStatus, User, Zone, ZoneDistrict
from app.schemas import ErrorRead, ZoneAssignmentRead, ZoneCreate, ZoneRead

router = APIRouter(
    prefix="/api/zones",
    tags=["zones"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)

NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorRead}}
CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": ErrorRead}}


def district_key(name: str) -> str:
    """A district without case, accents or extra spaces: "Nuñez", "NUÑEZ" and "nunez " match."""
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


async def _courier(db: DbSession, admin: User, courier_id: int | None) -> User | None:
    if courier_id is None:
        return None
    courier = await db.get(User, courier_id)
    if (
        courier is None
        or courier.role != Role.COURIER
        or not courier.is_active
        or courier.country_code != admin.country_code
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "courier_not_found")
    return courier


async def _zone(db: DbSession, admin: User, zone_id: int) -> Zone:
    zone = await db.get(Zone, zone_id, with_for_update=True)
    if zone is None or zone.country_code != admin.country_code:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "zone_not_found")
    return zone


async def _reads(db: DbSession, zones: list[Zone]) -> list[ZoneRead]:
    ids = [z.id for z in zones]
    districts: dict[int, list[str]] = {id_: [] for id_ in ids}
    if ids:
        query = (
            select(ZoneDistrict).where(ZoneDistrict.zone_id.in_(ids)).order_by(ZoneDistrict.name)
        )
        for d in await db.scalars(query):
            districts[d.zone_id].append(d.name)
    couriers = {z.courier_id for z in zones if z.courier_id is not None}
    names: dict[int, str] = {}
    if couriers:
        for user in await db.scalars(select(User).where(User.id.in_(couriers))):
            names[user.id] = user.full_name
    return [
        ZoneRead(
            id=z.id,
            name=z.name,
            districts=districts[z.id],
            courier_id=z.courier_id,
            courier_name=names.get(z.courier_id) if z.courier_id is not None else None,
        )
        for z in zones
    ]


async def _save(db: DbSession, admin: User, zone: Zone | None, body: ZoneCreate) -> Zone:
    """Writes a new zone ([zone] None) or an existing one: its name, courier and districts,
    refusing a name or a district another zone of the country already has."""
    courier = await _courier(db, admin, body.courier_id)
    other = Zone.id != zone.id if zone is not None else true()
    taken_name = await db.scalar(
        select(Zone.id).where(
            Zone.country_code == admin.country_code, Zone.name == body.name, other
        )
    )
    if taken_name is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "zone_name_taken")
    wanted: dict[str, str] = {}
    for name in body.districts:
        wanted.setdefault(district_key(name), name)
    taken = await db.scalar(
        select(ZoneDistrict.id).where(
            ZoneDistrict.country_code == admin.country_code,
            ZoneDistrict.key.in_(wanted),
            ZoneDistrict.zone_id != zone.id if zone is not None else true(),
        )
    )
    if taken is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "district_taken")
    if zone is None:
        zone = Zone(country_code=admin.country_code, name=body.name)
        db.add(zone)
    zone.name = body.name
    zone.courier_id = courier.id if courier else None
    await db.flush()
    await db.execute(delete(ZoneDistrict).where(ZoneDistrict.zone_id == zone.id))
    for key, name in wanted.items():
        db.add(ZoneDistrict(zone_id=zone.id, country_code=admin.country_code, key=key, name=name))
    return zone


@router.get("")
async def list_zones(admin: AdminUser, db: DbSession) -> list[ZoneRead]:
    """The zones of the admin's country, by name."""
    zones = await db.scalars(
        select(Zone).where(Zone.country_code == admin.country_code).order_by(Zone.name)
    )
    return await _reads(db, list(zones))


@router.post("", status_code=status.HTTP_201_CREATED, responses=NOT_FOUND | CONFLICT)
async def create_zone(body: ZoneCreate, admin: AdminUser, db: DbSession) -> ZoneRead:
    """A new zone. Its districts can't be in another zone of the country."""
    zone = await _save(db, admin, None, body)
    await _commit(db)
    return (await _reads(db, [zone]))[0]


@router.put("/{zone_id}", responses=NOT_FOUND | CONFLICT)
async def update_zone(zone_id: int, body: ZoneCreate, admin: AdminUser, db: DbSession) -> ZoneRead:
    """Replaces the zone's name, districts and courier."""
    zone = await _zone(db, admin, zone_id)
    await _save(db, admin, zone, body)
    await _commit(db)
    return (await _reads(db, [zone]))[0]


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_zone(zone_id: int, admin: AdminUser, db: DbSession) -> Response:
    """Removes the zone; the shipments already on routes stay where they are."""
    zone = await _zone(db, admin, zone_id)
    await db.delete(zone)
    await _commit(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/assign")
async def assign_by_zone(admin: AdminUser, db: DbSession) -> ZoneAssignmentRead:
    """Puts on a route every shipment of the admin's country that is waiting for one and due
    today or earlier: deliveries in the warehouse and pickups just ordered. Each goes last on the
    route of its district's courier, oldest first, while its packages fit. The rest stay waiting."""
    country = COUNTRIES[admin.country_code]
    districts = {
        key: courier_id
        for key, courier_id in await db.execute(
            select(ZoneDistrict.key, Zone.courier_id)
            .join(Zone, Zone.id == ZoneDistrict.zone_id)
            .where(ZoneDistrict.country_code == admin.country_code)
        )
    }
    waiting = list(
        await db.scalars(
            select(Shipment)
            .where(
                Shipment.country_code == admin.country_code,
                Shipment.courier_id.is_(None),
                Shipment.delivery_date <= country.today(),
                (
                    (Shipment.kind == ShipmentKind.DELIVERY)
                    & (Shipment.status == ShipmentStatus.IN_WAREHOUSE)
                )
                | (
                    (Shipment.kind == ShipmentKind.PICKUP)
                    & (Shipment.status == ShipmentStatus.CREATED)
                ),
            )
            .order_by(Shipment.created_at, Shipment.id)
            .with_for_update()
        )
    )
    couriers: dict[int, User | None] = {}
    assigned: list[Shipment] = []
    unmatched = full = 0
    for shipment in waiting:
        courier_id = districts.get(district_key(shipment.district))
        if courier_id is not None and courier_id not in couriers:
            couriers[courier_id] = await db.get(User, courier_id)
        courier = couriers.get(courier_id) if courier_id is not None else None
        if courier is None or not courier.is_active or courier.role != Role.COURIER:
            unmatched += 1
            continue
        try:
            await put_on_route(db, shipment, courier, admin)
        except HTTPException as refused:
            if refused.detail != "courier_full":
                raise
            full += 1
            continue
        assigned.append(shipment)
    await _commit(db)
    return ZoneAssignmentRead(
        assigned=await _read(db, admin, assigned), unmatched=unmatched, full=full
    )

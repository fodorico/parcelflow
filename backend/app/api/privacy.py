"""How long a country keeps recipients' details after a delivery, and erasing them (admins)."""

from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.auth import AdminUser, DbSession
from app.models import PrivacySettings
from app.privacy import count_erasable, erase
from app.proofs import ProofFiles
from app.schemas import ErasureRead, ErrorRead, PrivacyRead, PrivacyUpdate

router = APIRouter(
    prefix="/api/privacy",
    tags=["privacy"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)

CONFLICT: dict[int | str, dict[str, Any]] = {409: {"model": ErrorRead}}


@router.get("")
async def read_privacy(admin: AdminUser, db: DbSession) -> PrivacyRead:
    """The admin's country: days its recipients' details are kept after delivery, and how many
    delivered shipments are past that now."""
    settings = await db.get(PrivacySettings, admin.country_code)
    days = settings.retention_days if settings else None
    waiting = await count_erasable(db, admin.country_code, days) if days else 0
    return PrivacyRead(retention_days=days, erasable_now=waiting)


@router.put("")
async def update_privacy(body: PrivacyUpdate, admin: AdminUser, db: DbSession) -> PrivacyRead:
    """Sets how many days (1 to 3650) the details are kept after delivery; null keeps them."""
    settings = await db.get(PrivacySettings, admin.country_code, with_for_update=True)
    if settings is None:
        settings = PrivacySettings(country_code=admin.country_code)
        db.add(settings)
    settings.retention_days = body.retention_days
    await db.commit()
    return await read_privacy(admin, db)


@router.post("/erase", responses=CONFLICT)
async def erase_now(admin: AdminUser, db: DbSession, files: ProofFiles) -> ErasureRead:
    """Erases now the details of every delivered shipment of the country past its days. The same
    runs on a schedule with `python -m app.erase_personal_data`."""
    settings = await db.get(PrivacySettings, admin.country_code)
    if settings is None or settings.retention_days is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "no_retention")
    return ErasureRead(erased=await erase(db, files, admin.country_code, settings.retention_days))

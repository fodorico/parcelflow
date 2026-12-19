from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import AdminUser, DbSession
from app.models import Role, User
from app.schemas import CourierCostsUpdate, ErrorRead, UserCreate, UserRead
from app.security import hash_password

router = APIRouter(
    prefix="/api/users",
    tags=["users"],
    responses={401: {"model": ErrorRead}, 403: {"model": ErrorRead}},
)


@router.get("")
async def list_users(_: AdminUser, db: DbSession, role: Role | None = None) -> list[UserRead]:
    """All accounts, newest first (admins only)."""
    query = select(User).order_by(User.created_at.desc(), User.id.desc())
    if role:
        query = query.where(User.role == role)
    return [UserRead.model_validate(user) for user in await db.scalars(query)]


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: {"model": ErrorRead}})
async def create_user(body: UserCreate, _: AdminUser, db: DbSession) -> UserRead:
    """Create an account with any role, e.g. a courier (admins only)."""
    user = User(
        email=body.email,
        full_name=body.full_name,
        password_hash=await hash_password(body.password),
        role=body.role,
        country_code=body.country_code,
        language=body.language,
        vehicle=body.vehicle,
        plate=body.plate,
        capacity=body.capacity,
        cost_per_hour_minor=body.cost_per_hour_minor,
        cost_per_km_minor=body.cost_per_km_minor,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "email_taken") from None
    return UserRead.model_validate(user)


@router.put("/{user_id}/costs", responses={404: {"model": ErrorRead}})
async def set_courier_costs(
    user_id: int, body: CourierCostsUpdate, admin: AdminUser, db: DbSession
) -> UserRead:
    """What an hour of a courier's work and a kilometer driven cost, to work out the cost of each
    delivery of their shifts (admins of the courier's country only)."""
    courier = await db.get(User, user_id, with_for_update=True)
    if (
        courier is None
        or courier.role != Role.COURIER
        or courier.country_code != admin.country_code
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "courier_not_found")
    courier.cost_per_hour_minor = body.cost_per_hour_minor
    courier.cost_per_km_minor = body.cost_per_km_minor
    await db.commit()
    return UserRead.model_validate(courier)

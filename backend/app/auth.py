"""Sessions and the dependencies that protect endpoints."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.models import Role, User, UserSession
from app.security import hash_token, new_session_token

DbSession = Annotated[AsyncSession, Depends(get_session)]


def get_settings_from_app(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


AppSettings = Annotated[Settings, Depends(get_settings_from_app)]


async def create_session(db: AsyncSession, settings: Settings, user: User) -> tuple[str, datetime]:
    """Store a new session for `user`; returns its token and when it expires. Only the token's
    SHA-256 is stored."""
    token = new_session_token()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.session_ttl_hours)
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), expires_at=expires_at))
    await db.commit()
    return token, expires_at


async def start_session(
    db: AsyncSession, response: Response, settings: Settings, user: User
) -> None:
    """Start a browser session: the token goes in an httpOnly cookie."""
    token, _ = await create_session(db, settings, user)
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        # Not sent on cross-site POSTs, which together with JSON-only endpoints blocks CSRF.
        samesite="lax",
        path="/",
    )


# Native clients (the Reparto Android app) send the same session token in an
# `Authorization: Bearer` header instead of a cookie. Browsers never add that header on their
# own, so it needs no CSRF protection. auto_error=False: a missing header falls back to the cookie.
_bearer = HTTPBearer(auto_error=False, description="Session token from /api/auth/token")
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def session_token(
    request: Request, settings: Settings, bearer: HTTPAuthorizationCredentials | None
) -> str | None:
    """The request's session token: the Bearer header first, then the cookie."""
    if bearer is not None:
        return bearer.credentials
    return request.cookies.get(settings.session_cookie_name)


async def end_session(
    db: AsyncSession,
    request: Request,
    response: Response,
    settings: Settings,
    bearer: HTTPAuthorizationCredentials | None,
) -> None:
    token = session_token(request, settings, bearer)
    if token:
        await db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(
        settings.session_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def get_current_user(
    request: Request, db: DbSession, settings: AppSettings, bearer: BearerCredentials
) -> User:
    token = session_token(request, settings, bearer)
    if token:
        user = await db.scalar(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == hash_token(token),
                UserSession.expires_at > datetime.now(UTC),
                User.is_active,
            )
        )
        if user:
            return user
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated")


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], Awaitable[User]]:
    """Dependency that lets through only logged-in users with one of `roles`."""

    async def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
CourierUser = Annotated[User, Depends(require_roles(Role.COURIER))]
CustomerUser = Annotated[User, Depends(require_roles(Role.CUSTOMER))]

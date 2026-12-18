"""Native clients log in for a session token and send it as `Authorization: Bearer`."""

from collections.abc import Awaitable, Callable

from httpx import AsyncClient

from app.models import Role, User
from tests.conftest import PASSWORD

CreateUser = Callable[..., Awaitable[User]]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_token_logs_in_without_a_cookie(client: AsyncClient, create_user: CreateUser) -> None:
    await create_user("rider@example.com", Role.COURIER)

    response = await client.post(
        "/api/auth/token", json={"email": "rider@example.com", "password": PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "courier"
    assert "set-cookie" not in response.headers
    assert (await client.get("/api/auth/me")).status_code == 401
    me = await client.get("/api/auth/me", headers=bearer(body["access_token"]))
    assert me.json()["email"] == "rider@example.com"


async def test_token_gives_the_same_answer_for_any_failure(
    client: AsyncClient, create_user: CreateUser
) -> None:
    await create_user("rider@example.com", Role.COURIER)
    for email, password in [
        ("rider@example.com", "wrong password"),
        ("nobody@example.com", PASSWORD),
    ]:
        response = await client.post("/api/auth/token", json={"email": email, "password": password})
        assert response.status_code == 401
        assert response.json() == {"detail": "invalid_credentials"}


async def test_logout_revokes_a_bearer_token(client: AsyncClient, create_user: CreateUser) -> None:
    await create_user("rider@example.com", Role.COURIER)
    token = (
        await client.post(
            "/api/auth/token", json={"email": "rider@example.com", "password": PASSWORD}
        )
    ).json()["access_token"]

    assert (await client.post("/api/auth/logout", headers=bearer(token))).status_code == 204

    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401


async def test_an_unknown_bearer_token_is_rejected(client: AsyncClient) -> None:
    response = await client.get("/api/auth/me", headers=bearer("not-a-session"))

    assert response.status_code == 401
    assert response.json() == {"detail": "not_authenticated"}


async def test_bearer_tokens_keep_the_role_checks(
    client: AsyncClient, create_user: CreateUser
) -> None:
    await create_user("rider@example.com", Role.COURIER)
    token = (
        await client.post(
            "/api/auth/token", json={"email": "rider@example.com", "password": PASSWORD}
        )
    ).json()["access_token"]

    assert (await client.get("/api/users", headers=bearer(token))).status_code == 403


async def test_demo_token_is_off_by_default(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/demo-token", json={"role": "courier", "country_code": "AR"}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "demo_disabled"}


async def test_demo_token_logs_in_as_the_demo_account(demo_client: AsyncClient) -> None:
    response = await demo_client.post(
        "/api/auth/demo-token", json={"role": "courier", "country_code": "AR"}
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["user"]["role"], body["user"]["country_code"]) == ("courier", "AR")
    me = await demo_client.get("/api/auth/me", headers=bearer(body["access_token"]))
    assert me.json()["id"] == body["user"]["id"]

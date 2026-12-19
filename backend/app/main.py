import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.api import (
    auth,
    health,
    messages,
    privacy,
    routes,
    shifts,
    shipments,
    tracking,
    users,
    webhooks,
    zones,
)
from app.config import Settings, get_settings
from app.db import create_engine, create_session_factory
from app.demo import seed_demo_accounts
from app.proofs import LocalProofStorage
from app.webhooks import HttpWebhookSender, WebhookDispatcher


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            engine = create_engine(settings.database_url)
            stack.push_async_callback(engine.dispose)
            app.state.settings = settings
            app.state.proofs = LocalProofStorage(Path(settings.proof_dir))
            app.state.session_factory = create_session_factory(engine)
            app.state.webhooks = WebhookDispatcher(app.state.session_factory, HttpWebhookSender())
            stack.push_async_callback(app.state.webhooks.drain)
            if settings.demo_mode:
                await seed_demo_accounts(app.state.session_factory)
            yield

    app = FastAPI(
        title="ParcelFlow API",
        version="0.1.0",
        lifespan=lifespan,
        # Operation IDs become the generated frontend function names (e.g. getHealth).
        generate_unique_id_function=_operation_id,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(shipments.router)
    app.include_router(messages.router)
    app.include_router(routes.router)
    app.include_router(tracking.router)
    app.include_router(zones.router)
    app.include_router(shifts.router)
    app.include_router(privacy.router)
    app.include_router(webhooks.router)
    return app


logging.basicConfig(level=logging.INFO)
app = create_app()

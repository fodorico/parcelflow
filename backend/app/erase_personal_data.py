"""Erases recipients' details past each country's retention days.

The server does it by itself every ERASE_EVERY_MINUTES (6 hours unless set; 0 turns it off). To
run it once by hand, or from cron with the server's own loop turned off:

uv run python -m app.erase_personal_data
"""

import asyncio
import logging
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db import create_engine, create_session_factory
from app.models import PrivacySettings
from app.privacy import erase
from app.proofs import LocalProofStorage, ProofStorage

logger = logging.getLogger(__name__)


async def erase_all(
    sessions: async_sessionmaker[AsyncSession], files: ProofStorage
) -> dict[str, int]:
    """Erases what each country with a retention set keeps too long; how many, by country."""
    async with sessions() as db:
        countries = list(
            await db.scalars(
                select(PrivacySettings).where(PrivacySettings.retention_days.is_not(None))
            )
        )
    erased: dict[str, int] = {}
    for country in countries:
        assert country.retention_days is not None
        async with sessions() as db:
            erased[country.country_code] = await erase(
                db, files, country.country_code, country.retention_days
            )
    return erased


class Eraser:
    """The server's own loop: erases on start and then every [every]."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], files: ProofStorage, every: timedelta
    ) -> None:
        self.sessions = sessions
        self.files = files
        self.every = every
        self.runs = 0
        self.ran = asyncio.Event()

    async def run_forever(self) -> None:
        while True:
            try:
                erased = await erase_all(self.sessions, self.files)
                if any(erased.values()):
                    logger.info("Erased personal data: %s", erased)
            except Exception:
                # A failed run (e.g. the database restarting) is tried again next time.
                logger.exception("Erasing personal data failed")
            self.runs += 1
            self.ran.set()
            await asyncio.sleep(self.every.total_seconds())


async def main() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    try:
        erased = await erase_all(
            create_session_factory(engine), LocalProofStorage(Path(settings.proof_dir))
        )
        for country, count in erased.items():
            print(f"{country}: {count} shipments erased")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

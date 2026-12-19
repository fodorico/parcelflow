"""Erases recipients' details past each country's retention days. Run it daily, e.g. from cron:

uv run python -m app.erase_personal_data
"""

import asyncio
from pathlib import Path

from sqlalchemy import select

from app.config import get_settings
from app.db import create_engine, create_session_factory
from app.models import PrivacySettings
from app.privacy import erase
from app.proofs import LocalProofStorage


async def main() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    sessions = create_session_factory(engine)
    files = LocalProofStorage(Path(settings.proof_dir))
    try:
        async with sessions() as db:
            countries = list(
                await db.scalars(
                    select(PrivacySettings).where(PrivacySettings.retention_days.is_not(None))
                )
            )
        for country in countries:
            assert country.retention_days is not None
            async with sessions() as db:
                erased = await erase(db, files, country.country_code, country.retention_days)
            print(f"{country.country_code}: {erased} shipments erased")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

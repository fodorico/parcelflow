"""Countries ParcelFlow operates in. A shipment never leaves its country, and each country prices
everything in its own currency."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo


class CountryCode(StrEnum):
    """ISO 3166-1 alpha-2 codes of the operating countries."""

    AR = "AR"
    US = "US"
    ES = "ES"


class CurrencyCode(StrEnum):
    """ISO 4217 codes."""

    ARS = "ARS"
    USD = "USD"
    EUR = "EUR"


class Language(StrEnum):
    """UI languages (BCP 47 tags)."""

    EN = "en"
    ES_419 = "es-419"


@dataclass(frozen=True)
class Country:
    code: CountryCode
    currency: CurrencyCode
    default_language: Language
    # Where "today" is counted for delivery dates. The US spans several zones; its operations
    # start on the East Coast.
    time_zone: str

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.time_zone)).date()


COUNTRIES: dict[CountryCode, Country] = {
    CountryCode.AR: Country(
        CountryCode.AR, CurrencyCode.ARS, Language.ES_419, "America/Argentina/Buenos_Aires"
    ),
    CountryCode.US: Country(CountryCode.US, CurrencyCode.USD, Language.EN, "America/New_York"),
    CountryCode.ES: Country(CountryCode.ES, CurrencyCode.EUR, Language.ES_419, "Europe/Madrid"),
}

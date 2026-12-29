"""An explicit, fictional exchange schedule independent of the incoming data."""

from datetime import UTC, date, datetime, time, timedelta
from functools import cache
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
PHOENIX = ZoneInfo("America/Phoenix")
SESSION = date(2025, 6, 30)
AS_OF = datetime(2025, 6, 30, 20, 15, tzinfo=UTC)
SYMBOLS = (
    "ACME",
    "NOVA",
    "KEST",
    "VECT",
    "LUMA",
    "BRIX",
    "ORBI",
    "MIST",
    "FENN",
    "RUNE",
    "HALT",
    "SPLT",
)
CLOSURES = frozenset(
    date.fromisoformat(day)
    for day in (
        "2024-07-04",
        "2024-09-02",
        "2024-11-28",
        "2024-12-25",
        "2025-01-01",
        "2025-01-09",
        "2025-01-20",
        "2025-02-17",
        "2025-04-18",
        "2025-05-26",
        "2025-06-19",
    )
)
SHORT_DAYS = {date(2024, 7, 3), date(2024, 11, 29), date(2024, 12, 24)}


@cache
def closing_time(day: date) -> datetime:
    if day.weekday() >= 5 or day in CLOSURES:
        raise ValueError("closed session")
    hour = 13 if day in SHORT_DAYS else 16
    return datetime.combine(day, time(hour), EASTERN).astimezone(UTC)


def schedule(end: date, count: int = 252) -> tuple[datetime, ...]:
    closes = [closing_time(end)]
    day = end
    while len(closes) < count:
        day -= timedelta(days=1)
        if day.weekday() < 5 and day not in CLOSURES:
            closes.append(closing_time(day))
    return tuple(reversed(closes))


EXPECTED = schedule(SESSION)
EXPECTED_CLOSES = frozenset(EXPECTED)

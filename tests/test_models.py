import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from scanner_demo.models import Bar, ordered_history
from scanner_demo.replay import closing_time


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("open", Decimal("NaN")),
        ("close", Decimal("sNaN")),
        ("high", Decimal("Infinity")),
        ("close", 11.0),
        ("open", Decimal("-1")),
        ("low", Decimal(0)),
        ("open", Decimal("11.0000001")),
        ("high", Decimal("9")),
        ("close", Decimal("13")),
        ("open", Decimal("9")),
        ("volume", True),
        ("volume", -1),
        ("volume", 1.5),
        ("halted", "yes"),
        ("symbol", "bad"),
        ("timestamp", datetime(2025, 6, 30, 20)),
        ("timestamp", datetime(2025, 6, 30, 21, tzinfo=UTC)),
    ],
)
def test_invalid_bar(history, key, value):
    with pytest.raises(ValueError):
        replace(history[-1], **{key: value})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("open", "NaN"),
        ("low", 1.25),
        ("close", "1e1"),
        ("volume", "100"),
        ("timestamp", "2025-02-30T20:00:00Z"),
        ("timestamp", "2025-06-30"),
        ("timestamp", "2025-06-30T16:00:00-04:00"),
        ("extra", False),
    ],
)
def test_strict_wire_format(universe, key, value):
    row = json.loads(universe.splitlines()[0])
    with pytest.raises(ValueError):
        Bar.from_row({**row, key: value})


def test_duplicate_bar(history):
    with pytest.raises(ValueError, match="duplicate"):
        ordered_history([history[0], history[0]])


def test_mixed_symbols(history):
    with pytest.raises(ValueError, match="one symbol"):
        ordered_history([history[0], replace(history[1], symbol="NOVA")])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("adr_pct", Decimal("NaN")),
        ("range_pct", Decimal(101)),
        ("low", Decimal(-1)),
        ("rvol", Decimal(-1)),
        ("sma20", 8.5),
        ("volume", False),
    ],
)
def test_signal_validation(scan, key, value):
    with pytest.raises(ValueError):
        replace(scan.candidates[0], **{key: value})


@pytest.mark.parametrize("day", [date(2025, 6, 19), date(2025, 6, 29)])
def test_closed_days(day):
    with pytest.raises(ValueError, match="closed"):
        closing_time(day)


def test_short_day_and_daylight_saving():
    assert closing_time(date(2024, 12, 24)).hour == 18
    assert closing_time(date(2025, 1, 2)).hour == 21
    assert closing_time(date(2025, 6, 30)).hour == 20

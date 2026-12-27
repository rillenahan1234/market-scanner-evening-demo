from decimal import Decimal
from pathlib import Path

import pytest

from scanner_demo.models import Bar
from scanner_demo.replay import EXPECTED
from scanner_demo.screener import screen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/synthetic_universe.jsonl"


@pytest.fixture(scope="session")
def universe():
    return DATA.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def scan():
    with DATA.open(encoding="utf-8") as feed:
        return screen(feed)


@pytest.fixture(scope="session")
def history():
    return tuple(
        Bar("ACME", stamp, Decimal("11"), Decimal("12"), Decimal("10"), Decimal("11"), 100)
        for stamp in EXPECTED
    )

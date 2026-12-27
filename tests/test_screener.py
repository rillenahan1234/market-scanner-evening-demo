import json
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

import pytest

from scanner_demo.replay import AS_OF, EXPECTED, closing_time
from scanner_demo.screener import Rules, read_feeds, screen, validate_feed


def test_dispositions(scan):
    assert [s.symbol for s in scan.candidates] == ["ACME", "NOVA", "KEST", "VECT", "LUMA"]
    assert scan.candidates[0].gap_pct > 7
    assert scan.complete == 8
    assert (scan.advances, scan.declines) == (3, 5)
    assert scan.rejected == {
        "BRIX": ("RVOL below minimum",),
        "MIST": ("volume below minimum",),
        "ORBI": ("RVOL below minimum",),
    }
    assert scan.quarantined == {
        "FENN": ("invalid volume",),
        "HALT": ("halted session",),
        "RUNE": ("stale feed, last close 2025-06-27",),
        "SPLT": ("possible unadjusted split or extreme gap",),
    }


def test_order_invariance(scan, universe):
    assert screen(StringIO("\n".join(reversed(universe.splitlines())))) == scan


def test_exact_tie_uses_symbol(universe):
    rows = [json.loads(line) for line in universe.splitlines()]
    for row in rows:
        if row["symbol"] in {"VECT", "KEST"}:
            row["volume"] = 200000
    result = screen(StringIO("\n".join(map(json.dumps, reversed(rows)))))
    assert [s.symbol for s in result.candidates[-2:]] == ["KEST", "VECT"]
    assert result.candidates[-1].rvol == result.candidates[-2].rvol == 1


def test_multiple_rejection_reasons(scan):
    s = scan.candidates[0]
    assert Rules(s.volume, s.rvol).failures(s) == ()
    assert len(Rules(s.volume + 1, Decimal(10)).failures(s)) == 2


def test_duplicate_closes_quarantine_whole_feed(universe):
    # Supply a repaired feed so that a single new quarantine still meets coverage.
    fixed = universe.replace('"volume":-1', '"volume":1200000')
    result = screen(StringIO(fixed + fixed.splitlines()[0]))
    assert result.quarantined["ACME"] == ("duplicate session",)
    assert "FENN" not in result.quarantined


def test_bad_historical_bar_blocks_reuse_of_good_rows(universe):
    row = json.loads(universe.splitlines()[0])
    row["volume"] = -10
    _, issues = read_feeds(StringIO(universe + json.dumps(row)))
    assert issues["ACME"] == {"invalid volume"}


@pytest.mark.parametrize("data", ["{", "[]", '{"symbol":"XXX"}', '{"a":1,"a":2}'])
def test_unattributed_input_is_fatal(data):
    with pytest.raises(ValueError, match="line 1"):
        screen(StringIO(data))


def test_future_close(history):
    later = replace(history[-1], timestamp=closing_time(date(2025, 7, 1)))
    with pytest.raises(ValueError, match="future"):
        validate_feed([*history[:-1], later])


def test_missing_or_misdated_internal_session(history):
    with pytest.raises(ValueError, match="unexpected session"):
        validate_feed([history[0], *history[2:]])
    earlier = replace(history[0], timestamp=closing_time(date(2024, 6, 26)))
    with pytest.raises(ValueError, match="unexpected session"):
        validate_feed([earlier, *history[1:]])


def test_clock_guard(universe):
    with pytest.raises(ValueError, match="has not closed"):
        screen(StringIO(universe), as_of=EXPECTED[-1] - timedelta(seconds=1))
    with pytest.raises(ValueError, match="outside"):
        screen(StringIO(universe), as_of=AS_OF + timedelta(days=1))


def test_adjacent_day_batch_fails(universe):
    stale = [line for line in universe.splitlines() if "2025-06-30" not in line]
    with pytest.raises(ValueError, match="2025-06-30: 0/12"):
        screen(StringIO("\n".join(stale)))

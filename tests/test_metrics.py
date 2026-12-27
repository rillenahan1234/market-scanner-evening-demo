from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, localcontext

import pytest

from scanner_demo.metrics import atr14, calculate


def test_constant_history(history):
    s = calculate(history)
    assert s.atr14 == 2
    assert s.sma20 == s.sma50 == s.close == 11
    assert s.adr_pct == 20
    assert s.range_pct == 50
    assert s.rvol == 1
    assert s.gap_pct == s.vwap_distance_pct == 0
    assert s.alignment == "mixed"


def test_wilder_gap_and_smoothing(history):
    # The gap makes true range 16 (27 minus previous close 11), then range returns to 2.
    up = tuple(
        replace(b, low=Decimal(25), high=Decimal(27), open=Decimal(26), close=Decimal(26))
        for b in history[14:16]
    )
    assert atr14(history[:14] + up[:1]) == 3
    assert atr14(history[:14] + up) == Decimal("2.928571428571428571428571428571429")


def test_rvol_excludes_latest_and_old_volume(history):
    bars = list(history)
    bars[-22] = replace(bars[-22], volume=900000)
    bars[-1] = replace(bars[-1], volume=225)
    assert calculate(tuple(bars)).rvol == Decimal("2.25")


def test_weighted_typical_price_and_window(history):
    last = replace(
        history[-1],
        open=Decimal(13),
        high=Decimal(15),
        low=Decimal(12),
        close=Decimal(15),
        volume=1900,
    )
    # Typical prices 11 and 14 have the same aggregate weight. VWAP is 12.5.
    s = calculate(history[:-1] + (last,))
    assert s.vwap_distance_pct == 20
    assert s.sma20 == Decimal("11.2")
    assert s.sma50 == Decimal("11.08")
    assert s.range_pct == 100
    assert s.adr_pct == Decimal("20.25")
    assert s.alignment == "up"


def test_old_low_affects_only_annual_position(history):
    old = replace(history[0], low=Decimal("8"))
    s = calculate((old,) + history[1:])
    assert s.range_pct == 75
    assert s.adr_pct == 20
    assert s.vwap_distance_pct == 0


def test_independent_of_decimal_context(history):
    bars = history[:-1] + (replace(history[-1], close=Decimal("10.123456")),)
    expected = calculate(bars)
    with localcontext() as context:
        context.prec = 3
        context.rounding = ROUND_DOWN
        assert calculate(bars) == expected
        assert context.prec == 3
    assert expected.sma20 == Decimal("10.9561728")
    assert expected.alignment == "down"


def test_zero_range(history):
    flat = tuple(replace(b, high=b.close, low=b.close) for b in history)
    with pytest.raises(ValueError, match="undefined"):
        calculate(flat)


def test_zero_volume_baseline(history):
    with pytest.raises(ValueError, match="undefined"):
        calculate(tuple(replace(b, volume=0) for b in history[:-1]) + history[-1:])


def test_short_history(history):
    with pytest.raises(ValueError, match="252"):
        calculate(history[1:])
    with pytest.raises(ValueError, match="14"):
        atr14(history[:13])


def test_out_of_order_history(history):
    with pytest.raises(ValueError, match="strict"):
        calculate(history[::-1])

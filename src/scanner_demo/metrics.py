"""Daily metrics. All rolling windows end at the last close unless noted."""

from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from itertools import pairwise

from .models import Bar, Signal

MATH = Context(prec=34, rounding=ROUND_HALF_EVEN)


def atr14(bars: tuple[Bar, ...]) -> Decimal:
    """Wilder smoothing, seeded with the first fourteen true ranges."""
    if len(bars) < 14:
        raise ValueError("need 14 sessions")
    with localcontext(MATH):
        ranges = [bars[0].high - bars[0].low]
        for previous, bar in pairwise(bars):
            ranges.append(max(bar.high, previous.close) - min(bar.low, previous.close))
        atr = sum(ranges[:14]) / 14
        for value in ranges[14:]:
            atr = (13 * atr + value) / 14
        return atr


def calculate(bars: tuple[Bar, ...]) -> Signal:
    """Compute a signal for one validated, chronological feed."""
    if any(a.symbol != b.symbol or a.timestamp >= b.timestamp for a, b in pairwise(bars)):
        raise ValueError("expected one symbol in strict session order")
    if len(bars) < 252:
        raise ValueError("need 252 sessions")
    bars = bars[-252:]
    latest = bars[-1]
    recent = bars[-20:]
    low = min(b.low for b in bars)
    high = max(b.high for b in bars)
    baseline = sum(b.volume for b in bars[-21:-1])
    if high == low or not baseline or not latest.volume:
        raise ValueError("undefined range or volume baseline")
    with localcontext(MATH):
        weighted = sum((b.high + b.low + b.close) * b.volume for b in recent)
        vwap = weighted / (3 * sum(b.volume for b in recent))
        return Signal(
            symbol=latest.symbol,
            high=latest.high,
            low=latest.low,
            close=latest.close,
            volume=latest.volume,
            gap_pct=(latest.open - bars[-2].close) * 100 / bars[-2].close,
            atr14=atr14(bars),
            rvol=Decimal(latest.volume * 20) / baseline,
            adr_pct=sum((b.high - b.low) * 100 / b.low for b in recent) / 20,
            range_pct=(latest.close - low) * 100 / (high - low),
            sma20=sum(b.close for b in recent) / 20,
            sma50=sum(b.close for b in bars[-50:]) / 50,
            vwap_distance_pct=(latest.close - vwap) * 100 / vwap,
        )

"""Keep quality failures separate from valid feeds that miss a screen."""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from itertools import pairwise
from typing import TextIO

from .metrics import MATH, calculate
from .models import Bar, Signal, finite, ordered_history
from .replay import AS_OF, EASTERN, EXPECTED, SESSION, SYMBOLS

MIN_COMPLETE = 8


@dataclass(frozen=True, slots=True)
class Rules:
    min_volume: int = 100_000
    min_rvol: Decimal = Decimal("1")

    def __post_init__(self) -> None:
        finite(self.min_rvol, "min_rvol")
        if type(self.min_volume) is not int or self.min_volume < 0 or self.min_rvol < 0:
            raise ValueError("thresholds must be nonnegative")

    def failures(self, signal: Signal) -> tuple[str, ...]:
        reasons = []
        if signal.volume < self.min_volume:
            reasons.append("volume below minimum")
        if signal.rvol < self.min_rvol:
            reasons.append("RVOL below minimum")
        return tuple(reasons)


@dataclass(frozen=True, slots=True)
class Scan:
    as_of: datetime
    rules: Rules
    candidates: tuple[Signal, ...]
    rejected: dict[str, tuple[str, ...]]
    quarantined: dict[str, tuple[str, ...]]
    advances: int
    declines: int

    @property
    def complete(self) -> int:
        return len(self.candidates) + len(self.rejected)


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate JSON field")
    return row


def read_feeds(source: TextIO) -> tuple[dict[str, list[Bar]], dict[str, set[str]]]:
    feeds = {symbol: [] for symbol in SYMBOLS}
    issues = {symbol: set() for symbol in SYMBOLS}
    for number, line in enumerate(source, start=1):
        try:
            row = json.loads(line, object_pairs_hook=unique_object)
        except ValueError as exc:
            raise ValueError(f"invalid JSON on line {number}") from exc
        symbol = row.get("symbol") if isinstance(row, dict) else None
        if not isinstance(symbol, str) or symbol not in feeds:
            raise ValueError(f"unknown or missing symbol on line {number}")
        try:
            feeds[symbol].append(Bar.from_row(row))
        except ValueError as exc:
            issues[symbol].add(str(exc))
    return feeds, issues


def validate_feed(history: list[Bar]) -> tuple[Bar, ...]:
    if not history:
        raise ValueError("missing feed")
    bars = ordered_history(history)
    if bars[-1].timestamp < EXPECTED[-1]:
        raise ValueError(f"stale feed, last close {bars[-1].timestamp.date()}")
    if bars[-1].timestamp > EXPECTED[-1]:
        raise ValueError("future session")
    if tuple(bar.timestamp for bar in bars) != EXPECTED:
        raise ValueError("missing or unexpected session")
    if any(bar.halted for bar in bars):
        raise ValueError("halted session")
    with localcontext(MATH):
        for previous, current in pairwise(bars):
            if current.open * 3 <= previous.close * 2 or current.open * 2 >= previous.close * 3:
                raise ValueError("possible unadjusted split or extreme gap")
    return bars


def screen(source: TextIO, rules: Rules = Rules(), *, as_of: datetime = AS_OF) -> Scan:
    if as_of.tzinfo is None or as_of < EXPECTED[-1]:
        raise ValueError(f"session {SESSION} has not closed")
    if as_of.astimezone(EASTERN).date() != SESSION:
        raise ValueError(f"clock outside replay session {SESSION}")
    feeds, issues = read_feeds(source)
    candidates = []
    rejected = {}
    quarantined = {}
    advances = declines = 0
    for symbol in sorted(feeds):
        if issues[symbol]:
            quarantined[symbol] = tuple(sorted(issues[symbol]))
            continue
        try:
            bars = validate_feed(feeds[symbol])
            signal = calculate(bars)
        except ValueError as exc:
            quarantined[symbol] = (str(exc),)
            continue
        advances += signal.close > bars[-2].close
        declines += signal.close < bars[-2].close
        if failures := rules.failures(signal):
            rejected[symbol] = failures
        else:
            candidates.append(signal)
    # copy_negate preserves all digits even under a caller's reduced decimal precision.
    candidates.sort(key=lambda s: (s.rvol.copy_negate(), s.symbol))
    result = Scan(as_of, rules, tuple(candidates), rejected, quarantined, advances, declines)
    if result.complete < MIN_COMPLETE:
        raise ValueError(
            f"{SESSION}: {result.complete}/{len(SYMBOLS)} complete feeds, need {MIN_COMPLETE}. "
            "Restore the closing data and rerun."
        )
    return result

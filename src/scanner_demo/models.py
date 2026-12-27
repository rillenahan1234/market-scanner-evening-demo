"""Value types at the boundary between feed validation and calculations."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from .replay import EASTERN, closing_time


def validate_symbol(symbol: str) -> None:
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z]{1,5}", symbol):
        raise ValueError("invalid symbol")


def finite(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")


@dataclass(frozen=True, slots=True)
class Bar:
    symbol: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    halted: bool = False

    def __post_init__(self) -> None:
        validate_symbol(self.symbol)
        stamp = self.timestamp
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("expected a timezone-aware timestamp")
        if stamp.year < 2 or stamp != closing_time(stamp.astimezone(EASTERN).date()):
            raise ValueError("wrong session close timestamp")
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            finite(value, name)
            if not 0 < value < 10**9 or value.as_tuple().exponent < -6:
                raise ValueError(f"invalid {name} price")
        if self.high < self.low:
            raise ValueError("inverted high and low")
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("open or close outside range")
        if type(self.volume) is not int or not 0 <= self.volume < 10**12:
            raise ValueError("invalid volume")
        if type(self.halted) is not bool:
            raise ValueError("invalid halt flag")

    @classmethod
    def from_row(cls, row: dict) -> "Bar":
        fields = {"symbol", "timestamp", "open", "high", "low", "close", "volume"}
        if set(row) - {"halted"} != fields:
            raise ValueError("unexpected or missing fields")
        stamp = row["timestamp"]
        if not isinstance(stamp, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp
        ):
            raise ValueError("expected UTC timestamp with seconds")
        try:
            instant = datetime.fromisoformat(stamp).astimezone(UTC)
        except ValueError as exc:
            raise ValueError("invalid timestamp") from exc
        prices = {}
        for name in ("open", "high", "low", "close"):
            token = row[name]
            if not isinstance(token, str) or not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,6})?", token):
                raise ValueError(f"invalid {name} price")
            prices[name] = Decimal(token)
        return cls(
            symbol=row["symbol"],
            timestamp=instant,
            volume=row["volume"],
            halted=row.get("halted", False),
            **prices,
        )


def ordered_history(bars: list[Bar]) -> tuple[Bar, ...]:
    if not bars or len({bar.symbol for bar in bars}) != 1:
        raise ValueError("expected one symbol")
    if len({bar.timestamp for bar in bars}) != len(bars):
        raise ValueError("duplicate session")
    return tuple(sorted(bars, key=lambda bar: bar.timestamp))


@dataclass(frozen=True, slots=True)
class Signal:
    symbol: str
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    gap_pct: Decimal
    atr14: Decimal
    rvol: Decimal
    adr_pct: Decimal
    range_pct: Decimal
    sma20: Decimal
    sma50: Decimal
    vwap_distance_pct: Decimal

    def __post_init__(self) -> None:
        validate_symbol(self.symbol)
        for name in self.__slots__:
            if name not in ("symbol", "volume"):
                finite(getattr(self, name), name)
        if type(self.volume) is not int or self.volume <= 0:
            raise ValueError("invalid signal volume")
        if not 0 < self.low <= self.close <= self.high or min(self.sma20, self.sma50) <= 0:
            raise ValueError("invalid signal price")
        if min(self.atr14, self.rvol, self.adr_pct) < 0 or not 0 <= self.range_pct <= 100:
            raise ValueError("invalid signal metric")

    @property
    def alignment(self) -> str:
        if self.close > self.sma20 > self.sma50:
            return "up"
        if self.close < self.sma20 < self.sma50:
            return "down"
        return "mixed"

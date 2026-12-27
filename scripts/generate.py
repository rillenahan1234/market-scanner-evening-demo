"""Rebuild the fictional universe with integer cents and a fixed random seed."""

import json
from pathlib import Path
from random import Random

from scanner_demo.replay import EXPECTED, SYMBOLS

LAST_VOLUME = {
    "ACME": 5100000,
    "NOVA": 2300000,
    "KEST": 1900000,
    "VECT": 1500000,
    "LUMA": 1300000,
    "BRIX": 840000,
    "ORBI": 630000,
    "MIST": 18000,
}


def price(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def rows():
    for index, symbol in enumerate(SYMBOLS):
        rng = Random(90210 + index)
        close = 2200 + index * 650
        base_volume = 12000 if symbol == "MIST" else 1000000
        for timestamp in EXPECTED:
            last = timestamp == EXPECTED[-1]
            if last and symbol == "RUNE":
                break
            opening = close + close * rng.randint(-55, 55) // 10000
            if last and symbol == "ACME":
                opening = close * 108 // 100
            if last and symbol == "SPLT":
                opening = close // 2
            close = opening + opening * rng.randint(-150, 165) // 10000
            high = max(opening, close) + opening * rng.randint(15, 100) // 10000
            low = min(opening, close) - opening * rng.randint(15, 100) // 10000
            volume = base_volume * rng.randint(70, 130) // 100
            row = {
                "symbol": symbol,
                "timestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "open": price(opening),
                "high": price(high),
                "low": price(low),
                "close": price(close),
                "volume": LAST_VOLUME.get(symbol, volume) if last else volume,
            }
            if last and symbol == "FENN":
                row["volume"] = -1
            if last and symbol == "HALT":
                row.update(halted=True, volume=0)
            yield row


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "data/synthetic_universe.jsonl"
    with target.open("w", encoding="utf-8", newline="\n") as output:
        for row in rows():
            print(json.dumps(row, separators=(",", ":")), file=output)

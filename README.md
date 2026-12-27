# Offline market scanner and evening report

Replay a fictional market close from 3,023 daily bars. The scanner checks each
symbol against a fixed schedule, ranks complete feeds by relative volume and
writes a review sheet plus a JSON record. All prices, volumes and events come
from a seeded generator. The scanner has no network or account integration.

[Read the sample evening report](examples/evening-report.md)

## Run the replay

Use Python 3.11 or 3.12 with a system IANA time zone database. The runtime uses
only the Python standard library. Run directly from a checkout, offline, with
the source directory on the import path.

```sh
export PYTHONPATH=src
python3 -m scanner_demo --data data/synthetic_universe.jsonl --out out/report.md
```

Open `out/report.md` for the ranked table and session levels. Its sibling
`out/evening-report.json` includes the same decisions, thresholds, timestamps,
counts and full-precision metrics. Each output directory holds one JSON report.
Use a fresh directory to keep a separate run.

## What to check

The replay clock reads **June 30, 2025, at 16:15 in New York and 13:15 in
Phoenix**. Eight of twelve feeds are complete. Three close higher and five
close lower than the preceding session.

| Decision | Symbols | Evidence |
| --- | --- | --- |
| Ranked | ACME, NOVA, KEST, VECT, LUMA | ACME opens 7.98% above its prior close and leads at 5.17x RVOL. |
| Rejected | BRIX, ORBI, MIST | The first two fall below 1x RVOL. MIST trades only 18,000 shares. |
| Quarantined | FENN, HALT, RUNE, SPLT | Negative volume, a halt, a missing June 30 close and a split-like gap, respectively. |

The default demonstration filters require at least 100,000 shares and 1x RVOL.
Both boundaries are inclusive. Change them to test a narrower screen.

```sh
python3 -m scanner_demo --data data/synthetic_universe.jsonl \
  --min-volume 100000 --min-rvol 2 --out out/narrow/report.md
```

Only ACME and NOVA pass that run. The four quarantines stay the same.

## Data contract and failure handling

Each JSON line represents one symbol at one UTC session close. Prices are
positive decimal strings with up to six fractional digits. Volume is an
integer share count. The optional `halted` field is a boolean.

```json
{"symbol":"ACME","timestamp":"2024-06-27T20:00:00Z","open":"22.03","high":"22.21","low":"21.66","close":"21.74","volume":1010000}
```

1. [The replay schedule](src/scanner_demo/replay.py) fixes the expected universe,
   252 sessions, short days, closures and observation time independently of the
   file. This calendar covers the fixture only.
2. [Validation](src/scanner_demo/models.py) rejects impossible ranges and
   timestamps. [The screener](src/scanner_demo/screener.py) sorts each history
   and requires every expected close exactly once. One bad row quarantines its
   entire symbol. An opening price at least 1.5 times the preceding close, or
   at most two thirds of it, flags a possible split. The demo never adjusts prices.
3. Unreadable JSON, ambiguous ownership or fewer than eight complete histories
   stop the run before publication. A stale batch cannot set its own report
   date. Repair the input or regenerate the fixture, then repeat the command.
4. [Publication](src/scanner_demo/report.py) stages both outputs and replaces
   each file atomically. If the Markdown rename fails, it restores the prior
   JSON. Run one writer per directory. A crash between renames can leave a
   mismatched pair. Rerun the same command to regenerate both files.

Exit code `0` means the reports were written, including a valid empty screen.
Code `1` indicates a data or filesystem failure. Code `2` indicates invalid
arguments.

## Metric conventions

[Calculations](src/scanner_demo/metrics.py) use a local 34-digit Decimal
context with half-even rounding. JSON stores decimal values as strings and
counts as integers. Ranking uses unrounded RVOL descending, then symbol
ascending. Markdown rounds metrics to two places.

| Metric | Definition |
| --- | --- |
| ATR14 | True range spans the high, low and previous close. Use high minus low on day one, seed with the first 14 ranges, then apply Wilder smoothing. |
| RVOL | Latest volume divided by the average of the preceding 20 sessions, excluding the latest. |
| ADR % | Mean of 100 × (high − low) / low over the last 20 sessions. |
| 52-week position | 100 × (close − lowest low) / (highest high − lowest low) over 252 sessions. |
| SMA alignment | Up when close > SMA20 > SMA50, down for the reverse, mixed otherwise. |
| VWAP distance | Percent difference of close from the volume-weighted mean of 20 daily typical prices, each (high + low + close) / 3. Daily bars only approximate intraday VWAP. |
| Gap % | Percent change from the preceding close to the latest open. |

## Reproduce the checks

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e '.[dev]'
pytest -v
ruff check .
python3 scripts/generate.py
git diff --exit-code -- data/synthetic_universe.jsonl
python3 -m scanner_demo --data data/synthetic_universe.jsonl --out out/report.md
diff -u examples/evening-report.md out/report.md
```

CI repeats the checks on Python 3.11 and 3.12. Tests cover time zone changes,
gaps, invalid numbers, stale batches, duplicate sessions, input reordering,
failed writes, recovery and public content checks.

## Author

Riley Lenahan · [Portfolio](https://rillenahan1234.github.io/lenahan-systems/) · [GitHub](https://github.com/rillenahan1234)

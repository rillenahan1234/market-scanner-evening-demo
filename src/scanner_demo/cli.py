"""Command-line entry point for one offline replay."""

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .report import JSON_NAME, publish
from .screener import Rules, screen


def threshold(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("expected decimal RVOL") from exc
    if not number.is_finite() or number < 0:
        raise argparse.ArgumentTypeError("expected finite nonnegative RVOL")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="synthetic JSONL input")
    parser.add_argument("--out", type=Path, required=True, help="Markdown output path")
    parser.add_argument("--min-volume", type=int, default=Rules().min_volume)
    parser.add_argument("--min-rvol", type=threshold, default=Rules().min_rvol)
    args = parser.parse_args(argv)
    if args.min_volume < 0:
        parser.error("--min-volume must be nonnegative")
    if args.out.suffix.lower() != ".md":
        parser.error("--out must end in .md")
    try:
        if args.data.resolve() in (args.out.resolve(), args.out.with_name(JSON_NAME).resolve()):
            parser.error("input and output paths must differ")
        with args.data.open(encoding="utf-8") as source:
            scan = screen(source, Rules(args.min_volume, args.min_rvol))
        publish(scan, args.out)
    except (OSError, ValueError) as exc:
        print(f"Replay failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"{len(scan.candidates)} candidates, {len(scan.rejected)} rejected, "
        f"{len(scan.quarantined)} quarantined. Wrote {args.out} and {args.out.with_name(JSON_NAME)}"
    )
    return 0

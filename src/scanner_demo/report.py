"""Render the same accepted scan for a reviewer and a machine consumer."""

import json
from dataclasses import asdict
from decimal import localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from .metrics import MATH
from .replay import EASTERN, EXPECTED, PHOENIX, SESSION, SYMBOLS
from .screener import Scan

JSON_NAME = "evening-report.json"


def clocks(scan: Scan) -> dict[str, str]:
    return {
        zone.key: scan.as_of.astimezone(zone).isoformat(timespec="minutes")
        for zone in (PHOENIX, EASTERN)
    }


def render_json(scan: Scan) -> str:
    report = {
        "schema_version": 1,
        "source": "synthetic",
        "session": SESSION.isoformat(),
        "close_utc": EXPECTED[-1].isoformat(),
        "as_of": clocks(scan),
        "rules": asdict(scan.rules),
        "counts": {
            "expected": len(SYMBOLS),
            "complete": scan.complete,
            "candidates": len(scan.candidates),
            "rejected": len(scan.rejected),
            "quarantined": len(scan.quarantined),
            "advances": scan.advances,
            "declines": scan.declines,
            "unchanged": scan.complete - scan.advances - scan.declines,
        },
        "candidates": [
            {"rank": rank, **asdict(signal), "alignment": signal.alignment}
            for rank, signal in enumerate(scan.candidates, 1)
        ],
        "rejected": scan.rejected,
        "quarantined": scan.quarantined,
    }
    return json.dumps(report, indent=2, default=str, sort_keys=True) + "\n"


def render_markdown(scan: Scan) -> str:
    lines = [
        f"# Evening Prep | {SESSION}",
        "",
        "**Synthetic daily close** · Offline replay · Pending review",
        "",
        *[f"- {zone} · {stamp}" for zone, stamp in clocks(scan).items()],
        "",
        f"**{scan.complete}/{len(SYMBOLS)} complete feeds** · {scan.advances} up · "
        f"{scan.declines} down · {scan.complete - scan.advances - scan.declines} unchanged",
        "",
        f"## Ranked candidates ({len(scan.candidates)})",
        "",
        f"Volume ≥ {scan.rules.min_volume:,} shares and RVOL ≥ {scan.rules.min_rvol}x. "
        "Ties use symbol order.",
        "",
    ]
    if scan.candidates:
        lines += [
            "| Rank | Symbol | Close | Gap % | RVOL | ATR14 | ADR % | 52w % | SMA | VWAP Δ % |",
            "| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: |",
        ]
        with localcontext(MATH):
            for i, s in enumerate(scan.candidates, 1):
                lines.append(
                    f"| {i} | {s.symbol} | {s.close:.2f} | {s.gap_pct:+.2f} | {s.rvol:.2f}x "
                    f"| {s.atr14:.2f} | {s.adr_pct:.2f} | {s.range_pct:.2f} | {s.alignment} "
                    f"| {s.vwap_distance_pct:+.2f} |"
                )
            lines += [
                "",
                "VWAP uses 20 daily typical prices weighted by volume.",
                "",
                "### Session levels for next review",
                "",
                "| Symbol | High | Low | Close | Shares | SMA20 | SMA50 |",
                "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
            for s in scan.candidates:
                lines.append(
                    f"| {s.symbol} | {s.high:.2f} | {s.low:.2f} | {s.close:.2f} | {s.volume:,} "
                    f"| {s.sma20:.2f} | {s.sma50:.2f} |"
                )
    else:
        lines.append("No complete feed passed both rules.")
    for title, group in (("Rejected", scan.rejected), ("Quarantined", scan.quarantined)):
        lines += ["", f"## {title} ({len(group)})", ""]
        lines += [f"- **{name}** · {', '.join(reasons)}" for name, reasons in group.items()] or [
            "None."
        ]
    return "\n".join(lines) + "\n"


def publish(scan: Scan, output: Path) -> None:
    """Stage both files before replacement. Restore JSON on a failed Markdown rename."""
    output.parent.mkdir(parents=True, exist_ok=True)
    sidecar = output.with_name(JSON_NAME)
    if output == sidecar or output.suffix.lower() != ".md":
        raise ValueError("expected a Markdown output path ending in .md")
    with TemporaryDirectory(dir=output.parent) as work:
        staged_md = Path(work) / "report.md"
        staged_json = Path(work) / JSON_NAME
        backup = Path(work) / "previous.json"
        staged_md.write_text(render_markdown(scan), encoding="utf-8")
        staged_json.write_text(render_json(scan), encoding="utf-8")
        if sidecar.exists():
            backup.write_bytes(sidecar.read_bytes())
        staged_json.replace(sidecar)
        try:
            staged_md.replace(output)
        except OSError:
            if backup.exists():
                backup.replace(sidecar)
            else:
                sidecar.unlink()
            raise

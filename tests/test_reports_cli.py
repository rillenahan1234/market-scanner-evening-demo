import json
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import DATA, ROOT

from scanner_demo.report import JSON_NAME, publish, render_json, render_markdown


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "scanner_demo", *args],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def test_session_clocks_and_example(scan):
    report = render_markdown(scan)
    assert "America/Phoenix · 2025-06-30T13:15-07:00" in report
    assert "America/New_York · 2025-06-30T16:15-04:00" in report
    assert report == (ROOT / "examples/evening-report.md").read_text(encoding="utf-8")


def test_json_is_lossless(scan):
    report = json.loads(render_json(scan))
    assert report["schema_version"] == 1
    assert report["source"] == "synthetic"
    assert report["session"] == "2025-06-30"
    assert report["close_utc"] == "2025-06-30T20:00:00+00:00"
    assert report["counts"]["complete"] == 8
    assert report["counts"]["quarantined"] == 4
    assert report["as_of"]["America/Phoenix"].endswith("-07:00")
    for rank, (row, signal) in enumerate(
        zip(report["candidates"], scan.candidates, strict=True), 1
    ):
        assert row["rank"] == rank
        assert row["symbol"] == signal.symbol
        assert Decimal(row["rvol"]) == signal.rvol
        assert row["volume"] == signal.volume


def test_cli_rerun_is_byte_identical(tmp_path, scan):
    md = tmp_path / "nested" / "overview.md"
    sidecar = md.with_name(JSON_NAME)
    for _ in range(2):
        result = run_cli("--data", DATA, "--out", md)
        assert result.returncode == 0, result.stderr
        assert "5 candidates, 3 rejected, 4 quarantined" in result.stdout
        assert md.read_bytes() == render_markdown(scan).encode()
        assert sidecar.read_bytes() == render_json(scan).encode()
        assert set(md.parent.iterdir()) == {md, sidecar}


def test_valid_empty_screen(tmp_path):
    md = tmp_path / "none.md"
    result = run_cli("--data", DATA, "--out", md, "--min-rvol", "10")
    assert result.returncode == 0
    assert "No complete feed passed" in md.read_text(encoding="utf-8")
    assert json.loads(md.with_name(JSON_NAME).read_text())["counts"]["rejected"] == 8


@pytest.mark.parametrize(
    "extra",
    [
        ["--min-rvol", "NaN"],
        ["--min-rvol", "-1"],
        ["--min-rvol", "oops"],
        ["--min-volume", "-1"],
        ["--min-volume", "2.4"],
        ["--out", "foo.json"],
    ],
)
def test_usage_errors(tmp_path, extra):
    result = run_cli("--data", DATA, "--out", tmp_path / "report.md", *extra)
    assert result.returncode == 2
    assert "error:" in result.stderr
    assert not list(tmp_path.iterdir())


def test_input_cannot_be_overwritten(tmp_path):
    source = tmp_path / JSON_NAME
    source.write_bytes(DATA.read_bytes())
    result = run_cli("--data", source, "--out", tmp_path / "target.md")
    assert result.returncode == 2
    assert source.read_bytes() == DATA.read_bytes()


def test_missing_input(tmp_path):
    result = run_cli("--data", tmp_path / "missing", "--out", tmp_path / "report.md")
    assert result.returncode == 1
    assert "Replay failed" in result.stderr
    assert not list(tmp_path.iterdir())


def test_data_failure_preserves_both_files_and_allows_retry(tmp_path, universe):
    source = tmp_path / "partial.jsonl"
    source.write_text(universe.splitlines()[0])
    md = tmp_path / "report.md"
    sidecar = tmp_path / JSON_NAME
    md.write_text("previous")
    sidecar.write_text("{}")
    result = run_cli("--data", source, "--out", md)
    assert result.returncode == 1
    assert "Restore the closing data and rerun" in result.stderr
    assert md.read_text() == "previous"
    assert sidecar.read_text() == "{}"
    assert run_cli("--data", DATA, "--out", md).returncode == 0
    assert "Evening Prep" in md.read_text(encoding="utf-8")
    assert json.loads(sidecar.read_text())["counts"]["candidates"] == 5


@pytest.mark.parametrize("prior", [True, False])
def test_rollback_after_second_rename(tmp_path, scan, monkeypatch, prior):
    md = tmp_path / "report.md"
    sidecar = tmp_path / JSON_NAME
    if prior:
        md.write_text("previous")
        sidecar.write_text("{}")
    original = Path.replace

    def fail_markdown(path, target):
        if target == md:
            raise OSError("simulated failure")
        return original(path, target)

    monkeypatch.setattr(Path, "replace", fail_markdown)
    with pytest.raises(OSError, match="simulated failure"):
        publish(scan, md)
    if prior:
        assert md.read_text() == "previous"
        assert sidecar.read_text() == "{}"
    else:
        assert not list(tmp_path.iterdir())

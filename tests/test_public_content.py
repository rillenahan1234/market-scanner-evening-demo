"""Reject accidental publication of private material, including in test fixtures."""

import re
import subprocess

import pytest
from conftest import ROOT

ALLOWED_LINKS = {
    "https://rillenahan1234.github.io/lenahan-systems/",
    "https://github.com/rillenahan1234",
}
LINK = re.compile(r"""https?://[^\s<>"')\]]+""", re.I)
DANGERS = {
    "email": r"[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    "private key": r"-{5}BEGIN [A-Z ]*PRIVATE KEY",
    "access token": r"\b(?:gh[pousr]_|github_pat_|sk[-_]|xox[baprs]-)[\w-]{12,}",
    "cloud id": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "credential assignment": (
        r"""\b(?:api[_-]?key|access[_-]?key|password|token|secret|account[_-]?id)"""
        r"""['"]?\s*[:=]\s*['"]?[\w./+-]{6,}"""
    ),
    "bearer": r"\bbearer\s+[\w.-]{12,}",
    "local path": r"(?:/Users/|/home/|[a-z]:\\Users\\)[\w.-]+/",
    "coaching": r"\b(?:coachos|coaching|calendly)\.[a-z]+",
    "private domain": r"lenahan[.]systems\b",
    "em dash": r"\u2014",
}
PATTERNS = {name: re.compile(pattern, re.I) for name, pattern in DANGERS.items()}


def findings(text):
    names = {name for name, pattern in PATTERNS.items() if pattern.search(text)}
    if set(LINK.findall(text)) - ALLOWED_LINKS:
        names.add("unapproved link")
    return names


def files():
    if (ROOT / ".git").exists():
        result = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
        )
        return [ROOT / name.decode() for name in result.split(b"\0") if name]
    excluded = {".pytest_cache", ".ruff_cache", "__pycache__", "out", "build", "dist"}
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file()
        and not any(
            part in excluded or part.startswith(".venv") or part.endswith(".egg-info")
            for part in path.relative_to(ROOT).parts
        )
    ]


def test_public_tree():
    paths = files()
    assert ROOT / "data/synthetic_universe.jsonl" in paths
    for path in paths:
        assert not path.is_symlink()
        assert not path.name.startswith(".env")
        assert path.suffix not in {".pem", ".key", ".p12", ".pfx", ".sqlite", ".db"}
        problems = findings(path.read_text(encoding="utf-8"))
        assert not problems, (path.relative_to(ROOT), problems)


def test_readme_links():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert set(LINK.findall(readme)) == ALLOWED_LINKS


@pytest.mark.parametrize(
    "example",
    [
        "person" + chr(64) + "example.invalid",
        "gh" + "p_" + "x" * 36,
        "api" + "_key = " + "x" * 18,
        "https" + "://example.invalid/coach",
        "-----" + "BEGIN PRIVATE KEY-----",
        chr(8212),
    ],
)
def test_scanner_detects_prohibited_content(example):
    assert findings(example)

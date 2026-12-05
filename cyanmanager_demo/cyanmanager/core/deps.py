"""A service's own packages, as in the old CyanManager: services/<name>/requirements.txt.

A service whose requirements are not all installed is listed but cannot run: the page says
what is missing and offers to install it (the platform's install_packages: pip, with this
same Python). "Installed" means a
distribution of that name is present: versions are not compared. Lines whose marker does not
apply here (torch for another Python, a Windows-only package on Linux) are skipped.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import re
from pathlib import Path

try:
    from packaging.requirements import Requirement
except ImportError:                       # pip always has it
    from pip._vendor.packaging.requirements import Requirement

COMMENT = re.compile(r"(^|\s)#.*$")


def _lines(path: Path) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = COMMENT.sub("", line).strip()
        if line and not line.startswith("-"):     # pip options such as --extra-index-url
            out.append(line)
    return out


def missing(path: Path | None) -> list[str]:
    """The requirements in this file that are not installed."""
    if path is None or not path.is_file():
        return []
    absent = []
    for line in _lines(path):
        req = Requirement(line)
        if req.marker and not req.marker.evaluate():
            continue
        try:
            importlib.metadata.distribution(req.name)
        except importlib.metadata.PackageNotFoundError:
            absent.append(req.name)
    return absent


def summary(output: str) -> str:
    """The line of an install's output that says what went wrong: its last ERROR, else its last line."""
    lines = [l.strip() for l in output.splitlines() if l.strip() and not l.lstrip().startswith("[notice]")]
    errors = [l for l in lines if l.startswith(("ERROR", "error:", "Error", "E:")) or "Error:" in l]
    line = (errors or lines or ["failed"])[-1]
    return line if len(line) <= 200 else line[:199] + "…"

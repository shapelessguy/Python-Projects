"""Installing what a service needs: its requirements.txt (core/deps.py) with pip and this same
Python; the platform's install script for it (platform/<os>/install/<service>.sh with bash,
.ps1 with PowerShell)."""
from __future__ import annotations

import importlib
import logging
import os
import site
import subprocess
import sys
from pathlib import Path

from cyanmanager.core.deps import missing

log = logging.getLogger(__name__)


def _run(cmd: list[str], **kw) -> tuple[bool, str]:
    done = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **kw)
    out = done.stdout.strip()
    if done.returncode != 0:
        out += f"\n\n{Path(cmd[-1]).name}: exited with {done.returncode}"
    return done.returncode == 0, out


def install(path: Path) -> tuple[bool, str]:
    """pip-install this file: (did it go well, everything pip said)."""
    log.info("installing %s", path)
    user = [] if sys.prefix != sys.base_prefix else ["--user"]     # a virtualenv refuses --user
    ok, out = _run([sys.executable, "-m", "pip", "install", *user, "--disable-pip-version-check",
                    "-r", str(path)])
    # pip may have just made the user site-packages: Python adds it to sys.path only at startup
    user_site = site.getusersitepackages()
    if Path(user_site).is_dir() and user_site not in sys.path:
        site.addsitedir(user_site)
    importlib.invalidate_caches()
    still = missing(path) if ok else []
    if still:
        ok, out = False, out + "\n\nERROR: still missing after the install: " + ", ".join(still)
    if not ok:
        log.warning("installing %s failed", path)
    return ok, out


def scripts_in(folder: Path, suffix: str):
    """Platform.install_script: a service's script is <folder>/<its package's name><suffix>."""
    return lambda name: folder / f"{name}{suffix}"


def run_script(path: Path, env: dict[str, str] | None = None) -> tuple[bool, str]:
    """Run a service's install script from its own folder, with these in its environment
    (CYANMANAGER_TOOLS...): (did it go well, everything it said)."""
    if path.suffix == ".ps1":
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)]
    else:
        cmd = ["bash", str(path)]
    log.info("running %s", path)
    return _run(cmd, cwd=path.parent, env={**os.environ, **(env or {})})

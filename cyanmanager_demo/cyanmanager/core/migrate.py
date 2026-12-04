"""Profiles of the Windows-only CyanManager, read as they are.

An old application entry ({window_kw, excluded_kw, window_props, proc_name,
proc_type, path, arguments, runas, startup}) becomes the Windows half of a new
one: its program (path, arguments, proc_name) the Start of each OS, its window
keywords the window matcher. A Python script is the same script on Linux too
(python3 <file name> <arguments>: the folder is set there). The old window
position is kept as `legacy_window_props`, for the placement step.
"""
from __future__ import annotations

import ntpath
import shlex

from .models import AppDefinition, InstalledApp, LaunchSpec, Matcher, keywords_regex

OLD_KEYS = {"window_kw", "excluded_kw", "window_props", "proc_name", "proc_type", "path", "arguments", "runas"}


def is_old(entry: dict) -> bool:
    return "match" not in entry and bool(OLD_KEYS & entry.keys())


def _args(s: str) -> list[str]:
    try:
        return shlex.split(s, posix=False)
    except ValueError:
        return s.split()


def upgrade_app(entry: dict) -> dict:
    if not is_old(entry):
        return entry
    kind = entry.get("proc_type", "exe")
    path = entry.get("path", "")
    args = _args(entry.get("arguments", ""))
    include, exclude = list(entry.get("window_kw", [])), list(entry.get("excluded_kw", []))

    match: dict[str, Matcher] = {}
    launch: dict[str, LaunchSpec] = {}
    windows_m = Matcher(title=keywords_regex(include, exclude))
    if kind == "python":
        script = ntpath.basename(path) or entry.get("proc_name", "")
        match["windows"], match["linux"] = windows_m, Matcher(**windows_m.to_dict())
        launch["windows"] = LaunchSpec(command=["python", path, *args], cwd=ntpath.dirname(path))
        launch["linux"] = LaunchSpec(command=["python3", script, *args])   # the same script, wherever it runs
    else:
        process = entry.get("proc_name", "") or ("chrome.exe" if kind == "chrome" else "")
        match["windows"] = windows_m
        if path.startswith("app:"):
            launch["windows"] = LaunchSpec(entry=path[len("app:"):], process=process)   # a Start menu name
        elif path:
            launch["windows"] = LaunchSpec(command=[path, *args], cwd=ntpath.dirname(path),
                                           elevated=bool(entry.get("runas")),
                                           process="" if ntpath.basename(path).casefold() == process.casefold() else process)
        elif process:
            launch["windows"] = LaunchSpec(process=process)

    new = AppDefinition(name="", match=match, launch=launch, startup=bool(entry.get("startup", False)))
    out = new.to_dict()
    if entry.get("window_props"):
        out["legacy_window_props"] = entry["window_props"]
    return out


def start_menu_name(app: AppDefinition) -> str:
    return app.launcher("windows").entry


def link_installed(app: AppDefinition, os_key: str, installed: list[InstalledApp]) -> bool:
    """Give an application with nothing for this OS the installed app of the same name
    (its Start menu name, else its own). Returns whether it was linked."""
    spec = app.launch.get(os_key)
    if (spec and (not spec.empty or spec.process)) or app.matcher(os_key).app_id:
        return False
    names = {n.casefold() for n in (start_menu_name(app), app.name) if n}
    hit = next((i for i in installed if i.name.casefold() in names), None)
    if hit is None:
        return False
    windows = app.matcher("windows")
    app.match[os_key] = Matcher(app_id=hit.id, title=windows.title)
    app.launch[os_key] = LaunchSpec(entry=hit.id)
    return True

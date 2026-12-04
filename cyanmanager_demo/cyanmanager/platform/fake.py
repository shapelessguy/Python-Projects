"""A made-up desktop: for tests, and to run CyanManager on a machine with no backend.

Its config goes to a temporary folder unless CYANMANAGER_CONFIG says otherwise.
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from cyanmanager.core.models import (DesktopState, Display, InstalledApp, ProcessInfo, Rect, VirtualDesktop,
                                     WindowInfo, WindowState)
from cyanmanager.core.ports import Platform
from cyanmanager.services.hotkeys import NAME as HOTKEYS
from cyanmanager.services.volume import NAME as VOLUME
from .common.rules import PosixRules
from .windows.legacy import upgrade_profile


def sample_displays() -> list[Display]:
    return [
        Display("acme-a24", "DP-1", "Acme A24", Rect(0, 0, 1920, 1080), primary=True,
                work_area=Rect(0, 0, 1920, 1040)),
        Display("acme-a24", "DP-2", "Acme A24", Rect(1920, 0, 1920, 1080)),
    ]


def sample_processes() -> list[ProcessInfo]:
    return [
        ProcessInfo(100, "firefox", "/usr/lib64/firefox/firefox", ("/usr/lib64/firefox/firefox",)),
        ProcessInfo(200, "konsole", "/usr/bin/konsole", ("/usr/bin/konsole",)),
        ProcessInfo(300, "python3", "/usr/bin/python3", ("python3", "/home/u/cyanSync/cyanSync.py", "phone")),
    ]


def sample_windows() -> list[WindowInfo]:
    return [
        WindowInfo("w1", "Inbox — Mozilla Firefox", "org.mozilla.firefox", 100, Rect(0, 0, 1920, 1040),
                   "DP-1", state=WindowState.MAXIMIZED, desktop_ids=("vd-a",)),
        WindowInfo("w2", "home : bash — Konsole", "org.kde.konsole", 200, Rect(2000, 100, 900, 600), "DP-2"),
        WindowInfo("w3", "cyanSync — phone", "", 300, Rect(100, 100, 500, 400), desktop_ids=("vd-b",)),
    ]


@dataclass
class FakeDesktop:
    display_list: list[Display] = field(default_factory=sample_displays)
    window_list: list[WindowInfo] = field(default_factory=sample_windows)
    desktop_list: list[VirtualDesktop] = field(default_factory=lambda: [
        VirtualDesktop("vd-a", 1, "Desktop 1"), VirtualDesktop("vd-b", 2, "Desktop 2")])
    current: str = "vd-a"

    def displays(self):
        return list(self.display_list)

    def windows(self):
        return list(self.window_list)

    def snapshot(self):
        return DesktopState(tuple(self.display_list), tuple(self.window_list), tuple(self.desktop_list), self.current)

    def switch_desktop(self, desktop_id):
        assert any(d.id == desktop_id for d in self.desktop_list)
        self.current = desktop_id

    def create_desktop(self, name):
        d = VirtualDesktop(f"vd-{len(self.desktop_list) + 1}", len(self.desktop_list) + 1, name)
        self.desktop_list.append(d)
        return d.id

    def set_window(self, window_id, rect, state, activate=False, desktop_ids=None, on_top=None):
        from dataclasses import replace
        for i, w in enumerate(self.window_list):
            if w.id == window_id:
                new = replace(w, rect=rect or w.rect, state=state or (WindowState.NORMAL if rect else w.state),
                              connector=None if rect else w.connector,
                              desktop_ids=tuple(desktop_ids) if desktop_ids is not None else w.desktop_ids,
                              on_top=w.on_top if on_top is None else on_top)
                self.window_list[i] = new
                return
        raise KeyError(window_id)

    def set_display_order(self, connectors):
        from dataclasses import replace
        rank = {c: i for i, c in enumerate(connectors)}
        self.display_list[:] = [replace(d, primary=d.connector == connectors[0]) for d in
                                sorted(self.display_list, key=lambda d: rank.get(d.connector, len(rank)))]

    def close_window(self, window_id):
        """The window goes; its program keeps running (as one with a tray icon would)."""
        before = len(self.window_list)
        self.window_list[:] = [w for w in self.window_list if w.id != window_id]
        if len(self.window_list) == before:
            raise KeyError(window_id)


@dataclass
class FakeProcesses:
    process_list: list[ProcessInfo] = field(default_factory=sample_processes)

    def list_processes(self):
        return list(self.process_list)

    def alive(self, pids):
        running = {p.pid for p in self.process_list}
        return [p for p in pids if p in running]

    def terminate(self, pids, timeout=3.0):
        self.process_list[:] = [p for p in self.process_list if p.pid not in set(pids)]
        return []


class FakeLauncher:
    def __init__(self):
        self.launched: list = []

    def launch(self, spec):
        if spec.empty:
            raise RuntimeError("nothing to start")
        self.launched.append(spec)


@dataclass
class FakeCatalog:
    apps: list[InstalledApp] = field(default_factory=lambda: [
        InstalledApp("org.mozilla.firefox", "Firefox", "firefox %u", "firefox"),
        InstalledApp("org.kde.konsole", "Konsole", "konsole", "utilities-terminal"),
        InstalledApp("org.kde.kcalc", "KCalc", "kcalc", "accessories-calculator"),
    ])

    def list_installed(self):
        return list(self.apps)


class FakeHotkeys:
    """Holds chords in a dict; press() plays a key. `taken` chords (as text) are refused."""

    def __init__(self):
        self.held: dict[str, str] = {}       # id -> chord text
        self.taken: dict[str, str] = {"Meta+L": "Lock screen (KDE)"}
        self._on_press = None

    def bind(self, chords, labels, on_press):
        self._on_press = on_press
        self.held, result = {}, {}
        for cid, chord in chords.items():
            who = self.taken.get(str(chord))
            if who:
                result[cid] = f"taken by {who}"
            else:
                self.held[cid] = str(chord)
                result[cid] = None
        return result

    def release(self):
        self.held = {}

    def press(self, chord_text: str) -> bool:
        cid = next((i for i, c in self.held.items() if c == chord_text), None)
        if cid is not None and self._on_press:
            self._on_press(cid)
        return cid is not None


class FakeVolume:
    def __init__(self):
        self._level, self._muted, self.shown, self.displaying = 0.2, False, [], False
        self._outputs = {"spdif": "SPDIF-Out", "bt": "Soundcore Life Q30"}
        self._default = "spdif"

    def level(self) -> float:
        return self._level

    def set_level(self, level: float) -> None:
        self._level = level

    def muted(self) -> bool:
        return self._muted

    def set_muted(self, muted: bool) -> None:
        self._muted = muted

    def device(self) -> str:
        return self._outputs[self._default]

    def outputs(self) -> list[dict]:
        return [{"id": k, "name": v, "default": k == self._default} for k, v in self._outputs.items()]

    def set_output(self, output_id: str) -> None:
        self._default = output_id

    def start_display(self) -> None:
        self.displaying = True

    def stop_display(self) -> None:
        self.displaying = False

    def show(self, level: float, muted: bool) -> None:
        self.shown.append((level, muted))


class FakeIcons:
    """A coloured square for the programs it knows."""
    KNOWN = {"org.mozilla.firefox": "#e66000", "org.kde.konsole": "#333", "python3": "#3776ab"}

    def icon(self, app_id="", exe="", size=48):
        colour = self.KNOWN.get(app_id) or self.KNOWN.get(Path(exe).name if exe else "")
        if not colour:
            return None
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="{colour}"/></svg>'
        return svg.encode(), "image/svg+xml"


def create(config_dir: Path | None = None) -> Platform:
    if config_dir is None:
        env = os.environ.get("CYANMANAGER_CONFIG")
        config_dir = Path(env) if env else Path(tempfile.mkdtemp(prefix="cyanmanager-fake-"))
    return Platform(key="linux", name="fake", desktop=FakeDesktop(), processes=FakeProcesses(),
                    catalog=FakeCatalog(), config_dir=Path(config_dir),
                    rules=PosixRules(), upgrade_profile=upgrade_profile,
                    backends={HOTKEYS: FakeHotkeys(), VOLUME: FakeVolume()}, icons=FakeIcons(),
                    launcher=FakeLauncher())

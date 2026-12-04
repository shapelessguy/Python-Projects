"""What the core needs from the OS. Each platform (cyanmanager/platform/<name>)
implements these; the core never imports a platform, it is handed a `Platform`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Protocol, Sequence

from .keys import Chord
from .models import DesktopState, Display, InstalledApp, LaunchSpec, ProcessInfo, Rect, WindowInfo, WindowState


class DesktopBackend(Protocol):
    """Screens and top-level application windows."""

    def displays(self) -> Sequence[Display]: ...

    def windows(self) -> Sequence[WindowInfo]: ...

    def snapshot(self) -> DesktopState:
        """Screens, windows and virtual desktops at once, consistent with each other."""
        ...

    def set_window(self, window_id: str, rect: Rect | None, state: WindowState | None,
                   activate: bool = False, desktop_ids: Sequence[str] | None = None,
                   on_top: bool | None = None) -> None:
        """Give a window this geometry (logical pixels, frame included), state, desktops and/or
        on-top flag (kept above the others: KWin's keep above, Windows' HWND_TOPMOST).
        None leaves that part alone (state: normal if a rect is given); desktop_ids [] = all desktops."""
        ...

    def switch_desktop(self, desktop_id: str) -> None: ...

    def close_window(self, window_id: str) -> None:
        """Ask the window to close, as its close button does (the program may ask to save)."""
        ...

    def create_desktop(self, name: str) -> str:
        """Add a virtual desktop at the end; returns its id."""
        ...


class ProcessBackend(Protocol):
    def list_processes(self) -> Sequence[ProcessInfo]: ...

    def alive(self, pids: Sequence[int]) -> list[int]:
        """Those of these processes still running."""
        ...

    def terminate(self, pids: Sequence[int], timeout: float = 3.0) -> list[int]:
        """End them (politely, then by force after timeout); returns any still running."""
        ...


class Launcher(Protocol):
    """Starts programs: an installed entry (InstalledApp.id) or a command line."""

    def launch(self, spec: LaunchSpec) -> None:
        """Start it and return at once; raises if it could not be started."""
        ...


class AppCatalog(Protocol):
    """The applications installed on this machine, that can be started by entry."""

    def list_installed(self) -> Sequence[InstalledApp]: ...


class HotkeyBackend(Protocol):
    """Global key chords: how they are taken from the OS is the platform's business
    (a shortcut service, a keyboard hook, a helper program)."""

    def bind(self, chords: Mapping[str, Chord], labels: Mapping[str, str],
             on_press: Callable[[str], None]) -> Mapping[str, str | None]:
        """Hold exactly these chords (id -> chord), letting go of any other held before.
        labels: id -> what it does, for the OS's own shortcut lists. on_press(id) is called
        on each press, from any thread. Returns id -> None if held, else why not."""
        ...

    def release(self) -> None:
        """Let go of every chord (on exit: the keys must work again without us)."""
        ...


class IconProvider(Protocol):
    """A program's icon, as the OS shows it: from its desktop entry and icon theme (KDE),
    from the exe or the Start menu entry (Windows)."""

    def icon(self, app_id: str = "", exe: str = "", size: int = 48) -> tuple[bytes, str] | None:
        """(image bytes, MIME type), or None if there is none."""
        ...


@dataclass(frozen=True)
class Platform:
    key: str                  # "linux" or "windows": selects AppDefinition.match/launch
    name: str                 # which backend: "linux_kde", "windows", "fake"
    desktop: DesktopBackend
    processes: ProcessBackend
    catalog: AppCatalog
    config_dir: Path
    hotkeys: HotkeyBackend | None = None   # None: no global hotkeys here
    icons: IconProvider | None = None
    launcher: Launcher | None = None

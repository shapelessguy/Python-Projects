"""KDE Plasma on Linux."""
from __future__ import annotations

from cyanmanager.core.ports import Platform
from cyanmanager.paths import config_dir
from ..common.processes import PsutilProcesses
from .catalog import DesktopEntryCatalog
from .desktop import KdeDesktop
from .hotkeys import KdeHotkeys
from .icons import ThemeIcons
from .launcher import DesktopLauncher


def create() -> Platform:
    return Platform(key="linux", name="linux_kde", desktop=KdeDesktop(), processes=PsutilProcesses(),
                    catalog=DesktopEntryCatalog(), config_dir=config_dir(), hotkeys=KdeHotkeys(), icons=ThemeIcons(),
                    launcher=DesktopLauncher())

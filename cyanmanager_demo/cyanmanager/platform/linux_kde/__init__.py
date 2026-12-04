"""KDE Plasma on Linux."""
from __future__ import annotations

from cyanmanager.core.ports import Platform
from cyanmanager.paths import config_dir
from ..common.processes import PsutilProcesses
from ..common.rules import PosixRules
from ..windows.legacy import upgrade_profile
from .borrowed import Borrowed
from .catalog import DesktopEntryCatalog
from .desktop import KdeDesktop
from cyanmanager.services.hotkeys import NAME as HOTKEYS
from cyanmanager.services.volume import NAME as VOLUME
from .hotkeys import KdeHotkeys
from .icons import ThemeIcons
from .launcher import DesktopLauncher
from .volume import KdeVolume


def create() -> Platform:
    borrowed = Borrowed()     # one file, for both
    return Platform(key="linux", name="linux_kde", desktop=KdeDesktop(), processes=PsutilProcesses(),
                    catalog=DesktopEntryCatalog(), config_dir=config_dir(),
                    rules=PosixRules(), upgrade_profile=upgrade_profile, backends={HOTKEYS: KdeHotkeys(borrowed=borrowed), VOLUME: KdeVolume(borrowed)}, icons=ThemeIcons(),
                    launcher=DesktopLauncher())

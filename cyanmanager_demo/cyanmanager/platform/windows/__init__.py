"""Windows 10 / 11. The Win32 parts are imported in create(): keys.py, legacy.py, edid.py
and geometry.py are pure and import anywhere (the old profiles are read on any OS)."""
from __future__ import annotations

from cyanmanager.core.ports import Platform


def create() -> Platform:
    from cyanmanager.paths import config_dir
    from ..common.processes import PsutilProcesses
    from ..common.rules import WindowsRules
    from .catalog import StartMenuCatalog
    from .desktop import WinDesktop
    from cyanmanager.services.hotkeys import NAME as HOTKEYS
    from .hotkeys import WindowsHotkeys
    from .icons import WindowsIcons
    from .launcher import WindowsLauncher
    from .legacy import upgrade_profile
    from cyanmanager.services.volume import NAME as VOLUME
    from .volume import WindowsVolume

    catalog = StartMenuCatalog()
    return Platform(key="windows", name="windows", desktop=WinDesktop(), processes=PsutilProcesses(),
                    catalog=catalog, config_dir=config_dir(), rules=WindowsRules(),
                    upgrade_profile=upgrade_profile, backends={HOTKEYS: WindowsHotkeys(), VOLUME: WindowsVolume()}, icons=WindowsIcons(),
                    launcher=WindowsLauncher(catalog))

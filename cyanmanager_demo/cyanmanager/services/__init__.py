"""Services: the parts of CyanManager that keep running (the old CyanManager's threads),
each a plug-in of its own here -- hotkeys and the volume now; CyanHouse, the devices, the audio stream...

A service is a package, cyanmanager/services/<name>/, split as the rest:
  service.py  its logic, OS-agnostic: a name, start(), stop(), `running` (core/services.py
              decides when it runs, from the profile's "services")
  port.py     what it needs from the OS, if anything: each platform provides that as
              Platform.backends[<its name>] (cyanmanager/platform/<os>/)
  api.py      its part of the web API, if any: add_routes(app, service)
Its settings are a section of the profile (store.section / put_section).
Neither the core nor another service imports a service: install() puts them in.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cyanmanager.core.manager import CyanManager


def install(cm: "CyanManager") -> None:
    """Every service this version has, given its backend on this platform."""
    from .hotkeys import NAME as HOTKEYS, HotkeyService
    from .volume import NAME as VOLUME, VolumeService
    b = cm.platform.backends
    cm.services.register(VolumeService(cm, b.get(VOLUME)))
    cm.services.register(HotkeyService(cm, b.get(HOTKEYS)))

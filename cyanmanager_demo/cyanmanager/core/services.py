"""Services: the parts of CyanManager that keep running, as the old CyanManager's threads.

A service is anything with a name, start(), stop() and `running`; it lives in
cyanmanager/services/<name>/ and is registered from there: this only decides when it runs.
The profile says which are on ("services": {"Hotkeys": {"enabled": true}}); a
service the profile does not mention runs if it is on by default. On a profile
switch, or an on/off from the page, the running set is brought in line.
"""
from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .manager import CyanManager

log = logging.getLogger(__name__)


class Service(Protocol):
    name: str
    description: str
    default_enabled: bool

    @property
    def available(self) -> str | None:
        """None if it can run here, else why not (no backend on this OS...)."""
        ...

    @property
    def running(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


class ServiceManager:
    def __init__(self, cm: "CyanManager"):
        self.cm = cm
        self._services: dict[str, Service] = {}
        self._errors: dict[str, str] = {}
        self._lock = threading.RLock()
        self._active = False          # between start_all() and stop_all()

    def register(self, service: Service) -> None:
        self._services[service.name] = service

    def get(self, name: str) -> Service:
        if name not in self._services:
            raise KeyError(f"no service {name!r}")
        return self._services[name]

    def enabled(self, name: str) -> bool:
        cfg = self.cm.store.get_services().get(name, {})
        return bool(cfg.get("enabled", self.get(name).default_enabled))

    # ------------------------------------------------------------ lifecycle

    def start_all(self) -> None:
        """Run the profile's services, and follow its changes from now on."""
        self._active = True
        self.cm.store.subscribe(self._store_changed)
        self.reconcile()

    def stop_all(self) -> None:
        self._active = False
        self.cm.store.unsubscribe(self._store_changed)
        with self._lock:
            for s in reversed(list(self._services.values())):
                self._stop(s)

    def _store_changed(self) -> None:
        # called under the store's lock: the services read the store, so not from here
        threading.Thread(target=self.reconcile, name="services", daemon=True).start()

    def reconcile(self) -> None:
        if not self._active:
            return
        with self._lock:
            for s in self._services.values():
                want = self.enabled(s.name) and s.available is None
                if want and not s.running:
                    self._start(s)
                elif not want and s.running:
                    self._stop(s)

    def _start(self, s: Service) -> None:
        try:
            s.start()
            self._errors.pop(s.name, None)
        except Exception as e:
            log.exception("service %s failed to start", s.name)
            self._errors[s.name] = str(e)
            try:
                s.stop()
            except Exception:
                pass

    def _stop(self, s: Service) -> None:
        try:
            s.stop()
        except Exception as e:
            log.exception("service %s failed to stop", s.name)
            self._errors[s.name] = str(e)

    # ------------------------------------------------------------ the page's side

    def set_enabled(self, name: str, enabled: bool) -> None:
        """Turn a service on or off in the profile (it starts or stops at once)."""
        self.get(name)
        self.cm.store.set_service(name, enabled=enabled)
        self.reconcile()

    def restart(self, name: str) -> None:
        s = self.get(name)
        with self._lock:
            self._stop(s)
            if self._active and self.enabled(name) and s.available is None:
                self._start(s)

    def all(self) -> list[Service]:
        return list(self._services.values())

    def describe(self) -> list[dict]:
        out = []
        for s in self._services.values():
            out.append({"name": s.name, "description": s.description, "enabled": self.enabled(s.name),
                        "running": s.running, "available": s.available is None, "why": s.available or "",
                        "error": self._errors.get(s.name, "")})
        return out

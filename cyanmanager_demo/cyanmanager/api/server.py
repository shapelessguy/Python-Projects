"""The web API the page (and later the phone/CyanHouse) talks to.

Only on 127.0.0.1 for now: authentication comes with the services step.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cyanmanager.core.manager import CyanManager
from cyanmanager.core.hotkeys import Binding
from cyanmanager.core.keys import KEYS
from cyanmanager.core.models import AppDefinition, AppPlacement, Rect, WindowState
from cyanmanager.core.layout import desktops_needed
from cyanmanager.core.placement import MODES
from cyanmanager.core.store import ProfileError

STATIC = Path(__file__).parent / "static"


class FromWindow(BaseModel):
    window_id: str
    name: str | None = None


class MoveWindow(BaseModel):
    window_id: str
    display_id: str
    mode: str = "keep"


class WindowId(BaseModel):
    window_id: str


class WindowDesktop(BaseModel):
    window_id: str
    numbers: list[int] = []       # Ctrl+F<number>; empty: on all desktops


class Names(BaseModel):
    names: list[str] | None = None   # None: every application


class DesktopNumber(BaseModel):
    number: int


class Hotkeys(BaseModel):
    bindings: list[dict]


class RunAction(BaseModel):
    action: str
    args: dict = {}


class ServiceOn(BaseModel):
    enabled: bool


class PressKeys(BaseModel):
    keys: str


class SetWindow(BaseModel):
    window_id: str
    rect: dict | None = None      # {x, y, width, height}, logical pixels
    state: str | None = None      # normal, maximized, minimized, fullscreen
    activate: bool = True         # bring it to the front (false: the caller keeps the focus)
    on_top: bool | None = None    # kept above the other windows; None: left as it is


def create_app(cm: CyanManager, run_services: bool = False) -> FastAPI:
    """run_services: start the profile's services with the server and stop them with it.
    Here and not around uvicorn.run(): after a SIGTERM uvicorn sends the signal to itself
    again once shut down, so code after run() never runs, and the hotkeys' keys stayed held."""

    @asynccontextmanager
    async def lifespan(_app):
        if run_services:
            await run_in_threadpool(cm.services.start_all)
        try:
            yield
        finally:
            if run_services:
                await run_in_threadpool(cm.services.stop_all)

    app = FastAPI(title="CyanManager", version="0.1.0", lifespan=lifespan)

    def bad(e: Exception) -> HTTPException:
        return HTTPException(status_code=400, detail=str(e))

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})   # never an old page

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(STATIC / "favicon-32.png")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")   # icons, the app manifest

    @app.get("/api/state")
    def state():
        return {"platform": cm.platform.name, "os": cm.platform.key, "profile": cm.store.profile,
                "profiles": cm.store.list_profiles(), "version": cm.store.version}

    @app.get("/api/displays")
    async def displays():
        return [d.to_dict() for d in await run_in_threadpool(cm.displays)]

    @app.get("/api/scan")
    async def scan():
        return (await run_in_threadpool(cm.scan)).to_dict()

    @app.get("/api/installed")
    async def installed(refresh: bool = False):
        return [a.to_dict() for a in await run_in_threadpool(cm.installed_apps, refresh)]

    @app.get("/api/icon")
    async def icon(app_id: str = "", exe: str = "", size: int = 48):
        """A program's icon, by app id (desktop entry...) and/or file: what /api/scan gives."""
        found = await run_in_threadpool(cm.icon, app_id, exe, size)
        if found is None:
            raise HTTPException(status_code=404, detail="no icon")
        data, mime = found
        return Response(data, media_type=mime, headers={"Cache-Control": "max-age=3600"})

    @app.get("/api/applications")
    def applications():
        return {a.name: a.to_dict() for a in cm.store.list_apps()}

    @app.put("/api/applications/{name}")
    def put_application(name: str, body: dict, rename_to: str | None = None):
        """Create or replace `name`; with rename_to, it is saved under that name instead."""
        try:
            new = AppDefinition.from_dict(rename_to or name, body)
            cm.store.put_app(new, old_name=name if rename_to else None)
        except (ProfileError, KeyError, TypeError, ValueError) as e:
            raise bad(e)
        return {new.name: new.to_dict()}

    @app.delete("/api/applications/{name}")
    def delete_application(name: str):
        if not cm.store.delete_app(name):
            raise HTTPException(status_code=404, detail=f"no application named {name!r}")
        return {"deleted": name}

    @app.post("/api/applications/{name}/start")
    async def start_application(name: str):
        try:
            spec = await run_in_threadpool(cm.start_app, name)
        except Exception as e:
            raise bad(e)
        return {"started": spec.to_dict()}

    @app.post("/api/applications/{name}/stop")
    async def stop_application(name: str):
        try:
            return await run_in_threadpool(cm.stop_app, name)
        except Exception as e:
            raise bad(e)

    @app.post("/api/applications/from_window")
    async def from_window(body: FromWindow):
        try:
            new = await run_in_threadpool(cm.app_from_window, body.window_id, body.name)
        except ProfileError as e:
            raise bad(e)
        return {new.name: new.to_dict()}

    @app.post("/api/windows/move")
    async def move_window(body: MoveWindow):
        if body.mode not in MODES:
            raise bad(ValueError(f"mode must be one of {', '.join(MODES)}"))
        try:
            return await run_in_threadpool(cm.move_window, body.window_id, body.display_id, body.mode)
        except Exception as e:
            raise bad(e)

    @app.post("/api/windows/set")
    async def set_window(body: SetWindow):
        try:
            rect = Rect.from_dict(body.rect) if body.rect else None
            state = WindowState(body.state) if body.state else None
            await run_in_threadpool(cm.set_window, body.window_id, rect, state, body.activate, body.on_top)
        except Exception as e:
            raise bad(e)
        return {"ok": True}

    @app.post("/api/windows/close")
    async def close_window(body: WindowId):
        try:
            await run_in_threadpool(cm.close_window, body.window_id)
        except Exception as e:
            raise bad(e)
        return {"ok": True}

    @app.post("/api/windows/desktop")
    async def window_desktop(body: WindowDesktop):
        try:
            await run_in_threadpool(cm.send_to_desktop, body.window_id, body.numbers)
        except Exception as e:
            raise bad(e)
        return {"ok": True}

    @app.post("/api/desktops/switch")
    async def switch_desktop(body: DesktopNumber):
        try:
            await run_in_threadpool(cm.switch_desktop, body.number)
        except Exception as e:
            raise bad(e)
        return {"ok": True}

    @app.post("/api/desktops/create")
    async def create_desktop():
        return {"number": await run_in_threadpool(cm.create_desktop)}

    @app.get("/api/layout")
    def layout():
        apps = cm.store.list_apps()
        return {"apps": [{"name": a.name, "placement": a.placement.to_dict() if a.placement else None} for a in apps],
                "desktops_needed": desktops_needed(apps)}

    @app.put("/api/applications/{name}/placement")
    def put_placement(name: str, body: dict | None = None):
        """The application's saved placement; an empty body or null removes it."""
        try:
            p = AppPlacement.from_dict(body) if body else None
            new = cm.set_placement(name, p)
        except (ProfileError, KeyError, TypeError, ValueError) as e:
            raise bad(e)
        return {new.name: new.to_dict()}

    @app.post("/api/layout/capture")
    async def capture_layout(body: Names):
        return {"saved": await run_in_threadpool(cm.capture_layout, body.names)}

    @app.post("/api/layout/apply")
    async def apply_layout(body: Names):
        try:
            return await run_in_threadpool(cm.apply_layout, body.names)
        except Exception as e:
            raise bad(e)

    @app.get("/api/services")
    def services():
        return cm.services.describe()

    @app.post("/api/services/{name}")
    async def service_on(name: str, body: ServiceOn):
        """On or off in the profile: it starts or stops at once."""
        try:
            await run_in_threadpool(cm.services.set_enabled, name, body.enabled)
        except KeyError as e:
            raise HTTPException(status_code=404, detail=str(e))
        return cm.services.describe()

    @app.post("/api/services/{name}/restart")
    async def service_restart(name: str):
        try:
            await run_in_threadpool(cm.services.restart, name)
        except KeyError as e:
            raise HTTPException(status_code=404, detail=str(e))
        return cm.services.describe()

    @app.get("/api/hotkeys")
    def hotkeys():
        hk = cm.hotkeys
        return {"running": hk.running, "available": hk.backend is not None,
                "enabled": cm.services.enabled(hk.name), "error": hk.error, "bindings": hk.describe(),
                "actions": [a.to_dict() for a in hk.actions.values()], "keys": list(KEYS), "last": hk.last}

    @app.put("/api/hotkeys")
    async def put_hotkeys(body: Hotkeys):
        try:
            bindings = [Binding.from_dict(b) for b in body.bindings]
        except (TypeError, ValueError) as e:
            raise bad(e)
        cm.store.put_hotkeys(bindings)
        await run_in_threadpool(cm.hotkeys.sync, True)
        return hotkeys()

    @app.post("/api/hotkeys/run")
    async def run_action(body: RunAction):
        """Run an action now (the page's Test button)."""
        try:
            result = await run_in_threadpool(cm.hotkeys.run, body.action, body.args)
        except Exception as e:
            raise bad(e)
        return {"ok": True, "result": result}

    @app.post("/api/hotkeys/press")
    def press(body: PressKeys):
        """As if the chord were pressed (runs on the hotkeys' worker)."""
        try:
            return {"bindings": cm.hotkeys.press(body.keys)}
        except ValueError as e:
            raise bad(e)

    @app.post("/api/profile/{profile}")
    def switch_profile(profile: str):
        try:
            cm.store.switch(profile)
        except ProfileError as e:
            raise bad(e)
        return state()

    return app

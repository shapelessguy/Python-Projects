# CyanManager

Home and desktop automation for my PCs, rewritten from the Windows-only CyanManager so that the
same program runs on Fedora (KDE Plasma) and on Windows.

## The one rule: core vs platform

```
cyanmanager/
  core/        what CyanManager does: models, profiles, matching, scanning. No OS library may be
               imported here (tests/test_core_is_portable.py fails if one is).
    ports.py   what the core needs from an OS (DesktopBackend, ProcessBackend, AppCatalog)
  platform/    how each OS does it; picked once at startup (platform/__init__.py)
    linux_kde/ KWin scripts over D-Bus (windows, screens), desktop entries (installed apps)
    common/    what is the same on every OS (processes through psutil)
    fake.py    a made-up desktop for tests and for machines with no backend
  api/         the web API (FastAPI)
```

Going from Linux to Windows means writing `platform/windows/`; the core and the profiles do not
change. A profile describes each application per OS (`match.linux`, `match.windows`, `launch.…`),
so one profile serves both machines.

## Run

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m cyanmanager scan          # applications, running or not, and the other windows
.venv/bin/python -m cyanmanager displays
.venv/bin/python -m cyanmanager add WINDOW_ID [NAME]
.venv/bin/python -m cyanmanager serve         # API on http://127.0.0.1:8765/docs
.venv/bin/python -m pytest
```

Profiles are in `~/.config/cyanmanager/profiles/` (`CYANMANAGER_CONFIG` to use another folder,
`CYANMANAGER_PLATFORM=fake` to run without touching the desktop).

## Displays

A display's id comes from the monitor itself (maker, model, serial), so it does not change when
the cable moves to another port or the PC boots another OS. Identical monitors that report the
same serial are numbered left to right (`…-1`, `…-2`).

## Hotkeys

The logic is in the core: `core/keys.py` names keys the same on every OS
("Ctrl+Alt+Num6"), `core/actions.py` is what a hotkey can do (the old functions
come back there under their old names), `core/hotkeys.py` keeps the OS holding
exactly the profile's chords and runs a press on a worker thread. Old profiles'
hotkeys (Windows virtual-key codes) are read as they are.

How a chord is taken from the OS is the platform's `HotkeyBackend`:

- **linux_kde**: KDE's own shortcut service (kglobalaccel, over D-Bus), no helper
  program; they show in System Settings › Shortcuts › CyanManager. A key KDE
  already uses is left to KDE ("taken"). They are let go when CyanManager exits.
- **windows** (to write): `RegisterHotKey` on a thread of its own, or the old
  KeyboardHotkeys.exe — either way the core does not change.

Hotkeys run as a service (below); `python -m cyanmanager hotkeys` / `actions` list them.

## Services

What keeps running (the old CyanManager's threads): `core/services.py`. A service
is anything with a name, `start()`, `stop()` and `running`; its logic stays in its
own module. The profile's `"services": {"Hotkeys": {"enabled": true}}` says which
run; a profile switch or an on/off from the page starts and stops them at once.
`serve` runs the profile's services (`--no-services`: none); `python -m cyanmanager
services` lists them, `service NAME on|off` sets one in the profile.

import json
import time

import pytest
from fastapi.testclient import TestClient

from cyanmanager.api.server import create_app
from cyanmanager.core.hotkeys import Binding, upgrade_hotkey
from cyanmanager.core.keys import Chord, ChordError, from_windows


def wait_for(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_chord_parse_and_format():
    assert str(Chord.parse("alt + ctrl + num6")) == "Ctrl+Alt+Num6"
    assert str(Chord.parse("Win+f1")) == "Meta+F1"
    assert Chord.parse("Ctrl+Shift+A").slug == "ctrl_shift_a"
    for bad in ("", "Ctrl+", "Ctrl++", "Hyper+A", "Ctrl+Banana"):
        with pytest.raises(ChordError):
            Chord.parse(bad)


def test_old_windows_hotkeys_upgrade():
    assert from_windows(102, 3) == Chord("Num6", frozenset({"Ctrl", "Alt"}))
    assert upgrade_hotkey({"key": 175, "modifiers": 0, "function": "VOLUME_UP"}) == \
        {"keys": "VolumeUp", "action": "VOLUME_UP", "args": {}, "enabled": True}
    assert upgrade_hotkey({"key": 7, "modifiers": 0, "function": "X"})["keys"] == "VK7"


def test_old_profile_hotkeys_read(tmp_path):
    from cyanmanager.core.manager import CyanManager
    from cyanmanager.platform.fake import create
    (tmp_path / "configurations").mkdir()
    (tmp_path / "configurations" / "default.json").write_text(json.dumps(
        {"applications": {}, "hotkeys": [{"key": 112, "modifiers": 2, "function": "ORDER"}]}))
    cm = CyanManager(create(tmp_path))
    assert [b.keys for b in cm.store.list_hotkeys()] == ["Ctrl+F1"]


def test_service_grabs_enabled_known_bindings_and_runs_them(cm):
    backend = cm.platform.hotkeys
    calls = []
    cm.apply_layout = lambda names=None: calls.append(names) or {}
    cm.store.put_hotkeys([
        Binding("Ctrl+Alt+Num6", "ORDER"),
        Binding("Num1", "LIGHTS_ON"),                       # not in this version: not grabbed
        Binding("Num2", "ORDER", enabled=False),
        Binding("Meta+L", "ORDER"),                         # taken by the OS
        Binding("Num3", "ORDER_APP"),                       # missing its argument
    ])
    cm.hotkeys.start()
    try:
        assert set(backend.held.values()) == {"Ctrl+Alt+Num6"}
        st = {b["keys"]: b["status"] for b in cm.hotkeys.describe()}
        assert st == {"Ctrl+Alt+Num6": "active", "Num1": "no_action", "Num2": "off",
                      "Meta+L": "taken", "Num3": "bad_args"}
        assert backend.press("Ctrl+Alt+Num6")
        assert wait_for(lambda: calls == [None])

        # a change of the profile's hotkeys is grabbed at once
        cm.store.put_hotkeys([Binding("F9", "ORDER_APP", {"app": "Firefox"})])
        assert wait_for(lambda: set(backend.held.values()) == {"F9"})
        backend.press("F9")
        assert wait_for(lambda: calls == [None, ["Firefox"]])
    finally:
        cm.hotkeys.stop()
    assert backend.held == {}


def test_api_hotkeys(cm):
    cm.hotkeys.start()
    try:
        c = TestClient(create_app(cm))
        r = c.put("/api/hotkeys", json={"bindings": [{"keys": "ctrl+f2", "action": "SWITCH_DESKTOP",
                                                       "args": {"number": "2"}}]})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["bindings"][0]["keys"] == "Ctrl+F2" and data["bindings"][0]["status"] == "active"
        assert "SWITCH_DESKTOP" in {a["name"] for a in data["actions"]}
        assert c.post("/api/hotkeys/press", json={"keys": "Ctrl+F2"}).json() == {"bindings": 1}
        assert wait_for(lambda: cm.scan().current_desktop == "vd-b")
        assert c.post("/api/hotkeys/run", json={"action": "SWITCH_DESKTOP", "args": {"number": 1}}).status_code == 200
        assert c.post("/api/hotkeys/run", json={"action": "NOPE"}).status_code == 400
    finally:
        cm.hotkeys.stop()

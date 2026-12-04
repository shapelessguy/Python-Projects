import json

import pytest

from cyanmanager.core.models import AppDefinition, Matcher
from cyanmanager.core.store import ProfileError, ProfileStore


def test_scan_with_empty_profile_lists_every_window(cm):
    r = cm.scan()
    assert r.apps == () and len(r.unmatched_windows) == 3
    assert [d.id for d in r.displays] == ["acme-a24-1", "acme-a24-2"]
    assert {w.id: w.display_id for w in r.unmatched_windows} == {"w1": "acme-a24-1", "w2": "acme-a24-2", "w3": "acme-a24-1"}


def test_app_from_window_uses_installed_entry(cm):
    app = cm.app_from_window("w1")
    assert app.name == "Firefox"
    assert app.match == {} and app.launch["linux"].entry == "org.mozilla.firefox"   # its windows come with the entry
    s = {a.name: a for a in cm.scan().apps}["Firefox"]
    assert s.running and s.pids == (100,) and [w.id for w in s.windows] == ["w1"]


def test_app_from_window_without_app_id_is_its_command_line(cm):
    app = cm.app_from_window("w3", name="cyanSync phone")
    assert app.match == {} and app.launch["linux"].command == ["python3", "/home/u/cyanSync/cyanSync.py", "phone"]
    s = {a.name: a for a in cm.scan().apps}["cyanSync phone"]
    assert s.pids == (300,) and [w.id for w in s.windows] == ["w3"]


def test_name_taken(cm):
    cm.app_from_window("w1")
    assert cm.app_from_window("w1", save=False).name == "Firefox (2)"
    with pytest.raises(ProfileError):
        cm.app_from_window("w2", name="Firefox")


def test_store_round_trip_keeps_unknown_keys(tmp_path):
    store = ProfileStore(tmp_path)
    app = AppDefinition("X", match={"linux": Matcher(app_id="x")}, extra={"placements": {"1": {"display": "a"}}})
    store.put_app(app)
    raw = json.loads((tmp_path / "configurations" / "default.json").read_text())
    raw["services"] = {"keep": True}
    (tmp_path / "configurations" / "default.json").write_text(json.dumps(raw))
    store = ProfileStore(tmp_path)
    assert store.get_app("X").extra == {"placements": {"1": {"display": "a"}}}
    store.put_app(store.get_app("X"), old_name="X")
    assert json.loads((tmp_path / "configurations" / "default.json").read_text())["services"] == {"keep": True}


def test_rename_and_profiles(tmp_path):
    store = ProfileStore(tmp_path)
    store.put_app(AppDefinition("A"))
    store.put_app(AppDefinition("B"), old_name="A")
    assert [a.name for a in store.list_apps()] == ["B"]
    store.switch("work")
    assert store.list_apps() == [] and ProfileStore(tmp_path).profile == "work"
    with pytest.raises(ProfileError):
        store.switch("../etc")

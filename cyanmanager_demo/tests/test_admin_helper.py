"""The admin helper (platform/common/admin.py): a real second process over the pipe, started
here without elevation (the OS's prompt is the platform's spawn, not tested here)."""
import subprocess
import sys

import pytest

from cyanmanager.core.models import AppDefinition, LaunchSpec
from cyanmanager.platform.common.admin import AdminHelper, AdminLauncher, Forwarded

HELPER = '''
def helper_main(address, key):
    from cyanmanager.platform.common.admin import serve
    launched = []
    def boom():
        raise ValueError("it broke")
    serve(address, key, {"add": lambda a, b: a + b, "launched": lambda: launched, "boom": boom},
          launched.append)
'''

ALLOWED = LaunchSpec(command=["/usr/bin/tool", "--x"], elevated=True)


@pytest.fixture
def helper(tmp_path):
    (tmp_path / "echo_helper.py").write_text(HELPER)
    procs = []

    def spawn(args):        # as the platforms do, but unelevated and with the test's module folder
        assert args[0] == "-c"
        p = subprocess.Popen([sys.executable, "-c", args[1], str(tmp_path), *args[3:]])
        procs.append(p)
        return lambda: None if p.poll() is None else f"ended ({p.returncode})"
    h = AdminHelper("echo_helper", spawn)
    h.WAIT = 20
    h.procs = procs
    yield h
    h.stop()
    for p in procs:
        p.wait(10)


def test_calls_go_to_the_helper_and_back(helper):
    helper.start([ALLOWED])
    assert helper.running
    assert helper.call("add", 2, b=3) == 5
    with pytest.raises(RuntimeError, match="it broke"):
        helper.call("boom")
    with pytest.raises(RuntimeError, match="does not do"):
        helper.call("rm_rf")


def test_it_starts_only_the_programs_allowed_at_its_start(helper):
    helper.start([ALLOWED, LaunchSpec(command=["/usr/bin/plain"])])
    helper.call("launch", LaunchSpec(command=["/usr/bin/tool", "--x"], elevated=True))
    with pytest.raises(RuntimeError, match="was not marked"):
        helper.call("launch", LaunchSpec(command=["/usr/bin/other"], elevated=True))
    with pytest.raises(RuntimeError, match="was not marked"):   # not elevated: never was allowed
        helper.call("launch", LaunchSpec(command=["/usr/bin/plain"]))
    assert helper.call("launched") == [ALLOWED]


def test_a_program_marked_later_gets_a_new_helper(helper):
    helper.start([ALLOWED])
    helper.launch(ALLOWED)                  # allowed: the same helper
    assert len(helper.procs) == 1
    later = LaunchSpec(command=["/usr/bin/later"], elevated=True)
    helper.launch(later)                    # a new one, the OS asked again
    assert len(helper.procs) == 2
    assert helper.call("launched") == [later]
    helper.procs[0].wait(10)                # the old one ended with its pipe
    helper.launch(ALLOWED)                  # still allowed in the new one
    assert len(helper.procs) == 2


def test_a_program_without_a_helper_starts_one(helper):
    helper.launch(ALLOWED)                  # its start was refused, say: asked again now
    assert helper.running and helper.call("launched") == [ALLOWED]


def test_a_refused_prompt_for_a_new_program_keeps_the_running_helper(helper):
    helper.start([ALLOWED])
    spawn = helper._spawn
    helper._spawn = lambda args: (lambda: "the password prompt was dismissed")
    with pytest.raises(RuntimeError, match="dismissed"):
        helper.launch(LaunchSpec(command=["/usr/bin/later"], elevated=True))
    helper._spawn = spawn
    assert helper.call("add", 1, 2) == 3


def test_stopped_it_ends_and_calls_fail(helper):
    helper.start([ALLOWED])
    helper.stop()
    with pytest.raises(RuntimeError, match="not running"):
        helper.call("add", 1, 1)


def test_it_starts_without_any_program_marked(helper):
    helper.start([])
    assert helper.running and helper.call("add", 1, 1) == 2


def test_a_refused_prompt_is_an_error_at_once():
    h = AdminHelper("nothing", lambda args: (lambda: "the password prompt was dismissed"))
    with pytest.raises(RuntimeError, match="dismissed"):
        h.start([ALLOWED])
    assert not h.running
    with pytest.raises(RuntimeError, match="dismissed"):
        h.call("add", 1, 1)


class Recorder:
    def __init__(self):
        self.calls = []

    def launch(self, spec):
        self.calls.append(("launch", (spec,), {}))

    def call(self, name, *args, **kwargs):
        self.calls.append((name, args, kwargs))
        return "from helper"


class Local:
    def move(self, x):
        return "local move"

    def snapshot(self):
        return "local snapshot"

    def launch(self, spec):
        self.launched = spec


def test_forwarded_sends_only_its_methods():
    rec = Recorder()
    f = Forwarded(Local(), rec, {"move"})
    assert f.move(3) == "from helper" and rec.calls == [("move", (3,), {})]
    assert f.snapshot() == "local snapshot"


def test_admin_launcher_sends_only_elevated_programs():
    rec, local = Recorder(), Local()
    launcher = AdminLauncher(local, rec)
    plain = LaunchSpec(command=["ls"])
    launcher.launch(plain)
    launcher.launch(ALLOWED)
    assert local.launched == plain and rec.calls == [("launch", (ALLOWED,), {})]


def test_manager_allows_the_elevated_programs_of_every_profile(cm):
    class Admin:
        def start(self, allowed):
            self.allowed = list(allowed)

        def stop(self):
            pass
    admin = Admin()
    object.__setattr__(cm.platform, "admin", admin)
    key = cm.platform.key
    cm.store.put_app(AppDefinition("Tool", launch={key: ALLOWED}))
    cm.store.put_app(AppDefinition("Plain", launch={key: LaunchSpec(command=["plain"])}))
    cm.store.switch("other")
    other = LaunchSpec(command=["other"], elevated=True)
    cm.store.put_app(AppDefinition("Other", launch={key: other}))
    cm.store.put_app(AppDefinition("Again", launch={key: ALLOWED}))
    cm.start_admin()
    assert admin.allowed == [other, ALLOWED] or admin.allowed == [ALLOWED, other]
    assert len(admin.allowed) == 2

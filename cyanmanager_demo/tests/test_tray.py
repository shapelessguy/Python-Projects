"""Starting at login (the KDE backend's desktop entry) and the tray's server thread."""
import socket
import urllib.request

import pytest

from cyanmanager.platform.linux_kde.autostart import XdgAutostart, _quoted
from cyanmanager.tray import ServerThread


def test_autostart_entry_written_and_removed(tmp_path):
    a = XdgAutostart(tmp_path / "autostart" / "cyanmanager.desktop")
    assert not a.enabled()
    a.set(True)
    assert a.enabled()
    text = a.path.read_text()
    assert "[Desktop Entry]" in text and "-m cyanmanager tray" in text
    a.set(False)
    assert not a.enabled()
    a.set(False)                # already off: nothing to do


def test_exec_arguments_quoted():
    assert _quoted("/usr/bin/python") == "/usr/bin/python"
    assert _quoted("/home/me/my apps/python") == '"/home/me/my apps/python"'
    assert _quoted('a"b$c') == '"a\\"b\\$c"'


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_server_thread_starts_answers_and_stops(cm):
    port = _free_port()
    server = ServerThread(cm, "127.0.0.1", port)
    server.start(timeout=20)
    with urllib.request.urlopen(server.url + "api/services", timeout=5) as r:
        assert r.status == 200
    server.stop()
    assert not server.thread.is_alive()


def test_server_thread_port_taken_is_an_error(cm):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        server = ServerThread(cm, "127.0.0.1", busy.getsockname()[1])
        with pytest.raises(RuntimeError, match="already running"):
            server.start(timeout=20)

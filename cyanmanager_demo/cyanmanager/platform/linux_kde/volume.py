"""The volume on KDE Plasma: PipeWire's default output through pactl, and our symbol
(common/osd) in place of Plasma's, which is turned off meanwhile (plasmaparc's VolumeOsd
and MuteOsd: Plasma shows its own on the volume keys it handles) and given back after.

pactl's 0..100% is PipeWire's cubic scale, not Windows': the same steps sound a little
different here.
"""
from __future__ import annotations

import logging
import re
import subprocess
import threading

from ..common.osd import OsdProcess
from .borrowed import Borrowed

log = logging.getLogger(__name__)
SINK = "@DEFAULT_SINK@"
PLASMA_OSD = ("VolumeOsd", "MuteOsd")


def _pactl(*args: str) -> str:
    return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5, check=True).stdout


def _plasma(key: str, value: str | None = None) -> str:
    """Read (or write) one of Plasma's audio settings."""
    if value is None:
        return subprocess.run(["kreadconfig6", "--file", "plasmaparc", "--group", "General", "--key", key,
                               "--default", "true"], capture_output=True, text=True, timeout=5).stdout.strip()
    subprocess.run(["kwriteconfig6", "--file", "plasmaparc", "--group", "General", "--key", key,
                    "--type", "bool", value], timeout=5, check=False)
    return value


class KdeVolume:
    def __init__(self, borrowed: Borrowed | None = None):
        # the symbol's window is an X11 one: Wayland lets no window put itself at a place
        self.osd = OsdProcess(env={"QT_QPA_PLATFORM": "xcb"})
        self.borrowed = borrowed or Borrowed()
        self._watch: subprocess.Popen | None = None
        self._last: tuple | None = None
        self.give_back()          # left by a run that crashed

    # ------------------------------------------------------------ the volume

    def level(self) -> float:
        m = re.search(r"(\d+)%", _pactl("get-sink-volume", SINK))
        return int(m.group(1)) / 100 if m else 0.0

    def set_level(self, level: float) -> None:
        _pactl("set-sink-volume", SINK, f"{round(level * 100)}%")

    def muted(self) -> bool:
        return "yes" in _pactl("get-sink-mute", SINK)

    def set_muted(self, muted: bool) -> None:
        _pactl("set-sink-mute", SINK, "1" if muted else "0")

    def device(self) -> str:
        return next((o["name"] for o in self.outputs() if o["default"]), _pactl("get-default-sink").strip())

    def outputs(self) -> list[dict]:
        default = _pactl("get-default-sink").strip()
        out = []
        for block in _pactl("list", "sinks").split("\n\n"):
            name = re.search(r"^\s*Name: (.*)$", block, re.M)
            if not name:
                continue
            desc = re.search(r"^\s*Description: (.*)$", block, re.M)
            sid = name.group(1).strip()
            out.append({"id": sid, "name": desc.group(1).strip() if desc else sid, "default": sid == default})
        return out

    def set_output(self, output_id: str) -> None:
        _pactl("set-default-sink", output_id)

    # ------------------------------------------------------------ the symbol

    def start_display(self) -> None:
        for key in PLASMA_OSD:
            self.borrowed.keep(f"plasmaparc/{key}", _plasma(key))
            _plasma(key, "false")
        self.osd.start()
        self._last = self._read()
        self._watch = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._follow, args=(self._watch,), name="volume-watch", daemon=True).start()

    def stop_display(self) -> None:
        w, self._watch = self._watch, None
        if w is not None:
            w.terminate()
        self.osd.stop()
        self.give_back()

    def give_back(self) -> None:
        for k in self.borrowed.keys("plasmaparc/"):
            _plasma(k.split("/", 1)[1], self.borrowed.get(k))
            self.borrowed.give_back(k)

    def show(self, level: float, muted: bool) -> None:
        self.osd.show(level, muted)

    def _read(self) -> tuple | None:
        try:
            return _pactl("get-default-sink").strip(), self.level(), self.muted()
        except Exception:
            return None

    def _follow(self, proc: subprocess.Popen) -> None:
        """Every change of the default output's volume, whoever makes it (the keys, the
        panel, an application), shows the symbol."""
        for line in proc.stdout:
            if proc is not self._watch:
                break
            if "on sink #" not in line and "on server" not in line:
                continue
            now = self._read()
            if now is None or now == self._last:
                continue
            self._last = now
            self.osd.show(now[1], now[2])

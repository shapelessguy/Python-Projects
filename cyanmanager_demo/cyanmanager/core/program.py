"""An application is the program it runs, as in the old CyanManager (path, arguments,
proc_name): the same description starts it and tells whether it is running.

- a script (python3 foo.py args, or foo.py args): running when an interpreter's command
  line holds that script (same file name; same path when both are absolute) and its
  arguments after it -- so two runs of one script with other arguments are told apart;
- a program (/opt/svp/SVPManager, or an installed entry, whose Exec gives the program):
  running when a process runs that file, or has that name;
- `process` ("Runs as", the old proc_name) names the process when the command does not
  say it: a Start menu entry on Windows, chrome_proxy.exe that runs chrome.exe...

Windows or not: a tray program or a script with no window is still running. What a run
starts is the application's too (a wrapper script's program, a launcher's children).
Pure functions.
"""
from __future__ import annotations

import ntpath
import posixpath
import re
import shlex
from dataclasses import dataclass

from .models import LaunchSpec, ProcessInfo

_INTERPRETER = re.compile(r"^(python|pythonw|py|node|bash|sh|zsh|perl|ruby|pwsh|powershell)(\d+(\.\d+)*)?$")
_SCRIPT_EXT = (".py", ".pyw", ".js", ".sh", ".pl", ".rb", ".ps1")


def _windows(os_key: str) -> bool:
    return os_key == "windows"


def base_name(path: str, os_key: str) -> str:
    """A file's name as process names are compared: no folder; on Windows no .exe, any case."""
    if _windows(os_key):
        b = ntpath.basename(path.replace("/", "\\")).casefold()
        return b[:-4] if b.endswith(".exe") else b
    return posixpath.basename(path)


def _same_path(a: str, b: str, os_key: str) -> bool:
    if _windows(os_key):
        return ntpath.normcase(ntpath.normpath(a.replace("/", "\\"))) == ntpath.normcase(ntpath.normpath(b.replace("/", "\\")))
    return posixpath.normpath(a) == posixpath.normpath(b)


def _absolute(path: str, os_key: str) -> bool:
    return ntpath.isabs(path) if _windows(os_key) else posixpath.isabs(path)


def is_interpreter(path: str, os_key: str) -> bool:
    return bool(_INTERPRETER.match(base_name(path, os_key)))


@dataclass(frozen=True)
class Program:
    exe: str = ""                       # the program's file, when the command gives it
    names: frozenset[str] = frozenset()  # process names (as base_name gives them)
    script: tuple[str, ...] = ()        # a script and its arguments

    @property
    def empty(self) -> bool:
        return not (self.exe or self.names or self.script)


def exec_command(exec_line: str) -> list[str]:
    """An installed entry's Exec= as the command it runs: field codes (%u...) and
    `env VAR=x` dropped; `flatpak run --command=x app` runs x."""
    try:
        words = shlex.split(exec_line)
    except ValueError:
        words = exec_line.split()
    words = [w for w in words if not re.fullmatch(r"%[a-zA-Z]", w)]
    if words and posixpath.basename(words[0]) == "env":
        words = words[1:]
        while words and "=" in words[0] and not words[0].startswith("-"):
            words = words[1:]
    if words and posixpath.basename(words[0]) == "flatpak" and "run" in words:
        cmd = next((w.split("=", 1)[1] for w in words if w.startswith("--command=")), "")
        return [cmd] if cmd else []    # else the window's app id tells it
    return words


def program_of(spec: LaunchSpec, os_key: str, exec_line: str = "") -> Program:
    """What runs when `spec` starts. `exec_line`: the installed entry's Exec, for an entry."""
    cmd = list(spec.command) or ([*exec_command(exec_line), *spec.args] if spec.entry and exec_line else [])
    exe, names, script = "", set(), ()
    if cmd:
        first = cmd[0]
        if is_interpreter(first, os_key):
            rest = cmd[1:]
            while rest and rest[0].startswith("-"):      # python3 -u foo.py
                rest = rest[1:]
            script = tuple(rest)
        elif first.lower().endswith(_SCRIPT_EXT):
            script = tuple(cmd)
        else:
            exe = first if _absolute(first, os_key) else ""
            names.add(base_name(first, os_key))
    if spec.process:
        names = {base_name(spec.process, os_key)}
    return Program(exe=exe, names=frozenset(n for n in names if n), script=script)


def runs(prog: Program, proc: ProcessInfo, os_key: str) -> bool:
    """Whether `proc` is a run of `prog`."""
    if prog.script:
        words = list(proc.cmdline)
        target = prog.script[0]
        for i, w in enumerate(words):
            if base_name(w, os_key) != base_name(target, os_key):
                continue
            if _absolute(w, os_key) and _absolute(target, os_key) and not _same_path(w, target, os_key):
                continue
            after = words[i + 1:]
            if all(a in after for a in prog.script[1:]):
                return True
        return False
    if prog.exe and proc.exe and _same_path(prog.exe, proc.exe, os_key):
        return True
    if prog.exe and proc.cmdline and is_interpreter(proc.cmdline[0], os_key):
        # a wrapper script (/usr/bin/foo is a shell script): its shell runs it
        script = next((w for w in proc.cmdline[1:] if not w.startswith("-")), "")
        if script and _same_path(script, prog.exe, os_key):
            return True
    if prog.names:
        if base_name(proc.name, os_key) in prog.names:
            return True
        if proc.exe and base_name(proc.exe, os_key) in prog.names:
            return True
    return False

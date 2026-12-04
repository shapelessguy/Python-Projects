"""How each OS names files and programs (core.ports.ProgramRules)."""
from __future__ import annotations

import ntpath
import posixpath
import re
import shlex


class PosixRules:
    """Linux: paths as they are, names case-sensitive; an installed entry's command is a
    desktop entry's Exec= (field codes and `env VAR=x` dropped; `flatpak run --command=x app`
    runs x, else it does not say)."""

    def base_name(self, path: str) -> str:
        return posixpath.basename(path)

    def same_path(self, a: str, b: str) -> bool:
        return posixpath.normpath(a) == posixpath.normpath(b)

    def is_absolute(self, path: str) -> bool:
        return posixpath.isabs(path)

    def entry_command(self, command: str) -> list[str]:
        try:
            words = shlex.split(command)
        except ValueError:
            words = command.split()
        words = [w for w in words if not re.fullmatch(r"%[a-zA-Z]", w)]
        if words and posixpath.basename(words[0]) == "env":
            words = words[1:]
            while words and "=" in words[0] and not words[0].startswith("-"):
                words = words[1:]
        if words and posixpath.basename(words[0]) == "flatpak" and "run" in words:
            cmd = next((w.split("=", 1)[1] for w in words if w.startswith("--command=")), "")
            return [cmd] if cmd else []
        return words


class WindowsRules:
    """Windows: either slash, any case, a program's name without .exe; an installed entry
    (a Start menu app) gives as its command the program file it runs, when it has one."""

    @staticmethod
    def _norm(path: str) -> str:
        return path.replace("/", "\\")

    def base_name(self, path: str) -> str:
        b = ntpath.basename(self._norm(path)).casefold()
        return b[:-4] if b.endswith(".exe") else b

    def same_path(self, a: str, b: str) -> bool:
        return ntpath.normcase(ntpath.normpath(self._norm(a))) == ntpath.normcase(ntpath.normpath(self._norm(b)))

    def is_absolute(self, path: str) -> bool:
        return ntpath.isabs(self._norm(path))

    def entry_command(self, command: str) -> list[str]:
        return [command] if command else []

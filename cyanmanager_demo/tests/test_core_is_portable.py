"""The core must run unchanged on every OS: no OS, hardware, GUI or web library in it."""
import ast
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "cyanmanager" / "core"
FORBIDDEN = {
    "ctypes", "winreg", "win32api", "win32gui", "win32process", "win32con", "pywintypes", "pythoncom",
    "wmi", "comtypes", "pycaw", "pywinctl", "dbus_next", "dbus_fast", "jeepney", "subprocess", "psutil",
    "PySide6", "PyQt5", "PyQt6", "fastapi", "uvicorn", "keyboard", "mouse", "sounddevice", "screeninfo",
    "cyanmanager.platform", "cyanmanager.api",
}


def imports(path: Path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module


def test_core_imports_nothing_os_specific():
    bad = []
    for path in CORE.rglob("*.py"):
        for name in imports(path):
            if any(name == f or name.startswith(f + ".") for f in FORBIDDEN):
                bad.append(f"{path.name}: {name}")
    assert not bad, "OS-specific imports in core/: " + ", ".join(bad)

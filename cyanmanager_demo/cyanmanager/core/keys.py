"""Key chords, by name, the same on every OS: "Ctrl+Alt+Num6", "Meta+F1", "VolumeUp".

A profile stores chords as these strings; each platform turns a name into its own
key code (Qt keys for KDE, virtual-key codes for Windows). WINDOWS_VK is here and
not in the Windows backend because the old profiles stored those codes: reading
them is the core's job, on any OS.
"""
from __future__ import annotations

from dataclasses import dataclass

MODIFIERS = ("Ctrl", "Alt", "Shift", "Meta")
_MOD_ALIASES = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift",
                "meta": "Meta", "win": "Meta", "super": "Meta", "cmd": "Meta"}

KEYS: tuple[str, ...] = (
    *(chr(c) for c in range(ord("A"), ord("Z") + 1)),
    *(str(n) for n in range(10)),
    *(f"F{n}" for n in range(1, 25)),
    *(f"Num{n}" for n in range(10)),
    "NumAdd", "NumSubtract", "NumMultiply", "NumDivide", "NumDecimal", "NumEnter",
    "Space", "Enter", "Tab", "Escape", "Backspace", "Insert", "Delete", "Home", "End", "PageUp", "PageDown",
    "Left", "Right", "Up", "Down", "Print", "Pause", "ScrollLock",
    "VolumeUp", "VolumeDown", "VolumeMute", "MediaPlay", "MediaStop", "MediaNext", "MediaPrevious",
    "Minus", "Equal", "Comma", "Period", "Slash", "Semicolon", "Quote", "BracketLeft", "BracketRight",
    "Backslash", "Backquote",
)
_KEY_LOOKUP = {k.casefold(): k for k in KEYS}


class ChordError(ValueError):
    pass


@dataclass(frozen=True)
class Chord:
    key: str
    modifiers: frozenset[str] = frozenset()

    @classmethod
    def parse(cls, text: str) -> "Chord":
        parts = text.replace(" ", "").split("+")
        if not all(parts):                        # "", "Ctrl+", "Ctrl++"
            raise ChordError(f"not a key chord: {text!r}")
        *mods, key = parts
        canon = set()
        for m in mods:
            name = _MOD_ALIASES.get(m.casefold())
            if name is None:
                raise ChordError(f"unknown modifier {m!r} in {text!r}")
            canon.add(name)
        k = _KEY_LOOKUP.get(key.casefold())
        if k is None:
            raise ChordError(f"unknown key {key!r} in {text!r}")
        return cls(k, frozenset(canon))

    def __str__(self) -> str:
        return "+".join([*(m for m in MODIFIERS if m in self.modifiers), self.key])

    @property
    def slug(self) -> str:
        """A name for it made of [a-z0-9_]: an id the OS can store."""
        return str(self).lower().replace("+", "_")


# The Windows virtual-key code of each key (NumEnter has none of its own: it is Enter).
WINDOWS_VK: dict[str, int] = {
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(n): 0x30 + n for n in range(10)},
    **{f"F{n}": 0x6F + n for n in range(1, 25)},
    **{f"Num{n}": 0x60 + n for n in range(10)},
    "NumMultiply": 0x6A, "NumAdd": 0x6B, "NumSubtract": 0x6D, "NumDecimal": 0x6E, "NumDivide": 0x6F,
    "Space": 0x20, "Enter": 0x0D, "Tab": 0x09, "Escape": 0x1B, "Backspace": 0x08, "Insert": 0x2D,
    "Delete": 0x2E, "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22,
    "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28, "Print": 0x2C, "Pause": 0x13, "ScrollLock": 0x91,
    "VolumeMute": 0xAD, "VolumeDown": 0xAE, "VolumeUp": 0xAF,
    "MediaNext": 0xB0, "MediaPrevious": 0xB1, "MediaStop": 0xB2, "MediaPlay": 0xB3,
    "Semicolon": 0xBA, "Equal": 0xBB, "Comma": 0xBC, "Minus": 0xBD, "Period": 0xBE, "Slash": 0xBF,
    "Backquote": 0xC0, "BracketLeft": 0xDB, "Backslash": 0xDC, "BracketRight": 0xDD, "Quote": 0xDE,
}
_VK_NAME = {vk: name for name, vk in WINDOWS_VK.items()}
# RegisterHotKey's modifier bits
WINDOWS_MOD = {"Alt": 1, "Ctrl": 2, "Shift": 4, "Meta": 8}


def from_windows(vk: int, mods: int) -> Chord:
    name = _VK_NAME.get(int(vk))
    if name is None:
        raise ChordError(f"no key for Windows virtual-key code {vk}")
    return Chord(name, frozenset(m for m, bit in WINDOWS_MOD.items() if int(mods) & bit))

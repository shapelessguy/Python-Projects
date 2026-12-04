"""What a hotkey (and later the API, the phone, the LLM) can make CyanManager do.

An action is logic: it calls the manager, which reaches the OS only through the
platform's ports. The old CyanManager's functions come back here one by one, under
the same names (ORDER, VOLUME_UP, LIGHTS_ON...), so the old profiles' hotkeys work
as each arrives; until then a binding to one is kept, and shown as not available.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from .manager import CyanManager


@dataclass(frozen=True)
class Param:
    name: str
    type: str = "string"          # "string", "integer" or "number"
    description: str = ""
    required: bool = True

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.type, "description": self.description, "required": self.required}


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    run: Callable[["CyanManager", dict], Any] = field(repr=False)
    params: tuple[Param, ...] = ()

    def check(self, args: dict) -> dict:
        """The arguments, converted to their types; ValueError if one is missing or wrong."""
        out = {}
        for p in self.params:
            v = args.get(p.name)
            if v is None or v == "":
                if p.required:
                    raise ValueError(f"{self.name} needs {p.name}")
                continue
            try:
                out[p.name] = (int(v) if p.type == "integer" else float(v) if p.type == "number" else str(v))
            except (TypeError, ValueError):
                raise ValueError(f"{self.name}: {p.name} must be a {p.type}")
        return out

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description, "params": [p.to_dict() for p in self.params]}


def default_actions() -> dict[str, Action]:
    actions = [
        Action("ORDER", "Put every application of the layout where it is saved (Apply layout).",
               lambda cm, a: cm.apply_layout()),
        Action("ORDER_APP", "Put one application where the layout saves it.",
               lambda cm, a: cm.apply_layout([a["app"]]),
               (Param("app", description="the application's name in the profile"),)),
        Action("SAVE_LAYOUT", "Save where every running application of the profile is now.",
               lambda cm, a: cm.capture_layout()),
        Action("SWITCH_DESKTOP", "Go to a virtual desktop.",
               lambda cm, a: cm.switch_desktop(a["number"]),
               (Param("number", "integer", "the desktop's number, as in Ctrl+F<number>"),)),
        Action("PRIMARY_SCREEN", "Make a screen the primary one: the first of the list that is connected.",
               lambda cm, a: cm.set_primary(a["screens"]),
               (Param("screens", description="screens by priority, comma separated (name, id or port)"),)),
        Action("SWITCH_PROFILE", "Switch to another profile.",
               lambda cm, a: cm.store.switch(a["profile"]),
               (Param("profile", description="the profile's name"),)),
    ]
    return {a.name: a for a in actions}

"""Keymap loader.

Parses a YAML file like ``configs/default_keymap.yaml`` into a `KeyMap`
object that the keyboard listener can query: "given this pynput key event,
which controller-state fields should change?"

The schema is intentionally tiny — see the comments in
``configs/default_keymap.yaml``.

Importing this module does NOT import pynput. Key strings are kept as plain
strings; the listener resolves them against actual pynput Key/KeyCode objects
at runtime. This lets the unit tests run on machines without an X server.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml

from .controller_state import BUTTON_FIELDS

DPadDir = Literal["up", "down", "left", "right"]
StickDir = Literal["up", "down", "left", "right"]
_DPAD_DIRS: frozenset[str] = frozenset(("up", "down", "left", "right"))


@dataclass(frozen=True)
class KeyMap:
    """Resolved keymap. All dict values are lower-snake field names."""

    # key-string → button field on ControllerState (e.g. "j" → "b")
    buttons: dict[str, str] = field(default_factory=dict)
    # key-string → "up"/"down"/"left"/"right"
    dpad: dict[str, DPadDir] = field(default_factory=dict)
    # key-string → "up"/"down"/"left"/"right"  (left analog stick)
    left_stick: dict[str, StickDir] = field(default_factory=dict)
    # key-string → "up"/"down"/"left"/"right"  (right analog stick)
    right_stick: dict[str, StickDir] = field(default_factory=dict)

    def all_keys(self) -> set[str]:
        """Every key-string this map cares about. Useful for the listener."""
        return (
            set(self.buttons)
            | set(self.dpad)
            | set(self.left_stick)
            | set(self.right_stick)
        )


MOUSE_DEFAULTS = {"mouse.left": "a", "mouse.right": "b",
                  "mouse.forward": "x", "mouse.back": "y"}


def add_mouse_defaults(keymap: KeyMap) -> KeyMap:
    """Bind clicks to A/B and side buttons to X/Y unless the file binds them itself."""
    bound = keymap.all_keys()
    for key, button in MOUSE_DEFAULTS.items():
        if key not in bound:
            keymap.buttons[key] = button
    return keymap


def load_keymap(path: str | Path) -> KeyMap:
    """Read a YAML keymap file and validate it. Raises ValueError on issues."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: top-level must be a mapping")

    buttons = _validate_section(
        raw.get("buttons", {}), path, "buttons",
        legal_values=set(BUTTON_FIELDS),
    )
    dpad = _validate_section(
        raw.get("dpad", {}), path, "dpad",
        legal_values=_DPAD_DIRS,
    )
    left_stick = _validate_section(
        raw.get("left_stick", {}), path, "left_stick",
        legal_values=_DPAD_DIRS,
    )
    right_stick = _validate_section(
        raw.get("right_stick", {}), path, "right_stick",
        legal_values=_DPAD_DIRS,
    )
    return KeyMap(buttons=buttons, dpad=dpad,
                  left_stick=left_stick, right_stick=right_stick)


def _validate_section(
    section: object, path: Path, name: str, *, legal_values: set[str] | frozenset[str],
) -> dict[str, str]:
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise ValueError(f"{path}: '{name}' must be a mapping, got {type(section).__name__}")
    out: dict[str, str] = {}
    for key, value in section.items():
        if not isinstance(key, str):
            raise ValueError(f"{path}: '{name}' key {key!r} must be a string")
        if not isinstance(value, str):
            raise ValueError(f"{path}: '{name}.{key}' value must be a string, got {type(value).__name__}")
        if value not in legal_values:
            raise ValueError(
                f"{path}: '{name}.{key}' = {value!r} is not one of {sorted(legal_values)}"
            )
        out[key] = value
    return out

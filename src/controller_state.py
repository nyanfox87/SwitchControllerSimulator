"""Pro Controller state model.

Pure-python data: every Pro Controller button + the two analog sticks. No
Bluetooth, no IO, no threading deps beyond ``threading.RLock``. The keyboard /
GPIO listener layer mutates an instance of this class; the BT layer reads it
and emits HID input reports.

Stick values are normalised to [-1.0, 1.0] in this layer (positive Y is up,
positive X is right). Conversion to nxbt's raw range happens at the boundary
in `to_nxbt_state()`.

D-pad is four independent booleans because the Pro Controller hat switch
supports diagonals (Up+Right, Down+Left, etc.). Opposing pairs (Up+Down or
Left+Right) are physically impossible on real hardware; we don't enforce that
here — the input layer decides whether to cancel or pass through.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Literal

DPadDir = Literal["up", "down", "left", "right"]

# Every Pro Controller face/shoulder/system button + d-pad + stick clicks.
# Lower-snake names so they can be used directly as keymap targets in YAML.
BUTTON_FIELDS: tuple[str, ...] = (
    "a", "b", "x", "y",
    "l", "r", "zl", "zr",
    "minus", "plus",
    "home", "capture",
    "l_stick_press", "r_stick_press",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
)


def _clamp(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


@dataclass
class ControllerState:
    """Mutable, thread-safe Pro Controller state."""

    # Face & shoulder buttons.
    a: bool = False
    b: bool = False
    x: bool = False
    y: bool = False
    l: bool = False
    r: bool = False
    zl: bool = False
    zr: bool = False
    # System buttons.
    minus: bool = False
    plus: bool = False
    home: bool = False
    capture: bool = False
    # Stick clicks.
    l_stick_press: bool = False
    r_stick_press: bool = False
    # D-pad: four independent booleans (diagonals legal; opposing pairs not enforced).
    dpad_up: bool = False
    dpad_down: bool = False
    dpad_left: bool = False
    dpad_right: bool = False
    # Analog sticks: normalised [-1.0, 1.0]. (0, 0) is centred.
    l_stick: tuple[float, float] = (0.0, 0.0)
    r_stick: tuple[float, float] = (0.0, 0.0)

    # Mouse input, kept apart so it never cancels keys held on the right stick.
    mouse_stick: tuple[float, float] = (0.0, 0.0)

    _lock: RLock = field(default_factory=RLock, repr=False, compare=False)

    # ----- mutators (thread-safe) -----

    def set_button(self, name: str, pressed: bool) -> None:
        if name not in BUTTON_FIELDS:
            raise KeyError(f"unknown button: {name!r}")
        with self._lock:
            setattr(self, name, bool(pressed))

    def set_dpad(self, direction: DPadDir, pressed: bool) -> None:
        field_name = f"dpad_{direction}"
        if field_name not in BUTTON_FIELDS:
            raise ValueError(f"invalid dpad direction: {direction!r}")
        with self._lock:
            setattr(self, field_name, bool(pressed))

    def set_stick(self, side: Literal["l", "r"], x: float, y: float) -> None:
        if side not in ("l", "r"):
            raise ValueError(f"invalid stick side: {side!r}")
        with self._lock:
            value = (_clamp(float(x)), _clamp(float(y)))
            if side == "l":
                self.l_stick = value
            else:
                self.r_stick = value

    def set_mouse_stick(self, x: float, y: float) -> None:
        with self._lock:
            self.mouse_stick = (_clamp(float(x)), _clamp(float(y)))

    @property
    def effective_r_stick(self) -> tuple[float, float]:
        """The mouse wins while it is moving; otherwise keys / drag apply."""
        with self._lock:
            return self.mouse_stick if self.mouse_stick != (0.0, 0.0) else self.r_stick

    def reset(self) -> None:
        """Release everything. Useful between scripted sequences."""
        with self._lock:
            for f in BUTTON_FIELDS:
                setattr(self, f, False)
            self.l_stick = (0.0, 0.0)
            self.r_stick = (0.0, 0.0)
            self.mouse_stick = (0.0, 0.0)

    # ----- snapshot for the BT layer -----

    def to_nxbt_state(self) -> dict:
        """Render a snapshot in the dict shape nxbt's `set_controller_input` wants.

        Reference: nxbt.controller.controller_protocol.DEFAULT_CONTROLLER_STATES.
        Stick X/Y here are the normalised [-1.0, 1.0] form; nxbt's
        `set_controller_input` accepts that form via the `X_VALUE` / `Y_VALUE`
        keys when given as floats, scaling internally to the 12-bit HID range.
        """
        with self._lock:
            return {
                "Y": self.y,
                "X": self.x,
                "B": self.b,
                "A": self.a,
                "JCL_SR": False,
                "JCL_SL": False,
                "R": self.r,
                "ZR": self.zr,
                "MINUS": self.minus,
                "PLUS": self.plus,
                "R_STICK_PRESS": self.r_stick_press,
                "L_STICK_PRESS": self.l_stick_press,
                "HOME": self.home,
                "CAPTURE": self.capture,
                "DPAD_DOWN": self.dpad_down,
                "DPAD_UP": self.dpad_up,
                "DPAD_RIGHT": self.dpad_right,
                "DPAD_LEFT": self.dpad_left,
                "JCR_SR": False,
                "JCR_SL": False,
                "L": self.l,
                "ZL": self.zl,
                "L_STICK": {
                    "X_VALUE": self.l_stick[0] * 100,
                    "Y_VALUE": self.l_stick[1] * 100,
                    "PRESSED": self.l_stick_press,
                },
                "R_STICK": {
                    "X_VALUE": self.effective_r_stick[0] * 100,
                    "Y_VALUE": self.effective_r_stick[1] * 100,
                    "PRESSED": self.r_stick_press,
                },
            }

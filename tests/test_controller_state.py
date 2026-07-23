"""Unit tests for src.controller_state. No BT, no pynput."""

from __future__ import annotations

import pytest

from src.controller_state import BUTTON_FIELDS, ControllerState


def test_default_state_is_neutral() -> None:
    s = ControllerState()
    snap = s.to_nxbt_state()
    # All boolean fields default False.
    for k, v in snap.items():
        if k in ("L_STICK", "R_STICK"):
            continue
        assert v is False, f"{k} should default False, got {v!r}"
    # Sticks centred.
    assert snap["L_STICK"]["X_VALUE"] == 0.0
    assert snap["L_STICK"]["Y_VALUE"] == 0.0
    assert snap["R_STICK"]["X_VALUE"] == 0.0
    assert snap["R_STICK"]["Y_VALUE"] == 0.0


@pytest.mark.parametrize("field", BUTTON_FIELDS)
def test_set_button_round_trip(field: str) -> None:
    s = ControllerState()
    s.set_button(field, True)
    assert getattr(s, field) is True
    s.set_button(field, False)
    assert getattr(s, field) is False


def test_set_button_rejects_unknown() -> None:
    s = ControllerState()
    with pytest.raises(KeyError):
        s.set_button("foo", True)


def test_dpad_diagonal_is_legal() -> None:
    s = ControllerState()
    s.set_dpad("up", True)
    s.set_dpad("right", True)
    snap = s.to_nxbt_state()
    assert snap["DPAD_UP"] is True
    assert snap["DPAD_RIGHT"] is True
    assert snap["DPAD_DOWN"] is False
    assert snap["DPAD_LEFT"] is False


def test_set_dpad_rejects_invalid_direction() -> None:
    s = ControllerState()
    with pytest.raises(ValueError):
        s.set_dpad("nowhere", True)  # type: ignore[arg-type]


def test_stick_clamping() -> None:
    s = ControllerState()
    s.set_stick("l", 5.0, -7.0)
    assert s.l_stick == (1.0, -1.0)
    s.set_stick("r", -2.0, 0.5)
    assert s.r_stick == (-1.0, 0.5)


def test_stick_unknown_side_rejected() -> None:
    s = ControllerState()
    with pytest.raises(ValueError):
        s.set_stick("middle", 0, 0)  # type: ignore[arg-type]


def test_reset_clears_everything() -> None:
    s = ControllerState()
    s.set_button("a", True)
    s.set_button("zr", True)
    s.set_dpad("left", True)
    s.set_stick("l", 0.7, -0.3)
    s.set_stick("r", -0.4, 0.9)
    s.reset()
    snap = s.to_nxbt_state()
    for k, v in snap.items():
        if k in ("L_STICK", "R_STICK"):
            assert v["X_VALUE"] == 0.0 and v["Y_VALUE"] == 0.0
            assert v["PRESSED"] is False
        else:
            assert v is False, f"{k} not reset"


def test_to_nxbt_state_button_alignment() -> None:
    """Each of our button fields surfaces in the right uppercase nxbt key."""
    cases = {
        "a": "A", "b": "B", "x": "X", "y": "Y",
        "l": "L", "r": "R", "zl": "ZL", "zr": "ZR",
        "minus": "MINUS", "plus": "PLUS",
        "home": "HOME", "capture": "CAPTURE",
        "l_stick_press": "L_STICK_PRESS",
        "r_stick_press": "R_STICK_PRESS",
        "dpad_up": "DPAD_UP", "dpad_down": "DPAD_DOWN",
        "dpad_left": "DPAD_LEFT", "dpad_right": "DPAD_RIGHT",
    }
    for field, nxbt_key in cases.items():
        s = ControllerState()
        s.set_button(field, True) if field.startswith("dpad_") is False else None
        if field.startswith("dpad_"):
            s.set_dpad(field[len("dpad_"):], True)  # type: ignore[arg-type]
        else:
            s.set_button(field, True)
        snap = s.to_nxbt_state()
        assert snap[nxbt_key] is True, f"{field} → {nxbt_key} not set"

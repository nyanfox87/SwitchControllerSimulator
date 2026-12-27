from pathlib import Path

from src.controller_state import ControllerState
from src.keymap import KeyMap, add_mouse_defaults, load_keymap
from src.mouse_input import MouseStick


def test_direction_and_recentre():
    state = ControllerState()
    stick = MouseStick(state)
    stick.move(100, -100)
    stick.update()
    x, y = state.effective_r_stick
    assert x > 0 and y > 0
    assert x * x + y * y <= 1.0001
    for _ in range(20):
        stick.update()
    assert state.effective_r_stick == (0.0, 0.0)


def test_held_key_survives_mouse_movement():
    state = ControllerState()
    stick = MouseStick(state)
    state.set_stick("r", -1, 0)
    stick.move(100, 0)
    stick.update()
    assert state.effective_r_stick[0] > 0
    for _ in range(20):
        stick.update()
    assert state.effective_r_stick == (-1.0, 0.0)


def test_goat_keymap_binds_mouse_buttons():
    km = load_keymap(Path(__file__).parents[1] / "configs" / "goat_sim.yaml")
    assert km.buttons["mouse.left"] == "a"
    assert km.buttons["mouse.right"] == "b"
    assert km.dpad["wheel.up"] == "up"


def test_mouse_defaults_do_not_override_the_file():
    km = add_mouse_defaults(KeyMap(buttons={"mouse.left": "zr"}))
    assert km.buttons == {"mouse.left": "zr", "mouse.right": "b",
                          "mouse.forward": "x", "mouse.back": "y"}

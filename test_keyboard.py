"""Keyboard input diagnostic — run this to verify key events reach the controller.

Run without sudo to test the pynput/X11 backend (needs graphical session):
    source .venv/bin/activate
    python test_keyboard.py

Run with sudo (evdev backend, works headless):
    sudo .venv/bin/python test_keyboard.py

Press keys and watch the output. Esc to quit.
"""
import logging
import os
import sys
import time

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

sys.path.insert(0, os.path.dirname(__file__))
from src.controller_state import ControllerState
from src.keymap import load_keymap
from src.keyboard_input import KeyboardController, _has_display

keymap_path = os.path.join(os.path.dirname(__file__), "configs", "default_keymap.yaml")
keymap = load_keymap(keymap_path)
state = ControllerState()

print(f"DISPLAY       = {os.environ.get('DISPLAY', '(not set)')!r}")
print(f"WAYLAND       = {os.environ.get('WAYLAND_DISPLAY', '(not set)')!r}")
print(f"Backend       = {'pynput' if _has_display() else 'evdev'}")
print(f"UID           = {os.getuid()} ({'root' if os.getuid() == 0 else 'non-root'})")
print()
print("Press keys (Ctrl+C to quit)...")
print()

kbd = KeyboardController(state, keymap)
kbd.start()

prev = None
try:
    while True:
        snap = state.to_nxbt_state()
        if snap != prev:
            print(f"  {snap}")
            prev = snap
        time.sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    kbd.stop()
    print("Stopped.")

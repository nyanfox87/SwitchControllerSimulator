"""Keyboard listener that mutates a shared ControllerState.

Two backends are supported and selected automatically:

- **pynput / X11** — used when ``$DISPLAY`` or ``$WAYLAND_DISPLAY`` is set.
  Requires an X or Wayland session; works in any graphical terminal.

- **evdev** — used when no display variable is set (headless TTY, ``sudo``
  without ``-E``, SSH without X forwarding).  Reads directly from
  ``/dev/input/event*``; requires root or membership in the ``input`` group.

The public API is identical for both: ``start()`` / ``stop()``.
"""

from __future__ import annotations

import math
import os
import select
import threading
from threading import RLock
from typing import Iterable

from .controller_state import ControllerState
from .keymap import KeyMap


# ---------------------------------------------------------------------------
# Key-string helpers shared by both backends
# ---------------------------------------------------------------------------

# evdev KEY_* name → our YAML key string
_EVDEV_TO_KEY: dict[str, str] = {}

def _build_evdev_map() -> None:
    """Populate _EVDEV_TO_KEY from evdev.ecodes at import time."""
    try:
        import evdev.ecodes as ec  # type: ignore[import-untyped]
    except ImportError:
        return
    # Letters a–z
    for ch in "abcdefghijklmnopqrstuvwxyz":
        name = f"KEY_{ch.upper()}"
        if hasattr(ec, name):
            _EVDEV_TO_KEY[getattr(ec, name)] = ch
    # Digits 0–9
    for d in "0123456789":
        name = f"KEY_{d}"
        if hasattr(ec, name):
            _EVDEV_TO_KEY[getattr(ec, name)] = d
    # Special keys — map to pynput's Key.name style ("key.xxx")
    specials = {
        "KEY_SPACE":     "key.space",
        "KEY_ENTER":     "key.enter",
        "KEY_TAB":       "key.tab",
        "KEY_ESC":       "key.esc",
        "KEY_LEFTSHIFT": "key.shift_l",
        "KEY_RIGHTSHIFT":"key.shift_r",
        "KEY_LEFTCTRL":  "key.ctrl_l",
        "KEY_RIGHTCTRL": "key.ctrl_r",
        "KEY_LEFTALT":   "key.alt_l",
        "KEY_RIGHTALT":  "key.alt_r",
        "KEY_UP":        "key.up",
        "KEY_DOWN":      "key.down",
        "KEY_LEFT":      "key.left",
        "KEY_RIGHT":     "key.right",
        "KEY_HOME":      "key.home",
        "KEY_END":       "key.end",
        "KEY_DELETE":    "key.delete",
        "KEY_PAGEDOWN":  "key.page_down",
        "KEY_PAGEUP":    "key.page_up",
        "KEY_INSERT":    "key.insert",
        "KEY_BACKSPACE": "key.backspace",
        **{f"KEY_F{i}": f"key.f{i}" for i in range(1, 13)},
    }
    for evname, our_name in specials.items():
        if hasattr(ec, evname):
            _EVDEV_TO_KEY[getattr(ec, evname)] = our_name

_build_evdev_map()


def _has_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


# ---------------------------------------------------------------------------
# Shared routing logic (used by both backends)
# ---------------------------------------------------------------------------

class _BaseController:
    def __init__(self, state: ControllerState, keymap: KeyMap) -> None:
        self._state = state
        self._keymap = keymap
        self._lock = RLock()
        self._left_held: set[str] = set()
        self._right_held: set[str] = set()
        self._held_keys: set[str] = set()

    def _on_press(self, key_string: str | None) -> None:
        if key_string is None:
            return
        with self._lock:
            if key_string in self._held_keys:
                return
            self._held_keys.add(key_string)
        self._apply(key_string, pressed=True)

    def _on_release(self, key_string: str | None) -> None:
        if key_string is None:
            return
        with self._lock:
            if key_string not in self._held_keys:
                return
            self._held_keys.discard(key_string)
        self._apply(key_string, pressed=False)

    def _apply(self, key_string: str, *, pressed: bool) -> None:
        km = self._keymap
        button = km.buttons.get(key_string)
        if button is not None:
            self._state.set_button(button, pressed)
        dpad_dir = km.dpad.get(key_string)
        if dpad_dir is not None:
            self._state.set_dpad(dpad_dir, pressed)
        l_dir = km.left_stick.get(key_string)
        if l_dir is not None:
            self._update_stick("l", l_dir, pressed)
        r_dir = km.right_stick.get(key_string)
        if r_dir is not None:
            self._update_stick("r", r_dir, pressed)

    def _update_stick(self, side: str, direction: str, pressed: bool) -> None:
        with self._lock:
            held = self._left_held if side == "l" else self._right_held
            if pressed:
                held.add(direction)
            else:
                held.discard(direction)
            x, y = _resolve_stick_vector(held)
        self._state.set_stick(side, x, y)  # type: ignore[arg-type]

    def _release_all(self) -> None:
        self._state.reset()
        with self._lock:
            self._left_held.clear()
            self._right_held.clear()
            self._held_keys.clear()


# ---------------------------------------------------------------------------
# pynput backend (needs $DISPLAY or $WAYLAND_DISPLAY)
# ---------------------------------------------------------------------------

class _PynputController(_BaseController):
    def __init__(self, state: ControllerState, keymap: KeyMap) -> None:
        super().__init__(state, keymap)
        from pynput import keyboard  # type: ignore[import-untyped]
        self._kb = keyboard
        self._listener = None

    def start(self) -> None:
        self._listener = self._kb.Listener(
            on_press=self._pynput_press,
            on_release=self._pynput_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None
        self._release_all()

    def _pynput_press(self, key) -> None:
        self._on_press(_pynput_key_to_string(key, self._kb))

    def _pynput_release(self, key) -> None:
        self._on_release(_pynput_key_to_string(key, self._kb))


def _pynput_key_to_string(key, kb_module) -> str | None:
    if isinstance(key, kb_module.KeyCode):
        ch = key.char
        return ch.lower() if ch else None
    if isinstance(key, kb_module.Key):
        # pynput on Linux reports left Shift/Ctrl/Alt without the "_l".
        name = {"shift": "shift_l", "ctrl": "ctrl_l", "alt": "alt_l"}.get(key.name, key.name)
        return f"key.{name}"
    return None


# ---------------------------------------------------------------------------
# evdev backend (headless / no display / sudo without -E)
# ---------------------------------------------------------------------------

class _EvdevController(_BaseController):
    """Reads raw keyboard events from all /dev/input/event* keyboard nodes."""

    EV_KEY = 1
    KEY_PRESS = 1
    KEY_RELEASE = 0

    def __init__(self, state: ControllerState, keymap: KeyMap) -> None:
        super().__init__(state, keymap)
        self._stop_r, self._stop_w = os.pipe()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        os.write(self._stop_w, b"\x00")
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None
        self._release_all()

    def _run(self) -> None:
        try:
            import evdev  # type: ignore[import-untyped]
        except ImportError:
            import logging
            logging.getLogger(__name__).error(
                "evdev not installed and no display found — keyboard will not work."
            )
            return

        devices = self._open_keyboards(evdev)
        if not devices:
            import logging
            logging.getLogger(__name__).error(
                "No keyboard devices found in /dev/input/. "
                "Try running as root or add yourself to the 'input' group."
            )
            return

        fds = {dev.fd: dev for dev in devices}
        stop_fd = self._stop_r

        try:
            while True:
                readable, _, _ = select.select(
                    list(fds.keys()) + [stop_fd], [], []
                )
                if stop_fd in readable:
                    break
                for fd in readable:
                    if fd not in fds:
                        continue
                    dev = fds[fd]
                    try:
                        for event in dev.read():
                            if event.type != self.EV_KEY:
                                continue
                            key_str = _EVDEV_TO_KEY.get(event.code)
                            if event.value == self.KEY_PRESS:
                                self._on_press(key_str)
                            elif event.value == self.KEY_RELEASE:
                                self._on_release(key_str)
                    except OSError:
                        fds.pop(fd, None)
        finally:
            for dev in devices:
                try:
                    dev.close()
                except Exception:
                    pass

    @staticmethod
    def _open_keyboards(evdev) -> list:
        """Return all evdev devices that look like keyboards."""
        devices = []
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                keys = caps.get(evdev.ecodes.EV_KEY, [])
                # Must have letter keys to qualify as a keyboard
                if evdev.ecodes.KEY_A in keys and evdev.ecodes.KEY_Z in keys:
                    devices.append(dev)
            except (PermissionError, OSError):
                pass
        return devices


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class KeyboardController:
    """Auto-selects pynput (display session) or evdev (headless/sudo)."""

    def __init__(self, state: ControllerState, keymap: KeyMap,
                 global_capture: bool = False) -> None:
        import logging
        log = logging.getLogger(__name__)
        if global_capture:
            log.info("Keyboard backend: evdev (--global, works in any window)")
            self._impl: _BaseController = _EvdevController(state, keymap)
        elif _has_display():
            log.info("Keyboard backend: pynput (display session detected)")
            self._impl = _PynputController(state, keymap)
        else:
            log.info(
                "Keyboard backend: evdev (no display — reading /dev/input directly). "
                "Requires root or 'input' group membership."
            )
            self._impl = _EvdevController(state, keymap)

    def start(self) -> None:
        self._impl.start()

    def stop(self) -> None:
        self._impl.stop()


def _resolve_stick_vector(held: Iterable[str]) -> tuple[float, float]:
    held = set(held)
    dx = (1 if "right" in held else 0) - (1 if "left" in held else 0)
    dy = (1 if "up" in held else 0) - (1 if "down" in held else 0)
    if dx == 0 and dy == 0:
        return (0.0, 0.0)
    length = math.hypot(dx, dy)
    return (dx / length, dy / length)

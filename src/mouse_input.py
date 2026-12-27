"""Mouse → right analog stick.

A mouse reports movement; a stick reports how far it is pushed. So mouse
*speed* becomes stick deflection: move faster to turn faster, stop to centre.

``MouseStick`` is the pure conversion (used by both input modes).
``EvdevMouse`` feeds it from /dev/input (keyboard mode). Reading raw movement
works on X11, Wayland and a bare TTY, and never stops at a screen edge.
"""

from __future__ import annotations

import logging
import math
import os
import select
import threading

from .controller_state import ControllerState

log = logging.getLogger(__name__)


class MouseStick:
    """Accumulates mouse movement and turns it into stick deflection."""

    SMOOTHING = 0.5   # share of the newest tick; evens out uneven mouse reports
    IDLE = 0.03       # below this deflection the stick is centred

    def __init__(self, state: ControllerState, sensitivity: float = 0.04,
                 deadzone: float = 0.15, invert_y: bool = False) -> None:
        self._state = state
        self.sensitivity = sensitivity  # deflection per mouse count per tick
        self.deadzone = deadzone        # minimum push, to clear the game's deadzone
        self.invert_y = invert_y
        self._lock = threading.Lock()
        self.reset()

    def move(self, dx: float, dy: float) -> None:
        with self._lock:
            self._dx += dx
            self._dy += dy

    def reset(self) -> None:
        with self._lock:
            self._dx = self._dy = 0.0
            self._vx = self._vy = 0.0
        self._state.set_mouse_stick(0.0, 0.0)

    def update(self) -> None:
        """Call once per tick (60 Hz)."""
        with self._lock:
            a = self.SMOOTHING
            self._vx += a * (self._dx - self._vx)
            self._vy += a * (self._dy - self._vy)
            self._dx = self._dy = 0.0
            speed = math.hypot(self._vx, self._vy)
            push = speed * self.sensitivity
            if push < self.IDLE:
                self._vx = self._vy = 0.0
                x = y = 0.0
            else:
                out = min(1.0, self.deadzone + (1.0 - self.deadzone) * push)
                x = self._vx / speed * out
                # Mouse Y grows downwards; stick Y grows upwards.
                y = self._vy / speed * out * (1 if self.invert_y else -1)
        self._state.set_mouse_stick(x, y)


class EvdevMouse:
    """Reads relative movement from every mouse in /dev/input."""

    WHEEL_HOLD = 0.1  # seconds; a scroll notch is held long enough to register

    def __init__(self, stick: MouseStick, grab: bool = False, on_button=None) -> None:
        self._on_button = on_button or (lambda key, down: None)
        self._stick = stick
        self._grab = grab
        self._devices: list = []
        self._thread: threading.Thread | None = None
        self._stop_r, self._stop_w = os.pipe()

    def start(self) -> None:
        try:
            import evdev  # type: ignore[import-untyped]
        except ImportError as e:
            raise RuntimeError("--mouse needs evdev: pip install evdev") from e
        ec = evdev.ecodes
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
            except OSError:
                continue
            rel = caps.get(ec.EV_REL, [])
            if ec.REL_X not in rel or ec.REL_Y not in rel:
                dev.close()
                continue
            # Never grab a device that is also a keyboard.
            if self._grab and ec.KEY_A not in caps.get(ec.EV_KEY, []):
                try:
                    dev.grab()
                except OSError:
                    log.warning("Could not grab %s", dev.name)
            log.info("Using mouse: %s", dev.name)
            self._devices.append(dev)
        if not self._devices:
            raise RuntimeError("no mouse found in /dev/input (are you running with sudo?)")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        from evdev import ecodes as ec  # type: ignore[import-untyped]
        fds = {dev.fd: dev for dev in self._devices}
        while True:
            readable, _, _ = select.select([*fds, self._stop_r], [], [])
            if self._stop_r in readable:
                return
            for fd in readable:
                try:
                    for event in fds[fd].read():
                        if event.type == ec.EV_KEY:
                            name = {ec.BTN_LEFT: "mouse.left",
                                    ec.BTN_RIGHT: "mouse.right",
                                    ec.BTN_MIDDLE: "mouse.middle",
                                    # Side buttons: mice use either pair of codes.
                                    ec.BTN_SIDE: "mouse.back", ec.BTN_BACK: "mouse.back",
                                    ec.BTN_EXTRA: "mouse.forward",
                                    ec.BTN_FORWARD: "mouse.forward"}.get(event.code)
                            if name and event.value in (0, 1):
                                self._on_button(name, bool(event.value))
                            continue
                        if event.type != ec.EV_REL:
                            continue
                        if event.code == ec.REL_X:
                            self._stick.move(event.value, 0)
                        elif event.code == ec.REL_Y:
                            self._stick.move(0, event.value)
                        elif event.code == ec.REL_WHEEL and event.value:
                            name = "wheel.up" if event.value > 0 else "wheel.down"
                            self._on_button(name, True)
                            threading.Timer(self.WHEEL_HOLD, self._on_button,
                                            (name, False)).start()
                except OSError:  # unplugged
                    fds.pop(fd, None)

    def stop(self) -> None:
        if self._thread:
            os.write(self._stop_w, b"\x00")
            self._thread.join(timeout=2)
            self._thread = None
        for dev in self._devices:
            try:
                dev.close()  # also releases any grab
            except OSError:
                pass
        self._devices.clear()
        self._stick.reset()

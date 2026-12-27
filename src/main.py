"""Run the Switch Pro Controller emulator.

Glues an input source (keyboard or web UI) and ControllerState onto nxbt.
nxbt does the actual Bluetooth Classic / HID work.

Usage::

    sudo .venv/bin/python -m src.main --pair              # keyboard input
    sudo .venv/bin/python -m src.main --pair --web        # browser UI at :8080
    sudo .venv/bin/python -m src.main --reconnect
    sudo .venv/bin/python -m src.main --reconnect --web

Why ``sudo``: nxbt rewrites the SDP record and HCI device class via the D-Bus
system bus, which requires root. sudo -E preserves $DISPLAY for pynput.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import time
from pathlib import Path

from .controller_state import ControllerState
from .keymap import add_mouse_defaults, load_keymap
from .mouse_input import EvdevMouse, MouseStick

TICK_HZ = 60.0
TICK_SECONDS = 1.0 / TICK_HZ


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="bluetooth-switch-controller",
        description="Emulate a Nintendo Switch Pro Controller over Bluetooth.",
    )
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--pair", action="store_true",
        help="First-time pairing. Open Switch → Change Grip/Order BEFORE starting.",
    )
    mode.add_argument(
        "--reconnect", action="store_true",
        help="Reconnect to a Switch we have previously paired with.",
    )
    p.add_argument(
        "--web", action="store_true",
        help="Use browser UI instead of keyboard (opens http://localhost:8080). "
             "No display or pynput needed — works even without sudo -E.",
    )
    p.add_argument(
        "--port", type=int, default=8080,
        help="Web UI port (default 8080, only used with --web).",
    )
    p.add_argument(
        "--keybind", "--keymap", dest="keymap", type=Path,
        default=Path(__file__).resolve().parent.parent / "configs" / "goat_sim.yaml",
        help="Path to a YAML keymap file.",
    )
    p.add_argument(
        "--reconnect-address", default=None,
        help="Switch BD address to reconnect to (--reconnect only).",
    )
    p.add_argument(
        "--global", dest="global_capture", action="store_true",
        help="Capture keys whichever window is focused (Linux, needs sudo).",
    )
    p.add_argument(
        "--mouse", action="store_true",
        help="Mouse controls the right stick (keyboard mode; --web has a button).",
    )
    p.add_argument(
        "--mouse-grab", action="store_true",
        help="With --mouse, stop the mouse moving your desktop cursor. Ctrl+C to quit.",
    )
    p.add_argument("--mouse-sensitivity", type=float, default=0.04,
                   help="Higher turns faster (default 0.04).")
    p.add_argument("--mouse-deadzone", type=float, default=0.15,
                   help="Minimum stick push while moving, 0-1 (default 0.15).")
    p.add_argument("--mouse-invert-y", action="store_true", help="Invert mouse Y.")
    p.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("bluetooth-switch")

    keymap = add_mouse_defaults(load_keymap(args.keymap))
    log.info("Loaded keymap from %s (%d total keys)", args.keymap, len(keymap.all_keys()))

    try:
        import nxbt  # type: ignore[import-untyped]
    except ImportError as e:
        log.error("nxbt not installed: %s. Run `pip install nxbt`.", e)
        return 2

    state = ControllerState()

    mouse_stick = MouseStick(
        state,
        sensitivity=args.mouse_sensitivity,
        deadzone=args.mouse_deadzone,
        invert_y=args.mouse_invert_y,
    )
    mouse = None

    # --- Pick input source ---
    if args.web:
        from .web_ui import WebController
        input_ctrl = WebController(state, keymap, mouse_stick)
    else:
        # Keyboard via pynput (display) or evdev (headless).
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            log.info(
                "No $DISPLAY/$WAYLAND_DISPLAY — using evdev backend "
                "(reads /dev/input directly; requires root). "
                "Tip: use --web for a browser UI that avoids this entirely."
            )
        from .keyboard_input import KeyboardController
        input_ctrl = KeyboardController(state, keymap, global_capture=args.global_capture)

    # --- Start nxbt ---
    nx = nxbt.Nxbt()
    log.info("Creating Pro Controller (mode=%s)…", "pair" if args.pair else "reconnect")
    if args.pair:
        controller_index = nx.create_controller(
            nxbt.PRO_CONTROLLER,
            reconnect_address=None,
        )
    else:
        addresses = (
            [args.reconnect_address]
            if args.reconnect_address is not None
            else nx.get_switch_addresses() or []
        )
        if not addresses:
            log.error(
                "No paired Switch addresses found. Run with --pair first, "
                "or pass --reconnect-address."
            )
            return 1
        controller_index = nx.create_controller(
            nxbt.PRO_CONTROLLER,
            reconnect_address=addresses,
        )

    # --- Start input source (web UI runs in a daemon thread) ---
    if args.web:
        input_ctrl.start(port=args.port)
        log.info("Open http://localhost:%d in your browser, then pair the Switch.", args.port)
    else:
        # Keyboard listener starts after Switch connects (so no keys leak).
        pass

    log.info("Waiting for Switch connection… (controller=%d)", controller_index)
    nx.wait_for_connection(controller_index)
    log.info("Switch connected!")

    if args.web:
        input_ctrl.set_connected(True)
    else:
        input_ctrl.start()
        log.info("Keyboard listener active. Press Ctrl+C to stop.")
        if args.mouse:
            from .keyboard_input import _BaseController
            router = _BaseController(state, keymap)
            mouse = EvdevMouse(
                mouse_stick, grab=args.mouse_grab,
                on_button=lambda key, down: (router._on_press if down else router._on_release)(key),
            )
            try:
                mouse.start()
            except RuntimeError as e:
                log.error("Mouse input failed: %s", e)
                input_ctrl.stop()
                return 1

    mouse_stick.reset()  # drop movement made while waiting to connect

    stop_flag = {"stop": False}

    def _handle_signal(signum, _frame) -> None:
        log.info("Received signal %d, shutting down…", signum)
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        next_tick = time.monotonic()
        while not stop_flag["stop"]:
            mouse_stick.update()
            snapshot = state.to_nxbt_state()
            nx.set_controller_input(controller_index, snapshot)
            next_tick += TICK_SECONDS
            sleep_for = next_tick - time.monotonic()
            if sleep_for > 0:
                time.sleep(sleep_for)
            else:
                next_tick = time.monotonic()
    finally:
        log.info("Stopping input source.")
        input_ctrl.stop()
        if mouse:
            mouse.stop()

    return 0


if __name__ == "__main__":
    sys.exit(main())

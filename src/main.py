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
from .keymap import load_keymap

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
        "--keymap", type=Path,
        default=Path(__file__).resolve().parent.parent / "configs" / "default_keymap.yaml",
        help="Path to a YAML keymap file.",
    )
    p.add_argument(
        "--reconnect-address", default=None,
        help="Switch BD address to reconnect to (--reconnect only).",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("bluetooth-switch")

    keymap = load_keymap(args.keymap)
    log.info("Loaded keymap from %s (%d total keys)", args.keymap, len(keymap.all_keys()))

    try:
        import nxbt  # type: ignore[import-untyped]
    except ImportError as e:
        log.error("nxbt not installed: %s. Run `pip install nxbt`.", e)
        return 2

    state = ControllerState()

    # --- Pick input source ---
    if args.web:
        from .web_ui import WebController
        input_ctrl = WebController(state, keymap)
    else:
        # Keyboard via pynput (display) or evdev (headless).
        if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            log.info(
                "No $DISPLAY/$WAYLAND_DISPLAY — using evdev backend "
                "(reads /dev/input directly; requires root). "
                "Tip: use --web for a browser UI that avoids this entirely."
            )
        from .keyboard_input import KeyboardController
        input_ctrl = KeyboardController(state, keymap)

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

    stop_flag = {"stop": False}

    def _handle_signal(signum, _frame) -> None:
        log.info("Received signal %d, shutting down…", signum)
        stop_flag["stop"] = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        next_tick = time.monotonic()
        while not stop_flag["stop"]:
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

    return 0


if __name__ == "__main__":
    sys.exit(main())

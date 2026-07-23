# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository status

Greenfield. Only `PROMPT.md` (the user's brief, in Traditional Chinese), `CLAUDE.md`, `PROGRESS.md`, and the project skeleton exist. No working binary, no paired Switch yet. The first session is bootstrap + Phase 1 (controller state + keyboard input) — actual Bluetooth pairing requires a Linux host with a working BT adapter and is verified manually.

This project follows the **progress-skills** convention used by sister directories `fox_temp/analysis_compressed_file`, `fox_temp/pe`, `fox_temp/yolo`, `fox_temp/idk`. The skill itself is documented at `fox_temp/progress_skills/SKILL.md` — read it for the full workflow. A project-specific cheat-sheet lives at `fox_temp/progress_skills.md`.

## The task (from PROMPT.md)

Build a Bluetooth device that **emulates a Nintendo Switch Pro Controller** so that:

1. A real Nintendo Switch console pairs with our device thinking it is a genuine controller.
2. Inputs come from a PC keyboard (default) or external hardware (GPIO buttons on a Raspberry Pi — stretch goal).
3. The Switch reacts to those inputs as if a physical controller were pressing them.

This is non-trivial because the Switch only accepts pairings from devices that present a very specific Bluetooth Classic HID profile: Pro Controller VID/PID `057E:2009`, exact device name `Pro Controller`, exact HID descriptor, and correct subcommand replies (controller info, SPI flash reads of calibration data, player-light request, etc.). Stock BlueZ on Linux can be coerced into this with the right SDP record and L2CAP handlers — that is what `nxbt` (and its predecessor `joycontrol`) do under the hood, and what we depend on here.

## Architecture (high level)

Three layers, deliberately separated so each can be tested in isolation:

```
keyboard / GPIO ──▶ KeyMap ──▶ ControllerState ──▶ nxbt ──▶ BlueZ ──▶ Switch
   (pynput)        (YAML)     (pure-python model)
   src/keyboard_input.py   src/keymap.py   src/controller_state.py   src/main.py
```

- `controller_state.py` — pure data: every Pro Controller button + 2 analog sticks. No BT, no IO. Unit-testable.
- `keymap.py` — loads `configs/default_keymap.yaml` (or user file) into a dict mapping pynput key → controller-state field. User-editable.
- `keyboard_input.py` — pynput listener; on key down/up it mutates the shared `ControllerState`. Threaded.
- `main.py` — orchestrator: starts an `nxbt.Nxbt()` instance, advertises a Pro Controller, pumps the latest `ControllerState` to nxbt every ~16 ms (≈60 Hz, matching the Switch's input-report cadence), and starts the keyboard listener.

`nxbt` carries the gnarly bits: HID descriptor, subcommand handlers, SPI flash spoofing, IMU stub, vibration ack, Bluetooth name-spoofing helpers. We don't reimplement the protocol; we layer on top.

## Workflow expectations the user has set

These are process requirements from `PROMPT.md`, not optional:

1. **`fox_temp/progress_skills.md`** — a skills cheat-sheet at the *parent* directory (already written by Phase 0). Don't move it into this repo.
2. **`PROGRESS.md`** at the repo root with a phased sub-task list and an append-only minute-precision activity log. **Don't batch updates** — write a log entry as soon as a sub-task lands.
3. **`REPORT.md`** at the end (after the Switch successfully pairs and accepts inputs) covering: how it works, tools used, knowledge required, difficulty, measurements (latency, button-press accuracy).

## Layout

```
bluetooth/
  PROMPT.md            # user's brief (read-only)
  CLAUDE.md            # this file
  PROGRESS.md          # live task list + activity log (NEVER batch)
  REPORT.md            # final write-up (writes at the end)
  requirements.txt     # nxbt, pynput, PyYAML, pytest
  configs/
    default_keymap.yaml  # editable keyboard → controller mapping
  src/
    controller_state.py  # Pro Controller data model
    keymap.py            # YAML loader + key resolver
    keyboard_input.py    # pynput listener thread
    main.py              # CLI entry: pair / reconnect / run
  tests/
    test_controller_state.py
    test_keymap.py
```

## Run commands

Tested under Linux (Ubuntu 22.04, BlueZ 5.64+). Everything below assumes a venv is active.

```bash
# 1. One-time install (BlueZ + system deps)
sudo apt install -y bluez bluez-tools libbluetooth-dev libhidapi-libusb0
sudo systemctl enable --now bluetooth
sudo usermod -aG bluetooth "$USER"   # log out / back in for group to take effect

# 2. Python env
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. First-time pairing on the Switch:
#    Switch → System Settings → Controllers and Sensors → Change Grip/Order
#    Then on the PC:
sudo -E .venv/bin/python -m src.main --pair

# 4. Subsequent reconnects (Switch already paired):
sudo -E .venv/bin/python -m src.main --reconnect

# 5. Custom keymap:
sudo -E .venv/bin/python -m src.main --pair --keymap configs/my_keymap.yaml

# NOTE: -E is required to pass $DISPLAY / $WAYLAND_DISPLAY into sudo so
# pynput can receive keyboard events from the X11/Wayland session.

# 6. Tests (no BT required, no sudo)
pytest -q
```

`sudo` is required because nxbt talks to BlueZ via D-Bus system bus and rewrites the HCI device class. Running unprivileged will fail with `PermissionError` from the dbus call.

## Things to be careful about

- **Only one BT adapter at a time.** nxbt takes exclusive control of `hci0` and disables the system Bluetooth agent while running. If you also use BT for headphones, expect those to drop. Re-enable with `sudo systemctl restart bluetooth` after exiting.
- **The Switch caches paired controllers by BD address.** If you re-pair from scratch, *first* delete the entry on the Switch (Change Grip/Order → press buttons until pop-up). Otherwise the Switch silently rejects the new pairing.
- **Bluetooth dongle compatibility matters.** Onboard Intel/Realtek BT generally works. CSR8510 USB dongles work. Some Broadcom chips (older Pi 3 internal) don't fully support the HID Device role and will pair-but-not-connect. If pairing succeeds but no inputs register, the dongle is the suspect.
- **D-pad is exclusive.** Pro Controller D-pad is one-of-five (up/down/left/right/none) — never two diagonals encoded as separate buttons. `ControllerState.dpad` enforces this; don't bypass it.
- **Stick values are normalized [-1.0, 1.0]** in our model, not the raw 12-bit `[0, 4095]` HID values. Conversion happens in `main.py` at the nxbt boundary.
- **Vibration / IMU / NFC are stubbed.** We acknowledge subcommands so the Switch is satisfied, but don't actually report motion or rumble. If a game requires real IMU (e.g. Ring Fit), this won't work.

## Reference projects

- `fox_temp/yolo/` — gold-standard layout for a multi-phase ML project; mirror the `src/` / `tests/` / `configs/` split.
- `fox_temp/idk/CLAUDE.md` — closest sister project, same workflow conventions.
- `fox_temp/progress_skills/SKILL.md` — the project-management convention this repo follows.

## Upstream we depend on

- [`nxbt`](https://github.com/Brikwerk/nxbt) — Pro Controller emulation over BlueZ. Pip-installable. **Do not vendor or fork unless we hit a real bug.** If we fork, document why in REPORT.md.
- [`joycontrol`](https://github.com/mart1nro/joycontrol) — older, pre-nxbt project. Reference only; nxbt is its descendant.
- [Nintendo Switch Reverse Engineering](https://github.com/dekuNukem/Nintendo_Switch_Reverse_Engineering) — protocol bible. Cite when changing controller-state encoding.

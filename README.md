# Switch Controller Simulator

Emulates a Nintendo Switch Pro Controller over Bluetooth Classic so a real
Nintendo Switch pairs with this device thinking it's a genuine controller,
and drives it from a PC keyboard (or a browser UI) instead of physical
buttons.

```
keyboard / web UI ──▶ KeyMap ──▶ ControllerState ──▶ nxbt ──▶ BlueZ ──▶ Switch
   (pynput/evdev/Flask)  (YAML)   (pure-python model)
```

- `src/controller_state.py` — pure data model of every Pro Controller button
  and the two analog sticks. No Bluetooth, no IO — unit-testable.
- `src/keymap.py` — loads `configs/default_keymap.yaml` into a dict mapping
  input key → controller-state field.
- `src/keyboard_input.py` — pynput/evdev listener that mutates the shared
  `ControllerState` in a background thread.
- `src/web_ui.py` — Flask-based browser UI as an alternative input source
  (useful headless, or when `pynput` can't reach the display).
- `src/main.py` — CLI entry point: brings up an `nxbt.Nxbt()` instance,
  advertises a Pro Controller, and pumps `ControllerState` into nxbt at
  ~60 Hz (matching the Switch's input-report cadence).

`nxbt` does the heavy lifting: HID descriptor, subcommand handlers, SPI
flash spoofing, IMU stub, vibration ack, and BT name-spoofing. This project
only supplies the input source and the state model on top of it.

## Requirements

- Linux with BlueZ 5.64+ (tested on Ubuntu 22.04) and a working Bluetooth
  adapter (onboard Intel/Realtek or a CSR8510 USB dongle are known-good;
  some older Broadcom chips pair but won't pass input — swap dongles if
  that happens).
- Python 3.10+

## Setup

```bash
# System deps.
sudo apt install -y bluez bluez-tools libbluetooth-dev libhidapi-libusb0
sudo systemctl enable --now bluetooth
sudo usermod -aG bluetooth "$USER"   # log out / back in for the group to apply

# Python env
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

First pairing — on the Switch, go to **System Settings → Controllers and
Sensors → Change Grip/Order**, then on the PC:

```bash
sudo -E .venv/bin/python -m src.main --pair
```

Subsequent reconnects (Switch already paired):

```bash
sudo -E .venv/bin/python -m src.main --reconnect
```

Browser UI instead of keyboard (no `$DISPLAY` needed, works headless):

```bash
sudo -E .venv/bin/python -m src.main --pair --web
# open http://localhost:8080
```

Mouse as the right stick (camera):

```bash
sudo -E .venv/bin/python -m src.main --pair --mouse --mouse-grab
```

Move faster to turn faster. `--mouse-grab` keeps the desktop cursor still
(quit with Ctrl+C). Tune with `--mouse-sensitivity` (default 0.04),
`--mouse-deadzone` (default 0.15) and `--mouse-invert-y`. In the browser UI
(`--web`), click the "Mouse → right stick" button instead; Esc releases it.
Touchpads are not supported in keyboard mode.

To keep controlling while another window is focused, add `--global` (keys are
also still typed into that window).

Custom keymap:

```bash
sudo -E .venv/bin/python -m src.main --pair --keybind configs/my_keymap.yml
```

`-E` passes `$DISPLAY`/`$WAYLAND_DISPLAY` into `sudo` so `pynput` can read
keyboard events from your X11/Wayland session. `sudo` itself is required
because `nxbt` rewrites the SDP record and HCI device class over the D-Bus
system bus.

## Tests

Pure-Python layers only — no Bluetooth hardware or root required:

```bash
pytest -q
```

## Things to be careful about

- **Only one BT adapter at a time.** nxbt takes exclusive control of
  `hci0` and disables the system Bluetooth agent while running. This will
  drop other BT devices (e.g. headphones) until you
  `sudo systemctl restart bluetooth` after exiting.
- **The Switch caches paired controllers by BD address.** Re-pairing from
  scratch requires deleting the old entry on the Switch first
  (Change Grip/Order → hold buttons until the removal prompt appears),
  or the Switch silently rejects the new pairing.
- **D-pad is exclusive.** One of up/down/left/right/none — never two
  diagonal buttons at once. Enforced by `ControllerState.dpad`.
- **Stick values are normalized to `[-1.0, 1.0]`** in this codebase, not
  the raw 12-bit `[0, 4095]` HID range. Conversion to raw happens at the
  nxbt boundary in `main.py`.
- **Vibration / IMU / NFC are stubbed.** Subcommands are acknowledged so
  the Switch is satisfied, but no real motion or rumble is reported —
  games that require real IMU input (e.g. Ring Fit) won't work.


## Upstream

- [`nxbt`](https://github.com/Brikwerk/nxbt) — Pro Controller emulation
  over BlueZ. Not vendored or forked.
- [`joycontrol`](https://github.com/mart1nro/joycontrol) — predecessor to
  nxbt, reference only.
- [Nintendo Switch Reverse Engineering](https://github.com/dekuNukem/Nintendo_Switch_Reverse_Engineering) —
  protocol reference.

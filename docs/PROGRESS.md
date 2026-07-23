# PROGRESS

Timestamp precision: minutes (`YYYY-MM-DD HH:MM CST`).

## High-level approach (chosen 2026-04-29)

**Don't reimplement the Switch HID protocol — layer on top of `nxbt`.** Reasons:

- `nxbt` (`pip install nxbt`) already nails the hard parts: exact HID descriptor, subcommand replies (controller info, SPI flash spoof, player lights, IMU/vibration acks), D-Bus dance with BlueZ, BD-address rewrite. Reimplementing this from scratch is days of work and a brittle re-derivation of public reverse-engineering notes.
- The novel value we add is: a clean **keyboard / GPIO → controller-state** layer, an editable YAML keymap, and a CLI that handles pair vs. reconnect cleanly.
- If `nxbt` ever blocks us (e.g. bug, missing subcommand, unsupported game), we vendor a minimal patch and document it in REPORT.md — but we don't pre-emptively fork.

**Three layers, deliberately separated** (so each is testable in isolation):

```
keyboard/GPIO ─▶ KeyMap ─▶ ControllerState ─▶ nxbt ─▶ BlueZ ─▶ Switch
```

See `CLAUDE.md` for the file-by-file mapping.

---

## Subtasks

### Phase 0 — Bootstrap

- [x] 0.1 Read user prompt (`PROMPT.md`) and reference projects
- [x] 0.2 Write `fox_temp/progress_skills.md` (project-specific skills cheat-sheet)
- [x] 0.3 Write `CLAUDE.md` (greenfield onboarding)
- [x] 0.4 Write `PROGRESS.md` (this file)

### Phase 1 — Pure-Python layers (no BT required)

- [x] 1.1 Project skeleton (`src/`, `tests/`, `configs/`, `requirements.txt`)
- [x] 1.2 `src/controller_state.py` — Pro Controller data model (buttons + sticks, 4-bool D-pad)
- [x] 1.3 `configs/default_keymap.yaml` — sensible PC keyboard mapping
- [x] 1.4 `src/keymap.py` — YAML loader + key-string → state-field resolver
- [x] 1.5 `src/keyboard_input.py` — pynput listener thread that mutates a shared `ControllerState`
- [x] 1.6 `tests/` — controller state, keymap loader, stick-vector resolver. **41 passed.**

### Phase 2 — BT integration (requires Linux host with working BT adapter)

- [x] 2.1 `src/main.py` — CLI entry; nxbt setup; report-pump loop @ ~60 Hz
- [x] 2.2 First-time pairing dry-run — nxbt advertises "Pro Controller" (state: connecting) on Realtek hci0. Patched nxbt 0.1.4 Python 3.10 incompatibility (SIGTERM lambda signature).
- [ ] 2.3 Real pairing against a Switch — `--pair` mode, manual verification (button shows on Switch's controller test screen)
- [ ] 2.4 Reconnect mode — `--reconnect` after pairing persists across `nxbt` restarts
- [ ] 2.5 Latency & stability check — run a game (e.g. SMB Wonder), measure perceived input lag, look for drops

### Phase 3 — Hardening & docs (after Switch is happy)

- [ ] 3.1 GPIO input adapter (Raspberry Pi, optional) — mirrors keyboard listener API
- [ ] 3.2 Write `REPORT.md` — implementation walkthrough, tools, knowledge, difficulty, measurements
- [ ] 3.3 Tune the keymap based on real-game playtesting

Legend: `[ ]` pending, `[~]` in progress, `[x]` done.

---

## Activity log

**2026-04-29 08:02 CST** — Read PROMPT.md and the four reference projects (`analysis_compressed_file`, `pe`, `yolo`, `idk`) plus `progress_skills/SKILL.md`. Confirmed the four-file convention. Local box has BlueZ tools but Bluetooth service is `inactive` and no HCI adapter is exposed — so Phase 2 (BT integration) cannot be verified on this machine; user will run it on a different box.

**2026-04-29 08:08 CST** — Wrote `fox_temp/progress_skills.md` summarizing the domain knowledge (BT Classic + HID, Switch Pro Controller protocol, BlueZ D-Bus dance, Python tooling, debugging modes). Pointed to `progress_skills/SKILL.md` for the project-management workflow rather than duplicating it.

**2026-04-29 08:10 CST** — Wrote `CLAUDE.md` with repo status, three-layer architecture, run commands, and gotchas. Decision logged: depend on `nxbt` for the hard BT bits; don't reimplement the protocol.

**2026-04-29 08:11 CST** — Initialised this `PROGRESS.md` with the phased sub-task list. About to start Phase 1.1 (project skeleton + requirements.txt).

**2026-04-29 08:13 CST** — Phase 1.1–1.5 done. `requirements.txt` lists nxbt / pynput / PyYAML / pytest. `src/controller_state.py` exposes a thread-safe `ControllerState` with 4-bool D-pad (so diagonals like Up+Right are representable, matching the Pro Controller hat switch — earlier draft had a one-of-five enum and was too restrictive). `configs/default_keymap.yaml` ships a WASD-on-left-stick / arrow-keys-on-D-pad / JK-on-AB layout. `src/keymap.py` validates against `BUTTON_FIELDS` so a typo in YAML fails loud at startup. `src/keyboard_input.py` runs a pynput listener in a daemon thread; opposing stick keys cancel and diagonals are length-normalised so 8-direction movement is uniform-speed.

**2026-04-29 08:14 CST** — Phase 1.6: wrote three test files. `pytest -q` reports 41 passed in 0.06s. The stick-vector resolver test is loaded from source via `exec` so it doesn't drag pynput in.

**2026-04-29 08:15 CST** — Phase 2.1: wrote `src/main.py`. CLI takes `--pair` / `--reconnect` (mutually exclusive, one required), optional `--keymap`, `--reconnect-address`, `--verbose`. Imports nxbt and pynput lazily so `--help` works without them. Report-pump loop at 60 Hz with monotonic-clock drift compensation (resyncs on overrun). Signal handlers shut down cleanly on SIGINT/SIGTERM and `state.reset()` on stop so a hung key doesn't leak.

**2026-04-29 08:16 CST** — End of session bootstrap. Local box has no active BT adapter (`systemctl is-active bluetooth` → `inactive`, no HCI device exposed) so Phase 2.2+ is blocked here; user runs those steps on a Linux machine with a working dongle. Pure-python layers are green; BT layer is wired but unverified end-to-end.

**2026-04-29 08:22 CST** — Wrote `REQUIRE.md` — purchase guide. Covers host machine (Linux mandatory; macOS/Windows/WSL2 won't work), BT dongle picks (CSR8510 primary; ASUS USB-BT400 / TP-Link UB400 / Realtek alternates; Intel AX200/AX210/AX201 explicitly listed as 不支援), Switch (any model), optional GPIO button stretch (12 arcade buttons + 2 analog sticks + MCP3008 ADC), three pre-priced bundles (~$18 / ~$83 / ~$126 USD), and a quick-decision tree.

**2026-04-30 CST** — Phase 2.2 complete on Ubuntu laptop (IMC Networks / Realtek hci0, BT 4.2). Setup: installed gcc, pkg-config, libdbus-1-dev, libglib2.0-dev, python3.10-venv; created venv with --system-site-packages to use system python3-dbus 1.2.18 (nxbt pins 1.2.16 but 1.2.18 is compatible); installed nxbt --no-deps then all other deps manually. Patched nxbt 0.1.4 Python 3.10 incompatibility: `signal.signal(SIGTERM, lambda sigterm_handler: ...)` → `lambda signum, frame: ...` in nxbt/nxbt.py:230. Dry-run confirmed: adapter accepts class 0x002508 (Peripheral, Gamepad) and name "Pro Controller"; nxbt starts and reaches state "connecting" (advertising). 41 pytest tests still pass. Ready for Phase 2.3 (real Switch pairing).

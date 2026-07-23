# Hardware Requirements (採購清單)

What to buy to run the Switch Pro Controller emulator in this repo. Each section lists the **primary pick** plus **alternatives** so that if a part is broken / out of stock / 不支援 (not supported), you have a fallback.

Last updated: 2026-04-29.

---

## 1. Host machine (主機)

You need a machine to run the Python code. **Linux is mandatory** — only BlueZ supports the Bluetooth HID *Device* role we need.

### Primary pick
- **A Linux laptop / desktop you already own.** Ubuntu 22.04+ or Debian 12+ recommended. Anything with BlueZ 5.64+ works.

### Alternatives (if no Linux box on hand)
| Option | Price (USD) | Notes |
|---|---|---|
| **Raspberry Pi 4 (4 GB)** kit | ~$70 | Standalone box, leave it next to the Switch. Pi OS / Ubuntu Server. **Recommended for permanent setup.** |
| **Raspberry Pi 5 (4 GB)** kit | ~$90 | Same idea, faster. Overkill for this workload. |
| **Old laptop + Ubuntu USB stick** | ~$0 | Free if you have a spare. Battery drain is the only downside. |
| **Mini PC (Intel N100 / N305)** | ~$150 | Quietest "always-on" option. |

### Will NOT work
- **macOS** — Apple's Bluetooth stack doesn't expose HID Device role.
- **Windows (native)** — Microsoft BT stack same limitation. WSL2 also can't (no direct HCI access).
- **ChromeOS** — locked-down BT.

If you only have Windows / macOS, the cheapest fix is a **Raspberry Pi 4** running headless.

---

## 2. Bluetooth adapter (藍牙適配器) — **the most likely failure point**

The host needs a BT 4.0+ Classic adapter that supports the **HID Device role**. Most consumer BT chips only support the Host role; we have to pick carefully.

### Primary pick
- **CSR8510 A10 USB dongle** — ~$5–8. Sold under many brand names ("CSR 4.0 Bluetooth Adapter"). Known to work with `nxbt` / `joycontrol`. Cheapest reliable option.
  - Buying tip: read reviews for "Linux", "joycontrol", or "Pro Controller" before clicking buy. Lots of fakes exist.

### Alternatives (in order of preference)
| Adapter | Price (USD) | Why pick this |
|---|---|---|
| **ASUS USB-BT400** | ~$15 | Slightly pricier, much more consistent than no-name CSR clones. |
| **TP-Link UB400** | ~$10 | Same chipset family as USB-BT400; widely available in Taiwan. |
| **Raspberry Pi 4/5 internal BT** (Broadcom 43455) | $0 (built-in) | Works, but ~30% of users hit pairing flakiness. Use as fallback only. |
| **Edimax BT-8500** | ~$12 | Reported working; Realtek RTL8761B chipset. |
| **Plugable USB-BT4LE** | ~$15 | CSR8510-based, US-friendly source. |

### Known to NOT work / 不支援 (avoid these)
- **Intel AX200 / AX201 / AX210** (Wi-Fi+BT combo cards in most modern laptops) — refuse the HID Device role. **This is the #1 reason a laptop's built-in BT fails.** If your laptop has one of these, buy an external dongle.
- **Apple Broadcom chipsets** in Macs — see "Will NOT work" above.
- **MediaTek MT7921** combo cards — partial support, often flaky.
- **Cheap unbranded "Bluetooth 5.0" dongles under $3** — usually rebadged BLE-only chips with no Classic HID Device support.

### How to test before buying more hardware
On the candidate machine, with the dongle plugged in:
```bash
sudo apt install -y bluez-tools
sudo btmgmt info | grep -i "supported settings"
```
If the output mentions `hid` (or `peripheral`), you're good. If it only lists `central`, the adapter is host-only — get a different one.

### Recovery if the primary fails
Buy **two** different cheap dongles up front (one CSR8510 + one Realtek-based) — saves a second shipping wait when the first one is a fake. Combined cost is still under $20.

---

## 3. Nintendo Switch (要被控制的對象)

You need an actual Switch to test against. Any model works:
- **Switch (original / OLED / Lite)** — all use the same BT controller protocol.
- **Switch 2** — works with Pro Controller pairing protocol; same code path.

No accessory required. Just a Switch and its charger.

---

## 4. Optional — physical buttons (Phase 3 GPIO 擴展)

Only if you want real arcade-style buttons in addition to keyboard input. **Skip this entire section for the basic build.**

### If on a Raspberry Pi
| Item | Quantity | Price (USD) | Notes |
|---|---|---|---|
| 30 mm arcade tactile button | 12 | ~$1.50 each | A, B, X, Y, L, R, ZL, ZR, +, −, Home, Capture |
| 10 kΩ analog joystick (PSP-style or arcade) | 2 | ~$3 each | Optional — for L/R sticks |
| MCP3008 ADC chip (DIP-16) | 1 | ~$3 | Required to read analog joysticks (Pi has no built-in ADC) |
| Female-female jumper wires (40-pack) | 1 | ~$3 | Wiring |
| Solderless breadboard (half-size or full) | 1 | ~$5 | Prototyping |
| GPIO breakout / T-cobbler | 1 | ~$8 | Cleaner wiring (optional) |

### Alternatives if buttons are broken
- Any normally-open momentary push button — switch type doesn't matter, only "press = closed".
- If a joystick breaks, fall back to keyboard for sticks (default keymap covers WASD).

### Alternatives if MCP3008 is unavailable
- **ADS1115** ADC — I²C instead of SPI, more precision, ~$5. Code change required.
- **Skip analog sticks entirely** — use 4 buttons per stick as a digital D-pad-style stick.

---

## 5. Cables and accessories

- **USB-A → USB-C cable** (or whatever port your BT dongle / Pi uses).
- **microSD card 32 GB+ (Class A1/A2)** if using a Pi — ~$8.
- **Pi power supply (5 V 3 A USB-C)** if using Pi 4/5 — ~$10.
- **Ethernet cable or working Wi-Fi** for the host — for `pip install`.

---

## 6. 最低 budget bundle (cheapest viable setup)

Assumes you already have a Linux laptop:
- CSR8510 USB BT dongle: **~$8**
- A backup Realtek dongle (in case the first is a fake): **~$10**
- **Total: ~$18 USD** (~NT$580)

## 6b. Standalone bundle (no laptop tied up)

If you want a dedicated box living next to the Switch:
- Raspberry Pi 4 (4 GB) starter kit (Pi + case + PSU + microSD): **~$75**
- CSR8510 USB BT dongle: **~$8**
- **Total: ~$83 USD** (~NT$2,700)

## 6c. Full hardware-buttons bundle (Phase 3)

Standalone bundle + arcade controls:
- Standalone bundle (above): **~$83**
- 12× arcade buttons: **~$18**
- 2× analog joysticks + MCP3008 ADC: **~$9**
- Breadboard + jumpers + breakout: **~$16**
- **Total: ~$126 USD** (~NT$4,100)

---

## 7. What NOT to buy

- **Genuine Joy-Con / Pro Controller** — we're *emulating* one, not capturing one.
- **Arduino / ESP32 dev board** — viable for a different architecture, but not what this codebase uses; would mean rewriting everything in C/C++.
- **USB-OTG cable** — we use Bluetooth, not wired HID.
- **HDMI capture card** — we don't need to see the Switch screen for this project.
- **"Bluetooth 5.0 Low Energy" dongles under $3** — almost always BLE-only, won't support Classic HID.

---

## 8. Quick decision tree

```
Do you have a Linux laptop already?
├── Yes → Does its BT work in HID Device mode? (run the btmgmt test above)
│         ├── Yes → Buy nothing. Just install the Python deps.
│         └── No  → Buy CSR8510 + a backup dongle (~$18).
└── No  → Do you want a dedicated box, or just to test once?
          ├── Dedicated → Pi 4 kit + CSR8510 (~$83).
          └── Test once → Borrow a friend's Linux laptop + CSR8510 (~$8).
```

"""Web-based controller UI.

Serves a visual Pro Controller at http://localhost:8080.
The browser captures keyboard events and button clicks, then POSTs them
to /api/key. No $DISPLAY or pynput needed on the Python side.
"""

from __future__ import annotations

import logging
import math
import threading
from threading import RLock
from typing import Iterable

from flask import Flask, jsonify, request  # type: ignore[import-untyped]

from .controller_state import BUTTON_FIELDS, ControllerState
from .keymap import KeyMap
from .mouse_input import MouseStick

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Routing logic (same as keyboard_input._BaseController)
# ---------------------------------------------------------------------------

class _InputRouter:
    def __init__(self, state: ControllerState, keymap: KeyMap) -> None:
        self._state = state
        self._keymap = keymap
        self._lock = RLock()
        self._left_held: set[str] = set()
        self._right_held: set[str] = set()
        self._held_keys: set[str] = set()

    def apply_key(self, key_string: str, pressed: bool) -> None:
        with self._lock:
            if pressed:
                if key_string in self._held_keys:
                    return
                self._held_keys.add(key_string)
            else:
                if key_string not in self._held_keys:
                    return
                self._held_keys.discard(key_string)
        self._route(key_string, pressed=pressed)

    def release_all(self) -> None:
        self._state.reset()
        with self._lock:
            self._left_held.clear()
            self._right_held.clear()
            self._held_keys.clear()

    def _route(self, key_string: str, *, pressed: bool) -> None:
        km = self._keymap
        if (btn := km.buttons.get(key_string)) is not None:
            self._state.set_button(btn, pressed)
        if (d := km.dpad.get(key_string)) is not None:
            self._state.set_dpad(d, pressed)
        if (ld := km.left_stick.get(key_string)) is not None:
            self._update_stick("l", ld, pressed)
        if (rd := km.right_stick.get(key_string)) is not None:
            self._update_stick("r", rd, pressed)

    def _update_stick(self, side: str, direction: str, pressed: bool) -> None:
        with self._lock:
            held = self._left_held if side == "l" else self._right_held
            if pressed:
                held.add(direction)
            else:
                held.discard(direction)
            x, y = _vec(held)
        self._state.set_stick(side, x, y)  # type: ignore[arg-type]


def _vec(held: Iterable[str]) -> tuple[float, float]:
    held = set(held)
    dx = (1 if "right" in held else 0) - (1 if "left" in held else 0)
    dy = (1 if "up" in held else 0) - (1 if "down" in held else 0)
    if not dx and not dy:
        return (0.0, 0.0)
    n = math.hypot(dx, dy)
    return (dx / n, dy / n)


# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------

_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Switch Pro Controller</title>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: #1a1a2e;
    color: #eee;
    font-family: 'Segoe UI', sans-serif;
    display: flex;
    flex-direction: column;
    align-items: center;
    min-height: 100vh;
    padding: 20px;
    gap: 14px;
  }

  h1 { font-size: 1.1rem; letter-spacing: 2px; color: #aaa; margin-top: 6px; }

  #status {
    font-size: 0.82rem;
    padding: 4px 14px;
    border-radius: 99px;
    background: #333;
    color: #aaa;
  }
  #status.ok { background: #1a472a; color: #6fcf97; }

  /* ---- Controller shell ---- */
  .pad {
    background: linear-gradient(160deg, #2d2d44 0%, #1e1e30 100%);
    border: 1px solid #3a3a55;
    border-radius: 28px;
    padding: 18px 24px 22px;
    width: 680px;
    max-width: 98vw;
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    grid-template-rows: auto auto;
    gap: 12px 8px;
    box-shadow: 0 8px 32px rgba(0,0,0,.6);
  }

  /* ---- Shoulder row ---- */
  .shoulders {
    grid-column: 1 / -1;
    display: flex;
    justify-content: space-between;
    gap: 6px;
  }
  .shoulder-pair { display: flex; gap: 6px; }

  /* ---- Left section ---- */
  .left { display: flex; flex-direction: column; align-items: center; gap: 10px; }
  .right { display: flex; flex-direction: column; align-items: center; gap: 10px; }
  .center { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; }

  /* ---- Buttons ---- */
  .btn {
    background: #3a3a55;
    border: 1px solid #555;
    border-radius: 8px;
    color: #ddd;
    cursor: pointer;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: .5px;
    line-height: 1;
    padding: 0;
    text-align: center;
    transition: background .08s, transform .06s, box-shadow .08s;
    user-select: none;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }
  .btn:active, .btn.pressed {
    background: #6c63ff;
    border-color: #9d97ff;
    color: #fff;
    transform: scale(0.93);
    box-shadow: 0 0 10px rgba(108,99,255,.5);
  }

  /* Size variants */
  .btn-shoulder { width: 72px; height: 36px; border-radius: 8px; font-size: 0.78rem; }
  .btn-round    { width: 46px; height: 46px; border-radius: 50%; font-size: 0.75rem; }
  .btn-small    { width: 34px; height: 34px; border-radius: 50%; font-size: 0.65rem; }
  .btn-face     { width: 46px; height: 46px; border-radius: 50%; font-size: 0.8rem; font-weight: 700; }

  /* Face button colors */
  .btn-a  { background: #7a1c1c; color: #ff8080; }
  .btn-b  { background: #1c4d1c; color: #80ff80; }
  .btn-x  { background: #1a2d5a; color: #80b0ff; }
  .btn-y  { background: #5a4000; color: #ffd080; }
  .btn-a:active, .btn-a.pressed { background: #e53935; }
  .btn-b:active, .btn-b.pressed { background: #388e3c; }
  .btn-x:active, .btn-x.pressed { background: #1565c0; }
  .btn-y:active, .btn-y.pressed { background: #f9a825; color: #fff; }

  /* D-Pad */
  .dpad-wrap {
    display: grid;
    grid-template-areas:
      ". up ."
      "left . right"
      ". down .";
    gap: 3px;
    width: 120px;
  }
  .dpad-wrap .btn { width: 36px; height: 36px; border-radius: 6px; font-size: 1rem; }
  .dp-up    { grid-area: up; }
  .dp-down  { grid-area: down; }
  .dp-left  { grid-area: left; }
  .dp-right { grid-area: right; }

  /* Face button cluster */
  .face-wrap {
    display: grid;
    grid-template-areas:
      ". x ."
      "y . a"
      ". b .";
    gap: 4px;
    width: 148px;
  }
  .face-a { grid-area: a; }
  .face-b { grid-area: b; }
  .face-x { grid-area: x; }
  .face-y { grid-area: y; }

  /* Stick */
  .stick-wrap { position: relative; width: 90px; height: 90px; }
  .stick-bg {
    position: absolute; inset: 0;
    background: #111122;
    border-radius: 50%;
    border: 2px solid #444;
  }
  .stick-dot {
    position: absolute;
    width: 28px; height: 28px;
    background: #6c63ff;
    border-radius: 50%;
    top: 50%; left: 50%;
    transform: translate(-50%, -50%);
    transition: top .05s, left .05s;
    box-shadow: 0 0 6px rgba(108,99,255,.7);
  }
  .stick-label {
    position: absolute;
    bottom: -18px;
    width: 100%;
    text-align: center;
    font-size: 0.62rem;
    color: #777;
  }

  /* Center buttons */
  .center-row { display: flex; gap: 8px; align-items: center; }
  .btn-home { background: #222; border: 2px solid #888; font-size: 1rem; }
  .btn-home:active, .btn-home.pressed { background: #555; }

  /* Hint bar */
  #hints {
    font-size: 0.72rem;
    color: #666;
    text-align: center;
    max-width: 680px;
    line-height: 1.6;
  }
</style>
</head>
<body>

<h1>SWITCH PRO CONTROLLER</h1>
<div id="status">⚡ Connecting…</div>

<button class="btn" id="mouse-btn" style="padding:10px 16px">🖱 Mouse → right stick (Esc to release)</button>

<div class="pad">

  <!-- Shoulder row -->
  <div class="shoulders">
    <div class="shoulder-pair">
      <button class="btn btn-shoulder" data-field="zl">ZL<br><span style="font-size:.6rem;color:#aaa"></span></button>
      <button class="btn btn-shoulder" data-field="l">L<br><span style="font-size:.6rem;color:#aaa"></span></button>
    </div>
    <div class="shoulder-pair">
      <button class="btn btn-shoulder" data-field="r">R<br><span style="font-size:.6rem;color:#aaa"></span></button>
      <button class="btn btn-shoulder" data-field="zr">ZR<br><span style="font-size:.6rem;color:#aaa"></span></button>
    </div>
  </div>

  <!-- Left section -->
  <div class="left">
    <div class="stick-wrap" id="lstick-wrap">
      <div class="stick-bg"></div>
      <div class="stick-dot" id="lstick-dot"></div>
      <div class="stick-label">WASD · click</div>
    </div>
    <div class="dpad-wrap">
      <button class="btn dp-up"    data-field="dpad_up">▲</button>
      <button class="btn dp-left"  data-field="dpad_left">◀</button>
      <button class="btn dp-right" data-field="dpad_right">▶</button>
      <button class="btn dp-down"  data-field="dpad_down">▼</button>
    </div>
  </div>

  <!-- Center -->
  <div class="center">
    <div class="center-row">
      <button class="btn btn-small" data-field="minus" title="Minus">−<br><span style="font-size:.55rem;color:#aaa"></span></button>
      <button class="btn btn-small btn-home" data-field="home" title="Home">⌂<br><span style="font-size:.55rem;color:#aaa"></span></button>
      <button class="btn btn-small" data-field="plus" title="Plus">+<br><span style="font-size:.55rem;color:#aaa"></span></button>
    </div>
    <button class="btn btn-small" data-field="capture" title="Capture" style="font-size:.6rem;">📷<br><span style="font-size:.55rem;color:#aaa"></span></button>
  </div>

  <!-- Right section -->
  <div class="right">
    <div class="stick-wrap" id="rstick-wrap">
      <div class="stick-bg"></div>
      <div class="stick-dot" id="rstick-dot"></div>
      <div class="stick-label">Mouse · drag</div>
    </div>
    <div class="face-wrap">
      <button class="btn btn-face btn-x face-x" data-field="x">X<br><span style="font-size:.55rem"></span></button>
      <button class="btn btn-face btn-y face-y" data-field="y">Y<br><span style="font-size:.55rem"></span></button>
      <button class="btn btn-face btn-a face-a" data-field="a">A<br><span style="font-size:.55rem"></span></button>
      <button class="btn btn-face btn-b face-b" data-field="b">B<br><span style="font-size:.55rem"></span></button>
    </div>
  </div>

</div>

<div id="hints">
  Click buttons above or press keyboard shortcuts. Keep this tab focused for key input.
  <br>Stick: click &amp; drag on the circle.
</div>

<script>
// ── Browser key → keymap key string ──────────────────────────────────────
const NAMED = {' ':'space', Enter:'enter', Tab:'tab', Escape:'esc',
  ArrowUp:'up', ArrowDown:'down', ArrowLeft:'left', ArrowRight:'right',
  Home:'home', End:'end', Delete:'delete', Insert:'insert',
  Backspace:'backspace', PageUp:'page_up', PageDown:'page_down'};

function keyString(e) {
  if (/^Digit\d$/.test(e.code)) return e.code.slice(5);
  if (e.key.length === 1 && e.key !== ' ') return e.key.toLowerCase();
  const side = e.code.endsWith('Right') ? '_r' : '_l';
  if (e.key === 'Shift') return 'key.shift' + side;
  if (e.key === 'Control') return 'key.ctrl' + side;
  if (e.key === 'Alt') return 'key.alt' + side;
  if (/^F\d+$/.test(e.key)) return 'key.' + e.key.toLowerCase();
  return NAMED[e.key] ? 'key.' + NAMED[e.key] : null;
}

let KEYMAP = {};  // key string → controller field
fetch('/api/keymap').then(r => r.json()).then(map => {
  KEYMAP = map;
  document.querySelectorAll('.btn[data-field]').forEach(btn => {
    const span = btn.querySelector('span');
    const key = Object.keys(map).find(k => map[k] === btn.dataset.field);
    if (span && key) span.textContent = key.replace('key.', '').replace('mouse.', 'mouse ');
  });
});

// ── State ─────────────────────────────────────────────────────────────────
const held = new Set();

function sendKey(keyStr, pressed) {
  fetch('/api/key', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({key: keyStr, pressed}),
  }).catch(() => {});
}

// ── Keyboard events ───────────────────────────────────────────────────────
document.addEventListener('keydown', e => {
  if (e.repeat) return;
  // Esc releases the mouse; don't also press Home.
  if (e.key === 'Escape' && document.pointerLockElement) return;
  const k = keyString(e);
  if (!k || !(k in KEYMAP)) return;
  e.preventDefault();
  held.add(k);
  sendKey(k, true);
  highlightKey(k, true);
});

document.addEventListener('keyup', e => {
  const k = keyString(e);
  if (!k || !(k in KEYMAP)) return;
  e.preventDefault();
  held.delete(k);
  sendKey(k, false);
  highlightKey(k, false);
});

// ── Button click (mouse) ──────────────────────────────────────────────────
document.querySelectorAll('.btn[data-field]').forEach(btn => {
  let down = false;
  const set = pressed => {
    if (pressed === down) return;
    down = pressed;
    fetch('/api/button', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({name: btn.dataset.field, pressed}),
    }).catch(() => {});
    btn.classList.toggle('pressed', pressed);
  };
  btn.addEventListener('mousedown', e => { e.preventDefault(); set(true); });
  btn.addEventListener('mouseup', () => set(false));
  btn.addEventListener('mouseleave', () => set(false));
});

// ── Visual key highlight ──────────────────────────────────────────────────
function highlightKey(keyStr, on) {
  const btn = document.querySelector(`.btn[data-field="${KEYMAP[keyStr]}"]`);
  if (btn) btn.classList.toggle('pressed', on);
}

// ── Stick drag ────────────────────────────────────────────────────────────
function setupStick(wrapId, dotId, keyPrefix) {
  const wrap = document.getElementById(wrapId);
  const dot  = document.getElementById(dotId);
  const R = wrap.offsetWidth / 2;
  let active = false;

  function moveDot(cx, cy) {
    const rect = wrap.getBoundingClientRect();
    let dx = cx - (rect.left + rect.width / 2);
    let dy = cy - (rect.top  + rect.height / 2);
    const dist = Math.hypot(dx, dy);
    const cap  = rect.width / 2 - 14;
    if (dist > cap) { dx = dx/dist*cap; dy = dy/dist*cap; }
    dot.style.left = (50 + dx/rect.width*100)  + '%';
    dot.style.top  = (50 + dy/rect.height*100) + '%';
    // Send as raw axis values [-1, 1]
    const nx = Math.max(-1, Math.min(1, dx / cap));
    const ny = Math.max(-1, Math.min(1, dy / cap));
    fetch('/api/stick', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({side: keyPrefix, x: nx, y: -ny}),
    }).catch(()=>{});
  }

  function resetDot() {
    dot.style.left = '50%';
    dot.style.top  = '50%';
    fetch('/api/stick', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({side: keyPrefix, x: 0, y: 0}),
    }).catch(()=>{});
  }

  wrap.addEventListener('mousedown', e => {
    active = true;
    moveDot(e.clientX, e.clientY);
    e.preventDefault();
  });
  document.addEventListener('mousemove', e => {
    if (!active) return;
    moveDot(e.clientX, e.clientY);
  });
  document.addEventListener('mouseup', () => {
    if (!active) return;
    active = false;
    resetDot();
  });
}

setupStick('lstick-wrap', 'lstick-dot', 'l');
setupStick('rstick-wrap', 'rstick-dot', 'r');

// ── Stick dot update from server state ───────────────────────────────────
function updateStickDot(dotId, x, y) {
  const dot = document.getElementById(dotId);
  const cap = 36; // px radius
  dot.style.left = (50 + x * cap / 45 * 50) + '%';
  dot.style.top  = (50 - y * cap / 45 * 50) + '%';
}

// ── Mouse → right stick (pointer lock) ───────────────────────────────────
const mouseBtn = document.getElementById('mouse-btn');
let mdx = 0, mdy = 0;
mouseBtn.addEventListener('click', () => mouseBtn.requestPointerLock());
document.addEventListener('pointerlockchange', () => {
  mouseBtn.classList.toggle('pressed', !!document.pointerLockElement);
  if (!document.pointerLockElement) MOUSE_KEYS.forEach(k => sendKey(k, false));
  mdx = mdy = 0;
});
document.addEventListener('mousemove', e => {
  if (!document.pointerLockElement) return;
  mdx += e.movementX;
  mdy += e.movementY;
});
setInterval(() => {
  if (!mdx && !mdy) return;
  fetch('/api/mouse', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({dx: mdx, dy: mdy}),
  }).catch(()=>{});
  mdx = mdy = 0;
}, 16);

const MOUSE_KEYS = ['mouse.left', 'mouse.middle', 'mouse.right',
                    'mouse.back', 'mouse.forward'];
['mousedown', 'mouseup'].forEach(type => document.addEventListener(type, e => {
  if (document.pointerLockElement && MOUSE_KEYS[e.button]) {
    e.preventDefault();  // don't let side buttons change page
    sendKey(MOUSE_KEYS[e.button], type === 'mousedown');
  }
}));
document.addEventListener('contextmenu', e => {
  if (document.pointerLockElement) e.preventDefault();
});
document.addEventListener('wheel', e => {
  if (!document.pointerLockElement || !e.deltaY) return;
  const k = e.deltaY < 0 ? 'wheel.up' : 'wheel.down';
  sendKey(k, true);
  setTimeout(() => sendKey(k, false), 100);
});

// ── Status poll ───────────────────────────────────────────────────────────
async function pollStatus() {
  try {
    const r = await fetch('/api/status');
    const j = await r.json();
    const el = document.getElementById('status');
    if (j.connected) {
      el.textContent = '✅ Connected to Switch';
      el.className = 'ok';
    } else {
      el.textContent = '⚡ Waiting for Switch…';
      el.className = '';
    }
    // Update stick dots
    updateStickDot('lstick-dot', j.lx ?? 0, j.ly ?? 0);
    updateStickDot('rstick-dot', j.rx ?? 0, j.ry ?? 0);
  } catch {}
}
setInterval(pollStatus, 800);
pollStatus();
</script>
</body>
</html>
"""


class WebController:
    """Serves the controller UI and translates browser events into ControllerState."""

    def __init__(self, state: ControllerState, keymap: KeyMap,
                 mouse_stick: MouseStick) -> None:
        self._mouse_stick = mouse_stick
        self._router = _InputRouter(state, keymap)
        self._state = state
        self._connected = False
        self._app = self._build_app()
        self._thread: threading.Thread | None = None

    def set_connected(self, value: bool) -> None:
        self._connected = value

    def start(self, host: str = "0.0.0.0", port: int = 8080) -> None:
        import logging as _lg
        _lg.getLogger("werkzeug").setLevel(_lg.WARNING)  # quieten Flask logs
        self._thread = threading.Thread(
            target=lambda: self._app.run(host=host, port=port, debug=False, use_reloader=False),
            daemon=True,
            name="web-ui",
        )
        self._thread.start()
        log.info("Web UI started — open http://localhost:%d in your browser", port)

    def stop(self) -> None:
        self._router.release_all()

    def _build_app(self) -> Flask:
        app = Flask(__name__)

        @app.route("/")
        def index():
            return _HTML

        @app.route("/api/key", methods=["POST"])
        def key_event():
            data = request.get_json(silent=True) or {}
            key = data.get("key", "")
            pressed = bool(data.get("pressed", True))
            if key:
                self._router.apply_key(key, pressed)
            return jsonify(ok=True)

        @app.route("/api/button", methods=["POST"])
        def button_event():
            data = request.get_json(silent=True) or {}
            name = data.get("name", "")
            if name not in BUTTON_FIELDS:
                return jsonify(ok=False), 400
            self._state.set_button(name, bool(data.get("pressed")))
            return jsonify(ok=True)

        @app.route("/api/keymap")
        def keymap_info():
            km = self._router._keymap
            out = {k: "l_stick" for k in km.left_stick}
            out.update({k: "r_stick" for k in km.right_stick})
            out.update({k: f"dpad_{d}" for k, d in km.dpad.items()})
            out.update(km.buttons)
            return jsonify(out)

        @app.route("/api/stick", methods=["POST"])
        def stick_event():
            data = request.get_json(silent=True) or {}
            side = data.get("side", "l")
            x = float(data.get("x", 0.0))
            y = float(data.get("y", 0.0))
            x = max(-1.0, min(1.0, x))
            y = max(-1.0, min(1.0, y))
            self._state.set_stick(side, x, y)  # type: ignore[arg-type]
            return jsonify(ok=True)

        @app.route("/api/mouse", methods=["POST"])
        def mouse_event():
            data = request.get_json(silent=True) or {}
            self._mouse_stick.move(float(data.get("dx", 0)), float(data.get("dy", 0)))
            return jsonify(ok=True)

        @app.route("/api/status")
        def status():
            return jsonify(
                connected=self._connected,
                lx=self._state.l_stick[0],
                ly=self._state.l_stick[1],
                rx=self._state.effective_r_stick[0],
                ry=self._state.effective_r_stick[1],
            )

        return app

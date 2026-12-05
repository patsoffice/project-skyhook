#!/usr/bin/env python3
"""Skyhook saucer preview builder — frames-32x32/ -> index.html.

Embeds the exact pen assignment baked into src/saucer_tiles.h as hex
strings (one hex char per pixel, row-major, 32x32). The page is fully
self-contained: no images, fonts, scripts, or fetches at runtime.

Pure stdlib (no Pillow): includes a minimal RGBA-PNG reader plus a tiny
PIL stub, so `quantize_frame()` is imported from tools/tiles.py itself —
pens cannot drift from the header. Also cross-checks every embedded pen
against the packed tiles decoded from src/saucer_tiles.h.

Usage: python3 tools/build_preview.py   (writes preview/saucer.html)
"""
import json
import os
import re
import struct
import sys
import types
import zlib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES_DIR = os.path.join(BASE, "frames-32x32")
HEADER = os.path.join(BASE, "src", "saucer_tiles.h")


def read_png_rgba(path):
    """Minimal reader: 8-bit non-interlaced RGBA PNG -> rows of (r,g,b,a)."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    pos, raw, width, height, ctype = 8, b"", None, None, None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype4 = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if ctype4 == b"IHDR":
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
            assert depth == 8 and ctype == 6 and interlace == 0, (path, depth, ctype)
        elif ctype4 == b"IDAT":
            raw += chunk
        elif ctype4 == b"IEND":
            break
        pos += 12 + length
    px = zlib.decompress(raw)
    stride = width * 4
    rows, prev, off = [], bytearray(stride), 0
    for y in range(height):
        ftype = px[off]
        off += 1
        cur = bytearray(px[off:off + stride])
        off += stride
        if ftype == 1:
            for i in range(4, stride):
                cur[i] = (cur[i] + cur[i - 4]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                b = prev[i]
                c = prev[i - 4] if i >= 4 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        elif ftype != 0:
            raise ValueError((path, "filter", ftype))
        rows.append([tuple(cur[i:i + 4]) for i in range(0, stride, 4)])
        prev = cur
    return width, height, rows


class FakeImage:
    def __init__(self, path):
        width, height, self._rows = read_png_rgba(path)
        self.size = (width, height)

    def convert(self, mode):
        assert mode == "RGBA"
        return self

    def load(self):
        rows = self._rows

        class Px:
            def __getitem__(self, xy):
                x, y = xy
                return rows[y][x]

        return Px()


# PIL stub so tools/tiles.py imports without Pillow; only Image.open is used.
_pil = types.ModuleType("PIL")
_pil.Image = types.SimpleNamespace(open=lambda path: FakeImage(path))
sys.modules["PIL"] = _pil
sys.path.insert(0, os.path.join(BASE, "tools"))
from tiles import quantize_frame, FRAMES  # noqa: E402  (same pens)

ORDER = (
    ["flat"]
    + [f"bank_l1_{a:03d}" for a in range(0, 360, 20)]
    + [f"bank_l2_{a:03d}" for a in range(0, 360, 20)]
    + [f"bank_l3_{a:03d}" for a in range(0, 360, 20)]
    + [f"bank_l4_{a:03d}" for a in range(0, 360, 20)]
    + [f"bank_l5_{a:03d}" for a in range(0, 360, 20)]
)


def decode_header_pens():
    """Decode the packed tiles in src/saucer_tiles.h back to pen rows."""
    with open(HEADER) as f:
        text = f.read()
    tiles = re.findall(r"\{((?:0x[0-9a-f]{2},?\s*)+)\}", text)
    # Saucer frames plus the gray diamond grid. Laser combo pixels are not
    # emitted: the game addresses them by code and geometry tables, the
    # high-res preview reads the baked renders, and pack-time checks in
    # tools/tiles.py verify the packed bytes. The cross-check below covers
    # the saucer frames only.
    want = (int(re.search(r"#define SKYHOOK_SAUCER_TILES (\d+)", text).group(1))
            + int(re.search(r"#define SKYHOOK_GRID_TILES (\d+)", text).group(1)))
    assert len(tiles) == want, (len(tiles), want)
    out = []
    for t in tiles:
        raw = bytes(int(b, 16) for b in re.findall(r"0x([0-9a-f]{2})", t))
        assert len(raw) == 32, len(raw)
        pens = [[0] * 8 for _ in range(8)]
        for plane in range(4):
            for y in range(8):
                b = raw[plane * 8 + y]
                for x in range(8):
                    if (b >> (7 - x)) & 1:
                        pens[y][x] |= 1 << plane
        out.append(pens)
    return out


HTML_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Skyhook saucer sprite preview</title>
<style>
  body { background: #141414; color: #eee; font: 14px/1.4 system-ui, sans-serif;
         margin: 2em auto; max-width: 560px; padding: 0 1em; text-align: center; }
  canvas#saucer { width: min(78vw, 440px); height: auto;
    image-rendering: crisp-edges; image-rendering: pixelated;
    background-image: conic-gradient(#222 25%, #333 0 50%, #222 0 75%, #333 0);
    background-size: 16px 16px; border: 1px solid #555; }
  .controls { display: flex; flex-wrap: wrap; gap: 0.6em 1.2em; justify-content: center;
    align-items: center; margin: 1em 0; }
  .controls label { display: flex; gap: 0.4em; align-items: center; }
  button { font: inherit; padding: 0.3em 0.8em; cursor: pointer; }
  button[aria-pressed="true"] { outline: 2px solid #ffd400; }
  #frameName { font-family: monospace; }
  figcaption { color: #bbb; max-width: 480px; margin: 0 auto; }
</style>
</head>
<body>
<h1>Skyhook saucer</h1>
<figure>
<canvas id="saucer" width="32" height="32" role="img"
  aria-label="Saucer sprite, frame flat"></canvas>
<figcaption>Renders the actual quantized tile pens from saucer_tiles.h: 91 saucer frames, round-trip verified with zero mismatches. The full tileset (grid plus laser combos) is listed in the header; the laser has its own render preview.</figcaption>
</figure>
<div class="controls">
  <button id="rollBtn" type="button">Pause roll</button>
  <div role="group" aria-label="Bank level">
    <button type="button" data-bank="flat" aria-pressed="true">Flat</button>
    <button type="button" data-bank="l1" aria-pressed="false">L1</button>
    <button type="button" data-bank="l2" aria-pressed="false">L2</button>
    <button type="button" data-bank="l3" aria-pressed="false">L3</button>
    <button type="button" data-bank="l4" aria-pressed="false">L4</button>
    <button type="button" data-bank="l5" aria-pressed="false">L5</button>
  </div>
  <label>Direction <input id="dir" type="range" min="0" max="340" step="20" value="0">
    <span id="dirVal">0</span></label>
  <label>Chase <input id="chase" type="range" min="40" max="400" step="20" value="120">
    <span id="chaseVal">120 ms</span></label>
</div>
<p>Frame: <span id="frameName">flat</span></p>
<script>
"""

HTML_TAIL = """
const ORDER = SKYHOOK.order;
const FRAMES = SKYHOOK.frames;
const BASE = {1:[176,176,176],2:[160,160,160],3:[144,144,144],4:[112,112,112],
  5:[32,32,32],6:[64,64,64],7:[80,80,80]};
const ENGINE = [[220,180,60],[230,150,40],[200,100,40],[180,70,30]];
const MAGENTA = [255,0,255,255];

const canvas = document.getElementById('saucer');
const ctx = canvas.getContext('2d');
const readout = document.getElementById('frameName');
const rollBtn = document.getElementById('rollBtn');
const dirSlider = document.getElementById('dir');
const dirVal = document.getElementById('dirVal');
const chaseSlider = document.getElementById('chase');
const chaseVal = document.getElementById('chaseVal');
const bankBtns = Array.from(document.querySelectorAll('[data-bank]'));

const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const L1 = ORDER.slice(1, 19), L2 = ORDER.slice(19, 37),
      L3 = ORDER.slice(37, 55), L4 = ORDER.slice(55, 73),
      L5 = ORDER.slice(73, 91);
const ROLL_SEQ = ['flat'].concat(L1, L2, L3, L4, L5,
  L4.slice().reverse(), L3.slice().reverse(),
  L2.slice().reverse(), L1.slice().reverse());

let state = { bank: 'flat', dir: 0 };
let currentName = 'flat';
let rollIdx = 0, rollTimer = null, rollPlaying = false;
let chaseStep = 0, chaseTimer = null, chaseMs = 120;

function colorFor(pen) {
  if (pen === 0) return [0, 0, 0, 0];
  if (pen >= 8 && pen <= 11) return ENGINE[(pen - 8 + chaseStep) % 4].concat([255]);
  if (BASE[pen]) return BASE[pen].concat([255]);
  return MAGENTA;
}

function draw(name) {
  currentName = name;
  const hex = FRAMES[name];
  const img = ctx.createImageData(32, 32);
  for (let i = 0; i < 1024; i++) {
    const c = colorFor(parseInt(hex[i], 16));
    img.data[i * 4] = c[0]; img.data[i * 4 + 1] = c[1];
    img.data[i * 4 + 2] = c[2]; img.data[i * 4 + 3] = c[3];
  }
  ctx.putImageData(img, 0, 0);
  readout.textContent = name;
  canvas.setAttribute('aria-label', 'Saucer sprite, frame ' + name);
}

function frameFor(bank, dir) {
  return bank === 'flat' ? 'flat' : 'bank_' + bank + '_' + String(dir).padStart(3, '0');
}

function setBankUI() {
  bankBtns.forEach(function (b) {
    b.setAttribute('aria-pressed', b.dataset.bank === state.bank ? 'true' : 'false');
  });
}

function pauseRoll() {
  if (rollTimer) { clearInterval(rollTimer); rollTimer = null; }
  rollPlaying = false;
  rollBtn.textContent = 'Play roll';
}

function playRoll() {
  pauseRoll();
  rollPlaying = true;
  rollBtn.textContent = 'Pause roll';
  rollTimer = setInterval(function () {
    rollIdx = (rollIdx + 1) % ROLL_SEQ.length;
    draw(ROLL_SEQ[rollIdx]);
  }, 240);
}

function jump(bank, dir) {
  pauseRoll();
  state.bank = bank; state.dir = dir;
  dirSlider.value = String(dir); dirVal.textContent = String(dir);
  setBankUI();
  draw(frameFor(bank, dir));
}

rollBtn.addEventListener('click', function () {
  if (rollPlaying) { pauseRoll(); } else { playRoll(); }
});

bankBtns.forEach(function (b) {
  b.addEventListener('click', function () { jump(b.dataset.bank, state.dir); });
});

dirSlider.addEventListener('input', function () {
  const d = parseInt(dirSlider.value, 10);
  jump(state.bank === 'flat' ? 'l1' : state.bank, d);
});

function startChase() {
  if (chaseTimer) { clearInterval(chaseTimer); chaseTimer = null; }
  if (reduced) return;
  chaseTimer = setInterval(function () {
    chaseStep = (chaseStep + 1) % 4;
    draw(currentName);
  }, chaseMs);
}

chaseSlider.addEventListener('input', function () {
  chaseMs = parseInt(chaseSlider.value, 10);
  chaseVal.textContent = chaseMs + ' ms';
  startChase();
});

draw('flat');
setBankUI();
if (!reduced) playRoll();
startChase();
</script>
</body>
</html>
"""


def main():
    missing = [fn for _, fn in FRAMES
               if not os.path.isfile(os.path.join(FRAMES_DIR, fn))]
    if missing:
        print("saucer.html needs the downsampled saucer frames in "
              "frames-32x32/ (missing %d, e.g. %s)."
              % (len(missing), missing[0]))
        print("Bake them with `make frames` (uses renders/*.png), then rerun.")
        raise SystemExit(1)
    frames = {}
    for name, fn in FRAMES:
        im = FakeImage(os.path.join(FRAMES_DIR, fn))
        assert im.size == (32, 32), (fn, im.size)
        pens, _ = quantize_frame(im)
        frames[name] = "".join(f"{pens[y][x]:x}" for y in range(32) for x in range(32))

    assert sorted(frames) == sorted(ORDER) and len(frames) == 91, "frame set mismatch"
    for name, hx in frames.items():
        assert len(hx) == 1024 and all(c in "0123456789abcdef" for c in hx), name

    # Cross-check: every embedded pen must equal the packed tile in the header.
    header_tiles = decode_header_pens()
    bad = 0
    for fi, name in enumerate(ORDER):
        hx = frames[name]
        for p in range(16):
            # Grid position p is row-major; header tiles are column-major.
            dec = header_tiles[fi * 16 + (p % 4) * 4 + (p // 4)]
            for y in range(8):
                for x in range(8):
                    if int(hx[(p // 4 * 8 + y) * 32 + (p % 4) * 8 + x], 16) != dec[y][x]:
                        bad += 1
    print(f"header cross-check mismatches: {bad}")
    assert bad == 0, "embedded pens differ from src/saucer_tiles.h"

    payload = {"order": ORDER, "frames": {n: frames[n] for n in ORDER}}
    html = HTML_HEAD + "var SKYHOOK = " + json.dumps(payload) + ";" + HTML_TAIL
    os.makedirs(os.path.join(BASE, "preview"), exist_ok=True)
    out = os.path.join(BASE, "preview", "saucer.html")
    with open(out, "w") as f:
        f.write(html)
    print(f"wrote {out}: {len(frames)} frames, {len(html)} bytes")


if __name__ == "__main__":
    main()

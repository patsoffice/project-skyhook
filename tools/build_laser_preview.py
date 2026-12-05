#!/usr/bin/env python3
"""High-res render preview builder: writes preview/high-res.html.

Shows the baked 256px combo renders (renders/laser_cPPP_DDD.png: ship
pose P crossed with laser direction D) referenced by relative path, so
the page stays small. No palette animation: these are final Workbench
pixels, not tile pens. A ship-only toggle flips each view to the plain
saucer render, which is exactly what the occlusion keying compares
against. Pure stdlib.
"""

import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDERS = os.path.join(BASE, "renders")

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Skyhook high-res render preview</title>
<style>
  body { background: #141414; color: #eee; font: 14px/1.4 system-ui, sans-serif;
         margin: 2em auto; max-width: 560px; padding: 0 1em; text-align: center; }
  img#shot { width: min(78vw, 440px); height: auto;
    background-image: conic-gradient(#222 25%, #333 0 50%, #222 0 75%, #333 0);
    background-size: 16px 16px; border: 1px solid #555; }
  .controls { display: flex; flex-wrap: wrap; gap: 0.6em 1.2em; justify-content: center;
    align-items: center; margin: 1em 0; }
  .controls label { display: flex; gap: 0.4em; align-items: center; }
  button { font: inherit; padding: 0.3em 0.8em; cursor: pointer; }
  button[aria-pressed="true"] { outline: 2px solid #ffd400; }
  #comboName, #shipName { font-family: monospace; }
  figcaption { color: #bbb; max-width: 480px; margin: 0 auto; }
</style>
</head>
<body>
<h1>Skyhook high-res renders</h1>
<figure>
<img id="shot" role="img" alt="Laser combo render">
<figcaption>Every ship pose crossed with every laser direction, baked from
Blender: pose 0 is the flat ship, poses 1-90 are bank levels L1-L5 crossed
with 18 headings. The laser rides the mount. Flip to ship-only to compare:
the packed tiles keep only the pixels that differ from the ship frame, so
covered emitters pack to almost nothing.</figcaption>
</figure>
<div class="controls">
  <div role="group" aria-label="Bank level">
    <button type="button" data-bank="flat" aria-pressed="true">Flat</button>
    <button type="button" data-bank="l1" aria-pressed="false">L1</button>
    <button type="button" data-bank="l2" aria-pressed="false">L2</button>
    <button type="button" data-bank="l3" aria-pressed="false">L3</button>
    <button type="button" data-bank="l4" aria-pressed="false">L4</button>
    <button type="button" data-bank="l5" aria-pressed="false">L5</button>
  </div>
  <label>Ship <input id="shipDir" type="range" min="0" max="340" step="20" value="0">
    <span id="shipDirVal">0</span></label>
  <label>Laser <input id="laserDir" type="range" min="0" max="340" step="20" value="0">
    <span id="laserDirVal">0</span></label>
  <label><input id="shipOnly" type="checkbox"> Ship only</label>
</div>
<p>Combo: <span id="comboName">-</span><br>Ship: <span id="shipName">-</span></p>
<script>
const img = document.getElementById('shot');
const comboName = document.getElementById('comboName');
const shipName = document.getElementById('shipName');
const shipDirSlider = document.getElementById('shipDir');
const shipDirVal = document.getElementById('shipDirVal');
const laserDirSlider = document.getElementById('laserDir');
const laserDirVal = document.getElementById('laserDirVal');
const shipOnlyBox = document.getElementById('shipOnly');
const bankBtns = Array.from(document.querySelectorAll('[data-bank]'));

const state = { bank: 'flat', shipDir: 0, laserDir: 0 };

function pad(n) { return String(n).padStart(3, '0'); }

function pose() {
  if (state.bank === 'flat') return 0;
  const lvl = parseInt(state.bank.slice(1), 10);
  return 1 + (lvl - 1) * 18 + state.shipDir / 20;
}

function shipFile() {
  if (state.bank === 'flat') return 'saucer_flat.png';
  return 'saucer_bank_' + state.bank + '_' + pad(state.shipDir) + '.png';
}

function comboFile() {
  return 'laser_c' + pad(pose()) + '_' + pad(state.laserDir) + '.png';
}

function setBankUI() {
  bankBtns.forEach(function (b) {
    b.setAttribute('aria-pressed', b.dataset.bank === state.bank ? 'true' : 'false');
  });
}

function show() {
  const ship = shipFile();
  const combo = comboFile();
  img.src = '../renders/' + (shipOnlyBox.checked ? ship : combo);
  img.alt = shipOnlyBox.checked ? 'Ship render ' + ship : 'Laser combo ' + combo;
  comboName.textContent = combo;
  shipName.textContent = ship;
  shipDirVal.textContent = String(state.shipDir);
  laserDirVal.textContent = String(state.laserDir);
  setBankUI();
}

bankBtns.forEach(function (b) {
  b.addEventListener('click', function () { state.bank = b.dataset.bank; show(); });
});
shipDirSlider.addEventListener('input', function () {
  state.shipDir = parseInt(shipDirSlider.value, 10); show();
});
laserDirSlider.addEventListener('input', function () {
  state.laserDir = parseInt(laserDirSlider.value, 10); show();
});
shipOnlyBox.addEventListener('change', show);

show();
</script>
</body>
</html>
"""


def main():
    # Spot-check the renders this page addresses: flat plus one banked pose.
    for fn in ("laser_c000_000.png", "saucer_flat.png",
               "laser_c090_340.png", "saucer_bank_l5_340.png"):
        path = os.path.join(RENDERS, fn)
        assert os.path.isfile(path), "missing render: " + path
    out = os.path.join(BASE, "preview", "high-res.html")
    os.makedirs(os.path.join(BASE, "preview"), exist_ok=True)
    with open(out, "w") as f:
        f.write(HTML)
    print("wrote %s (%d bytes)" % (out, len(HTML)))


if __name__ == "__main__":
    main()

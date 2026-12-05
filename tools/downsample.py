#!/usr/bin/env python3
"""Skyhook render downsampler — Blender renders -> 32x32 sprite frames.

Codified 2026-12-03, after Patrick asked how the images were downsampled.
This is the exact method used for the 37-frame saucer set that produced
saucer_tiles.h (verified round-trip, 0 mismatches).

Usage:
    python3 tools/downsample.py [renders_dir] [frames_dir]
Defaults: renders/  frames-32x32/  (relative to the game repo root,
i.e. the directory containing tools/.)

Method:
  - Input: one 256x256 RGBA PNG per frame, transparent background.
    Blender Workbench, flat shading, no shadows.
  - Downsample: PIL resize to 32x32 with Image.LANCZOS.
    LANCZOS, not NEAREST and not BOX: at 8x downsample it averages the
    high-res pixels instead of picking one, so thin engine panels and
    the dome edge survive instead of flickering out. NEAREST at this
    ratio drops whole panels depending on alignment.
  - Do NOT let Blender anti-alias into the final palette: render
    high-res, downsample here, then quantize in tools/tiles.py.
  - Preview: upscale the 32x32 back to 256x256 with Image.NEAREST
    (8x, hard pixels, no smoothing) so you see the real sprite pixels.
  - Output: <name>-32x32.png (the tile input) and <name>-32x32-8x.png
    (preview only, never fed to the converter).

Name mapping (renders/ -> frames-32x32/):
  saucer_flat.png            -> flat-32x32.png
  saucer_flat-<hash>.png     -> flat-32x32.png (Blender/MCP export suffix)
  saucer_bank_l1_000.png     -> bank_l1_000-32x32.png
  saucer_bank_l5_340.png     -> bank_l5_340-32x32.png
  laser_c000_000.png           -> combo_000_000-32x32.png
Files with no angle suffix (saucer_bank_l1.png, etc.) and non-square
renders are skipped: those were the old 256x128 test renders.
Sprite frames downsample to 32x32 (plus 8x previews).

After this, run: python3 tools/tiles.py
"""
from PIL import Image
import os, re, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "renders")
DST = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, "frames-32x32")

def frame_name(fn):
    if re.match(r"saucer_flat(-\w+)?\.png$", fn):
        return "flat"
    m = re.match(r"saucer_(bank_l[0-9]_\d{3})\.png$", fn)
    if m:
        return m.group(1)
    if re.match(r"laser_flat(-\w+)?\.png$", fn):
        return "laser_flat"
    m = re.match(r"laser_c(\d{3})_(\d{3})\.png$", fn)
    if m:
        return "combo_%s_%s" % (m.group(1), m.group(2))
    return None

def out_size(name):
    return 32


def main():
    os.makedirs(DST, exist_ok=True)
    done, skipped = [], []
    for fn in sorted(os.listdir(SRC)):
        if not fn.endswith(".png"):
            continue
        if not os.path.isfile(os.path.join(SRC, fn)):
            continue
        name = frame_name(fn)
        if not name:
            skipped.append(fn)
            continue
        im = Image.open(os.path.join(SRC, fn)).convert("RGBA")
        if im.size[0] != im.size[1]:
            skipped.append(f"{fn} (non-square {im.size})")
            continue
        size = out_size(name)
        small = im.resize((size, size), Image.LANCZOS)
        small.save(os.path.join(DST, f"{name}-{size}x{size}.png"))
        # Combo frames are an intermediate keyed in tiles.py; skip the
        # preview upscale (1638 of them would drown the frames dir).
        if size == 32 and not name.startswith("combo_"):
            small.resize((256, 256), Image.NEAREST).save(
                os.path.join(DST, f"{name}-32x32-8x.png"))
        done.append(name)
    print(f"downsampled {len(done)} frames: LANCZOS")
    for n in done:
        print(f"  {n}")
    if skipped:
        print(f"skipped {len(skipped)}: {', '.join(skipped)}")
    print(f"wrote {DST}")

if __name__ == "__main__":
    main()

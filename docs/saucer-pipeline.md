# Saucer sprite pipeline: model → renders → frames → `src/saucer_tiles.h`

How the 37-frame banking saucer gets from Blender into the game.
Regenerate everything after adding or re-rendering (repo root):

```sh
make sprites   # renders/ -> frames-32x32/ -> src/saucer_tiles.h
```

(`make frames` / `make tiles` run the stages separately; the recipes call
`tools/downsample.py` and `tools/tiles.py`, which also work standalone.)
`make preview` rebuilds `preview/saucer.html`, the self-contained browser
preview, from the frames.

## 1. Model: `models/saucer.blend`

One group named `Saucer` (collection + parent empty; banking rotates the
empty, everything else is its child):

- `Hull`: flattened ellipsoid, dia 3.2 × height 0.8, light gray metallic.
- `LaserTrack`: dark gray band around the rim, radius 1.65 × height 0.3.
  No laser dot (the laser is a separate sprite).
- `Dome`: hemisphere, dia 1.2 × height 0.4, slightly darker gray, with
  `DomeRing_1/2/3`, three thin ring lines. No dots of any kind.
- `EnginePanel_00`...`EnginePanel_11`: 12 individual boxes around the rim,
  evenly spaced, sharing one bright-yellow `EnginePanel` material
  (the color-cycling engine: rectangular panels, not dots).

Four materials, kept separate so pens can be split for palette cycling:
`Hull`, `Dome`, `LaserTrack`, `EnginePanel`.

Camera `IsoCam`: orthographic, scale 5.0, at (7.59, −7.59, 5.37), i.e.
looking at the origin from (1, −1, 0.7071), the 2:1 isometric. Saucer stays
centered with padding top and bottom so 24° banks never clip. Light
`KeySun` is fixed in the scene, never parented to the saucer, and every
bank direction is rendered separately, never mirrored (mirroring would
flip the shading).

Posing: bank *toward* movement direction θ by φ about the horizontal axis
(−sinθ, cosθ, 0) via axis-angle on the `Saucer` empty. Flat + 3° (level 1)
+ 6° (level 2) + 9° (level 3) + 12° (level 4) + 15° (level 5),
18 directions each in 20° steps (000...340). File AAA banks toward
screen direction AAA clockwise from screen-up: the IsoCam looks from
world (1, −1), so the script translates each screen heading through
its screen-to-world table and renders that world azimuth under the
same screen-angle filename. Rendered by
`tools/render_saucer_banks.py` headless from Blender.

Render: Blender Workbench, flat light, MATERIAL color, no shadows,
transparent film, 256×256 RGBA PNG.

## 2. Renders: `renders/` (91 files)

`saucer_flat.png` plus `saucer_bank_l{1..5}_000.png` ...
`saucer_bank_l{1..5}_340.png`. Checked in at full
resolution so the downsample step is reproducible.

## 3. Frames: `frames-32x32/` (91 + previews)

`tools/downsample.py`: PIL resize 256×256 → 32×32 with `Image.LANCZOS`
(averages pixels so thin panels survive; NEAREST drops them at 8:1).
`*-32x32.png` files feed the converter; `*-8x.png` files and
`sheet-l1-8x.png` / `sheet-l2-8x.png` are NEAREST-upscaled previews only,
never converter input. Non-square or angle-less renders are skipped.

## 4. Tiles: `src/saucer_tiles.h` (generated, do not hand-edit)

`tools/tiles.py` quantizes each 32×32 frame to 16 pens and packs
Phosphor-layout 4bpp planar tiles (MSB-first, 4 planes × 8 bytes =
32 bytes/tile, matching `atari_system1.rs` `tile_layout`):

- Pen 0 transparent; 1-7 grays (`#B0B0B0` ... `#505050`); 8-11 engine
  panels, assigned per connected component by angle around the center so
  palette cycling pens 8-11 reads as a traveling chase light; 12-14
  grid blues; 15 laser tip cyan.
- Each frame = 4×4 tiles column-major, 16 tiles/frame, 91 × 16 = 1456
  tiles (46,592 bytes). Column-major because a motion object stacks
  consecutive codes downward: one column is one height-4 entry, so a
  32x32 sprite costs 4 MOBs out of the 64-entry bank.
- Gray diamond grid tilemap (Marble Madness floor homage): two 8x8
  tiles (left/right halves of the 16x8 2:1 dimetric cell) generated
  procedurally in `tools/tiles.py`, no Blender input. Total packed:
  1456 + 2 + 432 = 1890 tiles. `SKYHOOK_GRID_BASE + (c & 1)`
  addresses playfield row r, col c. The PROM lookup pages follow
  the tile count (currently pages 0-7).
- `saucer_frame_tile[f][p]`: frame 0 = flat, 1-18 = L1, 19-36 = L2,
  37-54 = L3, 55-72 = L4, 73-90 = L5 (000...340 within each bank);
  tile code = f × 16 + c × 4 + r for grid
  position p = r × 4 + c. Column c alone draws at base f × 16 + c × 4.
- `saucer_palette[16]`: IRGB-4444 words for MO RAM
  (`0x100 + palcolor*16 + pen`).

The script round-trip-verifies every tile (decode → compare pens, 0
mismatches expected) and writes `build/saucer-decoded-verify-8x.png`, a sheet of
all 91 frames as decoded from the packed tiles.

- Laser combos: 91 ship poses crossed with 18 laser dirs
  (`renders/laser_cPPP_DDD.png`), baked by
  `tools/render_laser_combos.py` with the whole ship posed per combo
  and the ring turned so the mount sits on the requested screen
  direction. Each combo keeps only pixels differing from its ship
  render past a noise threshold (connected components of 2+). Each
  column packs only its lit rows, so a blank column costs nothing
  and fully covered combos park both MOBs on one shared blank
  tile. Two MOBs draw the columns, positioned per column from
  `laser_mob_geom` with start codes from `laser_mob_code`. The game
  selects combo pose*18+dir, where pose 0 is flat and the rest fold
  bank level and heading step together. Total: 4725 tiles. The gfx
  ships as eleven 16KB chips mirroring the Marble layout (bank 1
  planes 0-3 lo/hi, bank 2 planes 0-2 upper half only, no plane-3
  chip), so the stock set covers it: bank 1 holds saucer, grid,
  and the first combos; bank 2 holds only pens 0-7, which is all
  the gray laser ever uses. Pages 24-31 are set explicitly to bank
  2, offsets 8-15; the maxpage loop covers the rest.
- Headless `blender --background` aborts on this machine (no Metal
  device for Workbench renders), so baking runs in the live Blender
  session over MCP: show everything, set the saucer rotation and
  ring angle per combo, render three poses per call, then restore
  visibility and rotation.
- `preview/high-res.html` (built by `tools/build_laser_preview.py`)
  pages through the 91x18 combo renders with ship-pose and
  laser-direction pickers plus a ship-only toggle. It references the
  renders by relative path, so there is no palette animation: what
  you see is the final baked pixel.

## 5. Wiring into the game (frame 0 done, rest open)

`src/main.c` includes the header, loads `saucer_palette` into the
motion-object palette bank (`0x100 + pen`), and points 4 height-4
motion-object entries at frame 0's column bases in a 4-wide arrangement
at (152, 104), chained so the beam's list walk terminates. The tile pixels
themselves still come from the probe's `load_gfx` stand-in, not from
cartridge graphics ROMs, which do not exist yet. Next: banking animation
by stepping the frame index with direction/level, and motion.

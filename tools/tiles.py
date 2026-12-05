#!/usr/bin/env python3
"""Skyhook tile converter: 91 saucer frames plus grid, 32x32, 4bpp, Phosphor layout.

Usage: python3 tools/tiles.py
Reads frames-32x32/*-32x32.png, writes src/saucer_tiles.h + decoded verification PNGs.
Pen map (fixed, so all frames agree):
  0 transparent
  1 hull light  #B0B0B0
  2 hull mid    #A0A0A0
  3 dome        #909090
  4 edge grey   #707070
  5 band dark   #202020
  6 band mid    #404040
  7 shadow grey #505050
  8-11 engine panels, assigned by angle around centre (rotating chase,
       pens repeat 8,9,10,11 around the rim; palette cycling moves the
       colours through pens 8-11, so the light travels around)
  12-14 grid blues, 15 unused (the tip lens reads as light gray)
Tile packing: planar MSB-first, 4 planes x 8 bytes = 32 bytes/tile,
matching Phosphor atari_system1.rs tile_layout (char_increment 64 bits).
Frames: flat + bank_l1_000..340 .. bank_l5_000..340 (18 dirs x 5 levels,
3/6/9/12/15 deg). Each frame: 4 across x 4 down = 16 tiles in
column-major order (down one column, then the next). Total 91*16 = 1456
tiles, plus the 32-tile gray diamond grid = 1488 packed. Column-major
because a
System 1 motion object is one tile wide and stacks consecutive codes
downward, so one column (codes f*16+c*4 .. f*16+c*4+3) is one height-4
entry and a 32x32 sprite costs 4 MOBs instead of 16.
The tilemap is a gray diamond grid (Marble Madness floor homage):
64x32 2:1 dimetric cells, 1px dark lines, alternating light/mid row
bands. Thirty-two 8x8 tiles (8 across, 4 down, row-major) repeat
across every row, so the game fills row r, col c with
SKYHOOK_GRID_BASE + ((r & 3) << 3) + (c & 7).
Grid pens 12-14 carry their own blues in both palette banks; the
saucer frames never use pens above 11, so the ship stays gray.
"""
from PIL import Image
import os, math
from collections import deque

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES_DIR = os.path.join(BASE, "frames-32x32")
OUT_H = os.path.join(BASE, "src", "saucer_tiles.h")

GREYS = [(176,176,176),(160,160,160),(144,144,144),(112,112,112),
         (32,32,32),(64,64,64),(80,80,80)]
GREY_PENS = [1,2,3,4,5,6,7]

def is_engine(r,g,b,a):
    return a>=128 and r>150 and g>100 and b<130 and r-b>60

def nearest_grey_pen(r,g,b):
    best, bd = 1, 1e9
    for pen,(pr,pg,pb) in zip(GREY_PENS, GREYS):
        d=(r-pr)**2+(g-pg)**2+(b-pb)**2
        if d<bd: bd, best = d, pen
    return best

def quantize_frame(im):
    """Return 32x32 pen indices. Engine panels get pens 8-11 by angle."""
    w,h = im.size
    px = im.load()
    pens = [[0]*w for _ in range(h)]
    engine = [[False]*w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r,g,b,a = px[x,y]
            if a < 128:
                pens[y][x]=0
            elif is_engine(r,g,b,a):
                engine[y][x]=True
                pens[y][x]=8  # placeholder, reassigned below
            else:
                pens[y][x]=nearest_grey_pen(r,g,b)
    # connected components of engine pixels (4-connected)
    seen=[[False]*w for _ in range(h)]
    comps=[]
    for y in range(h):
        for x in range(w):
            if engine[y][x] and not seen[y][x]:
                q=deque([(x,y)]); seen[y][x]=True; cells=[]
                while q:
                    cx,cy=q.popleft(); cells.append((cx,cy))
                    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                        nx,ny=cx+dx,cy+dy
                        if 0<=nx<w and 0<=ny<h and engine[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx]=True; q.append((nx,ny))
                comps.append(cells)
    # centre of saucer ~ (16,16); sort components by angle, assign 8..11
    def angle(cells):
        cx=sum(x for x,y in cells)/len(cells); cy=sum(y for x,y in cells)/len(cells)
        return math.atan2(cy-16, cx-16)
    comps.sort(key=angle)
    for i,cells in enumerate(comps):
        pen=8+(i%4)
        for x,y in cells: pens[y][x]=pen
    return pens, len(comps)

def pack_tile(pens, tx, ty):
    out=bytearray()
    for plane in range(4):
        for y in range(8):
            b=0
            for x in range(8):
                pen=pens[ty*8+y][tx*8+x]
                if (pen>>plane)&1: b|=1<<(7-x)
            out.append(b)
    return bytes(out)

def pack_window(pens, ox, oy):
    """Pack one 8x8 tile at absolute pixel origin (ox, oy)."""
    out=bytearray()
    for plane in range(4):
        for y in range(8):
            b=0
            for x in range(8):
                pen=pens[oy+y][ox+x]
                if (pen>>plane)&1: b|=1<<(7-x)
            out.append(b)
    return bytes(out)

def decode_tile(data):
    pens=[[0]*8 for _ in range(8)]
    for plane in range(4):
        for y in range(8):
            b=data[plane*8+y]
            for x in range(8):
                if (b>>(7-x))&1: pens[y][x]|=1<<plane
    return pens

# Gray diamond grid pens: own blues, clear of the saucer grays.
GRID_LINE_PEN = 12   # navy line
GRID_LIGHT_PEN = 13  # icy light fill
GRID_MID_PEN = 14    # steel mid fill

def grid_tile_pens(tx, ty):
    """Pens for one 8x8 block of the 64x32 diamond cell.

    Grid lines are the lattice x+2y = 32 (mod 64) and x-2y = 32
    (mod 64): 1px diagonals meeting at vertices (32,0) and (0,16)
    of each cell. Other pixels take the shade of their diamond row:
    even rows light, odd rows mid (diamond centers sit at
    (64i + 32*(j&1), 16j)).
    """
    pens = [[0] * 8 for _ in range(8)]
    for y in range(8):
        for x in range(8):
            gx = tx * 8 + x
            gy = ty * 8 + y
            if (gx + 2 * gy - 32) % 64 == 0 or (gx - 2 * gy - 32) % 64 == 0:
                pens[y][x] = GRID_LINE_PEN
                continue
            best, bj = None, 0
            for j in (-1, 0, 1, 2):
                for i in (-1, 0, 1):
                    cx = 64 * i + (32 if j & 1 else 0)
                    cy = 16 * j
                    m = abs(gx - cx) / 32 + abs(gy - cy) / 16
                    if best is None or m < best:
                        best, bj = m, j
            pens[y][x] = GRID_LIGHT_PEN if bj % 2 == 0 else GRID_MID_PEN
    return pens

FRAMES=[('flat','flat-32x32.png')]
for lvl in ('l1','l2','l3','l4','l5'):
    for a in range(0,360,20):
        FRAMES.append((f'bank_{lvl}_{a:03d}', f'bank_{lvl}_{a:03d}-32x32.png'))

def main():
    all_tiles=[]; frame_tiles={}; stats=[]
    for name, fn in FRAMES:
        im=Image.open(os.path.join(FRAMES_DIR, fn)).convert('RGBA')
        assert im.size==(32,32), (fn, im.size)
        pens, ncomp = quantize_frame(im)
        tiles=[]
        for tx in range(4):
            for ty in range(4):
                tiles.append(pack_tile(pens, tx, ty))
        frame_tiles[name]=tiles
        all_tiles.extend(tiles)
        stats.append((name, ncomp, len(set(p for row in pens for p in row))))
    NSAUCER = len(all_tiles)
    # Gray diamond grid: 8x4 8x8 blocks of the 64x32 cell, packed in
    # row-major order. The game repeats them across every playfield
    # row, so the grid has no seams or margins.
    grid_grids = [grid_tile_pens(tx, ty) for ty in range(4) for tx in range(8)]
    grid_tiles = [pack_tile(pens, 0, 0) for pens in grid_grids]
    all_tiles.extend(grid_tiles)
    assert len(all_tiles) == NSAUCER + 32, len(all_tiles)
    NSGRID = len(all_tiles)
    # Laser combos: 91 ship poses x 18 laser dirs, occlusion-keyed
    # against the ship-only render at 256px (diff past KEY_DIFF counts
    # as laser). A combo keeps only its differing pixels; covered
    # emitters pack nothing and share one blank tile pair. Each
    # non-empty combo packs a tile-aligned 2x2 window: two height-2
    # MOBs draw it, positioned by the per-combo window origin.
    # Column-major: column tx holds tiles tx*2, tx*2+1 consecutively,
    # matching the height-2 MOB strip.
    COMBO_POSES = 91
    COMBO_DIRS = 18
    KEY_DIFF = 64
    MIN_COMPONENT = 2

    def ship_frame_for(pose):
        if pose == 0:
            return os.path.join(FRAMES_DIR, "flat-32x32.png")
        lvl = (pose - 1) // 18 + 1
        di = (pose - 1) % 18
        return os.path.join(FRAMES_DIR,
                            "bank_l%d_%03d-32x32.png" % (lvl, di * 20))

    # Shared blank tile: fully covered combos park both MOB entries
    # here (transparent, so the saucer shows through undisturbed).
    all_tiles.append(bytes(32))
    BLANK = NSGRID
    assert len(all_tiles) == NSGRID + 1, len(all_tiles)
    bad = 0
    combo_codes = []   # per combo: [c0, c1] column strip start tiles
    combo_windows = [] # per combo: [wx, wy] window origin in frame px
    combo_geom = []    # per combo: [dy0, dy1, h0, h1] per-column offset/height
    n_empty = 0
    biggest = (0, None)
    def components(mask):
        seen = [[False] * 32 for _ in range(32)]
        out = []
        for y in range(32):
            for x in range(32):
                if not mask[y][x] or seen[y][x]:
                    continue
                stack = [(x, y)]
                seen[y][x] = True
                cells = []
                while stack:
                    cx, cy = stack.pop()
                    cells.append((cx, cy))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < 32 and 0 <= ny < 32 \
                                and mask[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
                out.append(cells)
        return out

    for pose in range(COMBO_POSES):
        ship_im = Image.open(ship_frame_for(pose)).convert("RGBA")
        assert ship_im.size == (32, 32), pose
        spx0 = ship_im.load()
        for d in range(COMBO_DIRS):
            di = d
            small = Image.open(os.path.join(
                FRAMES_DIR,
                "combo_%03d_%03d-32x32.png" % (pose, di * 20))).convert("RGBA")
            assert small.size == (32, 32), (pose, d)
            spx = small.load()
            # Key: 32px pixels differing past KEY_DIFF from the ship
            # frame, in components of MIN_COMPONENT or more. Speckles
            # drop out; the emitter body always survives.
            key = [[False] * 32 for _ in range(32)]
            for y in range(32):
                for x in range(32):
                    r, g, b, a = spx[x, y]
                    r2, g2, b2, a2 = spx0[x, y]
                    if abs(r - r2) + abs(g - g2) + abs(b - b2) \
                            + abs(a - a2) > KEY_DIFF:
                        key[y][x] = True
            for cells in components(key):
                if len(cells) < MIN_COMPONENT:
                    for cx, cy in cells:
                        key[cy][cx] = False
            xs = [x for y in range(32) for x in range(32) if key[y][x]]
            if not xs:
                combo_codes.append([BLANK, BLANK])
                combo_windows.append((0, 0))
                combo_geom.append([0, 0, 0, 0])
                n_empty += 1
                continue
            ys = [y for y in range(32) for x in range(32) if key[y][x]]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            if (x1 - x0 + 1) * (y1 - y0 + 1) > biggest[0]:
                biggest = ((x1 - x0 + 1) * (y1 - y0 + 1),
                           (pose, d, x0, y0, x1, y1))
            wx = (x0 // 8) * 8
            wy = (y0 // 8) * 8
            assert x1 - wx < 16 and y1 - wy < 16, (pose, d, x0, y0, x1, y1)
            assert wx + 16 <= 32 and wy + 16 <= 32, (pose, d, wx, wy)
            combo_windows.append((wx, wy))
            # Pens: transparent where not keyed, gray map everywhere
            # else (the tip lens reads as light gray at 32x32).
            pens = [[0] * 32 for _ in range(32)]
            for y in range(32):
                for x in range(32):
                    if not key[y][x]:
                        pens[y][x] = 0
                        continue
                    r, g, b, a = spx[x, y]
                    pens[y][x] = 0 if a < 128 \
                        else nearest_grey_pen(r, g, b)
            # Per column: which of the two 8px rows hold content.
            # Blank columns park on the shared blank tile; mixed
            # columns keep only their lit rows, positioned by dy.
            # colinfo[c] = (dy, h, code): strip starts at code and
            # runs h consecutive tiles.
            colinfo = []
            for tx in range(2):
                rows = [ty for ty in range(2)
                        if any(pens[wy + ty * 8 + y][wx + tx * 8 + x]
                               for y in range(8) for x in range(8))]
                if not rows:
                    colinfo.append((0, 0, BLANK))
                elif len(rows) == 2:
                    base = len(all_tiles)
                    for ty in range(2):
                        all_tiles.append(
                            pack_window(pens, wx + tx * 8, wy + ty * 8))
                    colinfo.append((0, 2, base))
                else:
                    ty = rows[0]
                    base = len(all_tiles)
                    all_tiles.append(
                        pack_window(pens, wx + tx * 8, wy + ty * 8))
                    colinfo.append((ty * 8, 1, base))
            combo_codes.append([colinfo[0][2], colinfo[1][2]])
            combo_geom.append([colinfo[0][0], colinfo[1][0],
                               colinfo[0][1], colinfo[1][1]])
            # Round-trip verify the packed tiles against the pens.
            for tx in range(2):
                dy, h, base = colinfo[tx]
                for ty in range(h):
                    dec = decode_tile(all_tiles[base + ty])
                    oy = wy + dy + ty * 8
                    for y in range(8):
                        for x in range(8):
                            if dec[y][x] != pens[oy + y][wx + tx * 8 + x]:
                                bad += 1
    # round-trip verify: decode every tile and compare pens
    for name, _ in FRAMES:
        im=Image.open(os.path.join(FRAMES_DIR, f'{name}-32x32.png')).convert('RGBA')
        pens,_=quantize_frame(im)
        for ty in range(4):
            for tx in range(4):
                dec=decode_tile(frame_tiles[name][tx*4+ty])
                for y in range(8):
                    for x in range(8):
                        if dec[y][x]!=pens[ty*8+y][tx*8+x]: bad+=1
    for ti, pens in enumerate(grid_grids):
        dec = decode_tile(all_tiles[NSAUCER + ti])
        for y in range(8):
            for x in range(8):
                if dec[y][x] != pens[y][x]:
                    bad += 1
    # Blank tile decodes to pen 0 everywhere (see-through).
    dec = decode_tile(all_tiles[BLANK])
    for y in range(8):
        for x in range(8):
            if dec[y][x] != 0:
                bad += 1
    # Stock bank 2 has no third plane: every tile at index 4096+
    # must use pens 0-7 only, or it renders wrong on hardware.
    for t in range(4096, len(all_tiles)):
        dec = decode_tile(all_tiles[t])
        for y in range(8):
            for x in range(8):
                assert dec[y][x] <= 7, (t, x, y, dec[y][x])
    print(f"frames={len(FRAMES)} combos={len(combo_codes)} tiles={len(all_tiles)} bytes={len(all_tiles)*32} roundtrip_mismatches={bad}")
    print(f"  combos empty: {n_empty}, biggest window {biggest[0]}px {biggest[1]}")
    for name, ncomp, npens in stats: print(f"  {name}: engine_panels={ncomp} pens_used={npens}")
    nbanks = max(t for codes in combo_codes for t in codes + [NSAUCER]) // 4096 + 1
    print(f"  gfx banks used: {nbanks} (bank ids 1..{nbanks})")
    # emit C header
    with open(OUT_H,'w') as f:
        f.write("/* Project Skyhook tiles, generated by tools/tiles.py\n")
        f.write("   91 saucer frames (flat + bank L1-L5 at 3/6/9/12/15 deg,\n")
        f.write("   18 dirs x 20 deg), 32x32, 4bpp, 16 tiles/frame, 1456 tiles,\n")
        f.write("   plus the 32-tile gray diamond grid and laser combos:\n")
        f.write("   32 bytes/tile planar MSB-first.\n")
        f.write("   Pen 0 transparent, 1-7 grays, 8-11 engine panels (rotating chase),\n")
        f.write("   12-14 grid blues, 15 unused.\n")
        f.write("   Palette: IRGB-4444 words, 0x100 + palcolor*16 + pen in MO RAM. */\n\n")
        f.write("#pragma once\n#include <stdint.h>\n\n")
        f.write("#define SKYHOOK_SAUCER_FRAMES 91\n#define SKYHOOK_SAUCER_TILES_PER_FRAME 16\n#define SKYHOOK_SAUCER_TILES 1456\n\n")
        f.write("#ifdef SKYHOOK_TILE_PIXELS\n")
        f.write("static const uint8_t saucer_tiles[SKYHOOK_SAUCER_TILES][32] = {\n")
        for i,t in enumerate(all_tiles[:NSAUCER]):
            f.write("  {"+", ".join(f"0x{b:02x}" for b in t)+"},\n")
        f.write("};\n#endif\n\n")
        f.write("/* Frame order: 0=flat, 1-18=L1, 19-36=L2, 37-54=L3, 55-72=L4,\n")
        f.write("   73-90=L5 (000..340 in 20 deg steps within each bank).\n")
        f.write("   Tile code for frame f, grid row r, grid col c = f*16 + c*4 + r.\n")
        f.write("   Column c alone is a height-4 strip at base f*16 + c*4.\n")
        f.write("   Table index is the row-major grid position p = r*4 + c. */\n")
        f.write("static const uint16_t saucer_frame_tile[SKYHOOK_SAUCER_FRAMES][16] = {\n")
        for fi,(name,_) in enumerate(FRAMES):
            codes=[str(fi*16+(p%4)*4+(p//4)) for p in range(16)]
            f.write("  {"+", ".join(codes)+f"}}, /* {name} */\n")
        f.write("};\n\n")
        # palette: pen -> IRGB4444 (I=15 for opaque pens, 0 for transparent)
        palette={0:0x0000,1:0xFBBB,2:0xFAAA,3:0xF999,4:0xF777,5:0xF222,6:0xF444,7:0xF555,
                 8:0xFDC8,9:0xFCB6,10:0xFA95,11:0xF963,12:0x8248,13:0xFACF,14:0xD8AD,15:0xF3DF}
        f.write("static const uint16_t saucer_palette[16] = {\n  ")
        f.write(", ".join(f"0x{palette[p]:04x}" for p in range(16)))
        f.write("\n};\n\n")
        f.write("/* Gray diamond grid: 8x4 8x8 blocks of the 64x32 2:1 dimetric\n")
        f.write("   cell (Marble Madness floor homage), row-major. Tile code\n")
        f.write("   for playfield row r, col c is SKYHOOK_GRID_BASE +\n")
        f.write("   ((r & 3) << 3) + (c & 7); the pattern repeats across\n")
        f.write("   every row, so the grid fills the screen.\n")
        f.write("   Pens are the grid blues (13 light, 14 mid, 12 line). */\n")
        f.write("#define SKYHOOK_GRID_BASE %d\n" % NSAUCER)
        f.write("#define SKYHOOK_GRID_TILES 32\n\n")
        f.write("#ifdef SKYHOOK_TILE_PIXELS\n")
        f.write("static const uint8_t skyhook_grid_tiles[SKYHOOK_GRID_TILES][32] = {\n")
        for t in all_tiles[NSAUCER:NSGRID]:
            f.write("  {"+", ".join(f"0x{b:02x}" for b in t)+"},\n")
        f.write("};\n#endif\n\n")
        f.write("/* Laser combos: 91 ship poses x 18 dirs, occlusion-keyed: a\n")
        f.write("   combo keeps only pixels differing from its ship frame, so\n")
        f.write("   covered emitters pack nothing and share one blank tile.\n")
        f.write("   Each non-empty column packs only its lit rows (tight\n")
        f.write("   windows): two MOBs draw it, positioned per column.\n")
        f.write("   Entries are full game words (page<<8|code): tiles past\n")
        f.write("   4095 live in gfx bank 2, whose pages the PROM maps\n")
        f.write("   automatically. laser_mob_code[i] gives column strip start\n")
        f.write("   codes; laser_mob_geom[i] gives wx, wy, dy0, dy1, h0, h1:\n")
        f.write("   MOB x = SAUCER_X + wx + c*8, top = SAUCER_Y + wy + dy_c,\n")
        f.write("   height h_c (0 parks on the shared blank tile). All pens\n")
        f.write("   stay at 7 or below past tile 4095, matching stock bank 2\n")
        f.write("   (no plane 3): the tip lens reads as light gray. */\n")
        f.write("#define SKYHOOK_LASER_BASE %d\n" % NSGRID)
        f.write("#define SKYHOOK_LASER_COMBOS %d\n" % len(combo_codes))
        def word_for(t):
            # Bank 1 tiles address directly; bank 2 tiles sit in the
            # upper half of each plane (local 2048+), addressed as
            # pages 24-31, offsets 8-15.
            if t < 4096:
                return ((t >> 8) << 8) | (t & 0xFF)
            i = t - 4096
            assert i < 2048, t
            return ((24 + (i >> 8)) << 8) | (i & 0xFF)

        f.write("#define SKYHOOK_BLANK_TILE_WORD %d\n"
                % word_for(BLANK))
        f.write("#define SKYHOOK_PACKED_TILES %d\n\n" % len(all_tiles))

        f.write("static const uint16_t laser_mob_code[SKYHOOK_LASER_COMBOS][2] = {\n")
        for ci, codes in enumerate(combo_codes):
            pose, d = divmod(ci, 18)
            words = [str(word_for(t)) for t in codes]
            f.write("  {" + ", ".join(words)
                    + f"}}, /* pose {pose:02d} dir {d * 20:03d} */\n")
        f.write("};\n\n")
        f.write("static const unsigned char laser_mob_geom[SKYHOOK_LASER_COMBOS][6] = {\n")
        for ci in range(len(combo_codes)):
            wx, wy = combo_windows[ci]
            dy0, dy1, h0, h1 = combo_geom[ci]
            pose, d = divmod(ci, 18)
            f.write("  {%d, %d, %d, %d, %d, %d}, /* pose %02d dir %03d */\n"
                    % (wx, wy, dy0, dy1, h0, h1, pose, d * 20))
        f.write("};\n\n")
    print("wrote", OUT_H)
    # Board-layout graphics ROMs for the Phosphor skyhook wrapper: one
    # 16KB file per chip, mirroring the Marble set. Bank 1 holds planes
    # 0-3 in full (two chips each: tiles 0-2047, 2048-4095). Bank 2
    # holds planes 0-2, upper half only (tiles 2048-4095 of the bank),
    # exactly where the Marble dumps sit; there is no plane-3 chip, so
    # every bank-2 tile must stay at pen 7 or below (asserted above).
    # Unpacked bytes stay 0xFF, which decodes to pen 0 (transparent)
    # after the wrapper's invert, so any tile code past the packed
    # tiles renders nothing. Bits are stored inverted, MAME chip order:
    # the wrapper inverts on load like the Marble tiles, so the files
    # must NOT be pre-inverted here.
    #
    # A game word addresses (page<<8|code); word_for() maps it so bank
    # 2 lands in the upper half: page 24-31 selects bank 2, offset
    # 8-15 through the PROM's active-low bank bits.
    assert len(all_tiles) <= 4096 + 2048, len(all_tiles)
    max_tile = len(all_tiles) - 1
    nbanks = max_tile // 4096 + 1
    assert nbanks <= 2, (len(all_tiles), nbanks)
    gfx_size = (nbanks - 1) * 0x80000 + 0x40000
    gfx = bytearray(b"\xff" * gfx_size)
    for t, tile in enumerate(all_tiles):
        bank = t // 4096 + 1
        i = t % 4096
        # Bank 2 tiles sit in the upper half of each plane, where the
        # Marble dumps sit; bank 1 fills its planes from zero.
        bi = i if bank == 1 else 2048 + i
        assert bi + 1 <= 4096, (t, bank, i)
        for p in range(4 if bank == 1 else 3):
            raw = tile[p * 8:p * 8 + 8]
            off = (bank - 1) * 0x80000 + p * 0x10000 + bi * 8
            gfx[off:off + 8] = bytes(b ^ 0xFF for b in raw)
    # Slice the image into 16KB chip files. Bank 1: planes 0-3, low and
    # high halves. Bank 2: planes 0-2, upper half only (no plane 3).
    gfx_chips = []
    for p in range(4):
        for h, half in ((0, "lo"), (1, "hi")):
            gfx_chips.append(("gfx_b1_p%d_%s.bin" % (p, half),
                              p * 0x10000 + h * 0x4000))
    for p in range(3):
        gfx_chips.append(("gfx_b2_p%d.bin" % p,
                          0x80000 + p * 0x10000 + 0x4000))
    written = []
    for name, base in gfx_chips:
        path = os.path.join(BASE, "build", name)
        with open(path, "wb") as f:
            f.write(gfx[base:base + 0x4000])
        # Read back: each chip must equal its slice of the image.
        with open(path, "rb") as f:
            assert f.read() == bytes(gfx[base:base + 0x4000]), name
        written.append(name)
    print("wrote %d gfx chips: %s" % (len(written), ", ".join(written)))
    print("gfx image covers banks 1..%d, wrapper region must be >= %#x"
          % (nbanks, gfx_size))
    # Fixed mapping PROMs: every entry in both halves addresses its bank
    # at 4bpp, colour 0. The word high byte selects the lookup, whose
    # 4-bit code offset becomes the tile code high bits; the game writes
    # full tile codes and the hardware splits them. Pages 0-15 hit bank
    # 1 by the stock auto-increment; pages 24-31 are set explicitly to
    # bank 2, offsets 8-15, matching the upper-half chip positions.
    # Playfield half first
    # (prom1 @ 0x000, prom2 @ 0x200), motion-object half
    # (prom1 @ 0x100, prom2 @ 0x300). The playfield half is mirrored at
    # +0x80 for the tile-bank-1 bankselect setting.
    prom = bytearray(0x400)
    prom[0x200:0x400] = b"\x0f" * 0x200
    maxpage = (len(all_tiles) - 1) >> 8
    for page in range(1, maxpage + 1):
        prom[0x100 + page] = page  # MO lookups: bank 1, colour 0
        prom[0x000 + page] = page  # playfield lookups
        prom[0x080 + page] = page  # playfield, tile bank 1 selected
    # Bank 2 upper half: pages 24-31 address bank 2, offsets 8-15.
    # The m1 byte carries its own bank select (0x10 set, 0x20 clear),
    # so no wrapper change is needed beyond the bigger region.
    for page in range(24, 32):
        prom[0x100 + page] = page
        prom[0x000 + page] = page
        prom[0x080 + page] = page
    prom_path = os.path.join(BASE, "build", "saucer_prom.bin")
    with open(prom_path, "wb") as f:
        f.write(prom)
    print("wrote", prom_path, len(prom), "bytes")
    # decoded verification sheet: reassemble pens -> RGB, 8x scale
    pal_rgb={0:(0,0,0,0),1:(176,176,176,255),2:(160,160,160,255),3:(144,144,144,255),
             4:(112,112,112,255),5:(32,32,32,255),6:(64,64,64,255),7:(80,80,80,255),
             8:(220,180,60,255),9:(230,150,40,255),10:(200,100,40,255),11:(180,70,30,255),
             12:(18,36,72,255),13:(169,203,254,255),14:(117,146,190,255),15:(50,221,255,255)}
    sheet=Image.new('RGBA',(7*32,13*32),(0,0,0,0))
    for i,(name,_) in enumerate(FRAMES):
        im=Image.new('RGBA',(32,32),(0,0,0,0))
        px=im.load()
        tiles=frame_tiles[name]
        for ty in range(4):
            for tx in range(4):
                dec=decode_tile(tiles[tx*4+ty])
                for y in range(8):
                    for x in range(8):
                        px[tx*8+x,ty*8+y]=pal_rgb[dec[y][x]]
        sheet.paste(im,((i%7)*32,(i//7)*32))
    sheet=sheet.resize((7*32*8,13*32*8), Image.NEAREST)
    build_dir=os.path.join(BASE,"build")
    os.makedirs(build_dir,exist_ok=True)
    sheet_path=os.path.join(build_dir,"saucer-decoded-verify-8x.png")
    sheet.save(sheet_path)
    print("wrote decoded verification sheet:",sheet_path)

if __name__=="__main__": main()

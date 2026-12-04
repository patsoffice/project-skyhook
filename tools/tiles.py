#!/usr/bin/env python3
"""Skyhook saucer tile converter — 91 frames, 32x32, 4bpp, Phosphor layout.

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
  12-15 unused for now
Tile packing: planar MSB-first, 4 planes x 8 bytes = 32 bytes/tile,
matching Phosphor atari_system1.rs tile_layout (char_increment 64 bits).
Frames: flat + bank_l1_000..340 .. bank_l5_000..340 (18 dirs x 5 levels,
3/6/9/12/15 deg). Each frame: 4 across x 4 down = 16 tiles in
column-major order (down one column, then the next). Total 91*16 = 1456
tiles, plus 4 pre-rendered 160x160 iso panels (20x20 tiles each, packed
row-major) = 3056 packed. Column-major because a
System 1 motion object is one tile wide and stacks consecutive codes
downward, so one column (codes f*16+c*4 .. f*16+c*4+3) is one height-4
entry and a 32x32 sprite costs 4 MOBs instead of 16.
Panels are baked by tools/render_panels.py (Blender, same 2:1 iso camera
as the saucer): plinth plus 18x18 text grid per panel, 4 panels.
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

def decode_tile(data):
    pens=[[0]*8 for _ in range(8)]
    for plane in range(4):
        for y in range(8):
            b=data[plane*8+y]
            for x in range(8):
                if (b>>(7-x))&1: pens[y][x]|=1<<plane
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
    # Pre-rendered iso panels: 160x160 RGBA renders, one 20x20 tile grid
    # each, packed row-major (game blits panel i at base + i*400 + r*20+c).
    # Nearest grey wins; alpha < 128 stays pen 0 (transparent).
    PANELS = [f'panel_{i}-160x160.png' for i in range(4)]
    panel_grids = []
    panel_tiles = []
    for name in PANELS:
        im = Image.open(os.path.join(FRAMES_DIR, name)).convert('RGBA')
        assert im.size == (160, 160), (name, im.size)
        px = im.load()
        pens = [[0] * 160 for _ in range(160)]
        for y in range(160):
            for x in range(160):
                r, g, b, a = px[x, y]
                pens[y][x] = 0 if a < 128 else nearest_grey_pen(r, g, b)
        panel_grids.append(pens)
        for ty in range(20):
            for tx in range(20):
                t = bytearray()
                for plane in range(4):
                    for yy in range(8):
                        bb = 0
                        for xx in range(8):
                            if (pens[ty * 8 + yy][tx * 8 + xx] >> plane) & 1:
                                bb |= 1 << (7 - xx)
                        t.append(bb)
                panel_tiles.append(bytes(t))
    all_tiles.extend(panel_tiles)
    assert len(all_tiles) == NSAUCER + 4 * 400, len(all_tiles)
    # round-trip verify: decode every tile and compare pens
    bad=0
    for name, _ in FRAMES:
        im=Image.open(os.path.join(FRAMES_DIR, f'{name}-32x32.png')).convert('RGBA')
        pens,_=quantize_frame(im)
        for ty in range(4):
            for tx in range(4):
                dec=decode_tile(frame_tiles[name][tx*4+ty])
                for y in range(8):
                    for x in range(8):
                        if dec[y][x]!=pens[ty*8+y][tx*8+x]: bad+=1
    for pi, pens in enumerate(panel_grids):
        base = NSAUCER + pi * 400
        for ty in range(20):
            for tx in range(20):
                dec = decode_tile(all_tiles[base + ty * 20 + tx])
                for y in range(8):
                    for x in range(8):
                        if dec[y][x] != pens[ty * 8 + y][tx * 8 + x]:
                            bad += 1
    print(f"frames={len(FRAMES)} tiles={len(all_tiles)} bytes={len(all_tiles)*32} roundtrip_mismatches={bad}")
    for name, ncomp, npens in stats: print(f"  {name}: engine_panels={ncomp} pens_used={npens}")
    # emit C header
    with open(OUT_H,'w') as f:
        f.write("/* Project Skyhook — saucer tiles, generated by tools/tiles.py\n")
        f.write("   91 frames (flat + bank L1-L5 at 3/6/9/12/15 deg, 18 dirs x 20 deg),\n")
        f.write("   32x32, 4bpp, 16 tiles/frame, 1456 tiles total, 32 bytes/tile planar MSB-first.\n")
        f.write("   Pen 0 transparent, 1-7 greys, 8-11 engine panels (rotating chase).\n")
        f.write("   Palette: IRGB-4444 words, 0x100 + palcolor*16 + pen in MO RAM. */\n\n")
        f.write("#pragma once\n#include <stdint.h>\n\n")
        f.write("#define SKYHOOK_SAUCER_FRAMES 91\n#define SKYHOOK_SAUCER_TILES_PER_FRAME 16\n#define SKYHOOK_SAUCER_TILES 1456\n\n")
        f.write("static const uint8_t saucer_tiles[SKYHOOK_SAUCER_TILES][32] = {\n")
        for i,t in enumerate(all_tiles[:NSAUCER]):
            f.write("  {"+", ".join(f"0x{b:02x}" for b in t)+"},\n")
        f.write("};\n\n")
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
                 8:0xFDC8,9:0xFCB6,10:0xFA95,11:0xF963,12:0x0000,13:0x0000,14:0x0000,15:0xFEEE}
        f.write("static const uint16_t saucer_palette[16] = {\n  ")
        f.write(", ".join(f"0x{palette[p]:04x}" for p in range(16)))
        f.write("\n};\n\n")
        f.write("/* Iso tilemap panels: pre-rendered 160x160 RGBA art, packed\n")
        f.write("   row-major, 20x20 8x8 tiles per panel. Tile code for panel p,\n")
        f.write("   grid row r, grid col c is SKYHOOK_PANEL_BASE + p*400 + r*20+c.\n")
        f.write("   Pens follow the saucer map (0 transparent, 1-7 greys). */\n")
        f.write("#define SKYHOOK_PANEL_BASE %d\n" % NSAUCER)
        f.write("#define SKYHOOK_PANELS 4\n")
        f.write("#define SKYHOOK_PANEL_TILES 400\n\n")
        f.write("static const uint8_t saucer_panel_tiles[SKYHOOK_PANELS * SKYHOOK_PANEL_TILES][32] = {\n")
        for t in all_tiles[NSAUCER:]:
            f.write("  {"+", ".join(f"0x{b:02x}" for b in t)+"},\n")
        f.write("};\n")
    print("wrote", OUT_H)
    # Board-layout graphics ROM for the Phosphor skyhook wrapper (and the
    # bring-up probe): plane p at p * 0x10000, tile t at +t * 8 within the
    # plane, matching tile_layout / TILE_PLANES_4. Bank 1 holds the saucer
    # tiles followed by the iso panel tiles; the rest decodes as pen 0.
    # Bits are stored inverted, MAME chip order: the wrapper inverts on
    # load like the Marble tiles, so the file must NOT be pre-inverted
    # here. Fill is 0xFF, which decodes to pen 0 (transparent) after the
    # wrapper's invert, so any tile code past the packed tiles renders
    # nothing.
    gfx = bytearray(b"\xff" * (4 * 0x10000))
    for t, tile in enumerate(all_tiles):
        for p in range(4):
            raw = tile[p * 8:p * 8 + 8]
            gfx[p * 0x10000 + t * 8:p * 0x10000 + t * 8 + 8] = bytes(b ^ 0xFF for b in raw)
    gfx_path = os.path.join(BASE, "build", "saucer_gfx.bin")
    with open(gfx_path, "wb") as f:
        f.write(gfx)
    print("wrote", gfx_path, len(gfx), "bytes")
    # Fixed mapping PROMs: every entry in both halves addresses gfx bank 1
    # at 4bpp, colour 0. The word high byte selects the lookup, whose
    # 4-bit code offset becomes the tile code high bits; the game writes
    # full tile codes and the hardware splits them. Playfield half first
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
    prom_path = os.path.join(BASE, "build", "saucer_prom.bin")
    with open(prom_path, "wb") as f:
        f.write(prom)
    print("wrote", prom_path, len(prom), "bytes")
    # decoded verification sheet: reassemble pens -> RGB, 8x scale
    pal_rgb={0:(0,0,0,0),1:(176,176,176,255),2:(160,160,160,255),3:(144,144,144,255),
             4:(112,112,112,255),5:(32,32,32,255),6:(64,64,64,255),7:(80,80,80,255),
             8:(220,180,60,255),9:(230,150,40,255),10:(200,100,40,255),11:(180,70,30,255),
             12:(0,0,0,255),13:(0,0,0,255),14:(0,0,0,255),15:(238,238,238,255)}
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

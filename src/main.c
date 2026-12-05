/* Skyhook skeleton — Atari System 1 (68010, bare metal).
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Boots to a main loop clocked by the VBLANK interrupt (IRQ4, served
 * through the cartridge $10006 slot by crt0.S), counts frames into
 * work RAM ($400000 block, test-ROM convention), and strobes the watchdog
 * once per frame, so a dead display reboots the board. First observed
 * frame sets MAGIC.
 * Draws the saucer as 4 height-4 motion objects in a 4-wide
 * arrangement, with its palette loaded into the sprite palette bank.
 * The ring laser rides as 2 more motion objects, tracking ship
 * pose and player 2 aim so it stays glued to the mount while the
 * ship banks.
 * Each frame the loop reads the left trackball, turns the roll into
 * one movement vector, and drives both the saucer's bank frame and
 * the tilemap scroll from that vector: the saucer stays centered and
 * the map scrolls under it. The right trackball aims the laser on
 * its own. The engine chase runs every 4 frames.
 * Draws the tilemap into playfield RAM: a repeating gray diamond grid
 * over the whole 64x64 (512x512) playfield, so every scroll window is floor.
 * Tile pixels live in the cartridge graphics ROMs, which the probe
 * stands in for via the board's
 * load_gfx entry point until those ROMs exist.
 */

#include "saucer_tiles.h"

#define WATCHDOG  (*(volatile unsigned char *)0x880001U)

#define RES_MAGIC (*(volatile unsigned short *)0x400000U)
#define RES_FRAME (*(volatile unsigned short *)0x400002U)
#define RES_IRQ   (*(volatile unsigned short *)0x400006U)

#define MO_RAM  ((volatile unsigned short *)0xA02000U)
#define PAL_RAM ((volatile unsigned short *)0xB00000U)
#define PF_RAM  ((volatile unsigned short *)0xA00000U)

/* Motion-object palette bank: index 0x100 + pen. */
#define MO_PAL_BASE 0x100U

/* Playfield palette bank: index 0x200 + pen. */
#define PF_PAL_BASE 0x200U

#define XSCROLL (*(volatile unsigned short *)0x800000U)
#define YSCROLL (*(volatile unsigned short *)0x820000U)

/* Left trackball, player 1: MAME atarisy1.cpp maps $F20000-$F20007
 * to trakball_r. $F20000 is u, $F20002 is v, 16-bit reads, value in
 * the low byte. The even read refreshes both values from the ports,
 * so read u first, then v. The pair is the 45-degree-rotated
 * trackball: u = x + y, v = x - y, each wrapping mod 256, where x
 * is the P1 X counter (reversed: rolling right decrements it) and y
 * is the P1 Y counter (rolling down increments it). The game diffs
 * successive reads, then inverts the rotation: screen-right is
 * -(du + dv) / 2, screen-down is (du - dv) / 2. Shifts, not /, keep
 * the 68010 off the libgcc divide helpers elsewhere in this file. */
#define TRK_U (*(volatile unsigned short *)0xF20000U)
#define TRK_V (*(volatile unsigned short *)0xF20002U)

/* Player 2 trackball, same rotated-counter wiring as player 1:
 * $F20004 is u, $F20006 is v; the even read refreshes both, so read
 * u first, then v. Drives the laser aim, independent of the ship. */
#define TRK2_U (*(volatile unsigned short *)0xF20004U)
#define TRK2_V (*(volatile unsigned short *)0xF20006U)

/* Tilemap: the gray diamond grid repeats every 8 tiles horizontally
 * and every 4 rows, so the code for row r, col c is
 * SKYHOOK_GRID_BASE + ((r & 3) << 3) + (c & 7). Filling all 64x64
 * cells keeps floor under the saucer at any scroll offset. */

#define MAGIC 0x5A5AU

/* Flat saucer frame and its 32x32 placement, top-left based. */
#define SAUCER_X 152
#define SAUCER_Y 104

/* Engine chase: pens 8-11 hold the amber engine panels; rotating the
 * four shades among the pens each 4 frames reads as running lights. */
#define ENGINE_FIRST 8
#define CHASE_SHIFT 2

/* Frame table: flat = 0, then L1-L5 (3/6/9/12/15 deg) x 18 dirs.
 * Level base for level L is the flat frame's index plus the levels
 * below it: 1, 19, 37, 55, 73. Frame = base[level] + dir. */
static const unsigned char level_base[6] = { 0, 1, 19, 37, 55, 73 };

/* Scroll: world position in sixteenths of a pixel; the window follows
 * the saucer, so the scroll registers take the position directly.
 * Increasing XSCROLL moves the window right through the playfield,
 * so the image shifts left as the saucer moves right. Shift 4 keeps
 * a full-tilt roll (up to ~100 trackball counts/frame per axis) near
 * 6 px/frame; shift 2 let the same roll hit 25 px/frame. */
#define SCROLL_SHIFT 4

/* Bumped by the VBLANK handler in crt0.S, once per interrupt. */
volatile unsigned short vblank_count;

static void pet_dog(void)
{
    WATCHDOG = 0; /* any write clears the counter */
}

/* One word of a bank-0 motion-object entry: plane 0 holds Y/height,
 * plane 1 the tile code, plane 2 X/priority, plane 3 the list link. */
static void mo_word(unsigned int entry, unsigned int plane, unsigned short v)
{
    MO_RAM[entry + plane * 0x40U] = v;
}

/* Load the saucer palette and point 4 height-4 entries at the flat
 * frame's columns in a 4-wide arrangement, chained 0->1->2->3->3 so
 * the beam's list walk terminates on the last entry. Column-major tile
 * codes make each column consecutive, so one entry draws a whole column.
 * Parked offscreen is unnecessary: the unused tail is never visited. */
static void init_saucer(void)
{
    /* Unrolled on purpose: any loop with a constant source-to-destination
     * offset invites GCC to share one register between a postincrement
     * source and an indexed destination, and on the 68000 that destination
     * sees the postincremented register, silently storing one word past
     * its target (this palette arrived shifted by one). Volatile stores
     * cannot be merged, so these stay exact absolute moves. */
    unsigned int c;

    PAL_RAM[MO_PAL_BASE + 0] = saucer_palette[0];
    PAL_RAM[MO_PAL_BASE + 1] = saucer_palette[1];
    PAL_RAM[MO_PAL_BASE + 2] = saucer_palette[2];
    PAL_RAM[MO_PAL_BASE + 3] = saucer_palette[3];
    PAL_RAM[MO_PAL_BASE + 4] = saucer_palette[4];
    PAL_RAM[MO_PAL_BASE + 5] = saucer_palette[5];
    PAL_RAM[MO_PAL_BASE + 6] = saucer_palette[6];
    PAL_RAM[MO_PAL_BASE + 7] = saucer_palette[7];
    PAL_RAM[MO_PAL_BASE + 8] = saucer_palette[8];
    PAL_RAM[MO_PAL_BASE + 9] = saucer_palette[9];
    PAL_RAM[MO_PAL_BASE + 10] = saucer_palette[10];
    PAL_RAM[MO_PAL_BASE + 11] = saucer_palette[11];
    PAL_RAM[MO_PAL_BASE + 12] = saucer_palette[12];
    PAL_RAM[MO_PAL_BASE + 13] = saucer_palette[13];
    PAL_RAM[MO_PAL_BASE + 14] = saucer_palette[14];
    PAL_RAM[MO_PAL_BASE + 15] = saucer_palette[15];

    for (c = 0; c < 4; c++) {
        unsigned int x = SAUCER_X + c * 8;
        /* Y field: ypos = -field - 256 - 32 (mod 512), so
         * field = (224 - y) mod 512. Height bits 3..0 are 3: four tiles. */
        unsigned short w0 = (unsigned short)(((224U - SAUCER_Y) & 0x1FFU) << 5) | 3;
        /* X field: xpos = (w2 >> 5) mod 512. Bit 15 clear: low priority. */
        unsigned short w2 = (unsigned short)((x & 0x1FFU) << 5);
        mo_word(c, 0, w0);
        mo_word(c, 1, saucer_frame_tile[0][c]);
        mo_word(c, 2, w2);
        mo_word(c, 3, (unsigned short)(c + 1));
    }
}

/* Laser entries 4-5: one MOB per window column, chained 4->5->5.
 * Each column draws its own tight strip: entry height h (1 or 2
 * tiles) starting dy pixels below the window top, so blank rows cost
 * nothing and fully covered combos park both entries on the shared
 * blank tile. set_laser repositions them every frame the pose or
 * direction changes. */
static void set_laser(unsigned int pose, unsigned int dir);

static void init_laser(void)
{
    /* Chain only; set_laser below fills in positions and tiles. */
    mo_word(4, 3, 5);
    mo_word(5, 3, 5);
    set_laser(0, 0);
}

/* Aim the laser: combo pose*18+dir. Column c draws h_c tiles from
 * laser_mob_code[f][c] at (SAUCER_X + wx + c*8, SAUCER_Y + wy + dy_c)
 * with height bits h_c - 1. Blank columns park on the shared blank
 * tile. No * or %: f = pose*18+dir is shifts and adds only. */
static void set_laser(unsigned int pose, unsigned int dir)
{
    unsigned int c;
    unsigned int f = (pose << 4) + (pose << 1) + dir;
    unsigned int wx = laser_mob_geom[f][0];
    unsigned int wy = laser_mob_geom[f][1];

    for (c = 0; c < 2; c++) {
        unsigned int h = laser_mob_geom[f][4 + c];
        unsigned int dy = laser_mob_geom[f][2 + c];
        unsigned int x = SAUCER_X + wx + (c << 3);
        unsigned int y = SAUCER_Y + wy + dy;
        unsigned int hh = h == 0 ? 1 : h;
        /* Y field: ypos = -field - 256 - hh*8 (mod 512), so field =
         * (256 - hh*8 - y) mod 512. Height bits hold hh - 1. Bit 15
         * clear: low priority. */
        unsigned short w0 = (unsigned short)(((256U - (hh << 3) - y) & 0x1FFU) << 5)
            | (unsigned short)(hh - 1);
        unsigned short w2 = (unsigned short)((x & 0x1FFU) << 5);
        mo_word(4 + c, 0, w0);
        mo_word(4 + c, 1, h == 0 ? SKYHOOK_BLANK_TILE_WORD : laser_mob_code[f][c]);
        mo_word(4 + c, 2, w2);
    }
}

/* Playfield tile word: high byte selects the PROM lookup (code page),
 * low byte is the code within the page. Grid tiles sit at 1456-1487,
 * so their words carry page 5. */
static void pf_put(unsigned int row, unsigned int col, unsigned int code)
{
    PF_RAM[row * 64U + col] = (unsigned short)code;
}

/* Draw the tilemap: fill the whole 64x64 playfield with the repeating
 * gray diamond grid. Playfield palette mirrors the saucer palette so
 * the grid blues (pens 12-14) render as drawn. The saucer keeps
 * the gray pens 1-7 in its own bank, so the ship is untouched. */
static void init_tilemap(void)
{
    unsigned int r, c;

    /* Unrolled like the motion-object palette above: the same
     * postincrement-into-indexed codegen hazard applies here. */
    PAL_RAM[PF_PAL_BASE + 0] = saucer_palette[0];
    PAL_RAM[PF_PAL_BASE + 1] = saucer_palette[1];
    PAL_RAM[PF_PAL_BASE + 2] = saucer_palette[2];
    PAL_RAM[PF_PAL_BASE + 3] = saucer_palette[3];
    PAL_RAM[PF_PAL_BASE + 4] = saucer_palette[4];
    PAL_RAM[PF_PAL_BASE + 5] = saucer_palette[5];
    PAL_RAM[PF_PAL_BASE + 6] = saucer_palette[6];
    PAL_RAM[PF_PAL_BASE + 7] = saucer_palette[7];
    PAL_RAM[PF_PAL_BASE + 8] = saucer_palette[8];
    PAL_RAM[PF_PAL_BASE + 9] = saucer_palette[9];
    PAL_RAM[PF_PAL_BASE + 10] = saucer_palette[10];
    PAL_RAM[PF_PAL_BASE + 11] = saucer_palette[11];
    PAL_RAM[PF_PAL_BASE + 12] = saucer_palette[12];
    PAL_RAM[PF_PAL_BASE + 13] = saucer_palette[13];
    PAL_RAM[PF_PAL_BASE + 14] = saucer_palette[14];
    PAL_RAM[PF_PAL_BASE + 15] = saucer_palette[15];

    for (r = 0; r < 64; r++) {
        for (c = 0; c < 64; c++)
            pf_put(r, c, (unsigned int)(SKYHOOK_GRID_BASE
                                       + ((r & 3) << 3) + (c & 7)));
        pet_dog(); /* writing 4K cells outlasts slow frames */
    }
}

/* Point the 4 column entries at frame f's tiles (column-major codes,
 * one entry per column). Same store shape as init_saucer, which the
 * hardware run already proves. */
static void set_bank(unsigned int f)
{
    unsigned int c;

    for (c = 0; c < 4; c++)
        mo_word(c, 1, saucer_frame_tile[f][c]);
}

/* Rotate the four engine shades one step. Unrolled like the initial
 * load: absolute destinations, so no shared-register hazard. */
static void chase_step(unsigned int phase)
{
    PAL_RAM[MO_PAL_BASE + 8] = saucer_palette[ENGINE_FIRST + ((0 + phase) & 3)];
    PAL_RAM[MO_PAL_BASE + 9] = saucer_palette[ENGINE_FIRST + ((1 + phase) & 3)];
    PAL_RAM[MO_PAL_BASE + 10] = saucer_palette[ENGINE_FIRST + ((2 + phase) & 3)];
    PAL_RAM[MO_PAL_BASE + 11] = saucer_palette[ENGINE_FIRST + ((3 + phase) & 3)];
}

/* One movement vector from a trackball. Deltas are wrap-aware:
 * (signed char)(cur - prev) turns the mod-256 counter into a signed
 * per-frame delta. */
static unsigned char prev_u, prev_v;
static unsigned char prev_2u, prev_2v;

static void trackball_step(int *vx, int *vy)
{
    unsigned char u = (unsigned char)(TRK_U & 0xFFU);
    unsigned char v = (unsigned char)(TRK_V & 0xFFU);
    int du = (signed char)(u - prev_u);
    int dv = (signed char)(v - prev_v);

    prev_u = u;
    prev_v = v;
    *vx = -((du + dv) >> 1); /* screen-right: undo x reversal and rotation */
    *vy = (du - dv) >> 1; /* screen-down: undo the rotation */
}

/* Player 2 vector, same wiring and un-rotation. Only the aim reads it. */
static void trackball2_step(int *vx, int *vy)
{
    unsigned char u = (unsigned char)(TRK2_U & 0xFFU);
    unsigned char v = (unsigned char)(TRK2_V & 0xFFU);
    int du = (signed char)(u - prev_2u);
    int dv = (signed char)(v - prev_2v);

    prev_2u = u;
    prev_2v = v;
    *vx = -((du + dv) >> 1);
    *vy = (du - dv) >> 1;
}

/* Bank level from speed (|vx| + |vy|, Manhattan: no sqrt, no
 * division). Stopped is flat; one level per 8 counts/frame up to
 * L5. Thresholds are the feel knobs. */
static unsigned int level_from_speed(unsigned int speed)
{
    unsigned int level;

    if (speed == 0)
        return 0;
    level = 1 + (speed >> 3);
    return level > 5 ? 5 : level;
}

/* Direction index from the movement vector: 0 = screen-up,
 * clockwise in 20-degree steps. Frames are rendered to screen
 * headings (file AAA banks toward screen AAA; the screen-to-world
 * table in tools/render_saucer_banks.py handles the IsoCam), so
 * this maps the screen vector straight to the frame. Sector
 * boundaries sit halfway between frame directions, at 20/40/60/80
 * degrees from the nearer screen axis: tan * 256 = 93/215/443/1452,
 * computed by shift-add. No * / % anywhere in this file: they risk
 * libgcc helpers, and this toolchain's libgcc holds 68020-only
 * instructions (a BSR.L in __umodsi3) that trap the 68010 and
 * reboot-loop the board. */
static unsigned int dir_from_vec(int vx, int vy)
{
    unsigned int ax = vx < 0 ? (unsigned int)(-vx) : (unsigned int)vx;
    unsigned int ay = vy < 0 ? (unsigned int)(-vy) : (unsigned int)vy;
    unsigned long t = (unsigned long)ay << 8;
    unsigned long p93 = ((unsigned long)ax << 6) + ((unsigned long)ax << 4)
        + ((unsigned long)ax << 3) + ((unsigned long)ax << 2) + ax;
    unsigned long p215 = ((unsigned long)ax << 7) + ((unsigned long)ax << 6)
        + ((unsigned long)ax << 4) + ((unsigned long)ax << 2)
        + ((unsigned long)ax << 1) + ax;
    unsigned long p443 = ((unsigned long)ax << 8) + ((unsigned long)ax << 7)
        + ((unsigned long)ax << 5) + ((unsigned long)ax << 4)
        + ((unsigned long)ax << 3) + ((unsigned long)ax << 1) + ax;
    unsigned long p1452 = ((unsigned long)ax << 10) + ((unsigned long)ax << 8)
        + ((unsigned long)ax << 7) + ((unsigned long)ax << 5)
        + ((unsigned long)ax << 3) + ((unsigned long)ax << 2);
    unsigned int sector;

    if (t < p93)
        sector = 0; /* within 20 deg of the X axis */
    else if (t < p215)
        sector = 1;
    else if (t < p443)
        sector = 2;
    else if (t < p1452)
        sector = 3;
    else
        sector = 4; /* within 10 deg of the Y axis */

    if (vx >= 0 && vy < 0) /* NE: 0-90 deg from north */
        return 4 - sector;
    if (vx >= 0) /* SE: 90-180 */
        return 5 + sector;
    if (vy >= 0) /* SW: 180-270 */
        return 13 - sector;
    /* NW: 270-360; sector 4 wraps 18 -> 0 */
    {
        unsigned int d = 14 + sector;
        return d >= 18 ? 0 : d;
    }
}

int main(void)
{
    unsigned int frame = 0;
    unsigned short last;
    unsigned int last_bank = 0;
    unsigned int last_laser_f = 0;
    unsigned int last_chase = 0;
    unsigned int cur_level = 0;
    unsigned int last_dir = 0;
    unsigned int last_p2_dir = 0;
    long pos_x = 0;
    long pos_y = 0;

    RES_MAGIC = 0;
    RES_FRAME = 0;
    RES_IRQ = 0;

    init_saucer();
    init_laser();
    init_tilemap();

    /* Seed the trackball previous values before the first frame,
     * so the first delta is zero and not a jump. */
    prev_u = (unsigned char)(TRK_U & 0xFFU);
    prev_v = (unsigned char)(TRK_V & 0xFFU);
    prev_2u = (unsigned char)(TRK2_U & 0xFFU);
    prev_2v = (unsigned char)(TRK2_V & 0xFFU);

    /* crt0 starts with all levels masked ($2700). VBLANK is IRQ4, so
     * mask 3 lets it (and only levels above it) through. */
    asm volatile ("move.w #0x2300,%sr");

    last = vblank_count;
    for (;;) {
        /* Deliberately no pet inside the wait: if the display stops
         * producing interrupts, the watchdog reboots the board
         * instead of feeding a wedge. */
        while (vblank_count == last) { }
        last = vblank_count;
        pet_dog(); /* one strobe per frame; ~8 missed edges reboots */
        RES_FRAME = (unsigned short)frame;
        RES_IRQ = vblank_count;
        if (frame == 0)
            RES_MAGIC = MAGIC;
        /* One movement vector drives both the bank and the scroll:
         * the saucer stays centered, the map scrolls under it.
         * The bank eases one level per frame toward the target, so
         * the saucer climbs and settles instead of snapping, and it
         * keeps its heading while it levels out. The scroll and the
         * bank only touch hardware on change. */
        {
            int vx, vy, lx, ly;
            unsigned int speed, target, bank;
            unsigned int chase = (frame >> CHASE_SHIFT) & 3;

            trackball_step(&vx, &vy);
            trackball2_step(&lx, &ly);
            speed = (unsigned int)(vx < 0 ? -vx : vx)
                  + (unsigned int)(vy < 0 ? -vy : vy);
            target = level_from_speed(speed);

            if (cur_level < target)
                cur_level++;
            else if (cur_level > target)
                cur_level--;

            if (speed > 0)
                last_dir = dir_from_vec(vx, vy);
            if (cur_level == 0)
                bank = 0;
            else
                bank = level_base[cur_level] + last_dir;

            if (bank != last_bank) {
                set_bank(bank);
                last_bank = bank;
            }
            /* Laser aim comes from player 2, tilt from the ship: the
             * emitter swings on its own while the mount banks with
             * the hull. Pose 0 is flat; otherwise 1 + bank level and
             * heading step. No * or % anywhere: shifts and adds only. */
            {
                unsigned int lspeed = (unsigned int)(lx < 0 ? -lx : lx)
                      + (unsigned int)(ly < 0 ? -ly : ly);
                unsigned int pose, lf;

                if (lspeed > 0)
                    last_p2_dir = dir_from_vec(lx, ly);
                if (cur_level == 0)
                    pose = 0;
                else
                    pose = 1 + ((cur_level - 1) << 4)
                           + ((cur_level - 1) << 1) + last_dir;
                lf = (pose << 4) + (pose << 1) + last_p2_dir;
                if (lf != last_laser_f) {
                    set_laser(pose, last_p2_dir);
                    last_laser_f = lf;
                }
            }
            if (chase != last_chase) {
                chase_step(chase);
                last_chase = chase;
            }

            pos_x += vx;
            pos_y += vy;
            XSCROLL = (unsigned short)((pos_x >> SCROLL_SHIFT) & 0x1FFU);
            YSCROLL = (unsigned short)((pos_y >> SCROLL_SHIFT) & 0x1FFU);
        }
        frame++;
    }
}

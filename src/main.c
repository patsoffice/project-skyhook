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
 * Each frame the loop flies the plan (climb the banks at one
 * heading, back down, then the same on the opposite heading) and
 * chases the four engine shades around pens 8-11.
 * Draws the tilemap into playfield RAM: 2x2 pre-rendered iso panels
 * of 20x20 cells, scrolling slowly through the 512x512 playfield.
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

/* Tilemap: 2x2 pre-rendered iso panels of 20x20 cells, 8-cell
 * margins and gutters. 8 + 20 + 8 + 20 + 8 = 64. Panel origins,
 * top-left based. Panels are baked by tools/render_panels.py
 * (Blender, same 2:1 iso camera as the saucer); the game just blits
 * each panel's 20x20 tile block. Tile code for panel p, grid row r,
 * grid col c is SKYHOOK_PANEL_BASE + p*400 + r*20 + c. */
static const unsigned char sq_ox[4] = { 8, 36, 8, 36 };
static const unsigned char sq_oy[4] = { 8, 8, 36, 36 };

#define MAGIC 0x5A5AU

/* Flat saucer frame and its 32x32 placement, top-left based. */
#define SAUCER_X 152
#define SAUCER_Y 104

/* Engine chase: pens 8-11 hold the amber engine panels; rotating the
 * four shades among the pens each 4 frames reads as running lights. */
#define ENGINE_FIRST 8
#define CHASE_SHIFT 2

/* Flight plan, one step each 12 frames (indices into
 * saucer_frame_tile). Climb the banks step by step, then back down,
 * then the same on the opposite heading: level, L1-L5 at 080, back
 * down to level, then L1-L5 at 260, back down to level, repeat.
 * Counters only: / and % pull in libgcc divide routines, and this
 * toolchain's libgcc holds 68020-only instructions (a BSR.L in
 * __umodsi3) that trap the 68010 and reboot-loop the board. */
#define STEP_HOLD 12
#define SEQ_LEN 20
static const unsigned char seq[SEQ_LEN] = {
    0,
    5, 23, 41, 59, 77,
    59, 41, 23, 5,
    0,
    14, 32, 50, 68, 86,
    68, 50, 32, 14
};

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
        mo_word(c, 3, (unsigned short)(c + 1 < 4 ? c + 1 : c));
    }
}

/* Playfield tile word: high byte selects the PROM lookup (code page),
 * low byte is the code within the page. Panels live past tile 1455,
 * so their words carry pages 5 and 6. */
static void pf_put(unsigned int row, unsigned int col, unsigned int code)
{
    PF_RAM[row * 64U + col] = (unsigned short)code;
}

/* Draw the 2x2 tilemap: clear the whole 64x64 playfield to pen 0,
 * then blit each pre-rendered iso panel into its square. Playfield
 * palette mirrors the saucer palette so panel greys render as drawn. */
static void init_tilemap(void)
{
    unsigned int i, r, c;

    for (r = 0; r < 64; r++) {
        for (c = 0; c < 64; c++)
            pf_put(r, c, 0);
        pet_dog(); /* clearing 4K cells outlasts slow frames */
    }

    for (i = 0; i < 16; i++)
        PAL_RAM[PF_PAL_BASE + i] = saucer_palette[i];

    for (i = 0; i < 4; i++) {
        unsigned int ox = sq_ox[i];
        unsigned int oy = sq_oy[i];
        for (r = 0; r < 20; r++) {
            for (c = 0; c < 20; c++)
                pf_put(oy + r, ox + c,
                       SKYHOOK_PANEL_BASE + i * 400 + r * 20 + c);
            if ((r & 3) == 0)
                pet_dog(); /* keep the dog fed while drawing */
        }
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

int main(void)
{
    unsigned int frame = 0;
    unsigned short last;
    unsigned int last_bank = 0;
    unsigned int last_chase = 0;
    unsigned int hold = 0;
    unsigned int step = 0;

    RES_MAGIC = 0;
    RES_FRAME = 0;
    RES_IRQ = 0;

    init_saucer();
    init_tilemap();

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
        /* Slow diagonal drift of the tilemap through the 512x512
         * playfield. The map wraps, so this runs forever. */
        XSCROLL = (unsigned short)((frame >> 2) & 0x1FFU);
        YSCROLL = (unsigned short)((frame >> 3) & 0x1FFU);
        if (frame == 0)
            RES_MAGIC = MAGIC;
        /* Flight plan: level, banked left, level, banked right,
         * repeat. Engine chase, one step each 4 frames. Both only
         * touch hardware on change. Counters instead of / and %
         * keep the loop free of helper calls. */
        {
            unsigned int bank;
            unsigned int chase = (frame >> CHASE_SHIFT) & 3;

            hold++;
            if (hold >= STEP_HOLD) {
                hold = 0;
                step++;
                if (step >= SEQ_LEN)
                    step = 0;
            }
            bank = seq[step];

            if (bank != last_bank) {
                set_bank(bank);
                last_bank = bank;
            }
            if (chase != last_chase) {
                chase_step(chase);
                last_chase = chase;
            }
        }
        frame++;
    }
}

/* Skyhook skeleton — Atari System 1 (68010, bare metal).
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Boots to a main loop that rides the VBLANK edge, counts frames into
 * work RAM ($400000 block, test-ROM convention), and strobes the watchdog
 * once per frame, so a dead display reboots the board. First observed
 * frame sets MAGIC.
 * No video RAM is touched yet; that comes with the tile POC.
 */

#define WATCHDOG  (*(volatile unsigned char *)0x880001U)
#define SWITCHES  (*(volatile unsigned short *)0xF60000U)
#define VB_MASK   0x0010U

#define RES_MAGIC (*(volatile unsigned short *)0x400000U)
#define RES_FRAME (*(volatile unsigned short *)0x400002U)

#define MAGIC 0x5A5AU

static void pet_dog(void)
{
    WATCHDOG = 0; /* any write clears the counter */
}

/* VBLANK bit is active low: 0 during the blank.
 * Deliberately no pet inside the waits: if the display stops producing
 * edges, the watchdog reboots the board instead of feeding a wedge. */
static void wait_vblank(void)
{
    while ((SWITCHES & VB_MASK) != 0) { }
}

static void wait_active(void)
{
    while ((SWITCHES & VB_MASK) == 0) { }
}

int main(void)
{
    unsigned int frame = 0;

    RES_MAGIC = 0;
    RES_FRAME = 0;

    for (;;) {
        wait_vblank();
        pet_dog(); /* one strobe per frame; ~8 missed edges reboots */
        RES_FRAME = (unsigned short)frame;
        if (frame == 0)
            RES_MAGIC = MAGIC;
        frame++;
        wait_active();
    }
}

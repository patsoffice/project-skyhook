| Skyhook minute-BIOS — motherboard ROM replacement for dev/CI.
| Copyright (C) 2026 Patrick Lawrence.
| SPDX-License-Identifier: GPL-2.0-or-later
|
| Lives at $000000-$007FFF (32K). Vectors, watchdog pet, work RAM
| clear, then an absolute jump to the cartridge entry at $010000.
| Real 136032 motherboard ROMs provide the same contract on hardware
| (plus RAM/ROM self-tests); this shim stands in where dumps cannot
| be committed. Behavior-compatible on purpose: the game cannot tell
| which BIOS it booted under.
|
| m68k GAS uses '|' for comments.

    .section .vectors,"a"
    .align 2
    .global _vectors
_vectors:
    .long 0x401F00             |  0: reset SSP
    .long _bios_reset          |  1: reset PC
    .rept 254
    .long _bios_reset          |  2-255: re-enter POST (no self-test menu here)
    .endr

    .text
    .align 2
    .global _bios_reset
_bios_reset:
    move.w #0x2700,%sr        | supervisor, mask all interrupt levels
    move.l #0x401F00,%a7      | explicit stack, as a program would
    move.b #0,0x880001        | pet the watchdog: any write clears it

    | Clear 8K work RAM $400000-$401FFF (2048 longs).
    lea 0x400000,%a0
    move.w #2047,%d0
zero_ram:
    clr.l (%a0)+
    dbf %d0,zero_ram

    move.b #0,0x880001        | pet the watchdog again before handoff
    move.l #0x10000,%a0       | cartridge entry: first byte of cart .text
    jmp (%a0)                 | hand off to the daughterboard

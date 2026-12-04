| Skyhook minute-BIOS — motherboard ROM replacement for dev/CI.
| Copyright (C) 2026 Patrick Lawrence.
| SPDX-License-Identifier: GPL-2.0-or-later
|
| Lives at $000000-$007FFF (32K). Vectors, watchdog pet, work RAM
| clear, then an absolute jump to the cartridge entry at $010000.
| Vector 28 chains VBLANK (IRQ4) through the cartridge $10006 slot
| and acknowledges at $8A0001, as the real BIOS does.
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
    .rept 26
    .long _bios_reset          |  2-27: re-enter POST (no self-test menu here)
    .endr
    .long _bios_vblank         |  28: VBLANK IRQ4 autovector: chain cartridge
    .rept 227
    .long _bios_reset          |  29-255: re-enter POST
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

    | VBLANK (IRQ4) handler, mirroring the real BIOS contract: call
    | the cartridge $10006 slot if nonzero, acknowledge the interrupt
    | at $8A0001, return from the exception. The cartridge returns
    | with RTS, so the ack runs here, not there.
    .align 2
    .global _bios_vblank
_bios_vblank:
    movem.l %d0/%a0,-(%sp)
    move.l #0x10006,%a0       | cartridge VBLANK slot
    tst.l (%a0)
    beq no_cart_vblank
    jsr (%a0)                 | ride the slot's jump into the handler
no_cart_vblank:
    movem.l (%sp)+,%d0/%a0
    move.b #0,0x8A0001        | ack: any access clears the latch
    rte

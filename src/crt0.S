| Skyhook crt0 — Atari System 1 (68010, bare metal).
| Copyright (C) 2026 Patrick Lawrence.
| SPDX-License-Identifier: GPL-2.0-or-later
|
| Vector table at address 0 (the 68010 fetches SP from 0 and PC from 4
| on reset), reset code, .data copy, .bss zero, then main(). Shapes follow
| Phosphor's roadrunner_video test ROM: STACKTOP $401F00, stray vectors
| record themselves instead of running address 0.
|
| m68k GAS uses '|' for comments.

    .section .vectors,"a"
    .align 2
    .global _vectors
_vectors:
    .long _stack_top          |  0: reset SSP
    .long _reset              |  1: reset PC
    .rept 254
    .long _trap               |  2-255: every other vector traps
    .endr

    .text
    .align 2
    .global _reset
_reset:
    move.w #0x2700,%sr        | supervisor, mask all interrupt levels
    move.l #_stack_top,%a7    | explicit stack, as a program would
    move.b #0,0x880001        | pet the watchdog: any write clears it

    | Copy .data from its ROM load address to RAM.
    lea _data_start,%a0
    lea _data_load,%a1
    lea _data_end,%a2
copy_data:
    cmpa.l %a2,%a0
    bhs copy_done
    move.b (%a1)+,(%a0)+
    bra copy_data
copy_done:

    | Zero .bss.
    lea _bss_start,%a0
    lea _bss_end,%a1
zero_bss:
    cmpa.l %a1,%a0
    bhs zero_done
    move.b #0,(%a0)+
    bra zero_bss
zero_done:

    jsr main                  | ELF target: no leading underscore

    | main() returned (it never should): park here, dog fed.
halt:
    move.b #0,0x880001
    bra halt

    | Stray exception: record $DEAD at RES+4, then park with dog fed so
    | the harness sees the trap word instead of a reboot.
    .global _trap
_trap:
    move.w #0xDEAD,0x400004
trap_loop:
    move.b #0,0x880001
    bra trap_loop

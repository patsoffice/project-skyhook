/* Skyhook linker script — Atari System 1 (68010, bare metal).
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * ROM $000000-$07FFFF holds everything; RAM $400000-$401FFF holds
 * .data and .bss. Nothing is placed in the Slapstic window
 * $080000-$087FFF: any access there arms the bank switcher.
 * Stack top $401F00 follows Phosphor's test ROMs.
 */
MEMORY
{
  ROM (rx)  : ORIGIN = 0x000000, LENGTH = 512K
  RAM (rwx) : ORIGIN = 0x400000, LENGTH = 8K
}

SECTIONS
{
  .vectors 0x000000 :
  {
    KEEP(*(.vectors))
  } > ROM

  .text :
  {
    *(.text)
    *(.text.*)
  } > ROM

  .rodata :
  {
    *(.rodata)
    *(.rodata.*)
  } > ROM

  /* .data lives in RAM at runtime, loaded from ROM (LMA in ROM). */
  .data :
  {
    _data_start = .;
    *(.data)
    *(.data.*)
    _data_end = .;
  } > RAM AT > ROM

  _data_load = LOADADDR(.data);

  .bss :
  {
    _bss_start = .;
    *(.bss)
    *(.bss.*)
    *(COMMON)
    _bss_end = .;
  } > RAM

  _stack_top = 0x401F00;
}

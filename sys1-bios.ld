/* Skyhook linker script — motherboard BIOS replacement (dev/CI).
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The shim owns $000000-$007FFF: vectors plus a minute POST (mask
 * interrupts, pet the watchdog, clear work RAM) that jumps to the
 * cartridge entry at $010000. Real 136032 motherboard ROMs provide
 * the same contract on hardware; this stands in where dumps cannot
 * be committed. Nothing is placed in the Slapstic window
 * $080000-$087FFF: any access there arms the bank switcher.
 */
MEMORY
{
  ROM (rx)  : ORIGIN = 0x000000, LENGTH = 32K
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
}

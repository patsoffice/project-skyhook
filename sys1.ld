/* Skyhook linker script — cartridge (daughterboard) program ROM.
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The game lives at $010000-$7FFFF. The motherboard BIOS owns
 * $000000-$007FFF (vectors, POST) and jumps to the cartridge entry
 * at $010000: a jump table (.cart_entry) leading to crt0, with the
 * checksum directory at $10080 and code from $100A0.
 * The .vectors section in crt0 is discarded: vectors belong to the
 * BIOS image, never the cartridge. RAM $400000-$401FFF holds .data
 * and .bss. Nothing is placed in the Slapstic window
 * $080000-$087FFF: any access there arms the bank switcher.
 * Stack top $401F00 follows Phosphor's test ROMs.
 */
ENTRY(_cart_entry)

MEMORY
{
  CART (rx) : ORIGIN = 0x010000, LENGTH = 448K
  RAM (rwx) : ORIGIN = 0x400000, LENGTH = 8K
}

SECTIONS
{
  /* Jump table the BIOS chains through: entry + VBLANK + spares. */
  .cart_entry 0x010000 :
  {
    KEEP(*(.cart_entry))
  } > CART

  /* Checksum directory the BIOS walks. */
  .cartdir 0x10080 :
  {
    KEEP(*(.cartdir))
  } > CART

  .text 0x100A0 :
  {
    *(.text)
    *(.text.*)
  } > CART

  .rodata :
  {
    *(.rodata)
    *(.rodata.*)
  } > CART

  /* Vectors belong to the BIOS image, never the cartridge. */
  /DISCARD/ :
  {
    *(.vectors)
  }

  /* The work-RAM result block $400000-$40000F belongs to the
   * test-ROM convention (magic, frame, trap, IRQ mirrors); C storage
   * starts past it so variables never collide with the block. */
  .data 0x400010 :
  {
    _data_start = .;
    *(.data)
    *(.data.*)
    _data_end = .;
  } > RAM AT > CART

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

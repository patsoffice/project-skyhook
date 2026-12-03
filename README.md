# Skyhook

Atari System 1 homebrew game in C, bare metal on the Motorola 68010.
[Phosphor](https://github.com/patsoffice/phosphor-emulator) is the runtime
and testbed; this repo holds the game itself.

POC: a native System 1 skeleton in C, scrolling over grid tiles. No enemies,
no elevation yet.

## Target

- CPU: Motorola 68010 at 7.159 MHz. Display 336x240, 256 colours.
- Program ROM `$000000-$07FFFF` (512 KB). Work RAM `$400000-$401FFF` (8 KB).
- Never touch the Slapstic window `$080000-$087FFF` — any access arms the
  bank-switching chip.
- Kick the watchdog (`$880001`) regularly or the board resets.

## Toolchain

A hermetic Nix flake provides `m68k-none-elf-gcc` 16.2.0 (bare metal, no
libc) on x86_64/aarch64 Linux and macOS. Design notes live in
[docs/c-toolchain-brief.md](docs/c-toolchain-brief.md).

`-m68010` is mandatory on every invocation: GCC's m68k backend defaults to
68020 code, and 68020-only instructions trap on the 68010.

## Quick start

```sh
nix develop
m68k-none-elf-gcc -m68010 -ffreestanding -nostdlib -nostartfiles \
  -c test/smoke.c -o /tmp/smoke.o
m68k-none-elf-objdump -d /tmp/smoke.o
```

```text
.
├── flake.nix   # dev shell + cross toolchain (m68k-none-elf)
├── flake.lock
├── test/       # smoke test: freestanding 68010 compile check
└── docs/       # design notes (toolchain brief)
```

## Status

Toolchain route and Phosphor load path verified 2026-12-03. Still open:
where homebrew code must live (BIOS at `$0400` under analysis), plus the
crt0, linker script, and image steps in the brief.

## License

Copyright (C) 2026 Patrick Lawrence.

This program is free software; you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation; either version 2 of the License, or (at your option)
any later version. See [LICENSE](LICENSE) for the full text.

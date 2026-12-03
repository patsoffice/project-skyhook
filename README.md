# Skyhook

Atari System 1 homebrew game in C, bare metal on the Motorola 68010.
[Phosphor](https://github.com/patsoffice/phosphor-emulator) is the runtime
and testbed; this repo holds the game itself.

POC: a native System 1 skeleton in C, scrolling over grid tiles. No enemies,
no elevation yet.

## Target

- CPU: Motorola 68010 at 7.159 MHz. Display 336x240, 256 colors.
- Program ROM `$000000-$07FFFF` (512 KB). Work RAM `$400000-$401FFF` (8 KB).
- Never touch the Slapstic window `$080000-$087FFF`; any access arms the
  bank-switching chip.
- Kick the watchdog (`$880001`) regularly or the board resets.

## Toolchain

A hermetic Nix flake provides `m68k-none-elf-gcc` 16.2.0 (bare metal, no
libc) on x86_64/aarch64 Linux and macOS. This currently requires an
environment that supports Nix; without it there is no toolchain.

`-m68010` is mandatory on every invocation: GCC's m68k backend defaults to
68020 code, and 68020-only instructions trap on the 68010.

## Quick start

```sh
nix develop
m68k-none-elf-gcc -m68010 -ffreestanding -nostdlib -nostartfiles \
  -c test/smoke.c -o /tmp/smoke.o
m68k-none-elf-objdump -d /tmp/smoke.o
```

With [direnv](https://direnv.net) installed, the shell enters `nix develop`
automatically: run `direnv allow` once in this directory (`.envrc`
contains `use flake`).

```text
.
├── flake.nix   # dev shell + cross toolchain (m68k-none-elf)
├── flake.lock
├── .envrc      # direnv: auto-enter `nix develop`
├── Makefile    # game.elf + game.bin; `make sprites` rebuilds sprite tiles
├── sys1.ld      # cartridge ROM layout: entry at $010000
├── sys1-bios.ld # minute-BIOS layout: vectors and POST at $0
├── src/
│   ├── bios.S  # minute-BIOS: vectors, RAM clear, jump to cartridge
│   ├── crt0.S  # cartridge entry, .data/.bss init, trap handler
│   ├── main.c  # VBLANK frame loop, watchdog fed, frame count at $400000
│   └── saucer_tiles.h  # generated saucer tiles (do not hand-edit)
├── models/     # Blender source: saucer.blend
├── renders/    # 37 saucer renders at 256x256 (Blender output)
├── frames-32x32/  # downsampled 32x32 frames + previews
├── tools/      # downsample.py, tiles.py, build_preview.py, checksum.py
├── preview/    # saucer.html: self-contained sprite preview
├── docs/       # saucer-pipeline.md, system1-bios.md
└── test/       # smoke test: freestanding 68010 compile check
```

## Status

Toolchain verified end to end: the skeleton builds and its image layout
checks out (BIOS vectors at 0, cartridge reset at `$10000`, nothing
in the Slapstic window).
Next: scrolling tiles.

## Saucer sprite

The enemy saucer is modeled in Blender ([`models/saucer.blend`](models/saucer.blend))
and baked to 37 pre-rendered banking frames (flat + 12°/24° banks in 18
directions), downsampled to 32x32 and packed as 4bpp Phosphor tiles in
[`src/saucer_tiles.h`](src/saucer_tiles.h) (592 tiles + 16-pen palette). The full
model → renders → frames → tiles pipeline is documented in
[`docs/saucer-pipeline.md`](docs/saucer-pipeline.md); regenerate with
`make sprites` (`make frames` / `make tiles` run the stages separately;
run from the Nix shell, which provides Python with Pillow). The header is
not used by the game code yet.

Preview it in a browser with [`preview/saucer.html`](preview/saucer.html):
one self-contained page rendering the actual quantized tile pens, with
roll, bank, direction, and engine-chase controls. Rebuild it with
`make preview` (runs `tools/build_preview.py`).

## License

Copyright (C) 2026 Patrick Lawrence.

This program is free software; you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation; either version 2 of the License, or (at your option)
any later version. See [LICENSE](LICENSE) for the full text.

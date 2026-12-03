# C toolchain brief — Atari System 1 homebrew (68010, bare metal)

Date: 2026-12-02. Prepared for Patrick Lawrence.
Decision behind it: the game is written in C (decided 2026-12-02, easier to review), as a separate project outside Phosphor. Phosphor (`github.com/patsoffice/phosphor-emulator`) is only the runtime/testbed. POC: a native System 1 skeleton in C, scrolling over grid tiles, no enemies, no elevation yet.

**Status of this brief:** verified 2026-12-03 (toolchain section and frontend load path). The toolchain route and the frontend load path — the two biggest open items — are now settled from primary sources, below. What is *not* yet verified: the BIOS-at-`$0400` question (needs a BIOS disassembly). The linker script and image steps are sketches, not tested builds.

## 1. Target and memory map (verified)

From the MAME driver `src/mame/atari/atarisy1.cpp` and Phosphor `machines/src/atari_system1.rs`, read 2026-12-02:

| Region | Address | Notes |
|---|---|---|
| Program ROM | `$000000–$07FFFF` | 512 KB usable. All code/data lives here. |
| Slapstic window | `$080000–$087FFF` | **Never touch.** See §5. |
| Program RAM | `$400000–$401FFF` | 8 KB work RAM. Stack top `$401F00` (Phosphor test ROMs) or `$402000`. |
| Playfield X scroll | `$800000` (write) | |
| Playfield Y scroll | `$820000` (write) | |
| BANKSELECT | `$860001` | |
| WATCHDOG | `$880001` | Must be kicked periodically or the board resets. |
| VBLANK_ACK | `$8A0001` | |
| Playfield RAM | `$A00000–$A01FFF` | 64×64 tiles. |
| Motion-object RAM | `$A02000–$A02FFF` | |
| Alphanumerics RAM | `$A03000` | |
| Palette RAM | `$B00000` | |
| Switches | `$F60000` | |
| Sound response | `$FC0001` | |

CPU: Motorola 68010 at 7.159 MHz. Sound CPU: MOS 6502 at 1.789 MHz. Display 336×240, 256 colours from a palette of 1024. Marble Madness donor cart: YM2151 + POKEY only, **no TMS5220** (verified in the MAME driver: `marble()` never calls `add_speech()`).

## 2. Getting a bare-metal m68k compiler — verified 2026-12-03

**Recommended route first: Fedora's own cross package, on the machine he already develops on.** Fedora ships `gcc-m68k-linux-gnu` 16.2.1 (Fedora 44, built Sep 2026; rpmfind listing, `cross-gcc-16.2.1-1.fc44.src.rpm`), providing `/usr/bin/m68k-linux-gnu-gcc`, plus `binutils-m68k-linux-gnu`. It is the **Linux** cross — its own description says "Only building kernels is currently supported" — but that does not block this game: a fully freestanding build (`-ffreestanding -nostdlib -nostartfiles`, own crt0, own linker script) never links glibc or any startup files, so the Linux triple's libc never enters the image. The compiler backend is the same m68k backend. One `dnf install gcc-m68k-linux-gnu binutils-m68k-linux-gnu` on the Fedora host is the fastest way to a working compiler. **Mandatory with this route: `-m68010`** (see below — the default codegen is 68020, and 68020-only instructions will fault on the 68010). Freestanding use of this package is the standard pattern, not a build tested in this session.

**Why `-m68010` is mandatory, not optional (GCC docs, `gcc.gnu.org/install/specific.html`, §m68k-*-*, read 2026-12-03):** `m68k-*-elf*`, `m68k-*-rtems`, `m68k-*-uclinux` and `m68k-*-linux` "build libraries for both M680x0 and ColdFire processors" and "default to … 68020 code otherwise" (68020 when `--with-arch` is not `cf`). The default CPU can be overridden at configure time with `--with-cpu=m68010` (accepted values include `m68000`, `m68010`, `m68020`…). At compile time the same is done with `-m68010` / `-mcpu=68010`. Without it the compiler may emit 68020-only instructions (bitfields, 32×32 multiply, etc.) that the 68010 traps on.

**nixpkgs, verified from source (master, `lib/systems/examples.nix`, read 2026-12-03):** `m68k = { config = "m68k-unknown-linux-gnu"; }` — so `pkgsCross.m68k` is definitively the Linux cross, not bare-metal. There is **no** `m68k-embedded` entry. The embedded pattern for other arches in the same file is `config = "<arch>-none-elf"` / `"<arch>-elf"` (`riscv64-embedded`, `arm-embedded`, `i686-embedded`). The Nix shape to try is therefore a custom `crossSystem = { config = "m68k-unknown-elf"; }` (bare-metal, no libc) — the pattern is verified, but whether nixpkgs actually builds a `m68k-unknown-elf` cross stdenv has **not** been build-tested. Only try this if the Fedora route is unavailable; it is not the first choice.

**Build GCC from source (verified shape, GCC docs):** `m68k-*-elf*` is a supported target. Configure binutils then GCC with `--target=m68k-elf --with-arch=m68k --with-cpu=m68010 --enable-languages=c` (binutils ≥ 2.17 required). `--with-arch=m68k` omits the ColdFire libraries; `--with-cpu=m68010` makes 68010 the default so `-m68010` is not needed on every invocation. The classic recipe is corroborated by the Sega/Neo Geo m68k dev-setup gist (binutils `--target=m68k-unknown-elf --with-cpu=m68000`; GCC `--target=m68k-unknown-elf --with-cpu=m68000 --with-newlib --without-headers --disable-threads --disable-nls --disable-libssp --disable-libgomp`, plus `--enable-languages=c,c++` and newlib) — a secondary source, 2022, for m68000; adapt `--with-cpu` to `m68010` and drop newlib if the build is fully freestanding with no libc at all.

**Retro68 (candidate, verified to exist):** `autc04/Retro68`, a GCC-based cross-compiler for classic 68K Macs (763 stars, active, current commit `a4a389c`), offers `nix develop github:autc04/Retro68#m68k` for a shell with the 68K compiler, and a Docker image `ghcr.io/autc04/retro68`. Caveat: it is Mac-targeted (Mac interfaces, newlib); its GCC target triple and default CPU were **not** verified, so check what its `m68k-gcc` actually is and whether it accepts `-m68010` before relying on it. Useful as a fallback, not the first choice.

**Bottom line:** try Fedora's `gcc-m68k-linux-gnu` first (fastest, on the dev host), always with `-m68010`. If that is unavailable, build GCC from source with the configure line above, or try Retro68's Nix shell.

## 3. Freestanding compile/link flags — verified shape, untested build

The standard bare-metal pattern (GCC docs verify the target and flags; the exact command below is a sketch, not a tested build):

```
m68k-linux-gnu-gcc -m68010 -ffreestanding -nostdlib -nostartfiles -T sys1.ld -o game.elf crt0.o main.o -lgcc
```

What each flag is for:

- `-m68010` — **mandatory.** GCC's m68k targets default to 68020 code (verified in the GCC install notes, §m68k-*-*); without `-m68010` the compiler may emit 68020-only instructions the 68010 traps on. `-m68010` (or `-mcpu=68010`) selects the 68010. The 68010 also adds a vector base register (VBR) and loop mode vs the 68000, but for this game the point is simply: generate 68010 code, not 68020 code.
- `-ffreestanding` — the environment has no OS; no hosted-library assumptions.
- `-nostdlib` / `-nostartfiles` — no C runtime startup, no libc; the game's own crt0 provides the entry point.
- `-lgcc` — link libgcc for compiler helpers the CPU lacks (integer division/modulo, etc.). ⚠️ The exact set of libgcc routines a 68010 C program pulls in was not verified.
- `-T sys1.ld` — the linker script in §6.

**Minimal crt0 — what it must do (standard bare-metal shape, ⚠️ to be validated against the actual hardware behaviour):**

1. Vector table at address 0: long initial SP, long reset PC, then the remaining exception vectors (bus error, address error, illegal instruction, interrupts, etc.). The 68010 fetches SP from 0 and PC from 4 on reset.
2. Set up the stack (SP is already loaded from the vector table, but the crt0 should confirm/establish it).
3. Zero `.bss`, copy `.data` from ROM to RAM if `.data` is used (keep `.data` tiny or zero in the POC; ROM-resident `.rodata` is the norm).
4. Kick the watchdog (`WATCHDOG $880001`) early and regularly.
5. Call `main()`. On return, loop forever (halt loop), kicking the watchdog.
6. VBLANK wait: poll/acknowledge via `VBLANK_ACK $8A0001` for frame timing (30 Hz like Marble Madness, or 60 Hz — to be decided in the POC).

Phosphor's own test ROMs do the equivalent in assembly: `roadrunner_video.asm` sets `org IMGBASE ($000000)` for the 256-entry vector table, `org $000400` for Reset, `STACKTOP $401F00`, work RAM result block at `$400000`. That file is a verified example of the shape, in ASL assembly rather than C.

## 4. How a custom ROM gets into Phosphor — frontend path now verified (2026-12-03)

**Verified (Phosphor repo, commit `f9d943c`, read 2026-12-02):**

- The test ROMs in `machines/tests/roms/` (`roadrunner_video.asm/.bin`, `toobin_video.asm/.bin`, `williams_video.asm/.bin`) are loaded **ROM-less**: `machines/tests/common/mod.rs` `load_and_reset` pokes the image into the machine through `BusDebug::write` (the debug write ignores `AccessKind`, so the read-only program-ROM region accepts the write), then resets. The 68000 fetches SP from 0 and PC from 4 through the bus. A drift guard (`assert_binary_matches_source`) re-assembles with `asl -q` + `p2bin -r <range> -l <fill>` and compares against the committed `.bin`.
- Assemble flow for those ROMs: `asl -q -o roadrunner_video.p roadrunner_video.asm`, then `p2bin roadrunner_video.p roadrunner_video.bin -r 0x0000-0x1FFF -l 0xA5`. Both tools are in Phosphor's Nix dev shell (`pkgs.asl` in `flake.nix`, `PHOSPHOR_ASM=1`).
- The Marble manifest in `machines/src/marblemadness.rs` (`MARBLE_PROGRAM_ROM`): motherboard BIOS chips `136032.205/.206` at image offset 0, cartridge banks `136033.*` at `0x10000+`, slapstic chips `136033.107/.108`. `load_maincpu_image` de-interleaves even/odd pairs into a `0x88000`-byte maincpu image: BIOS at `0x00000`, cartridge banks at `0x10000`, `0x18000`, `0x20000`, `0x28000`, slapstic at `0x80000`.
- Trackballs: `marblemadness.rs` puts the trackball at `0xF20000–0xF20007` (four byte ports), 45°-mounted (X port yields `x + y`, paired Y port `x - y`, even/X read latches both). P1 trackball defaults to mouse axes; P2 has no default bindings (one mouse only, per `machines/tests/input_contract_test.rs`).

**Verified (Phosphor repo `main`, read 2026-12-03 — frontend load path, the open item):**

- CLI: `phosphor marblemadness /path/to/roms` (machine name is `marblemadness`; `marble` is a former name). ROM path from the CLI arg, per-game config, or `config.toml` `rom_path`. `--rom-set` pins a revision; `--list` lists machines; `--headless` runs with no window and captures `OUT.png` + `OUT.wav` (600 frames by default) — handy for POC bring-up without a window.
- `phosphor_harness::resolve(entry, &rom_path, rom_set)` → `harness/src/rom_path.rs` `load_rom_set`: a path ending `.zip` loads that archive; a directory containing `{rom_name}.zip` loads it; a directory of loose files loads as `RomSet::from_directory`. So the frontend takes a MAME-style zip **or** a loose directory of chip files. There is no flat-binary frontend path.
- **The CRC catch:** the machine is the judge. `MarbleSystem::load_rom_set` loads `MARBLE_PROGRAM_ROM`, `MARBLE_ALPHA_ROM`, `MARBLE_TILE_ROM`, `MARBLE_PROM` and `MARBLE_SOUND_ROM` with the CRC-validating `.load()`. `RomRegion::load` (`machines/src/rom_loader.rs`) does CRC-first matching and returns a hard `ChecksumMismatch` when a file found by name has the wrong CRC. So dropping homebrew program banks into a zip/loose dir under Marble's chip names (`136033.623` etc.) **will not boot in the frontend** — the CRCs won't match. There is no `--skip-checksum` flag in the frontend.
- **`load_skip_checksums` exists** (`rom_loader.rs`): size-only validation, "Useful for modified/hacked ROMs or development builds". `MarbleSystem` doesn't call it. So the frontend route needs a small Phosphor-side change: a new registry entry (e.g. a `skyhook` machine reusing `MarbleSystem` with a homebrew manifest, or a second revision whose loader uses `load_skip_checksums`). The practical shape: reuse the real `marble.zip` (which Patrick already has in `~/ws/mame-runtime/roms`) for alpha/tiles/PROM/sound, replace the program banks, and boot through a skip-checksums loader. That is the one place the "separate project" principle meets Phosphor: the game repo alone can't boot in the frontend without a Phosphor-side entry naming it.
- **Dual-trackball hook is already there:** P2's trackball axes are rebindable analog controls with no default bindings (`p2_trackball_x` / `p2_trackball_y`, `default_bindings: &[]` in `MARBLE_CONTROLS`), and the frontend input system has `PadFullAxis` — a whole gamepad axis driving an analog control, deflection preserved. So the dual-stick gamepad mapping binds in the frontend's settings, no machine-code change needed for the binding itself.

**POC route, in order:**

1. First boot: test-harness ROM-less poke (`load_and_reset`, flat C-built binary). No manifest, no CRC. Fastest way to see the saucer move.
2. Interactive play: frontend via a new Phosphor-side registry entry using `load_skip_checksums`, reusing the real `marble.zip` for gfx/sound. Needs that small Phosphor change; the game repo can't do it alone.

## 5. BIOS question — partially verified, still open

**Verified:** reset vectors live in the motherboard BIOS at `$000000` — SSP `$00401000`, PC `$00000400` in Phosphor's Marble test (`machines/src/marblemadness.rs` test). Cartridge banks start at `$10000`.

**⚠️ Unverified:** what the Marble BIOS at `$0400` actually does. The repo does not contain the BIOS ROM contents, so whether the BIOS jumps to cartridge code at `$10000+` or a homebrew image must replace the vectors (as the ROM-less test ROMs do) cannot be settled from Phosphor source alone. It needs analysis of the BIOS ROM dump (MAME `marble` set, chips `136032.205/.206`) — e.g. disassembling the code at `$0400`. **Do not commit to a layout until that is read.**

Consequence either way: the homebrew image must place its vector table and reset code where the CPU actually fetches them — either at `$10000+` under the BIOS, or at `$000000` in a ROM-less-style image.

## 6. Linker script outline (sketch — ⚠️ adapt and verify)

Based on the verified map in §1. Standard GNU `ld` syntax; treat as a starting sketch, not a tested script. Nothing is placed in `$080000–$087FFF`.

```ld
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

  .bss :
  {
    _bss_start = .;
    *(.bss)
    *(.bss.*)
    *(COMMON)
    _bss_end = .;
  } > RAM

  /* Stack at the top of RAM. */
  _stack_top = ORIGIN(RAM) + LENGTH(RAM); /* $402000; test ROMs use $401F00 */
}
```

Notes: keep `.data` tiny or empty in the POC; put constants in `.rodata`. The linker must not emit anything into the Slapstic window — verify with `m68k-elf-objdump -h` / a map file that no section lands in `$080000–$087FFF`.

## 7. Producing a loadable image (sketch — ⚠️ verify against the chosen load path)

Standard shape, to be confirmed once §4 is settled:

```
m68k-elf-objcopy -O binary game.elf game.bin
```

- The flat binary must start with the vector table at offset 0 (initial SP, reset PC), so the CPU's reset fetch lands correctly.
- Fill/gap handling: Phosphor's test flow uses `p2bin -l 0xA5` (fill `0xA5`, so a truncated load does not checksum the same, and `$A5A5` decodes as line-A to the stray handler). For an `objcopy -O binary` output, gaps are zero-filled by default; whether that matters depends on the load path — check the image size and the reset vectors after building.
- If the MAME-zip path is used instead, the flat binary must be split/de-interleaved into the manifest's chip files (even/odd pairs, BIOS/cartridge/slapstic offsets in §4). That splitting step was not verified in this session.

## 8. Slapstic — do not trigger it (verified)

Slapstic 103 (Marble Madness), verified in Phosphor `core/src/device/slapstic.rs` and `machines/src/atari_system1.rs`:

- Window `$080000–$087FFF`, 4 × 8 KB banks, power-on bank 3. State machine: Idle → Active only on an access to the window base `$080000`. From Active, bank switches happen on in-window accesses to `$080080/$0800A0/$0800C0/$0800E0` (banks 0–3), or via alt/bitwise sequences.
- Consequence: never touch `$080000` at all and the chip stays Idle forever, whatever other addresses are touched. Avoidance must be total — no code fetch, data access, stack, vector, jump, or fall-through into the window, because `Slapstic::test` is fed every bus access including instruction prefetches. A stray PC there arms it, then a later matching access switches banks silently with no fault.
- Strategy: keep all code/data in `$000000–$07FFFF`; give up the extra 32 KB banked ROM. Belt and braces: fill all four slapstic banks with the same 8 KB or a trap; in Phosphor, assert the chip stays Idle / bank 3 during the POC.

## 9. What stayed unverified / next steps

1. **Try the compiler now** — on the Fedora host: `dnf install gcc-m68k-linux-gnu binutils-m68k-linux-gnu`, then confirm `m68k-linux-gnu-gcc -m68010` accepts the flag and builds a trivial freestanding object. That one command settles the toolchain route in practice. In Nix, the equivalent first try is `pkgsCross.m68k` (Linux cross, same freestanding trick, still `-m68010`).
2. **Frontend load path — settled 2026-12-03** (see §4): `phosphor marblemadness <rompath>`, MAME-style zip or loose dir, but CRC-enforced — a homebrew set needs a Phosphor-side registry entry using `load_skip_checksums`. First boot stays the test-harness ROM-less poke.
3. **BIOS at `$0400`** — disassemble the Marble BIOS dump to settle where homebrew code must live (`$10000+` under the BIOS vs replacing the vectors).
4. **Flag/codegen details** — confirm the libgcc routines needed, and the exact crt0/watchdog/VBLANK sequence against the real hardware docs and a first boot in Phosphor.
5. **Linker script and image step** — test end to end: build a "Hello, vector table" ELF, `objcopy` it, load it ROM-less in Phosphor, and confirm the reset PC runs and the watchdog does not reset the board.

## Sources

- Phosphor repo `main`, read 2026-12-03 (frontend load path): `frontend/src/main.rs` (CLI: `phosphor marblemadness <rompath>`, `--rom-set`, `--headless`), `harness/src/resolve.rs` and `harness/src/rom_path.rs` (`load_rom_set`: zip / `{name}.zip` in dir / loose dir), `machines/src/rom_loader.rs` (`RomRegion::load` CRC-enforces, `load_skip_checksums` for modified/dev builds), `machines/src/marblemadness.rs` (`MarbleSystem::load_rom_set` uses validating `.load()`; P2 trackball axes are rebindable with no defaults; `register_machine!("marblemadness", &["marble"])`), `machines/src/registry.rs` (inventory-based `MachineEntry`), `machines/src/lib.rs` (`register_machine!` macro).
- Phosphor repo, commit `f9d943c` — `machines/src/marblemadness.rs` (manifest, `load_maincpu_image`, trackball at `$F20000`), `machines/src/atari_system1.rs` (memory map, MOB rendering), `core/src/device/slapstic.rs`, `machines/tests/common/mod.rs` (`load_and_reset`), `machines/tests/roadrunner_video_timing_test.rs`, `machines/tests/roms/roadrunner_video.asm` (ASL + p2bin flow, vector table, `STACKTOP $401F00`), `flake.nix` (`pkgs.asl`). Read 2026-12-02.
- MAME driver `src/mame/atari/atarisy1.cpp` (base config YM2151 + POKEY, `add_speech()` only for IndyTemp / Road Runner / RoadBlasters, `marble()` = base + SLAPSTIC 103). Read 2026-12-02.
- GCC install notes, `gcc.gnu.org/install/specific.html`, §m68k-*-* (m68k-*-elf* supported; `--with-arch=m68k` omits ColdFire libs; default code is 68020; `--with-cpu=m68010` overrides). Read 2026-12-03.
- nixpkgs master, `lib/systems/examples.nix` (`m68k = { config = "m68k-unknown-linux-gnu"; }`; embedded entries use `<arch>-none-elf` / `<arch>-elf`; no `m68k-embedded`). Read 2026-12-03.
- Fedora 44, `gcc-m68k-linux-gnu` 16.2.1 (`cross-gcc-16.2.1-1.fc44.src.rpm`, built Sep 2026; `/usr/bin/m68k-linux-gnu-gcc`; "Only building kernels is currently supported"). rpmfind listing, read 2026-12-03.
- Retro68, `github.com/autc04/Retro68` (GCC-based 68K cross-compiler; `nix develop github:autc04/Retro68#m68k`; Docker `ghcr.io/autc04/retro68`). Read 2026-12-03.
- Sega/Neo Geo m68k dev-setup gist (binutils/GCC `--target=m68k-unknown-elf` recipe). Secondary source, 2022.
- Web search 2026-12-02 (not re-verified in this session): classic bare-metal pattern is `m68k-elf-gcc -nostartfiles -nostdlib` plus libgcc and a linker script. Treat as a lead, not a fact.

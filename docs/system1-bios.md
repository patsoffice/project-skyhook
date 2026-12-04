# Atari System 1 BIOS: what it does and what our cartridge owes it

Traced from the TTL-rev-2 motherboard ROMs (`136032.205/.206`) in a
user-supplied Marble Madness set. Method: interleave the even/odd dumps to
a 32KB image and disassemble from the reset vector with a throwaway
68K decoder. Dumps stay out of the repo; only findings are recorded here.

## ROMs on the motherboard

- `136032.205/.206`: BIOS, 2x16KB byte-wide, `$00000-$07FFF` (TTL rev 2).
  Rev 1 is `.105/.106`, LSI is `.114/.115`. Same role, same layout.
- `136032.104/.107`: 8KB alpha ROM. `136032.101/.102/.103`: motherboard PROMs.
- Everything game-specific lives on the cartridge (daughterboard).

The BIOS is not a service layer. There is no call interface. It owns
reset (vectors live at address 0), runs POST, then hands the machine to
the cartridge and gets out of the way except for chained interrupts.

## Vectors of interest

- 0: SSP `$401F00`. 1: reset PC `$466`.
- 2-24: default handler at `$300`. It reads a cartridge slot
  (`$10024`, `$1000C`, `$10018`, `$10012`, in that order) and jumps
  there if nonzero, else `RTE`. Unused slots read as zero on a
  well-formed cartridge, so the default is a plain return.
- 28: VBLANK handler at `$34A`. Tests the cartridge word at `$10006`:
  nonzero means jump there and never come back; only a zero slot falls
  through to the acknowledge at `$8A0001` and `RTE`. So a live slot owns
  the frame: the cartridge must ack and `RTE` itself (Marble Madness
  does `CLR.W $8A0000`, then `RTE`). Returning with `RTS` instead pops
  the frame as an address and faults.
- 30: handler at `$36C` (sound-response bookkeeping, then `RTE`).

## POST sequence (from `$466`)

1. Mask interrupts, set SSP, pet the watchdog (`$880001`).
2. Reset the sound CPU via the audio/video latch (`$86000x`), with a
   timed delay loop that keeps petting the dog.
3. Clear playfield RAM (`$A00000-$A03FFF`).
4. If the test switch is set, run the RAM self-tests instead and stop
   there: marching patterns over work RAM (`$400000`), palette RAM
   (`$B00000`), playfield RAM, and alpha RAM (`$A03000`).
5. Checksum its own 32KB (`$0-$7FFF`). Mismatch prints the Upper/Lower
   Main ROM error and drops to the error path.
6. Cartridge detect: a `BCLR` against `$10000`. Writes to ROM are
   ignored, so the bit behavior proves ROM is present. Absent ROM
   prints `NO CARTRIDGE`.
7. Checksum the cartridge per a directory the cartridge carries at
   `$10080` (format below). Per-region failure prints `Rom at XXXXX error`.
8. Clear work RAM, wait out the service switch, then hand off.

## Checksum directory format (verified against dumps)

Each entry is 4 longs: start address, inclusive end address, pairs per
pass, nonzero flags. A zero second long terminates the table. Marble
Madness carries exactly one entry: start `$10000`, end `$2FFFE`, pairs
`$4000` (decremented once at load, so `$4000` pairs = 32KB per pass),
flags `1`. That covers the full 128KB program ROM in 4 passes.

Per pass, two accumulators walk the bytes: d0 starts at
start-address divided by 4096, d1 starts one higher, even-position
bytes add into d0 and odd-position bytes into d1. The pass is good when
both accumulators end in low byte `$FF`; the ROM builder places fixup
bytes to make it so. The BIOS checks its own `$0-$7FFF` the same way
(seed zero). Both directions were recomputed over the actual ROM bytes
here: 4 of 4 cartridge passes and the BIOS self-check pass.

Beware one decoder-shaped trap that cost an hour: `LSR.L #6` (shift
*right*) seeds the accumulators with address divided by 4096. Read as a
left shift, the seeds come out as `$10000000`-style values and genuine
ROMs appear to fail.

The 200-odd text strings confirm the rest of the self-test menu: sound
CPU/RAM/ROM/speech tests, playfield/motion-object/alpha/color/
convergence tests, switch test, coin options, histograms, statistics,
EEPROM handling.

## The cartridge contract

| Address | Contents |
|---|---|---|
| `$10000` | Primary entry point. The BIOS jumps here flat, twice in the code. |
| `$10006` | VBLANK handler, jumped to without return. Acks and `RTE`s itself; zero means none (BIOS acks and returns). |
| `$1000C`, `$10012`, `$10018` | IRQ handler slots, chained the same way. |
| `$1001E`, `$10024` | Further slots; `$10024` is also a second BIOS jump target. |
| `$10080` | Checksum directory (format above). Marble Madness carries one entry covering `$10000-$2FFFF`. |

Marble Madness fills the handler slots with jumps: `$10000` holds
`JMP $100A8` (main entry), `$10006` holds `JMP $10116` (VBLANK), and
`$1000C`/`$10012`/`$10018` hold `JMP` stubs the same way. The BIOS
`TST then JMP` sequence lands on the jump opcode and rides it to the
real handler, so a zero slot means "no handler" with no extra work.

## What this means for Skyhook

- Our `jmp $10000` shim handoff matches the real BIOS exactly.
- Our minute-BIOS (`src/bios.S`) skips the checksum pass. Fine for dev,
  but a real cartridge needs a valid `$10080` directory plus correct
  checksums or the BIOS halts with `Rom at XXXXX error`. The build now
  emits both: the directory lives in `src/crt0.S` (pinned by `sys1.ld`)
  and `tools/checksum.py` solves the fixup bytes as part of `make`,
  failing the build on any mismatch.
- Our VBLANK slot at `$10006` holds a jump to a counter handler in
  `src/crt0.S` that acks at `$8A0000` and `RTE`s, owning the frame as
  the contract requires. `main` unmasks IRQ4 and rides the counter as
  its frame clock. Our minute-BIOS enforces the same contract (jump,
  conditional ack), so a handler that merely returns is caught on the
  shim instead of only on real hardware.
- The game must not assume RAM contents at entry. Our `.bss` zeroing
  already covers this.
- Swapping whole cartridges (Marble Madness card for Road Runner card)
  passes POST because each card carries its own `$10080` manifest. The
  motherboard never stores game-specific data.

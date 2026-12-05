#!/usr/bin/env python3
"""Skyhook packager — bundle the cartridge + shim files for skyhook.zip.

Reads build/bios.bin, build/game.bin, the eleven gfx_b*.bin chip files
and build/saucer_prom.bin, and writes build/skyhook.zip with flat entry
names matching the Phosphor skyhook ROM manifest. Deterministic: sorted
entries, stored (uncompressed), fixed timestamps.

With --mame-zip PATH, also pulls the real Marble motherboard BIOS dumps
out of that MAME set and ships them under their own names. The wrapper
prefers them by CRC and falls back to bios.bin, so one package boots the
real POST where dumps are available and the shim everywhere else. The
dumps stay out of the repo; only the command line points at them.
"""
import argparse
import os
import sys
import zipfile
import zlib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(BASE, "build")

# Gfx chips mirror the Marble set: bank 1 planes 0-3 in lo/hi halves,
# bank 2 planes 0-2, upper half only (no plane-3 chip on the board).
GFX_CHIPS = (["gfx_b1_p%d_%s.bin" % (p, h) for p in range(4)
              for h in ("lo", "hi")]
             + ["gfx_b2_p%d.bin" % p for p in range(3)])
FILES = ["bios.bin", "game.bin"] + GFX_CHIPS + ["saucer_prom.bin"]
STAMP = (2026, 1, 1, 0, 0, 0)

# Real Marble motherboard BIOS (TTL Rev 2), 16KB each. Sizes and CRCs mirror
# the wrapper manifest (SKYHOOK_BIOS_REAL); fail loud on anything else.
MAME_BIOS = [
    ("136032.205.l13", 0x4000, 0x88D0BE26),
    ("136032.206.l12", 0x4000, 0x3C79EF05),
]


def read_mame_bios(mame_zip):
    try:
        archive = zipfile.ZipFile(mame_zip)
    except (OSError, zipfile.BadZipFile) as e:
        print(f"package: FAIL: cannot open {mame_zip}: {e}", file=sys.stderr)
        sys.exit(1)
    found = {}
    for name, size, crc in MAME_BIOS:
        try:
            with archive.open(name) as f:
                data = f.read()
        except KeyError:
            print(f"package: FAIL: {mame_zip} has no {name}", file=sys.stderr)
            sys.exit(1)
        if len(data) != size:
            print(f"package: FAIL: {name} is {len(data)} bytes, want {size}",
                  file=sys.stderr)
            sys.exit(1)
        if zlib.crc32(data) & 0xFFFFFFFF != crc:
            print(f"package: FAIL: {name} CRC mismatch (not the TTL Rev 2 dump)",
                  file=sys.stderr)
            sys.exit(1)
        found[name] = data
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mame-zip", default=None,
                        help="MAME marble.zip supplying the real BIOS dumps")
    args = parser.parse_args()

    entries = {}
    for name in FILES:
        path = os.path.join(BUILD, name)
        if not os.path.isfile(path):
            print(f"package: FAIL: missing {path} (run `make all` first)",
                  file=sys.stderr)
            sys.exit(1)
        with open(path, "rb") as f:
            entries[name] = f.read()
    if args.mame_zip:
        for name, data in read_mame_bios(args.mame_zip).items():
            entries[name] = data
            print(f"package: using real BIOS {name} from {args.mame_zip}")

    out = os.path.join(BUILD, "skyhook.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=STAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            z.writestr(info, entries[name])
    print(f"wrote {out} ({os.path.getsize(out)} bytes)")


if __name__ == "__main__":
    main()

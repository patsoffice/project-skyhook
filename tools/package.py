#!/usr/bin/env python3
"""Skyhook packager — bundle the cartridge + shim files for skyhook.zip.

Reads build/bios.bin, build/game.bin, build/saucer_gfx.bin and
build/saucer_prom.bin, and writes build/skyhook.zip with flat entry names
matching the Phosphor skyhook ROM manifest. Deterministic: sorted entries,
stored (uncompressed), fixed timestamps.
"""
import os
import sys
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(BASE, "build")

FILES = ["bios.bin", "game.bin", "saucer_gfx.bin", "saucer_prom.bin"]
STAMP = (2026, 1, 1, 0, 0, 0)


def main():
    paths = []
    for name in FILES:
        path = os.path.join(BUILD, name)
        if not os.path.isfile(path):
            print(f"package: FAIL: missing {path} (run `make all` first)",
                  file=sys.stderr)
            sys.exit(1)
        paths.append((name, path))
    out = os.path.join(BUILD, "skyhook.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, path in sorted(paths):
            with open(path, "rb") as f:
                data = f.read()
            info = zipfile.ZipInfo(name, date_time=STAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    print(f"wrote {out} ({os.path.getsize(out)} bytes)")


if __name__ == "__main__":
    main()

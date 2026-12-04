# Skyhook skeleton — Atari System 1 (68010, bare metal).
# Build inside the Nix dev shell: `nix develop` then `make`.
# All outputs go under build/: game.elf, game.bin, game.map (cartridge
# at $010000); bios.elf, bios.bin, bios.map (minute-BIOS shim at $0);
# combined.bin (flat test image: BIOS at 0, cartridge at $010000).

BUILD   = build
CC      = m68k-none-elf-gcc
OBJCOPY = m68k-none-elf-objcopy
OBJDUMP = m68k-none-elf-objdump

# -m68010 stays explicit on every invocation even though the toolchain
# defaults to the 68010: belt and braces, and it documents the one CPU
# this game runs on.
CFLAGS  = -m68010 -ffreestanding -O2 -Wall -Wextra
LDFLAGS = -T sys1.ld -nostdlib -nostartfiles
LDLIBS  = -lgcc

OBJS = $(BUILD)/crt0.o $(BUILD)/main.o
ELF  = $(BUILD)/game.elf
BIN  = $(BUILD)/game.bin

BIOS_OBJS = $(BUILD)/bios.o
BIOS_ELF  = $(BUILD)/bios.elf
BIOS_BIN  = $(BUILD)/bios.bin
COMBINED  = $(BUILD)/combined.bin
GFX_ROM   = $(BUILD)/saucer_gfx.bin
PROM_BIN  = $(BUILD)/saucer_prom.bin

all: $(ELF) $(BIN) $(COMBINED) sprites preview gfx package

$(ELF): $(OBJS) sys1.ld | $(BUILD)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $(OBJS) $(LDLIBS) -Wl,-Map,$(BUILD)/game.map

$(BUILD)/%.o: src/%.c | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

# Tile header is generated; the game embeds its frame table and palette.
$(BUILD)/main.o: src/saucer_tiles.h

$(BUILD)/%.o: src/%.S | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BIN): $(ELF)
	$(OBJCOPY) -O binary $< $@
	python3 tools/checksum.py $@

$(BIOS_ELF): $(BIOS_OBJS) sys1-bios.ld | $(BUILD)
	$(CC) $(CFLAGS) -T sys1-bios.ld -nostdlib -nostartfiles -o $@ $(BIOS_OBJS) $(LDLIBS) -Wl,-Map,$(BUILD)/bios.map

$(BIOS_BIN): $(BIOS_ELF)
	$(OBJCOPY) -O binary $< $@
	truncate -s 32768 $@

# Flat test image: BIOS at 0, cartridge at $010000, zero-padded gap
# (a ROM-less board reads zero). Loads through the flat-poke path.
$(COMBINED): $(BIOS_BIN) $(BIN) | $(BUILD)
	cp $(BIOS_BIN) $@
	truncate -s 65536 $@
	cat $(BIN) >> $@

$(BUILD):
	mkdir -p $@

# Saucer sprite pipeline: renders/ -> frames-32x32/ -> src/saucer_tiles.h.
# Renders come from Blender (see docs/saucer-pipeline.md); run
# `make sprites` after adding or re-rendering any. Needs the Nix shell
# (Pillow ships in the dev environment).
RENDER_PNGS := renders/saucer_flat.png $(wildcard renders/saucer_bank_l?_???.png)
FRAMES_32 := $(patsubst renders/saucer_%.png,frames-32x32/%-32x32.png,$(RENDER_PNGS))
PANEL_RENDERS := $(wildcard renders/panel_?.png)
PANEL_FRAMES := $(patsubst renders/panel_%.png,frames-32x32/panel_%-160x160.png,$(PANEL_RENDERS))

frames: $(FRAMES_32) $(PANEL_FRAMES)

frames-32x32/%-32x32.png: renders/saucer_%.png tools/downsample.py
	python3 tools/downsample.py

frames-32x32/panel_%-160x160.png: renders/panel_%.png tools/downsample.py
	python3 tools/downsample.py

src/saucer_tiles.h: $(FRAMES_32) $(PANEL_FRAMES) tools/tiles.py
	python3 tools/tiles.py

tiles: src/saucer_tiles.h

# Board-layout graphics for the Phosphor skyhook wrapper: tile ROM plus
# mapping PROMs, built for skyhook.zip packaging. tools/tiles.py writes
# both in one run from the same tile data as the header. Bits are MAME
# chip order (inverted): the wrapper inverts on load like the Marble tiles.
$(GFX_ROM) $(PROM_BIN) &: src/saucer_tiles.h tools/tiles.py | $(BUILD)
	python3 tools/tiles.py

gfx: $(GFX_ROM) $(PROM_BIN)

# skyhook.zip for the Phosphor ROM path: shim BIOS, cartridge, tile ROM,
# mapping PROMs, flat names matching the wrapper manifest. Deterministic.
# With MAME_ZIP pointing at a Marble set, the real motherboard BIOS dumps
# ship in the same zip beside the shim (the wrapper prefers them by CRC).
# The dumps stay out of the repo; only this local path points at them.
# Changing MAME_ZIP does not retrigger the zip: rm build/skyhook.zip first.
MAME_ZIP ?=
ZIP = $(BUILD)/skyhook.zip

package: $(ZIP)

$(ZIP): $(BIOS_BIN) $(BIN) $(GFX_ROM) $(PROM_BIN) tools/package.py | $(BUILD)
	python3 tools/package.py $(if $(MAME_ZIP),--mame-zip $(MAME_ZIP))

sprites: frames tiles

preview/saucer.html: src/saucer_tiles.h tools/build_preview.py
	python3 tools/build_preview.py

preview: preview/saucer.html

# Section map plus a hard fail if anything lands in the Slapstic window.
check: $(ELF)
	$(OBJDUMP) -h $(ELF)
	@if $(OBJDUMP) -h $(ELF) | grep -q ' 0800'; then \
		echo 'FAIL: section lands in Slapstic window'; exit 1; fi

clean:
	rm -rf $(BUILD)

.PHONY: all check clean frames tiles sprites preview gfx package

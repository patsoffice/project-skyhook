# Skyhook skeleton — Atari System 1 (68010, bare metal).
# Build inside the Nix dev shell: `nix develop` then `make`.
# All outputs go under build/: game.elf, game.bin, game.map.

BUILD   = build
CC      = m68k-none-elf-gcc
OBJCOPY = m68k-none-elf-objcopy
OBJDUMP = m68k-none-elf-objdump

# -m68010 is mandatory: the backend defaults to 68020 code, which the
# 68010 traps on. Never drop it.
CFLAGS  = -m68010 -ffreestanding -O2 -Wall -Wextra
LDFLAGS = -T sys1.ld -nostdlib -nostartfiles
LDLIBS  = -lgcc

OBJS = $(BUILD)/crt0.o $(BUILD)/main.o
ELF  = $(BUILD)/game.elf
BIN  = $(BUILD)/game.bin

all: $(ELF) $(BIN) sprites preview

$(ELF): $(OBJS) sys1.ld | $(BUILD)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $(OBJS) $(LDLIBS) -Wl,-Map,$(BUILD)/game.map

$(BUILD)/%.o: src/%.c | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD)/%.o: src/%.S | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BIN): $(ELF)
	$(OBJCOPY) -O binary $< $@

$(BUILD):
	mkdir -p $@

# Saucer sprite pipeline: renders/ -> frames-32x32/ -> src/saucer_tiles.h.
# Renders come from Blender (see docs/saucer-pipeline.md); run
# `make sprites` after adding or re-rendering any. Needs the Nix shell
# (Pillow ships in the dev environment).
RENDER_PNGS := renders/saucer_flat.png $(wildcard renders/saucer_bank_l?_???.png)
FRAMES_32 := $(patsubst renders/saucer_%.png,frames-32x32/%-32x32.png,$(RENDER_PNGS))

frames: $(FRAMES_32)

frames-32x32/%-32x32.png: renders/saucer_%.png tools/downsample.py
	python3 tools/downsample.py

src/saucer_tiles.h: $(FRAMES_32) tools/tiles.py
	python3 tools/tiles.py

tiles: src/saucer_tiles.h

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

.PHONY: all check clean frames tiles sprites preview

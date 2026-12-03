# Skyhook — Atari System 1 homebrew (68010, bare metal).
# Copyright (C) 2026 Patrick Lawrence.
# SPDX-License-Identifier: GPL-2.0-or-later
{
  description = "Skyhook — hermetic m68010 bare-metal cross toolchain";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
        "aarch64-darwin"
        "x86_64-darwin"
      ];

      # Bare-metal target. nixpkgs ships pkgsCross.m68k as
      # m68k-unknown-linux-gnu (Linux cross, not bare-metal), so we define
      # our own crossSystem following the embedded pattern
      # (riscv64-none-elf, arm-none-eabi). Note: "m68k-unknown-elf" fails
      # nixpkgs platform elaboration with "Unknown kernel: unknown" — the
      # "-none-" vendor/OS pair is what marks a target as bare-metal.
      m68kBareMetal = {
        config = "m68k-none-elf";
      };

      forEachSystem = f:
        nixpkgs.lib.genAttrs systems (system: f system);
    in
    {
      devShells = forEachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
          crossPkgs = import nixpkgs {
            localSystem = system;
            crossSystem = m68kBareMetal;
          };
        in
        {
          default = pkgs.mkShell {
            packages = [
              crossPkgs.stdenv.cc
              crossPkgs.binutils
              pkgs.gnumake
              (pkgs.python3.withPackages (ps: [ ps.pillow ]))
            ];

            # -m68010 is mandatory: GCC's m68k default is 68020 code,
            # which faults on the 68010. Never drop this flag.
            M68K_CC = "m68k-none-elf-gcc";
            M68K_CFLAGS = "-m68010 -ffreestanding -nostdlib -nostartfiles";

            shellHook = ''
              echo "Skyhook m68010 toolchain"
              m68k-none-elf-gcc --version | head -n 1 || true
              echo "Target: m68k-none-elf (bare-metal, no libc)"
              echo "Mandatory CPU flag: -m68010"
            '';
          };
        });

      packages = forEachSystem (system:
        let
          crossPkgs = import nixpkgs {
            localSystem = system;
            crossSystem = m68kBareMetal;
          };
        in
        {
          default = crossPkgs.stdenv.cc;
          gcc = crossPkgs.stdenv.cc;
          binutils = crossPkgs.binutils;
        });
    };
}

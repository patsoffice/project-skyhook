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

      # Bare-metal toolchain, built from upstream sources (see
      # nix/toolchain.nix). nixpkgs only ships the m68k Linux cross
      # (m68k-unknown-linux-gnu), whose single libgcc multilib targets
      # GCC's default m68k CPU (68020) and holds 68020-only instructions.
      # Ours configures --with-arch=m68k --with-cpu=m68010, so 68010 is
      # the default for everything, libgcc included.
      toolchainFor = system:
        import ./nix/toolchain.nix {
          pkgs = import nixpkgs { inherit system; };
        };

      forEachSystem = f:
        nixpkgs.lib.genAttrs systems (system: f system);

    in
    {
      devShells = forEachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
          toolchain = toolchainFor system;
        in
        {
          default = pkgs.mkShell {
            packages = [
              toolchain.gcc
              toolchain.binutils
              pkgs.gnumake
              (pkgs.python3.withPackages (ps: [ ps.pillow ]))
            ];

            # -m68010 stays explicit on every invocation even though the
            # toolchain defaults to it: belt and braces, and it documents
            # the one CPU this game runs on.
            M68K_CC = "m68k-none-elf-gcc";
            M68K_CFLAGS = "-m68010 -ffreestanding -nostdlib -nostartfiles";

            shellHook = ''
              echo "Skyhook m68010 toolchain"
              m68k-none-elf-gcc --version | head -n 1 || true
              echo "Target: m68k-none-elf (bare-metal, no libc)"
              echo "Default CPU: 68010 (--with-cpu=m68010 at build time)"
            '';
          };
        });

      packages = forEachSystem (system:
        let
          toolchain = toolchainFor system;
        in
        {
          default = toolchain.gcc;
          gcc = toolchain.gcc;
          binutils = toolchain.binutils;
        });
    };
}

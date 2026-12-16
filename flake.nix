{
  description = "i.MX RT1062 (MIMXRT1062CVL5B, MAPBGA-196) industrial rack I/O controller: KiCad project tooling";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  # kopt: PCB autorouter + board-check CLI. Keeps its own nixpkgs pin (its kicad-small closure is in the binary cache).
  inputs.kopt.url = "github:jvishnefske/kopt";
  outputs = { self, nixpkgs, kopt }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAll = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});
    in {
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.kicad   # provides kicad-cli and python pcbnew bindings
            (pkgs.python3.withPackages (ps: [ ps.pytest ps.sexpdata ps.scipy ]))  # scipy: max-flow of the BGA escape check (gen.fanout)
            kopt.packages.${pkgs.stdenv.hostPlatform.system}.kopt  # `kopt` CLI (autorouter, board checks)
            pkgs.poppler-utils
            pkgs.just
            pkgs.git
          ];
          # easyeda2kicad is not in nixpkgs: `pipx install easyeda2kicad` (see README)
          shellHook = ''
            export PYTHONPATH="$PWD/tools:$PYTHONPATH"
          '';
        };
      });
    };
}

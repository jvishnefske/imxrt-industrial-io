{
  description = "i.MX 8M Nano (MIMX8MN1DVTJZAA, FCBGA486) KiCad project tooling";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAll = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});
    in {
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.kicad   # provides kicad-cli and python pcbnew bindings
            (pkgs.python3.withPackages (ps: [ ps.pytest ps.sexpdata ]))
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

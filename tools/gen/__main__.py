"""CLI: python -m gen {sym,mod,demo,erc,bom} ..."""
import argparse
from pathlib import Path
from . import balls as B, symbol, footprint, schematic, kicli, bom, board  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gen")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("sym", help="emit SoC .kicad_sym")
    a.add_argument("-o", default=str(ROOT / "build/mimxrt1062.kicad_sym"))
    a.add_argument("--csv", default=str(B.DEFAULT_CSV))
    a = sub.add_parser("mod", help="emit BGA .kicad_mod")
    a.add_argument("-o", default=str(ROOT / f"build/imx8nano.pretty/{footprint.NAME}.kicad_mod"))
    a.add_argument("--csv", default=str(B.DEFAULT_CSV))
    a.add_argument("--pad", type=float, default=footprint.PAD_DIA)
    a.add_argument("--smd-mask", action="store_true",
                   help="solder-mask-defined pads (extra copper under the mask); default is NSMD")
    a = sub.add_parser("erc"); a.add_argument("sch"); a.add_argument("-o", default=None)
    a.add_argument("--ignore", default="", help="comma-separated violation types to ignore")
    a = sub.add_parser("bom"); a.add_argument("sch"); a.add_argument("-o", default=None)
    a = sub.add_parser("pcb", help="emit kicad/imx8nano.kicad_pcb from the schematic netlist")
    a.add_argument("--sch", default=str(ROOT / "kicad/imx8nano.kicad_sch"))
    a.add_argument("-o", default=str(ROOT / "kicad/imx8nano.kicad_pcb"))
    args = ap.parse_args(argv)
    if args.cmd == "sym":
        rows = B.load_balls(args.csv)
        Path(args.o).parent.mkdir(parents=True, exist_ok=True)
        Path(args.o).write_text(symbol.emit_symbol_lib(rows))
    elif args.cmd == "mod":
        rows = B.load_balls(args.csv)
        Path(args.o).parent.mkdir(parents=True, exist_ok=True)
        Path(args.o).write_text(footprint.emit_bga([r["ball"] for r in rows], pad_dia=args.pad,
                                                   solder_mask_defined=args.smd_mask))
        # the 12-port field jack has no stock footprint either: generate it beside the BGA so that
        # gen.board.load_mod() finds it under build/imx8nano.pretty (docs/field-io.md)
        rj = Path(args.o).parent / f'{footprint.RJ45_2X6["name"]}.kicad_mod'
        rj.write_text(footprint.emit_rj45_2x6())
        # the backplane header reproduces its DigiKey EDA model (see footprint.DIN41612_C2_8609):
        # generated beside the BGA so gen.board.load_mod() finds it under build/imx8nano.pretty
        dn = Path(args.o).parent / f'{footprint.DIN41612_C2_8609["name"]}.kicad_mod'
        dn.write_text(footprint.emit_din41612_c2())
        print(args.o); print(rj); print(dn)
    elif args.cmd == "erc":
        out = args.o or str(Path(args.sch).with_suffix(".erc.json"))
        n, _ = kicli.run_erc(args.sch, out, ignore=set(filter(None, args.ignore.split(','))))
        print(f"ERC violations: {n}")
        return 1 if n else 0
    elif args.cmd == "pcb":
        print("footprints, nets: %d, %d" % board.generate(args.sch, args.o))
    elif args.cmd == "bom":
        out = args.o or str(Path(args.sch).with_suffix(".bom.csv"))
        print(kicli.export_bom(args.sch, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

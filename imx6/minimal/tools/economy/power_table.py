"""Single source of truth for the rex board's power nets: which nets are power, what current each is sized for,
and the IPC-2221 widths that follow.  Everything else (Power netclass patterns in rex.kicad_pro, the generated
block of rex.kicad_dru, kopt.toml [power], docs/economy.md, tests) is derived from or checked against this file.

  python3 power_table.py            print the table (markdown)
  python3 power_table.py dru        print the .kicad_dru block
  python3 power_table.py kopt       print the kopt.toml [power] block

IPC-2221 (external, from the standard's Fig. 6-4 fit):  I = k * dT**0.44 * A**0.725,  A in mil^2,
k = 0.048 outer layer, 0.024 inner layer.  dT = 10 C.  Copper: outer 1 oz = 0.035 mm, inner 0.5 oz = 0.0152 mm
(JLC's finished inner copper for JLC06161H-3313, https://jlcpcb.com/impedance; the board's stackup block says the same).
"""
import re
import sys

DT = 10.0
T_OUTER_MM, T_INNER_MM = 0.035, 0.0152
MIL = 0.0254
MIN_WIDTH = 0.30            # Power netclass default track width (mm): nothing in power is routed narrower by default
HARD_FLOOR = 0.25           # DRC error below this on any power-class net (necks excepted, see NECK_MAX_MM)
NECK_MAX_MM = 1.0           # a narrow power segment is only a legal neck if it is this short and touches a courtyard
POWER_CLEARANCE = 0.20      # mm, Power netclass clearance (JLC min is 0.09, this is a margin for the voltage + width)
VIA_DIA, VIA_DRILL = 0.60, 0.30   # 'power via'
VIA_AMPS = 1.0              # A per 0.30 mm via (assumption, see via_amps_note)

via_amps_note = ("0.30 mm drill, JLC average plating 18 um: barrel area = pi*(0.30+0.018)*0.018 = 0.018 mm^2 = 27.9 mil^2; "
                 "IPC-2221 external at 10 C gives 0.048*10^0.44*27.9^0.725 = 1.48 A; derated to 1.0 A per via "
                 "(plating tolerance, a hole is a thermal bottleneck, no thermal-test data in this repo)")


def width_mm(amps, outer):
    k = 0.048 if outer else 0.024
    t_mil = (T_OUTER_MM if outer else T_INNER_MM) / MIL
    area = (amps / (k * DT ** 0.44)) ** (1 / 0.725)       # mil^2
    return area / t_mil * MIL


def ceil01(x):
    return -(-round(x * 100, 6) // 1) / 100


# name, nets (regex on KiCad net name, full match), design current A, basis, typical load (A) / status
# 'basis' marks every figure that is an ASSUMPTION rather than a datasheet rating.
RAILS = [
    ('VIN', r'\+VIN', 5.0, 'USB-PD 5 A max contract (J4 + U14 CH224A); converters worst case 3.8 A', '<=3.8'),
    ('3V3', r'\+3V3|/PWR 3V3, 1V375/PHASE1_3V3', 3.0, 'TPS5430 3 A rating (SLVS632L); ASSUMED load ~1.5 A', '1.5 (assumed)'),
    ('1V375', r'\+1V375|/PWR 3V3, 1V375/PHASE2_1V375', 3.0, 'TPS5430 3 A rating; feeds the i.MX6 internal LDOs (ARM/SOC/PU) ~2-3 A at full load (assumed)', '2-3 (assumed)'),
    ('2V5', r'\+2V5|/PWR 2V5, 1V5-SchDoc/PHASE1_2V5', 3.0, 'TPS5430 3 A rating; ASSUMED load ~0.5 A', '0.5 (assumed)'),
    ('1V5_DDR', r'\+1V5_DDR|/PWR 2V5, 1V5-SchDoc/PHASE2_1V5', 3.0, 'TPS5430 3 A rating; 2 x x16 DDR3-1066 at ~0.6-1.2 A each (assumed, Micron/Hynix IDD datasheets)', '1.2-2.4 (assumed)'),
    ('1V375_VDDSOC_IN', r'/CPU-POWER/\+1V375_VDDSOC_IN', 2.5, 'FB2 220R 2.5 A series element; VDDSOC input ~2 A (assumed)', '2 (assumed)'),
    ('1V2_VDD_ARM_CAP', r'/CPU-POWER/\+1V2_VDD_ARM_CAP', 2.5, 'ARM core 1.1-1.4 V, ~2-3 A at 1 GHz quad (assumed from the i.MX6 datasheet / NXP HW guide)', '2-3 (assumed)'),
    ('1V1_VDDSOC_CAP', r'\+1V1_VDDSOC_CAP', 2.0, 'SoC core ~1-2 A (assumed)', '1-2 (assumed)'),
    ('VDDPU', r'/CPU-POWER/\+VDDPU', 1.0, 'GPU/VPU core ~1 A (assumed)', '1 (assumed)'),
    ('5V_USB', r'\+5V_USB_VBUS|/IO/BUCK5_SW', 2.0, 'U16 TPS54202 2 A (SLVSDE3)', '<=2'),
    ('USB_HOST_VBUS', r'/IO/USB_HOST_VBUS', 1.0, 'U17 AP2171W 1 A', '<=1'),
    ('1V1_ETH', r'\+1V1_ETH|/ETHERNET_PHY/SWR_LX|\+3V3_ETH_AVDDH', 0.5, 'RTL8363NB DS table 36: 234 mA + 128 mA, ~2x', '0.36'),
    ('2V5_ETH_IO', r'\+2V5_ETH_IO', 0.3, 'U22 XC6206 300 mA', '0.03'),
    ('3V0_ALWAYS', r'\+3V0_ALWAYS|/PWR 3V3, 1V375/SW_3V0_SNVS', 0.5, 'U12 TPS62175 500 mA', '<=0.5'),
    ('DDR_VREF', r'\+DDR_VREF', 0.05, 'VREF is load-limited (mA); wide only for the 0.30 mm class minimum', '0.002'),
    ('IMX6_SUPPLY_GROUPS',
     r'/CPU-POWER/\+(1V1_NVCC_PLL_OUT|2V5_VDDHIGH_VPH|NVCC_\w+|VDD_SNVS_CAP)|/CPU - USB, ETHERNET/\+VDDUSB|/CPU-HDMI, LVDS/\+LVDS_2V5'
     r'|/CPU-PCIE, SATA/\+(PCIE_VP|PCIE_VPH|PCIE_VPTX|SATA_VP|SATA_VPH)|/CPU-POWER/VDDHIGH_BULK|\+1V1_NVCC_PLL_OUT',
     0.3, 'single U1 supply groups behind a 0R/ferrite, 3-6 balls each (assumed <=0.3 A)', '<0.3 (assumed)'),
    ('GND', r'GND', 0.0, 'return path: solid planes L2/L5, GND tracks are pad stubs (own netclass GND, no per-rail width)', 'planes'),
]


def table():
    rows = []
    for name, rx, amps, basis, typ in RAILS:
        wo, wi = (width_mm(amps, True), width_mm(amps, False)) if amps else (0.0, 0.0)
        rows.append(dict(name=name, rx=rx, amps=amps, basis=basis, typ=typ,
                         w_outer=max(ceil01(wo), MIN_WIDTH), w_outer_ipc=wo, w_inner_ipc=wi,
                         vias=max(2, -(-int(round(amps / VIA_AMPS * 100)) // 100)) if amps else 0))
    return rows


def power_regex():
    return '^(' + '|'.join(f'({r[1]})' for r in RAILS) + ')$'


def is_power(net):
    return bool(re.match(power_regex(), net))


def rail_of(net):
    for name, rx, *_ in RAILS:
        if re.fullmatch(rx, net):
            return name
    return None


def markdown():
    out = ['| rail | nets | design I (A) | basis | IPC-2221 min width F/B 1 oz (mm) | inner 0.5 oz (mm) | rule width F/B (mm) | vias @1 A each |',
           '|---|---|---|---|---|---|---|---|']
    for r in table():
        out.append(f"| {r['name']} | `{r['rx']}` | {r['amps']} | {r['basis']} | {r['w_outer_ipc']:.2f} | {r['w_inner_ipc']:.2f} | "
                   f"{r['w_outer']:.2f} | {r['vias']} |")
    return '\n'.join(out)


# the component that feeds each rail (kopt's min-cut starts there); rails with no discrete source (the i.MX6's internal
# LDO outputs, 0R-branch supply groups) are width-ruled by the DRU but have no kopt [power.rails] entry
SOURCE = {'+VIN': ['D4'], '+3V3': ['L1'], '+1V375': ['L2'], '+2V5': ['L4'], '+1V5_DDR': ['L5'], '+3V0_ALWAYS': ['L3'],
          '+5V_USB_VBUS': ['L6'], '+1V1_ETH': ['L7'], '+2V5_ETH_IO': ['U22'], '/IO/USB_HOST_VBUS': ['U17'],
          '/CPU-POWER/+1V375_VDDSOC_IN': ['FB2'], '+1V1_VDDSOC_CAP': ['FB1']}


def kopt_block(nets):
    """[power.rails.*] for kopt.toml: one entry per power net (GND excluded), current = the rail's design current"""
    out = []
    used = set()
    for n in sorted(nets):
        r = rail_of(n)
        if not r or r == 'GND' or n not in SOURCE:
            continue
        amps = next(x['amps'] for x in table() if x['name'] == r)
        key = re.sub(r'[^a-z0-9]+', '_', n.lower()).strip('_')
        key = key[-40:] if key in used else key
        used.add(key)
        out.append(f"[power.rails.{key}]\nnet = {n!r}\nsource = {SOURCE[n]!r}\ncurrent = {amps}   # {r}: {next(x['basis'] for x in table() if x['name'] == r)}\n")
    return '\n'.join(out).replace("'", '"')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'md'
    if cmd == 'md':
        print(markdown())
    elif cmd == 'kopt':
        import glob, os
        from netclasses import net_names_from_schematic
        cli = os.environ.get('KICAD_CLI') or sorted(glob.glob('/nix/store/*-kicad-small-10.*/bin/kicad-cli'))[-1]
        print(kopt_block(net_names_from_schematic(cli)))
    elif cmd == 'regex':
        print(power_regex())

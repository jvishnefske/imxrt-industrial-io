"""Place the second DDR3 SDRAM (U3, H5TC4G63AFR, bottom-side hand-soldered BGA) and its 16 top-side
passives (C321..C334, R290, R291) on rex.kicad_pcb, sync U1's D16..D31/DQS2-3/DQM2-3 nets from the
schematic, add the In3 +1V5_DDR zone under U3, and fan out U3's balls with 0.30/0.40 tented dog-bone vias
(no via-in-pad).  Idempotent.

  tools/kpy_geo.sh tools/economy/place_u3.py [BOARD]

Placement:
  U3 on B.Cu at (120.5, 103.0) rot=180 deg:
    - courtyard x=[114.05, 126.95], y=[92.20, 113.80]
    - 2.50 mm rework clearance from U1 courtyard, 5.15 mm from U2 courtyard
    - 14.20 mm clear of reserved south strip (y > 128, x 60..126)
    - 0 inductors under it (L4 starts at y=117.5); 0 B.Cu tracks under it
    - Data (A..H) on north half y=[97.0, 102.6], A/C (J..T) on south half y=[103.4, 109.0] facing U2
  C321..C334, R290, R291 on F.Cu directly over U3 inside the open area x=[115.2, 126.2], y=[94.2, 109.8].
"""
import collections
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pcbnew
import shapely
from shapely.geometry import Point

from common import ROOT, SOUTH_STRIP, VIA_DIA_BGA, VIA_DRILL, board_path
from drc import cli as kicad_cli
from geom import MM, mm
from power_zones import add_zone
from viajobs import make_job, solve

U3_POS = (120.5, 103.0)
U3_ROT = 180.0

# Top-side passives directly over U3 (F.Cu), all well inside x=[115.0, 126.2], y=[94.2, 110.3]
# and placed in U3's north apron (y=95.2), centre gap (x=120.5), west apron (x=115.8), and east apron (x=125.4)
# so NO U3 dog-bone via column (x=116.9..119.3 or 121.7..124.1) can pass through any passive pad.
# (ref, donor, x, y, rot_deg)
PASSIVES = [
    # 2x 22u/25V 0805 bulk caps (+1V5_DDR / GND) at north end of U3 shadow
    ('C333', 'C12', 117.6, 95.2, 0.0),
    ('C334', 'C12', 123.4, 95.2, 0.0),
    # 6x 220n 0402 +1V5_DDR caps in U3's empty centre gap (cols 4..6, x=120.5)
    ('C323', 'C3', 120.5, 97.6, 90.0),
    ('C324', 'C3', 120.5, 100.0, 90.0),
    ('C325', 'C3', 120.5, 102.4, 90.0),
    ('C326', 'C3', 120.5, 104.8, 90.0),
    ('C327', 'C3', 120.5, 107.2, 90.0),
    ('C328', 'C3', 120.5, 109.3, 90.0),
    # West apron (x=115.8): 2x 220n +1V5_DDR, 2x 120R ZQ series near U3.L8, 1x 220n VREFCA near U3.M8
    ('C329', 'C3', 115.8, 100.0, 90.0),
    ('C330', 'C3', 115.8, 102.4, 90.0),
    ('R290', 'R4', 115.8, 104.8, 90.0),
    ('R291', 'R4', 115.8, 107.0, 90.0),
    ('C321', 'C3', 115.8, 109.1, 90.0),
    # East apron (x=125.4, clear of GND via at 125.0,100.3 and +2V5 via at 124.5,108.1): 2x 220n +1V5_DDR, 1x 220n VREFDQ
    ('C331', 'C3', 125.4, 98.0, 90.0),
    ('C322', 'C3', 125.4, 102.6, 90.0),
    ('C332', 'C3', 125.4, 105.4, 90.0),
]

NEW_REFS = {'U3'} | {r for r, *_ in PASSIVES}


def export_netlist():
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, 'net.xml')
        subprocess.run([kicad_cli(), 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', out,
                        os.path.join(ROOT, 'rex.kicad_sch')], check=True, capture_output=True)
        root = ET.parse(out).getroot()
        pin_nets = collections.defaultdict(dict)     # ref -> {pin: net_name}
        all_nets = set()
        for net in root.find('nets'):
            name = net.get('name')
            if name.startswith('unconnected-'):
                continue
            all_nets.add(name)
            for node in net.findall('node'):
                pin_nets[node.get('ref')][node.get('pin')] = name
        return pin_nets, all_nets


def ensure_net(b, name):
    if not name:
        return b.FindNet(0)
    ni = b.FindNet(name)
    if ni is None:
        ni = pcbnew.NETINFO_ITEM(b, name)
        b.Add(ni)
    return ni


def update_pro_dram1_zq(pro_path):
    d = json.load(open(pro_path))
    pats = d['net_settings']['netclass_patterns']
    want = {'netclass': 'DRAM_OTHERS', 'pattern': '/CPU-DDR3, DDR3 MEM/DRAM1_ZQ'}
    if want not in pats:
        pats.append(want)
        json.dump(d, open(pro_path, 'w'), indent=2)
        open(pro_path, 'a').write('\n')


def clone_fp(b, donor_ref, new_ref, x, y, rot):
    donor = b.FindFootprintByReference(donor_ref)
    assert donor is not None, f'missing donor footprint {donor_ref}'
    fp = pcbnew.Cast_to_FOOTPRINT(donor.Duplicate(False))
    fp.SetReference(new_ref)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    fp.SetOrientationDegrees(rot)
    # Duplicate(False) already allocates a fresh UUID; clear stale schematic sheet path
    fp.SetPath(pcbnew.KIID_PATH())
    b.Add(fp)
    return fp


def assign_fp_nets(b, fp, pmap):
    assigned = 0
    for p in fp.Pads():
        num = p.GetNumber()
        net = pmap.get(num, '')
        p.SetNet(ensure_net(b, net))
        if net:
            assigned += 1
    return assigned


def main():
    path = board_path(sys.argv[1] if len(sys.argv) > 1 else None)
    pro_path = os.path.join(os.path.dirname(path), 'rex.kicad_pro')
    update_pro_dram1_zq(pro_path)

    pin_nets, all_nets = export_netlist()
    b = pcbnew.LoadBoard(path)

    # 1. Remove any previous U3/passives/zone so this script is idempotent
    for ref in list(NEW_REFS):
        old = b.FindFootprintByReference(ref)
        if old is not None:
            b.RemoveNative(old)
    for z in list(b.Zones()):
        if not z.GetIsRuleArea() and z.GetZoneName() == 'PWR_1V5_DDR_U3':
            b.RemoveNative(z)

    # 2. Ensure all schematic nets exist and sync U1's newly-connected DDR3 balls
    for n in sorted(all_nets):
        ensure_net(b, n)
    u1 = b.FindFootprintByReference('U1')
    u1_updated = 0
    for p in u1.Pads():
        want = pin_nets['U1'].get(p.GetNumber(), '')
        if want and p.GetNetname() != want:
            p.SetNet(ensure_net(b, want))
            u1_updated += 1

    # 3. Place U3 on B.Cu and assign its 96 electrical pads
    u3 = clone_fp(b, 'U2', 'U3', U3_POS[0], U3_POS[1], U3_ROT)
    u3_pads = assign_fp_nets(b, u3, pin_nets['U3'])

    # 4. Place U3's 16 top-side passives on F.Cu (verify none touch south strip)
    sx0, sx1, sy0 = SOUTH_STRIP
    placed_passives = []
    for ref, donor, x, y, rot in PASSIVES:
        assert not (sx0 <= x <= sx1 and y > sy0), f'{ref} inside reserved south strip'
        fp = clone_fp(b, donor, ref, x, y, rot)
        assign_fp_nets(b, fp, pin_nets[ref])
        placed_passives.append(ref)

    # 5. Route short F.Cu link between R290.1 and R291.2 (Net-(R290-Pad1), series 120R+120R=240R ZQ)
    r290 = b.FindFootprintByReference('R290')
    r291 = b.FindFootprintByReference('R291')
    p1 = next(p for p in r290.Pads() if p.GetNumber() == '1')
    p2 = next(p for p in r291.Pads() if p.GetNumber() == '2')
    zq_mid = ensure_net(b, pin_nets['R290']['1'])
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(p1.GetPosition())
    tr.SetEnd(p2.GetPosition())
    tr.SetWidth(MM(0.20))
    tr.SetLayer(pcbnew.F_Cu)
    tr.SetNet(zq_mid)
    b.Add(tr)

    # 6. Add In3 +1V5_DDR power zone under U3, joining PWR_1V5_DDR_L4 at y>=104.1 while leaving
    #    PWR_2V5_In3_N / B3C_2V5_16 on x >= 124.2 intact
    from shapely.geometry import box
    add_zone(b, '+1V5_DDR', box(116.4, 94.5, 124.2, 114.5), 50, 'PWR_1V5_DDR_U3')

    # 7. Remove any pre-existing via that collides with U3's pads (< 0.62 mm from any U3 pad centre,
    #    covering 0.35/2 + 0.45/2 + 0.09 clearance + margin, incl. MECH corner pads)
    u3_pts = [(mm(p.GetX()), mm(p.GetY())) for p in u3.Pads()]
    removed_vias = []
    for t in list(b.GetTracks()):
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        vx, vy = mm(t.GetPosition().x), mm(t.GetPosition().y)
        if any((vx - px) ** 2 + (vy - py) ** 2 < 0.62 ** 2 for px, py in u3_pts):
            removed_vias.append((round(vx, 2), round(vy, 2), t.GetNetname()))
            b.RemoveNative(t)

    pcbnew.SaveBoard(path, b, True)

    # 8. Fan out U3 balls with 0.30/0.40 tented dog-bone vias (no via-in-pad):
    #    - all +1V5_DDR and GND balls
    #    - VREFCA (M8), VREFDQ (H1), ZQ (L8)
    #    - inner-column signal balls (cols 2, 3, 7, 8; outer cols 1 and 9 escape on B.Cu)
    #    - plus U1's newly-connected inner-row D16..D31 / DQS2-3 / DQM2-3 balls (not AE/AD/AC)
    #    Filter every candidate so no via centre ever lands inside an opposite-side SMD pad.
    from geom import smd_pads
    b = pcbnew.LoadBoard(path)
    all_smd = [poly for _, _, _, poly in smd_pads(b)]
    smd_tree = shapely.STRtree(all_smd)

    def clear_of_smd(pt):
        p_ = Point(pt[0], pt[1])
        return not any(all_smd[i].contains(p_) for i in smd_tree.query(p_))

    u3 = b.FindFootprintByReference('U3')
    jobs = []
    for p in u3.Pads():
        num = p.GetNumber()
        net = p.GetNetname()
        if not net or num.startswith('M'):
            continue
        col = int(''.join(c for c in num if c.isdigit()))
        is_pwr = net in ('+1V5_DDR', 'GND', '+DDR_VREF') or 'ZQ' in net
        is_inner_sig = col in (2, 3, 7, 8)
        if not (is_pwr or is_inner_sig):
            continue
        w = 0.20 if is_pwr else 0.10
        j = make_job(b, u3, p, net, w, VIA_DIA_BGA, drill=VIA_DRILL)
        j['ref'] = 'U3'
        j['cand'] = [pt for pt in j['cand'] if clear_of_smd(pt)]
        # For cols 3 and 7 (facing the 3.2 mm centre gap cols 4..6), prefer centre-gap pockets first!
        if col in (3, 7):
            j['cand'].sort(key=lambda pt: abs(pt[0] - U3_POS[0]))
        jobs.append(j)

    # Also give every new F.Cu passive pad on +1V5_DDR or GND its own 0.30/0.45 plane via (never in an SMD pad!)
    for ref, *_ in PASSIVES:
        fp = b.FindFootprintByReference(ref)
        for p in fp.Pads():
            net = p.GetNetname()
            if net not in ('+1V5_DDR', 'GND'):
                continue
            j = make_job(b, fp, p, net, 0.25 if net == '+1V5_DDR' else 0.20, 0.45, drill=VIA_DRILL)
            j['ref'] = ref
            j['cand'] = [pt for pt in j['cand'] if clear_of_smd(pt)]
            jobs.append(j)

    u1 = b.FindFootprintByReference('U1')
    u1_new_nets = {n for n in pin_nets['U1'].values()
                   if any(k in n for k in ('DRAM_D16', 'DRAM_D17', 'DRAM_D18', 'DRAM_D19',
                                           'DRAM_D20', 'DRAM_D21', 'DRAM_D22', 'DRAM_D23',
                                           'DRAM_D24', 'DRAM_D25', 'DRAM_D26', 'DRAM_D27',
                                           'DRAM_D28', 'DRAM_D29', 'DRAM_D30', 'DRAM_D31',
                                           'DRAM_DQS2', 'DRAM_DQS3', 'DRAM_DQM2', 'DRAM_DQM3'))}
    for p in u1.Pads():
        net = p.GetNetname()
        if net not in u1_new_nets:
            continue
        row = ''.join(c for c in p.GetNumber() if c.isalpha())
        if row in ('AE', 'AD', 'AC'):
            continue     # outer 3 rows escape on B.Cu
        j = make_job(b, u1, p, net, 0.10, VIA_DIA_BGA, drill=VIA_DRILL)
        j['ref'] = 'U1'
        j['cand'] = [pt for pt in j['cand'] if clear_of_smd(pt)]
        jobs.append(j)

    solve(b, jobs, path, rounds=8)
    pcbnew.SaveBoard(path, b, True)

    u3_jobs = [j for j in jobs if j['ref'] == 'U3']
    u1_jobs = [j for j in jobs if j['ref'] == 'U1']
    p_jobs = [j for j in jobs if j['ref'] not in ('U1', 'U3')]
    print(json.dumps(dict(
        u1_pads_synced=u1_updated,
        u3_pads_assigned=u3_pads,
        passives_placed=len(placed_passives),
        removed_conflicting_vias=removed_vias,
        u3_fanout_placed=sum(1 for j in u3_jobs if j['done']),
        u3_fanout_total=len(u3_jobs),
        u3_fanout_failed=[f"{j['pad'].GetNumber()}:{j['net']}" for j in u3_jobs if not j['done']],
        u1_new_fanout_placed=sum(1 for j in u1_jobs if j['done']),
        u1_new_fanout_total=len(u1_jobs),
        passive_planevias_placed=sum(1 for j in p_jobs if j['done']),
        passive_planevias_total=len(p_jobs),
        passive_planevias_failed=[f"{j['ref']}.{j['pad'].GetNumber()}:{j['net']}" for j in p_jobs if not j['done']],
    ), indent=1))


if __name__ == '__main__':
    main()

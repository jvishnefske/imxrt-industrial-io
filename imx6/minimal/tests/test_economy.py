"""JLCPCB economy rework invariants for imx6/minimal/ (docs/economy.md).

Verifies every measurable requirement from the rework brief and addendum:
  1. Smallest drill >= 0.30 mm (all vias, PTH pads, NPTH pads).
  2. All vias are plain through vias, explicitly tented front and back, with capping/plugging/filling off
     and zero via-in-pad.
  3. 6-layer JLC06161H-3313 stackup: L2/L5 unbroken GND planes (no tracks), L3 signal, L4 dedicated
     power areas (no signal tracks).
  4. Power netclass (>= 0.30 mm track, >= 0.20 mm clearance, 0.30/0.60 via), complete power-net
     assignment (no power net in Default), and .kicad_dru in sync with gen_dru.py.
  5. Single-sided JLC Economic PCBA: bottom side holds only the three hand-soldered BGAs (U1, U2, U3).
  6. Second DDR3 chip U3 placed on B.Cu with >= 2.0 mm rework clearance from U1/U2, 16 passives on F.Cu,
     all clear of the reserved south-edge strip (y > 128, x 60..126).
  7. KiCad DRC with refilled zones passes with 0 errors.
"""
import fnmatch
import importlib
import json
import re
import sys
from pathlib import Path

import pcbnew
import pytest
from shapely.geometry import box

MINIMAL = Path(__file__).resolve().parent.parent
ECON = MINIMAL / 'tools' / 'economy'
FAB = MINIMAL / 'fab'
for p in (str(ECON), str(FAB)):
    if p not in sys.path:
        sys.path.insert(0, p)

common = importlib.import_module('common')
econ_drc = importlib.import_module('drc')
gen_dru = importlib.import_module('gen_dru')
geom = importlib.import_module('geom')
make_bom = importlib.import_module('make_bom')
make_cpl = importlib.import_module('make_cpl')
netclasses = importlib.import_module('netclasses')
power_table = importlib.import_module('power_table')
PASSIVES = importlib.import_module('place_u3').PASSIVES


@pytest.fixture(scope='module')
def kpcb():
    return pcbnew.LoadBoard(str(MINIMAL / 'rex.kicad_pcb'))


@pytest.fixture(scope='module')
def pcb_text():
    return (MINIMAL / 'rex.kicad_pcb').read_text()


@pytest.fixture(scope='module')
def pro():
    return json.loads((MINIMAL / 'rex.kicad_pro').read_text())


def test_min_drill_030mm(kpcb, pro):
    """Every via drill and every pad drill (PTH and NPTH) is >= 0.30 mm."""
    vias = [t for t in kpcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    assert vias, 'no vias on board'
    bad_vias = [(round(v.GetDrill() / 1e6, 4), round(v.GetWidth(pcbnew.F_Cu) / 1e6, 4))
                for v in vias if v.GetDrill() < pcbnew.FromMM(common.MIN_DRILL) - 10]
    assert not bad_vias, f'{len(bad_vias)} vias below {common.MIN_DRILL} mm drill: {bad_vias[:10]}'

    bad_pads = []
    for f in kpcb.GetFootprints():
        for p in f.Pads():
            d = p.GetDrillSize()
            md = min(d.x, d.y)
            if md > 0 and md < pcbnew.FromMM(common.MIN_DRILL) - 10:
                bad_pads.append((f.GetReference(), p.GetNumber(), round(md / 1e6, 4)))
    assert not bad_pads, f'{len(bad_pads)} pads below {common.MIN_DRILL} mm drill: {bad_pads[:10]}'

    rules = pro['board']['design_settings']['rules']
    assert rules['min_through_hole_diameter'] >= common.MIN_DRILL
    assert rules['min_via_diameter'] >= common.VIA_DIA_BGA
    assert rules['min_hole_to_hole'] >= 0.20
    assert rules['min_hole_clearance'] >= 0.20


def test_vias_plain_through_tented_and_no_vip(kpcb, pcb_text):
    """All vias are plain through, explicitly tented front+back, capping/plugging/filling off, 0 VIP."""
    setup = re.search(r'\t\(setup\n(.*?)\n\t\)', pcb_text, re.S)
    assert setup, 'missing setup block'
    st = setup.group(1)
    assert '(capping no)' in st
    assert '(filling no)' in st
    assert re.search(r'\(plugging\s+\(front no\)\s+\(back no\)\s*\)', st)
    assert re.search(r'\(tenting\s+\(front yes\)\s+\(back yes\)\s*\)', st)

    vias = [t for t in kpcb.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
    non_through = [v for v in vias if v.GetViaType() != pcbnew.VIATYPE_THROUGH]
    assert not non_through, f'{len(non_through)} non-through vias'

    untented = [v for v in vias
                if v.GetFrontTentingMode() != pcbnew.TENTING_MODE_TENTED
                or v.GetBackTentingMode() != pcbnew.TENTING_MODE_TENTED]
    assert not untented, f'{len(untented)} vias not explicitly tented on both sides'

    small_ring = [(round(v.GetDrill() / 1e6, 3), round(v.GetWidth(pcbnew.F_Cu) / 1e6, 3))
                  for v in vias if v.GetWidth(pcbnew.F_Cu) - v.GetDrill() < pcbnew.FromMM(0.10) - 10]
    assert not small_ring, f'{len(small_ring)} vias with pad-drill < 0.10 mm: {small_ring[:10]}'

    vip = geom.vias_in_pads(kpcb)
    assert not vip, f'{len(vip)} via-in-pad sites remaining: {[(r, p.GetNumber()) for _, r, p in vip[:10]]}'


def test_stackup_jlc06161h_3313_and_layer_roles(kpcb, pcb_text):
    """6-layer JLC06161H-3313: L2/L5 unbroken GND planes, L3 signal, L4 power areas only."""
    ids = {'F.Cu': pcbnew.F_Cu, 'In1.Cu': pcbnew.In1_Cu, 'In2.Cu': pcbnew.In2_Cu,
           'In3.Cu': pcbnew.In3_Cu, 'In4.Cu': pcbnew.In4_Cu, 'B.Cu': pcbnew.B_Cu}
    for kname, (bname, _role) in common.LAYERS.items():
        lid = ids[kname]
        assert kpcb.GetLayerName(lid) == bname, (kname, kpcb.GetLayerName(lid), bname)
    for kname in ('In1.Cu', 'In3.Cu', 'In4.Cu'):
        assert kpcb.GetLayerType(ids[kname]) == pcbnew.LT_POWER, kname
    assert kpcb.GetLayerType(ids['In2.Cu']) == pcbnew.LT_SIGNAL

    for inner in ('In1.Cu', 'In2.Cu', 'In3.Cu', 'In4.Cu'):
        m = re.search(r'\(layer "%s"\s+\(type "copper"\)\s+\(thickness ([0-9.]+)\)' % re.escape(inner), pcb_text)
        assert m and float(m.group(1)) == pytest.approx(0.0152, abs=1e-4), (inner, m.group(1) if m else None)

    gnd_plane_tracks = [t for t in kpcb.GetTracks()
                        if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In4_Cu)]
    assert not gnd_plane_tracks, f'{len(gnd_plane_tracks)} tracks on GND planes In1/In4'

    in3_sig_tracks = [t for t in kpcb.GetTracks()
                      if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == pcbnew.In3_Cu
                      and not (power_table.is_power(t.GetNetname()) and t.GetNetname() != 'GND')]
    assert not in3_sig_tracks, f'{len(in3_sig_tracks)} signal tracks on L4 power layer In3'

    in1_gnd = [z for z in kpcb.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(pcbnew.In1_Cu) and z.GetNetname() == 'GND']
    in4_gnd = [z for z in kpcb.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(pcbnew.In4_Cu) and z.GetNetname() == 'GND']
    in3_nets = {z.GetNetname() for z in kpcb.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(pcbnew.In3_Cu)}
    assert in1_gnd and in4_gnd, 'missing GND plane zones on In1 or In4'
    assert {'+3V3', '+1V5_DDR', '+1V375', '+2V5', '+VIN'} <= in3_nets, in3_nets


def test_power_netclass_and_dru_complete(pro):
    """Power netclass meets floors, every power net is assigned (none in Default), DRU matches generator."""
    classes = {c['name']: c for c in pro['net_settings']['classes']}
    pwr = classes['Power']
    assert pwr['track_width'] >= power_table.MIN_WIDTH
    assert pwr['clearance'] >= power_table.POWER_CLEARANCE
    assert pwr['via_drill'] >= common.MIN_DRILL
    assert pwr['via_diameter'] >= common.POWER_VIA_DIA

    nets = netclasses.net_names_from_schematic(econ_drc.cli())
    pats = pro['net_settings']['netclass_patterns']
    pwr_pats = [p['pattern'] for p in pats if p['netclass'] == 'Power']
    gnd_pats = [p['pattern'] for p in pats if p['netclass'] == 'GND']
    unassigned = [n for n in nets if power_table.is_power(n) and n != 'GND'
                  and not any(fnmatch.fnmatch(n, pat) for pat in pwr_pats)]
    assert not unassigned, f'power nets left out of Power class: {unassigned}'
    assert any(fnmatch.fnmatch('GND', pat) for pat in gnd_pats), 'GND not assigned to GND netclass'

    want_dru = gen_dru.build(nets, vias=True)
    got_dru = (MINIMAL / 'rex.kicad_dru').read_text()
    assert got_dru == want_dru, 'rex.kicad_dru drifted from tools/economy/gen_dru.py'


def test_bottom_side_only_hand_bgas(kpcb):
    """JLC Economic PCBA single-sided top load: only hand-soldered BGAs U1, U2, U3 may be on B.Cu."""
    allowed = set(common.BOTTOM_ALLOWED)
    assert allowed == {'U1', 'U2', 'U3'}
    assert make_bom.HAND == allowed
    assert allowed <= make_cpl.SKIP_REFS

    bottom = {f.GetReference() for f in kpcb.GetFootprints() if f.IsFlipped()}
    assert bottom == allowed, f'unexpected bottom footprints: {sorted(bottom)}'

    bad = []
    for f in kpcb.GetFootprints():
        ref = f.GetReference()
        if ref in allowed:
            continue
        for p in f.Pads():
            if p.IsOnLayer(pcbnew.B_Paste):
                bad.append(f'B.Paste {ref}.{p.GetNumber()}')
            if p.IsOnLayer(pcbnew.B_Mask) and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                bad.append(f'B.Mask SMD {ref}.{p.GetNumber()}')
        for g in f.GraphicalItems():
            if g.GetLayer() in (pcbnew.B_Paste, pcbnew.B_Mask, pcbnew.B_SilkS):
                bad.append(f'bottom graphic {ref}')
    assert not bad, bad[:20]


def test_u3_second_ddr3_placed_and_south_strip_clear(kpcb):
    """U3 placed on B.Cu with rework clearance, 16 passives on F.Cu, none in reserved south strip."""
    u1 = kpcb.FindFootprintByReference('U1')
    u2 = kpcb.FindFootprintByReference('U2')
    u3 = kpcb.FindFootprintByReference('U3')
    assert u3 is not None and u3.IsFlipped(), 'U3 missing or not on B.Cu'

    def crt_box(fp, layer):
        c = fp.GetCourtyard(layer).BBox()
        return box(c.GetX() / 1e6, c.GetY() / 1e6, c.GetRight() / 1e6, c.GetBottom() / 1e6)

    b1, b2, b3 = crt_box(u1, pcbnew.B_Cu), crt_box(u2, pcbnew.B_Cu), crt_box(u3, pcbnew.B_Cu)
    assert b3.distance(b1) >= 2.0, f'U3 too close to U1 for rework: {b3.distance(b1):.2f} mm'
    assert b3.distance(b2) >= 2.0, f'U3 too close to U2 for rework: {b3.distance(b2):.2f} mm'

    u3_nets = {p.GetNetname() for p in u3.Pads() if p.GetNetname()}
    for bit in range(16, 32):
        assert f'/CPU-DDR3, DDR3 MEM/DRAM_D{bit}' in u3_nets, f'missing DRAM_D{bit} on U3'
    assert '/CPU-DDR3, DDR3 MEM/DRAM1_ZQ' in u3_nets
    assert '+1V5_DDR' in u3_nets and '+DDR_VREF' in u3_nets and 'GND' in u3_nets

    sx0, sx1, sy0 = common.SOUTH_STRIP
    south = box(sx0, sy0, sx1, 200.0)
    assert not b3.intersects(south), 'U3 intersects reserved south strip'

    for ref, *_ in PASSIVES:
        fp = kpcb.FindFootprintByReference(ref)
        assert fp is not None and not fp.IsFlipped(), f'{ref} missing or on bottom'
        cb = crt_box(fp, pcbnew.F_Cu)
        assert not cb.intersects(south), f'{ref} intersects reserved south strip'

    u3_zones = [z for z in kpcb.Zones() if not z.GetIsRuleArea() and z.GetZoneName() == 'PWR_1V5_DDR_U3']
    assert len(u3_zones) == 1
    zbb = u3_zones[0].GetBoundingBox()
    zb = box(zbb.GetX() / 1e6, zbb.GetY() / 1e6, zbb.GetRight() / 1e6, zbb.GetBottom() / 1e6)
    assert not zb.intersects(south), 'PWR_1V5_DDR_U3 intersects reserved south strip'


def test_drc_zero_errors():
    """KiCad DRC with zones refilled reports 0 errors."""
    s = econ_drc.summarise(econ_drc.run(str(MINIMAL / 'rex.kicad_pcb'), refill=True))
    assert s['errors'] == 0, s

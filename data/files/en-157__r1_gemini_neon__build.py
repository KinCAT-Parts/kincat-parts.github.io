#!/usr/bin/env python3
"""
EN 157 Plastic Hinges (Polyamide PA + AISI 303 stainless steel pin) - FreeCAD 1.1 library entry generator.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verify table, math, and geometry invariants
  freecadcmd build.py                   # Build model.FCStd, export variants/*.step, variants/index.json, dimension_map.json
  EN_MODE=build freecadcmd build.py     # Build model.FCStd only
  EN_MODE=export freecadcmd build.py    # Export from existing model.FCStd only

Coordinate system (main flat-open 0-deg pose):
  Z = 0          Flat continuous mounting back face (flush against door and frame)
  +Z             Barrel-protruding (exposed front) side; counterbores open on Z = h2 to depth t
  Y              Hinge pin axis direction (length l2, centered at Y = 0)
  X              Width across both leaves (l1, centered at X = 0)
                 HingeLeaf1 (right, grounded): X in [x_wing_in, +l1/2], knuckles 2 and 4 from +Y
                 HingeLeaf2 (left, moving):    X in [-l1/2, -x_wing_in], knuckles 1 and 3 from +Y
  Pivot axis     Line (X = 0, Z = z_pin = h3 / 2) parallel to +Y
  Revolute range Size-dependent from flat-open (0 deg):
                   l1 = 70 (70-50):  -95 deg (toward flat face) to +180 deg (toward barrel, folded height h3 = 21); 275 deg total
                   l1 = 80 (80-102): -20 deg (toward flat face) to +180 deg (toward barrel, folded height h3 = 26); 200 deg total
"""

import os
import sys
import re
import json
import math
import argparse

try:
    import FreeCAD as App
    import Part
    import Sketcher
    import Import
    HAS_FREECAD = True
    V = App.Vector
except ImportError:
    App = None
    Part = None
    Sketcher = None
    Import = None
    HAS_FREECAD = False
    V = None

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()

# ---------------- catalog table (family.json / manufacturer.pdf Metric table, mm) ----------------
FAMILY = 'EN 157'
SIZES = ['70-50', '80-102']
BORES = ['6.5', '8.5']
DEFAULT_SIZE = '70-50'
DEFAULT_BORE = '6.5'

COLS = [
    'sku_key', 'size_code', 'bore_code',
    'l1', 'l2', 'd1', 'd2', 'h1', 'h2', 'h3', 'l3', 'm1', 'm2', 't',
    'swivel_flat_deg', 'swivel_barrel_deg', 'D_cb', 'screw_din7984',
]
TABLE = [
    {
        'sku_key': '70-50-6.5',
        'size_code': '70-50',
        'bore_code': '6.5',
        'l1': 70.0,
        'l2': 50.0,
        'd1': 6.5,
        'd2': 6.0,
        'h1': 19.5,
        'h2': 10.0,
        'h3': 21.0,
        'l3': 24.0,
        'm1': 45.5,
        'm2': 30.0,
        't': 6.5,
        'swivel_flat_deg': 95.0,
        'swivel_barrel_deg': 180.0,
        'D_cb': 11.0,  # clearance for DIN 7984 M6 low-head socket cap screw (head dia 10 mm)
        'screw_din7984': 'M 6',
    },
    {
        'sku_key': '70-50-8.5',
        'size_code': '70-50',
        'bore_code': '8.5',
        'l1': 70.0,
        'l2': 50.0,
        'd1': 8.5,
        'd2': 6.0,
        'h1': 19.5,
        'h2': 10.0,
        'h3': 21.0,
        'l3': 24.0,
        'm1': 45.5,
        'm2': 30.0,
        't': 4.5,
        'swivel_flat_deg': 95.0,
        'swivel_barrel_deg': 180.0,
        'D_cb': 14.0,  # clearance for DIN 7984 M8 low-head socket cap screw (head dia 13 mm)
        'screw_din7984': 'M 8',
    },
    {
        'sku_key': '80-102-6.5',
        'size_code': '80-102',
        'bore_code': '6.5',
        'l1': 80.0,
        'l2': 102.0,
        'd1': 6.5,
        'd2': 5.0,
        'h1': 20.5,
        'h2': 13.0,
        'h3': 26.0,
        'l3': 35.5,
        'm1': 49.5,
        'm2': 72.5,
        't': 6.5,
        'swivel_flat_deg': 20.0,
        'swivel_barrel_deg': 180.0,
        'D_cb': 11.0,
        'screw_din7984': 'M 6',
    },
    {
        'sku_key': '80-102-8.5',
        'size_code': '80-102',
        'bore_code': '8.5',
        'l1': 80.0,
        'l2': 102.0,
        'd1': 8.5,
        'd2': 5.0,
        'h1': 20.5,
        'h2': 13.0,
        'h3': 26.0,
        'l3': 35.5,
        'm1': 49.5,
        'm2': 72.5,
        't': 8.0,
        'swivel_flat_deg': 20.0,
        'swivel_barrel_deg': 180.0,
        'D_cb': 14.0,
        'screw_din7984': 'M 8',
    },
]

# Spreadsheet alias for each catalog symbol (l1, d1, h1, m1, t ... collide with cell addresses in FreeCAD)
SYM_ALIAS = {
    'l1': 'l_1',
    'l2': 'l_2',
    'd1': 'd_1',
    'd2': 'd_2',
    'h1': 'h_1',
    'h2': 'h_2',
    'h3': 'h_3',
    'l3': 'l_3',
    'm1': 'm_1',
    'm2': 'm_2',
    't': 't_cb',
    'swivel_flat_deg': 'swivel_flat_deg',
    'swivel_barrel_deg': 'swivel_barrel_deg',
    'D_cb': 'D_cb',
}
TCOL = {
    'sku_key': 'A',
    'size_code': 'B',
    'bore_code': 'C',
    'l1': 'D',
    'l2': 'E',
    'd1': 'F',
    'd2': 'G',
    'h1': 'H',
    'h2': 'I',
    'h3': 'J',
    'l3': 'K',
    'm1': 'L',
    'm2': 'M',
    't': 'N',
    'swivel_flat_deg': 'O',
    'swivel_barrel_deg': 'P',
    'D_cb': 'Q',
    'screw_din7984': 'R',
}

DIM_ROWS = [
    ('l1 (overall width flat-open 0 deg, -0.5 mm)', 'l_1', 'l1'),
    ('l2 (overall length along pin axis)', 'l_2', 'l2'),
    ('d1 (mounting through-bore diameter)', 'd_1', 'd1'),
    ('d2 (stainless steel hinge pin diameter)', 'd_2', 'd2'),
    ('h1 (overall height flat-open, flat face to barrel crest)', 'h_1', 'h1'),
    ('h2 (leaf thickness, flat face to barrel-side face)', 'h_2', 'h2'),
    ('h3 (overall folded thickness at 180 deg toward barrel side)', 'h_3', 'h3'),
    ('l3 (single leaf body width at flat mounting face)', 'l_3', 'l3'),
    ('m1 (mounting hole spacing across leaves, +/-0.25 mm)', 'm_1', 'm1'),
    ('m2 (mounting hole spacing along pin axis, +/-0.25 mm)', 'm_2', 'm2'),
    ('t (counterbore depth from barrel-side face to shelf)', 't_cb', 't'),
    ('Swivel limit toward flat mounting-face side (deg)', 'swivel_flat_deg', 'swivel_flat_deg'),
    ('Swivel limit toward barrel-protrusion side (deg)', 'swivel_barrel_deg', 'swivel_barrel_deg'),
    ('Counterbore clearance diameter for DIN 7984 screw (assumed)', 'D_cb', 'D_cb'),
]

# ---------------- derived & assumed dimensions (python syntax on sheet aliases) ----------------
DERIVED = [
    ('z_pin', 'h_3 / 2', 'pin centerline height above flat mounting face Z=0 (gives exact folded height h3 at 180 deg)'),
    ('R_barrel', 'h_1 - z_pin', 'knuckle/barrel outer radius so barrel crest sits exactly at Z = h1'),
    ('D_barrel', '2 * R_barrel', 'knuckle/barrel outer diameter'),
    ('z_barrel_bot', 'z_pin - R_barrel', 'lowest Z of cylindrical barrel outer surface (>= 0, clear of mounting face)'),
    ('x_wing_in', 'l_1 / 2 - l_3', 'inner X edge of leaf body at flat mounting face Z=0'),
    ('x_hole', 'm_1 / 2', 'mounting hole X-distance from pin axis'),
    ('y_hole', 'm_2 / 2', 'mounting hole Y-distance from hinge midplane'),
    ('R_pin', 'd_2 / 2', 'hinge pin radius'),
    ('z_cb_shelf', 'h_2 - t_cb', 'counterbore seating shelf Z-height above flat mounting face'),
    ('angle_min', '-swivel_flat_deg', 'revolute joint minimum angle (deg, toward flat mounting-face side)'),
    ('angle_max', 'swivel_barrel_deg', 'revolute joint maximum angle (deg, toward barrel-protrusion side)'),
    ('sweep_deg', 'angle_max - angle_min', 'total documented swiveling range (275 deg for l1=70, 200 deg for l1=80)'),
]

ASSUME = [
    ('gap_ax', '0.4', 'axial clearance gap between alternating knuckles along Y (3 gaps total, estimated)'),
    ('l_knuckle', '(l_2 - 3 * gap_ax) / 4', 'axial length of each of the 4 equal alternating knuckles'),
    ('y_k2_top', 'gap_ax / 2 + l_knuckle', 'upper Y end of knuckle 2 (HingeLeaf1 upper-mid knuckle)'),
    ('y_k3_top', '-gap_ax / 2', 'upper Y end of knuckle 3 (HingeLeaf2 lower-mid knuckle)'),
    ('x_wing_top', 'R_barrel + 2.0', 'inner X edge of leaf top face Z=h2 (clears opposing barrel for both sizes)'),
    ('pin_recess', '1.0', 'axial recess of stainless pin ends inside outer knuckles (estimated from photo)'),
    ('l_pin', 'l_2 - 2 * pin_recess', 'hinge pin overall length'),
    ('pin_bore_clear', '0.1', 'radial running clearance between pin d2 and knuckle bore (estimated)'),
    ('R_pin_bore', 'R_pin + pin_bore_clear', 'knuckle pin-bore radius'),
]

# Compute Sheet row layout dynamically so the catalog table NEVER overlaps derived/assumed rows
ROW_SELECTORS_HEADER = 1
ROW_DIM_HEADER = 5
ROW_DIM_START = 6
ROW_DERIVED_HEADER = ROW_DIM_START + len(DIM_ROWS) + 1
ROW_ASSUME_HEADER = ROW_DERIVED_HEADER + 1 + len(DERIVED) + 1
T0 = ROW_ASSUME_HEADER + 1 + len(ASSUME) + 3  # first catalog table data row

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def row_of(size_code, bore_code):
    matches = [r for r in TABLE if r['size_code'] == size_code and r['bore_code'] == bore_code]
    if not matches:
        raise KeyError('Unknown (size_code, bore_code): (%s, %s)' % (size_code, bore_code))
    return matches[0]


def values(size_code=DEFAULT_SIZE, bore_code=DEFAULT_BORE):
    r = row_of(size_code, bore_code)
    v = {
        'l_1': r['l1'],
        'l_2': r['l2'],
        'd_1': r['d1'],
        'd_2': r['d2'],
        'h_1': r['h1'],
        'h_2': r['h2'],
        'h_3': r['h3'],
        'l_3': r['l3'],
        'm_1': r['m1'],
        'm_2': r['m2'],
        't_cb': r['t'],
        'swivel_flat_deg': r['swivel_flat_deg'],
        'swivel_barrel_deg': r['swivel_barrel_deg'],
        'D_cb': r['D_cb'],
    }
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


def ev(expr, v):
    return float(eval(expr, dict(EXPR_FUNCS), dict(v)))


def fc_expr(expr):
    """Convert Python expression on sheet aliases to a FreeCAD expression on Sheet."""
    e = expr.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE, DEFAULT_BORE).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        e,
    )


def designation(size_code, bore_code):
    return '%s-%s-%s' % (FAMILY, size_code, bore_code)


def file_stem(desig):
    return desig.replace(' ', '').replace('/', '_')


def dim_entries(v):
    """Exact 3D measurement endpoints (p1, p2) for dimension_map.json."""
    l1, l2, l3 = v['l_1'], v['l_2'], v['l_3']
    d1, d2 = v['d_1'], v['d_2']
    h1, h2, h3 = v['h_1'], v['h_2'], v['h_3']
    m1, m2, t = v['m_1'], v['m_2'], v['t_cb']
    xh, yh = v['x_hole'], v['y_hole']
    x_wing_in = v['x_wing_in']
    z_pin = v['z_pin']
    entries = []

    def add(sym, view, p1, p2, val, kind='length', state='main (flat_open_0deg)'):
        entries.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': state,
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    add('l1', 'top_left_plan', [-l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, 0.0], l1)
    add('l2', 'top_left_plan', [l1 / 2.0, -l2 / 2.0, 0.0], [l1 / 2.0, l2 / 2.0, 0.0], l2)
    add('l3', 'bottom_left_section', [x_wing_in, 0.0, 0.0], [l1 / 2.0, 0.0, 0.0], l3)
    add('m1', 'top_left_plan', [-xh, yh, 0.0], [xh, yh, 0.0], m1)
    add('m2', 'top_left_plan', [xh, -yh, 0.0], [xh, yh, 0.0], m2)
    add('d1', 'bottom_left_section', [xh - d1 / 2.0, yh, 0.0], [xh + d1 / 2.0, yh, 0.0], d1, 'diameter')
    add('d2', 'bottom_left_section', [-d2 / 2.0, 0.0, z_pin], [d2 / 2.0, 0.0, z_pin], d2, 'diameter')
    add('h1', 'bottom_left_section', [0.0, 0.0, 0.0], [0.0, 0.0, h1], h1)
    add('h2', 'bottom_left_section', [l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, h2], h2)
    add('h3', 'right_swiveling_range', [l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, h3], h3,
        state={'joint': 'Revolute_Hinge', 'value_deg': 180.0})
    add('t', 'bottom_left_section', [xh + d1 / 2.0, yh, h2 - t], [xh + d1 / 2.0, yh, h2], t)
    return entries


# ---------------- invariant checks (plain Python, no FreeCAD needed) ----------------
def check_invariants():
    expected_rows = [
        ('70-50', '6.5', {'l1': 70.0, 'l2': 50.0, 'd1': 6.5, 'd2': 6.0, 'h1': 19.5, 'h2': 10.0, 'h3': 21.0, 'l3': 24.0, 'm1': 45.5, 'm2': 30.0, 't': 6.5, 'swivel_flat_deg': 95.0, 'swivel_barrel_deg': 180.0}),
        ('70-50', '8.5', {'l1': 70.0, 'l2': 50.0, 'd1': 8.5, 'd2': 6.0, 'h1': 19.5, 'h2': 10.0, 'h3': 21.0, 'l3': 24.0, 'm1': 45.5, 'm2': 30.0, 't': 4.5, 'swivel_flat_deg': 95.0, 'swivel_barrel_deg': 180.0}),
        ('80-102', '6.5', {'l1': 80.0, 'l2': 102.0, 'd1': 6.5, 'd2': 5.0, 'h1': 20.5, 'h2': 13.0, 'h3': 26.0, 'l3': 35.5, 'm1': 49.5, 'm2': 72.5, 't': 6.5, 'swivel_flat_deg': 20.0, 'swivel_barrel_deg': 180.0}),
        ('80-102', '8.5', {'l1': 80.0, 'l2': 102.0, 'd1': 8.5, 'd2': 5.0, 'h1': 20.5, 'h2': 13.0, 'h3': 26.0, 'l3': 35.5, 'm1': 49.5, 'm2': 72.5, 't': 8.0, 'swivel_flat_deg': 20.0, 'swivel_barrel_deg': 180.0}),
    ]
    assert len(TABLE) == 4
    for sc, bc, exp in expected_rows:
        r = row_of(sc, bc)
        for k, val in exp.items():
            assert abs(r[k] - val) < 1e-12, (sc, bc, k, r[k], val)

    # Verify all 4 orderable designations
    desigs = [designation(s, b) for s in SIZES for b in BORES]
    assert desigs == [
        'EN 157-70-50-6.5',
        'EN 157-70-50-8.5',
        'EN 157-80-102-6.5',
        'EN 157-80-102-8.5',
    ], desigs

    # Verify dynamic spreadsheet row layout has no overlap
    last_assume_row = ROW_ASSUME_HEADER + len(ASSUME)
    assert last_assume_row < T0 - 2, (last_assume_row, T0)

    # Verify no spreadsheet alias collides with a cell address (e.g. A1..ZZ999)
    cell_re = re.compile(r'^[A-Za-z]{1,2}[0-9]+$')
    all_aliases = ['Size', 'Bore'] + [al for _, al, _ in DIM_ROWS] + [n for n, _, _ in DERIVED + ASSUME]
    assert len(all_aliases) == len(set(all_aliases)), 'Duplicate spreadsheet alias'
    for al in all_aliases:
        assert not cell_re.match(al), ('Alias collides with cell address:', al)

    for s in SIZES:
        for b in BORES:
            v = values(s, b)
            tag = (s, b)

            # 1. Barrel radius, height h1, folded height h3, and mounting-face clearance
            assert v['R_barrel'] > v['R_pin_bore'] + 3.0, (tag, v['R_barrel'], v['R_pin_bore'])
            assert abs((v['z_pin'] + v['R_barrel']) - v['h_1']) < 1e-9, tag
            assert abs(2.0 * v['z_pin'] - v['h_3']) < 1e-9, tag
            assert v['z_barrel_bot'] > 0.5, (tag, 'barrel protrudes past mounting plane Z=0')
            assert v['h_3'] >= 2.0 * v['h_2'] - 1e-9, (tag, 'leaves overlap when folded 180 deg')

            # 2. Wing inner sloped/vertical edge clears opposing barrel cylinder
            dx = v['x_wing_top'] - v['x_wing_in']
            dy = v['h_2']
            seg_len = math.hypot(dx, dy)
            assert seg_len > 1.0, tag
            # Distance from pin center (0, z_pin) to line (x_wing_in, 0) -> (x_wing_top, h_2)
            cross = abs(dx * v['z_pin'] - dy * (-v['x_wing_in']))
            dist_pin_to_wing = cross / seg_len
            assert dist_pin_to_wing > v['R_barrel'] + 1.0, (tag, dist_pin_to_wing, v['R_barrel'])
            assert v['x_wing_top'] >= v['x_wing_in'] - 1e-9, tag

            # 3. 4 alternating knuckles + 3 axial gaps sum exactly to l2
            axial_sum = 4.0 * v['l_knuckle'] + 3.0 * v['gap_ax']
            assert abs(axial_sum - v['l_2']) < 1e-9, (tag, axial_sum, v['l_2'])
            assert v['l_knuckle'] > 5.0 and v['gap_ax'] > 0.0, tag
            # Check knuckle intervals are strictly disjoint and symmetric
            k1 = (v['l_2'] / 2.0 - v['l_knuckle'], v['l_2'] / 2.0)
            k2 = (v['gap_ax'] / 2.0, v['y_k2_top'])
            k3 = (v['y_k3_top'] - v['l_knuckle'], v['y_k3_top'])
            k4 = (-v['l_2'] / 2.0, -v['l_2'] / 2.0 + v['l_knuckle'])
            assert abs((k1[0] - k2[1]) - v['gap_ax']) < 1e-9, (tag, k1, k2)
            assert abs((k2[0] - k3[1]) - v['gap_ax']) < 1e-9, (tag, k2, k3)
            assert abs((k3[0] - k4[1]) - v['gap_ax']) < 1e-9, (tag, k3, k4)
            assert abs(k1[0] + k4[1]) < 1e-9 and abs(k2[0] + k3[1]) < 1e-9, (tag, 'not 180-deg symmetric')

            # 4. Pin length & clearance
            assert v['l_pin'] > 2.0 * v['l_knuckle'] + 2.0 * v['gap_ax'], (tag, 'pin too short to engage outer knuckles')
            assert v['l_pin'] < v['l_2'], tag

            # 5. Counterbored mounting holes fit cleanly inside wings and thickness h2
            assert v['D_cb'] > v['d_1'] + 2.0, tag
            assert v['t_cb'] > 0.0 and v['z_cb_shelf'] >= 3.0, (tag, v['t_cb'], v['z_cb_shelf'])
            assert v['x_hole'] - v['D_cb'] / 2.0 > v['x_wing_top'] + 2.0, (tag, 'counterbore hits inner wing edge')
            assert v['x_hole'] + v['D_cb'] / 2.0 < v['l_1'] / 2.0 - 2.0, (tag, 'counterbore hits outer X edge')
            assert v['y_hole'] + v['D_cb'] / 2.0 < v['l_2'] / 2.0 - 2.0, (tag, 'counterbore hits outer Y edge')

            # 6. Swivel range & 180-deg folded clearance
            exp_sweep = 275.0 if s == '70-50' else 200.0
            assert abs(v['sweep_deg'] - exp_sweep) < 1e-9, (tag, v['sweep_deg'], exp_sweep)
            # At +180 deg, Leaf 2's barrel-side face Z = h2 rotates to Z' = 2*z_pin - h2 = h3 - h2 >= h2
            assert (v['h_3'] - v['h_2']) >= v['h_2'] - 1e-9, (tag, 'folded 180 deg Z overlap')

            # 7. Dimension map Euclidean distance verification
            for e in dim_entries(v):
                if e['p1'] is not None and e['p2'] is not None:
                    dist = math.sqrt(sum((b_ - a_) ** 2 for a_, b_ in zip(e['p1'], e['p2'])))
                    assert abs(dist - e['table_value']) < 1e-9, (tag, e['symbol'], dist, e['table_value'])

    print('INVARIANTS OK: %d sizes x %d bores = %d SKUs, T0=%d, all geometric/kinematic/dimension_map checks passed.' % (
        len(SIZES), len(BORES), len(TABLE), T0))


# ---------------- FreeCAD 1.1 spreadsheet ----------------
def make_sheet(doc):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sh.set('A%d' % ROW_SELECTORS_HEADER, 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (l1-l2: 70-50 | 80-102)')
    sh.set('B2', DEFAULT_SIZE)
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Bore diameter d1 (6.5 | 8.5)')
    sh.set('B3', DEFAULT_BORE)
    sh.setAlias('B3', 'Bore')

    sh.set('A%d' % ROW_DIM_HEADER, 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, angles in deg)')

    def sel(col):
        # Rows T0+0: 70-50-6.5, T0+1: 70-50-8.5, T0+2: 80-102-6.5, T0+3: 80-102-8.5
        # Note: FreeCAD Spreadsheet parses '6.5' as a float, so compare numerically (Bore == 6.5), not <<6.5>>!
        return '(Size == <<70-50>> ? (Bore == 6.5 ? %s%d : %s%d) : (Bore == 6.5 ? %s%d : %s%d))' % (
            col, T0, col, T0 + 1, col, T0 + 2, col, T0 + 3,
        )

    r = ROW_DIM_START
    for lab, al, col in DIM_ROWS:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % r, al)
        r += 1

    r = ROW_DERIVED_HEADER
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for name, expr, desc in DERIVED:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    r = ROW_ASSUME_HEADER
    sh.set('A%d' % r, 'ASSUMPTIONS (not numerically dimensioned in catalog; estimated)')
    r += 1
    for name, expr, desc in ASSUME:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    assert r <= T0 - 2, ('Catalog table overlaps assumptions rows:', r, T0)

    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE EN 157 (mm, deg) - 4 orderable SKUs')
    headers = [
        'SKU', 'Size', 'Bore', 'l1', 'l2', 'd1', 'd2', 'h1', 'h2', 'h3', 'l3', 'm1', 'm2', 't',
        'swivel_flat_deg', 'swivel_barrel_deg', 'D_cb', 'for_screw_DIN_7984',
    ]
    for col_ch, h in zip('ABCDEFGHIJKLMNOPQR', headers):
        sh.set('%s%d' % (col_ch, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col_ch in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col_ch, T0 + i), val if isinstance(val, str) else ('%g' % val))

    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'SPECIFICATION & MATERIAL DATA (non-geometric)')
    r += 1
    meta = [
        ('Body material', 'Plastic, Polyamide (PA), black, matte finish'),
        ('Pin material', 'Stainless steel AISI 303'),
        ('Operating temperature', 'l1=70: -20 C to +80 C; l1=80: -30 C to +100 C'),
        ('Recommended screws (not included)', 'DIN 7984 low-head socket cap screw: M6 (d1=6.5) / M8 (d1=8.5)'),
        ('Counterbore orientation', 'Opens on SAME face that barrel protrudes toward (+Z face Z = h2); d1 exits flat face Z = 0'),
        ('Symbol to alias mapping', '; '.join('%s->%s' % kv for kv in SYM_ALIAS.items())),
    ]
    for k, val in meta:
        sh.set('A%d' % r, k)
        sh.set('B%d' % r, val)
        r += 1
    return sh


# ---------------- FreeCAD 1.1 sketch & PartDesign helpers ----------------
def plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def cons_point(sk, g, p, xe, ye):
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1))
        return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, 1.0))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(xe))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, 1.0))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(ye))


def poly_sketch(body, name, role, verts, v, zoff=None):
    """Create a fully expression-constrained closed polygon sketch on an origin plane."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    n = len(verts)
    pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
    gs = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])) for i in range(n)]
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1])
    return sk


def circle_sketch(body, name, role, cx_expr, cy_expr, r_expr, v, zoff=None):
    """Create a fully expression-constrained single-circle sketch on an origin plane."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    cx, cy, rad = ev(cx_expr, v), ev(cy_expr, v), ev(r_expr, v)
    g = sk.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), rad))
    cons_point(sk, g, 3, cx_expr, cy_expr)
    ci = sk.addConstraint(Sketcher.Constraint('Radius', g, rad))
    sk.setExpression('Constraints[%d]' % ci, fc_expr(r_expr))
    return sk


def pad_len(body, name, sk, len_expr, v, symmetric=False, reversed_dir=False):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Length = ev(len_expr, v)
    f.setExpression('Length', fc_expr(len_expr))
    if symmetric:
        if 'SideType' in f.PropertiesList:
            f.SideType = 'Symmetric'
        else:
            f.Midplane = True
    if reversed_dir:
        f.Reversed = True
    sk.Visibility = False
    return f


def pocket_len(body, name, sk, len_expr, v, symmetric=False, reversed_dir=False):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Length = ev(len_expr, v)
    f.setExpression('Length', fc_expr(len_expr))
    if symmetric:
        if 'SideType' in f.PropertiesList:
            f.SideType = 'Symmetric'
        else:
            f.Midplane = True
    if reversed_dir:
        f.Reversed = True
    sk.Visibility = False
    return f


def pocket_through(body, name, sk):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Type = 'ThroughAll'
    if 'SideType' in f.PropertiesList:
        f.SideType = 'Symmetric'
    else:
        f.Midplane = True
    sk.Visibility = False
    return f


def add_counterbored_holes(body, side_sign, v):
    """Add 2 counterbored mounting holes on one leaf:
    - Narrower through-bore d1 exits flat mounting face Z = 0.
    - Wider counterbore D_cb opens on barrel-protrusion face Z = h2 to depth t_cb.
    """
    s = '' if side_sign > 0 else '-'

    # 1. Cylindrical through-bores d1
    sk_bore = body.newObject('Sketcher::SketchObject', 'SkMountBores')
    sk_bore.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_bore.MapMode = 'FlatFace'
    for ys in ('', '-'):
        cx_e, cy_e = s + 'x_hole', ys + 'y_hole'
        g = sk_bore.addGeometry(Part.Circle(V(ev(cx_e, v), ev(cy_e, v), 0), V(0, 0, 1), v['d_1'] / 2.0))
        cons_point(sk_bore, g, 3, cx_e, cy_e)
        ci = sk_bore.addConstraint(Sketcher.Constraint('Diameter', g, v['d_1']))
        sk_bore.setExpression('Constraints[%d]' % ci, fc_expr('d_1'))
    pocket_through(body, 'MountingBores_d1', sk_bore)

    # 2. Cylindrical counterbores D_cb opening on barrel-side face Z = h2, depth t_cb downward (-Z)
    sk_cb = body.newObject('Sketcher::SketchObject', 'SkCounterbores')
    sk_cb.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_cb.MapMode = 'FlatFace'
    sk_cb.AttachmentOffset = App.Placement(V(0, 0, v['h_2']), App.Rotation())
    sk_cb.setExpression('.AttachmentOffset.Base.z', fc_expr('h_2'))
    for ys in ('', '-'):
        cx_e, cy_e = s + 'x_hole', ys + 'y_hole'
        g = sk_cb.addGeometry(Part.Circle(V(ev(cx_e, v), ev(cy_e, v), 0), V(0, 0, 1), v['D_cb'] / 2.0))
        cons_point(sk_cb, g, 3, cx_e, cy_e)
        ci = sk_cb.addConstraint(Sketcher.Constraint('Diameter', g, v['D_cb']))
        sk_cb.setExpression('Constraints[%d]' % ci, fc_expr('D_cb'))
    pocket_len(body, 'Counterbores_t', sk_cb, 't_cb', v, reversed_dir=False)


# ---------------- component body builders ----------------
def build_hinge_leaf(body, side_sign, v):
    """Build one EN 157 polyamide hinge leaf (2 counterbored mounting holes + 2 interlocking knuckles).
    side_sign = +1 -> HingeLeaf1 (grounded, +X, knuckles 2 and 4 from +Y)
    side_sign = -1 -> HingeLeaf2 (moving, -X, knuckles 1 and 3 from +Y)
    """
    # 1. Flat leaf wing in XZ_Plane, padded symmetrically along Y by l_2
    #    At Z = 0, width is l_3 (from x_wing_in to l_1/2).
    #    At Z = h_2, inner edge is at x_wing_top = R_barrel + 2.0 (clears opposing barrel on both sizes).
    if side_sign > 0:
        wing_verts = [
            ('x_wing_in', '0'),
            ('l_1 / 2', '0'),
            ('l_1 / 2', 'h_2'),
            ('x_wing_top', 'h_2'),
        ]
        bridge_verts = [
            ('0', 'z_barrel_bot'),
            ('x_wing_in', '0'),
            ('x_wing_top + 1', '0'),
            ('x_wing_top + 1', 'h_2'),
            ('x_wing_top', 'h_2'),
            ('0', 'h_1'),
        ]
        # FreeCAD XZ_Plane normal = -Y -> AttachmentOffset.Base.z = zoff puts sketch at Y = -zoff,
        # and Pad(reversed_dir=False) extrudes in -Y.
        knuckle_specs = [
            ('K2', '-y_k2_top', 'l_knuckle', False),   # Y in [gap_ax/2, gap_ax/2 + l_knuckle]
            ('K4', 'l_2 / 2', 'l_knuckle', True),      # Y in [-l_2/2, -l_2/2 + l_knuckle]
        ]
    else:
        wing_verts = [
            ('-l_1 / 2', '0'),
            ('-x_wing_in', '0'),
            ('-x_wing_top', 'h_2'),
            ('-l_1 / 2', 'h_2'),
        ]
        bridge_verts = [
            ('-x_wing_top - 1', '0'),
            ('-x_wing_in', '0'),
            ('0', 'z_barrel_bot'),
            ('0', 'h_1'),
            ('-x_wing_top', 'h_2'),
            ('-x_wing_top - 1', 'h_2'),
        ]
        knuckle_specs = [
            ('K1', '-l_2 / 2', 'l_knuckle', False),    # Y in [l_2/2 - l_knuckle, l_2/2]
            ('K3', '-y_k3_top', 'l_knuckle', False),   # Y in [-gap_ax/2 - l_knuckle, -gap_ax/2]
        ]

    sk_wing = poly_sketch(body, 'SkWing', 'XZ_Plane', wing_verts, v)
    pad_len(body, 'FlatWing', sk_wing, 'l_2', v, symmetric=True)

    # 2. Two interlocking barrel knuckles + leaf-to-barrel bridge webs
    for tag, zoff_e, len_e, rev in knuckle_specs:
        sk_cyl = circle_sketch(body, 'SkKnuckleCyl_' + tag, 'XZ_Plane', '0', 'z_pin', 'R_barrel', v, zoff=zoff_e)
        pad_len(body, 'KnuckleCyl_' + tag, sk_cyl, len_e, v, reversed_dir=rev)

        sk_br = poly_sketch(body, 'SkKnuckleBridge_' + tag, 'XZ_Plane', bridge_verts, v, zoff=zoff_e)
        pad_len(body, 'KnuckleBridge_' + tag, sk_br, len_e, v, reversed_dir=rev)

    # 3. Pin through-bore along Y at (X = 0, Z = z_pin)
    sk_pb = circle_sketch(body, 'SkPinBore', 'XZ_Plane', '0', 'z_pin', 'R_pin_bore', v)
    pocket_through(body, 'PinBore', sk_pb)

    # 4. Two counterbored mounting holes (counterbores open on +Z face Z = h_2)
    add_counterbored_holes(body, side_sign, v)


def build_hinge_pin(body, v):
    """AISI 303 stainless steel cylindrical hinge pin of diameter d2, recessed slightly at both barrel ends."""
    sk_pin = circle_sketch(body, 'SkPin', 'XZ_Plane', '0', 'z_pin', 'R_pin', v)
    pad_len(body, 'PinShaft', sk_pin, 'l_pin', v, symmetric=True)


# ---------------- FreeCAD 1.1 assembly document ----------------
def build_doc():
    doc = App.newDocument('model')
    v = values(DEFAULT_SIZE, DEFAULT_BORE)
    make_sheet(doc)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    bodies = {}
    specs = [
        ('HingeLeaf1', lambda b, vv: build_hinge_leaf(b, +1, vv)),
        ('HingeLeaf2', lambda b, vv: build_hinge_leaf(b, -1, vv)),
        ('HingePin', build_hinge_pin),
    ]
    for bname, fn in specs:
        b = asm.newObject('PartDesign::Body', bname)
        b.Label = bname
        fn(b, v)
        bodies[bname] = b
        doc.recompute()

    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['HingeLeaf1'])
    gj.Label = 'Grounded_HingeLeaf1'

    fixed_leaf = bodies['HingeLeaf1']

    def add_joint(label, jtype, moving_body, offset=None, zexpr=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        if zexpr:
            j.setExpression('.Offset1.Base.z', zexpr)
            j.setExpression('.Offset2.Base.z', zexpr)
        j.Proxy.setJointConnectors(j, [[fixed_leaf, ['', '']], [moving_body, ['', '']]])
        return j

    add_joint('Fixed_HingePin', 'Fixed', bodies['HingePin'])

    # Revolute joint about model +Y through (0, 0, z_pin): rotate local Z by -90 deg about X -> local Z = +Y
    hinge_offset = App.Placement(V(0, 0, v['z_pin']), App.Rotation(V(1, 0, 0), -90))
    rev = add_joint('Revolute_Hinge', 'Revolute', bodies['HingeLeaf2'], hinge_offset, 'Sheet.z_pin')
    rev.EnableAngleMin = True
    rev.EnableAngleMax = True
    rev.AngleMin = v['angle_min']
    rev.AngleMax = v['angle_max']
    rev.setExpression('.AngleMin', 'Sheet.angle_min')
    rev.setExpression('.AngleMax', 'Sheet.angle_max')

    doc.recompute()
    asm.solve()
    doc.recompute()

    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, ('Document build errors:', bad)

    out_path = os.path.join(HERE, 'model.FCStd')
    doc.saveAs(out_path)
    print('BUILT', out_path, 'objects:', len(doc.Objects), 'bad:', bad)
    return doc


# ---------------- variant & dimension_map export ----------------
def bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def set_selectors(doc, size_code, bore_code):
    sh = doc.getObject('Sheet')
    sh.set('B2', size_code)
    sh.set('B3', bore_code)
    doc.recompute()
    leaf = doc.getObject('HingeLeaf2')
    leaf.Placement = App.Placement()
    doc.getObject('Assembly').solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size_code, bore_code, bad)


def pose_hinge(doc, angle_deg, z_pin):
    """Rotate HingeLeaf2 about pivot axis (X=0, Z=z_pin, parallel to +Y) and re-solve assembly."""
    leaf = doc.getObject('HingeLeaf2')
    asm = doc.getObject('Assembly')
    leaf.Placement = App.Placement(V(), App.Rotation(V(0, 1, 0), angle_deg), V(0, 0, z_pin))
    rc = asm.solve()
    doc.recompute()
    expected_rot = App.Rotation(V(0, 1, 0), angle_deg)
    got = leaf.Placement.Rotation.Angle * 180.0 / math.pi
    got_norm = min(got, 360.0 - got)
    assert leaf.Placement.Rotation.isSame(expected_rot, 1e-2) or abs(got_norm - abs(angle_deg)) < 1e-2, (angle_deg, got)
    return rc


def export_all(doc=None):
    close_after = False
    if doc is None:
        doc = App.openDocument(os.path.join(HERE, 'model.FCStd'))
        close_after = True

    variants_dir = os.path.join(HERE, 'variants')
    os.makedirs(variants_dir, exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}

    for size_code in SIZES:
        for bore_code in BORES:
            v = values(size_code, bore_code)
            set_selectors(doc, size_code, bore_code)
            desig = designation(size_code, bore_code)
            stem = file_stem(desig)
            sel = {
                'Size': size_code,
                'Bore': bore_code,
            }

            # 1. Main flat-open 0-deg pose
            step_main = stem + '.step'
            Import.export(bodies_of(doc), os.path.join(variants_dir, step_main))
            index[step_main] = {
                'designation': desig,
                'document': 'model.FCStd',
                'selectors': sel,
                'state': 'main (flat_open_0deg, joint angle 0 deg)',
            }
            dmap['sizes'][stem] = dim_entries(v)

            # 2. Folded 180 deg toward barrel-protrusion side (overall folded height h3)
            pose_hinge(doc, v['angle_max'], v['z_pin'])
            step_folded = '%s__folded_180deg.step' % stem
            Import.export(bodies_of(doc), os.path.join(variants_dir, step_folded))
            index[step_folded] = {
                'designation': desig,
                'document': 'model.FCStd',
                'selectors': sel,
                'state': {'joint': 'Revolute_Hinge', 'value_deg': v['angle_max']},
                'note': 'folded 180 deg toward barrel-protrusion side (overall height h3 = %g mm)' % v['h_3'],
            }

            # 3. Swiveled toward flat mounting-face side (-95 deg for l1=70, -20 deg for l1=80)
            flat_lim = v['angle_min']
            pose_hinge(doc, flat_lim, v['z_pin'])
            step_flat = '%s__swivel_flat_%gdeg.step' % (stem, flat_lim)
            Import.export(bodies_of(doc), os.path.join(variants_dir, step_flat))
            index[step_flat] = {
                'designation': desig,
                'document': 'model.FCStd',
                'selectors': sel,
                'state': {'joint': 'Revolute_Hinge', 'value_deg': flat_lim},
                'note': 'swiveled %g deg toward flat mounting-face side (total sweep %g deg)' % (
                    abs(flat_lim), v['sweep_deg']),
            }

            # Reset to flat-open
            pose_hinge(doc, 0.0, v['z_pin'])

    # Restore default selectors before closing
    set_selectors(doc, DEFAULT_SIZE, DEFAULT_BORE)

    dmap['motions'] = [
        {
            'name': 'hinge_swivel_l1_70',
            'joint': 'Revolute_Hinge',
            'size': '70-50',
            'kind': 'angle',
            'min': -95.0,
            'max': 180.0,
            'total_sweep_deg': 275.0,
            'source': 'drawing.png and pdf_pages/page-1.png (Swiveling range diagram l1 = 70)',
        },
        {
            'name': 'hinge_swivel_l1_80',
            'joint': 'Revolute_Hinge',
            'size': '80-102',
            'kind': 'angle',
            'min': -20.0,
            'max': 180.0,
            'total_sweep_deg': 200.0,
            'source': 'drawing.png and pdf_pages/page-1.png (Swiveling range diagram l1 = 80)',
        },
    ]
    index['_notes'] = (
        'File names = catalog designation with spaces removed. '
        '4 SKUs: 2 coupled sizes (70-50, 80-102) x 2 bore diameters (d1 = 6.5 mm for DIN 7984 M6, d1 = 8.5 mm for DIN 7984 M8). '
        'Counterbores open on the SAME face that the barrel protrudes toward (+Z face Z = h2) to depth t. '
        'Swiveling range is size-dependent: -95 deg to +180 deg (275 deg) for 70-50; -20 deg to +180 deg (200 deg) for 80-102.'
    )

    with open(os.path.join(variants_dir, 'index.json'), 'w') as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w') as f:
        json.dump(dmap, f, indent=1)
    print('EXPORTED', len(index) - 1, 'STEP files -> variants/index.json & dimension_map.json')

    if close_after:
        App.closeDocument(doc.Name)


# ---------------- entrypoint ----------------
def main(argv=None):
    parser = argparse.ArgumentParser(description='EN 157 FreeCAD 1.1 parametric builder')
    parser.add_argument('--check-invariants', action='store_true',
                        help='Verify table numbers, algebraic relations, and kinematic invariants without FreeCAD')
    parser.add_argument('--mode', choices=['build', 'export', 'all'],
                        default=os.environ.get('EN_MODE', 'all'),
                        help='Execution mode when running under freecadcmd (default: all)')
    args, _ = parser.parse_known_args(argv)

    check_invariants()
    if args.check_invariants:
        return 0

    if not HAS_FREECAD:
        print('ERROR: FreeCAD Python modules not found. Run with `freecadcmd build.py` or pass `--check-invariants`.',
              file=sys.stderr)
        return 1

    doc = None
    if args.mode in ('build', 'all'):
        doc = build_doc()
    if args.mode in ('export', 'all'):
        export_all(doc)
    if doc is not None:
        App.closeDocument(doc.Name)
    return 0


if __name__ in ('__main__', 'build'):
    rc = main()
    if __name__ == '__main__' and not HAS_FREECAD:
        sys.exit(rc)

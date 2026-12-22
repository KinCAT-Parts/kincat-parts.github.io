#!/usr/bin/env python3
"""
GN 437.3 Zinc Die-Cast Hinges with Spring-Loaded Return - FreeCAD 1.1 library entry generator.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verify table, math, and geometry invariants
  freecadcmd build.py                   # Build model.FCStd, export variants/*.step, variants/index.json, dimension_map.json
  GN_MODE=build freecadcmd build.py     # Build model.FCStd only
  GN_MODE=export freecadcmd build.py    # Export from existing model.FCStd only

Coordinate system (main flat-open 180-deg pose):
  Z = 0          Flat mounting back face (flush against door and frame)
  +Z             Barrel-protruding (front) side; countersinks open on Z = h2
  Y              Hinge pivot axis direction (length l2, centered at Y = 0)
  X              Width across both leaves (l1, centered at X = 0)
                 DoubleKnuckleLeaf (right, grounded): X in [0, +l1/2]
                 SingleKnuckleLeaf (left, moving):    X in [-l1/2, 0]
  Pivot axis     Line (X = 0, Z = h3) parallel to +Y
  Revolute range -90 deg (inward L-shape, L2 start) to +180 deg (folded-back stacked, R2 start); 270 deg total sweep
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
FAMILY = 'GN 437.3'
MATERIALS = ['ZD']
TYPES = ['L2', 'R2']
COLORS = ['SW', 'SR']

COLS = ['size_code', 'l1', 'l2', 'd', 'h1', 'h2', 'h3', 'l3', 'm1', 'm2', 'MR_max_Nm']
TABLE = [
    {
        'size_code': '60-60',
        'l1': 60.0,
        'l2': 60.0,
        'd': 8.3,
        'h1': 18.5,
        'h2': 7.5,
        'h3': 9.5,
        'l3': 20.0,
        'm1': 36.0,
        'm2': 36.0,
        'MR_max_Nm': 1.0,
    },
]
SIZES = [r['size_code'] for r in TABLE]
DEFAULT_SIZE = '60-60'
DEFAULT_MATERIAL = 'ZD'
DEFAULT_TYPE = 'L2'
DEFAULT_COLOR = 'SW'

# Fixed / performance catalog data
RETURN_TORQUE_NM = {0: 0.25, 90: 0.50, 180: 0.75, 270: 1.00}
MAX_OPERATING_TEMP_C = 80
ENDURANCE_CYCLES = 100000
WEIGHT_LBS = 0.324

# Spreadsheet alias for each catalog symbol (l1, h1, m1, d ... collide with cell addresses in FreeCAD)
SYM_ALIAS = {
    'l1': 'l_1',
    'l2': 'l_2',
    'd': 'd_bore',
    'h1': 'h_1',
    'h2': 'h_2',
    'h3': 'h_3',
    'l3': 'l_3',
    'm1': 'm_1',
    'm2': 'm_2',
    'MR_max_Nm': 'MR_max',
}
TCOL = {
    'size_code': 'A',
    'l1': 'B',
    'l2': 'C',
    'd': 'D',
    'h1': 'E',
    'h2': 'F',
    'h3': 'G',
    'l3': 'H',
    'm1': 'I',
    'm2': 'J',
    'MR_max_Nm': 'K',
}
T0 = 56  # first catalog table data row in Sheet

# ---------------- derived & assumed dimensions (python syntax on sheet aliases) ----------------
DERIVED = [
    ('R_barrel', 'h_1 - h_3', 'barrel outer radius, implied by h1 and h3'),
    ('D_barrel', '2 * R_barrel', 'barrel outer diameter = 2*(h1 - h3)'),
    ('z_barrel_bot', 'h_3 - R_barrel', 'barrel inset above flat mounting face Z=0'),
    ('x_wing_in', 'l_1 / 2 - l_3', 'inner edge X-distance of flat outer leaf wing from pivot axis'),
    ('x_hole', 'm_1 / 2', 'mounting hole X-distance from pivot axis'),
    ('y_hole', 'm_2 / 2', 'mounting hole Y-distance from hinge midplane'),
    ('angle_min', '-90.0', 'revolute joint minimum angle (deg): inward 90-deg L-shape (L2 start, R2 270-deg limit)'),
    ('angle_max', '180.0', 'revolute joint maximum angle (deg): folded-back stacked (R2 start, L2 270-deg limit)'),
    ('sweep_deg', 'angle_max - angle_min', 'total documented revolute sweep (270 deg)'),
]

ASSUME = [
    ('l_knuckle_mid', '0.50 * l_2', 'central knuckle axial length on single_knuckle_leaf (~50% of l2, estimated from drawing/photo)'),
    ('gap_ax', '0.5', 'axial clearance gap between central and outer knuckles (estimated)'),
    ('l_knuckle_out', '(l_2 - l_knuckle_mid) / 2 - gap_ax', 'each outer knuckle axial length on double_knuckle_leaf (~25% of l2 minus gap)'),
    ('D_csk', '16.0', 'DIN 7991 (ISO 10642) M8 countersink outer diameter, 90-deg cone (standard)'),
    ('h_csk', '(D_csk - d_bore) / 2', '90-deg countersink depth = (D_csk - d)/2'),
    ('R_bore', '0.60 * R_barrel', 'internal barrel bore radius for POM spring guide and torsion spring (estimated)'),
    ('R_guide', '0.55 * R_bore', 'POM spring guide central shaft radius (estimated)'),
    ('t_cap', '3.0', 'POM end cover cap axial thickness (estimated)'),
    ('l_key', '1.8', 'cover cap radial key tab protrusion engaging double_knuckle_leaf notch (estimated)'),
    ('w_key', '3.0', 'cover cap radial key tab width in Z (estimated)'),
    ('R_spring_in', 'R_guide + 0.3', 'torsion spring coil inner radius inside barrel annulus (estimated)'),
    ('R_spring_out', 'R_bore - 0.3', 'torsion spring coil outer radius inside barrel annulus (estimated)'),
    ('l_spring', 'l_2 - 2 * t_cap - 2.0', 'torsion spring axial length between end caps (estimated)'),
]

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def row_of(size_code):
    matches = [r for r in TABLE if r['size_code'] == size_code]
    if not matches:
        raise KeyError('Unknown size_code: %s' % size_code)
    return matches[0]


def values(size_code=DEFAULT_SIZE):
    r = row_of(size_code)
    v = {
        'l_1': r['l1'],
        'l_2': r['l2'],
        'd_bore': r['d'],
        'h_1': r['h1'],
        'h_2': r['h2'],
        'h_3': r['h3'],
        'l_3': r['l3'],
        'm_1': r['m1'],
        'm_2': r['m2'],
        'MR_max': r['MR_max_Nm'],
    }
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


def ev(expr, v):
    return float(eval(expr, dict(EXPR_FUNCS), dict(v)))


def fc_expr(expr):
    """Convert Python expression on sheet aliases to a FreeCAD expression on Sheet."""
    e = expr.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        e,
    )


def designation(size_code, typ, color, material=DEFAULT_MATERIAL):
    return '%s-%s-%s-%s-%s' % (FAMILY, material, size_code, typ, color)


def file_stem(desig):
    return desig.replace(' ', '').replace('/', '_')


def dim_entries(v):
    """Exact 3D measurement endpoints (p1, p2) in the flat-open 180-deg pose for dimension_map.json."""
    l1, l2, l3 = v['l_1'], v['l_2'], v['l_3']
    h1, h2, h3 = v['h_1'], v['h_2'], v['h_3']
    m1, m2, d = v['m_1'], v['m_2'], v['d_bore']
    xh, yh = v['x_hole'], v['y_hole']
    x_wing_in = v['x_wing_in']
    entries = []

    def add(sym, view, p1, p2, val, kind='length'):
        entries.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': 'main (flat_open_180)',
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    add('l1', 'top_left_front', [-l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, 0.0], l1)
    add('l2', 'top_left_front', [l1 / 2.0, -l2 / 2.0, 0.0], [l1 / 2.0, l2 / 2.0, 0.0], l2)
    add('l3', 'bottom_left_edge', [-l1 / 2.0, 0.0, h2], [-x_wing_in, 0.0, h2], l3)
    add('m1', 'top_left_front', [-xh, yh, 0.0], [xh, yh, 0.0], m1)
    add('m2', 'top_left_front', [xh, -yh, 0.0], [xh, yh, 0.0], m2)
    add('d', 'bottom_left_edge_section', [xh - d / 2.0, yh, 0.0], [xh + d / 2.0, yh, 0.0], d, 'diameter')
    add('h1', 'bottom_left_edge', [0.0, 0.0, 0.0], [0.0, 0.0, h1], h1)
    add('h2', 'bottom_left_edge', [l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, h2], h2)
    add('h3', 'bottom_left_edge', [0.0, 0.0, 0.0], [0.0, 0.0, h3], h3)
    entries.append({
        'symbol': 'MR_max_Nm',
        'view': 'Type_L2_R2_motion_diagrams',
        'kind': 'torque',
        'state': {'joint': 'Revolute_Hinge', 'sweep_deg': v['sweep_deg']},
        'p1': None,
        'p2': None,
        'table_value': v['MR_max'],
        'reason': 'spring return torque at 270-deg wind-up (0.25/0.50/0.75/1.00 Nm +/-10% at 0/90/180/270 deg), not a linear dimension',
    })
    return entries


# ---------------- invariant checks (plain Python, no FreeCAD needed) ----------------
def check_invariants():
    expected_row = {
        'l1': 60.0, 'l2': 60.0, 'd': 8.3, 'h1': 18.5, 'h2': 7.5,
        'h3': 9.5, 'l3': 20.0, 'm1': 36.0, 'm2': 36.0, 'MR_max_Nm': 1.0,
    }
    r0 = row_of('60-60')
    for k, exp in expected_row.items():
        assert abs(r0[k] - exp) < 1e-12, (k, r0[k], exp)

    # Verify all 4 orderable designations
    desigs = [designation(s, t, c) for s in SIZES for t in TYPES for c in COLORS]
    assert desigs == [
        'GN 437.3-ZD-60-60-L2-SW',
        'GN 437.3-ZD-60-60-L2-SR',
        'GN 437.3-ZD-60-60-R2-SW',
        'GN 437.3-ZD-60-60-R2-SR',
    ], desigs

    for s in SIZES:
        v = values(s)
        # 1. Barrel radius and mounting-face inset
        assert v['R_barrel'] > 0 and abs(v['R_barrel'] - (v['h_1'] - v['h_3'])) < 1e-9, s
        assert v['z_barrel_bot'] >= 0.0, (s, 'barrel protrudes past mounting plane Z=0')
        assert abs((v['h_3'] + v['R_barrel']) - v['h_1']) < 1e-9, s

        # 2. Central barrel zone wider than barrel OD
        central_zone = v['l_1'] - 2.0 * v['l_3']
        assert central_zone > v['D_barrel'] + 1.0, (s, central_zone, v['D_barrel'])

        # 3. Axial knuckle partition sums exactly to l2
        axial_sum = v['l_knuckle_mid'] + 2.0 * v['gap_ax'] + 2.0 * v['l_knuckle_out']
        assert abs(axial_sum - v['l_2']) < 1e-9, (s, axial_sum, v['l_2'])
        assert v['l_knuckle_mid'] > 0 and v['l_knuckle_out'] > 0 and v['gap_ax'] > 0, s

        # 4. Countersunk mounting holes fit cleanly inside flat wings and thickness h2
        assert v['D_csk'] > v['d_bore'], s
        assert v['h_csk'] > 0 and v['h_csk'] < v['h_2'] - 1.0, (s, v['h_csk'], v['h_2'])
        assert v['x_hole'] - v['D_csk'] / 2.0 >= v['x_wing_in'] - 1e-9, (s, 'countersink enters barrel zone')
        assert v['x_hole'] + v['D_csk'] / 2.0 < v['l_1'] / 2.0 - 1.0, (s, 'countersink hits outer X edge')
        assert v['y_hole'] + v['D_csk'] / 2.0 < v['l_2'] / 2.0 - 1.0, (s, 'countersink hits outer Y edge')

        # 5. Kinematic clearance across full 270-deg sweep [-90 deg, +180 deg]
        assert abs(v['sweep_deg'] - 270.0) < 1e-9, s
        # At theta = -90 deg about +Y through (0, h3): (x, z) -> (z - h3, h3 - x)
        # Moving leaf wing: x in [-l1/2, -x_wing_in], z in [0, h2]
        # Transformed: X' = -(z - h3) = h3 - z? Wait: right-hand rule about +Y:
        # x' = x*cos(a) + (z - h3)*sin(a), z' = h3 - x*sin(a) + (z - h3)*cos(a)
        for angle_deg in (-90.0, 180.0):
            ca, sa = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
            corners = [
                (-v['l_1'] / 2.0, 0.0),
                (-v['x_wing_in'], 0.0),
                (-v['x_wing_in'], v['h_2']),
                (-v['l_1'] / 2.0, v['h_2']),
            ]
            rot = [(x * ca + (z - v['h_3']) * sa, v['h_3'] - x * sa + (z - v['h_3']) * ca) for x, z in corners]
            xs = [p[0] for p in rot]
            zs = [p[1] for p in rot]
            if angle_deg == -90.0:
                # Moving leaf swings downward (Z < 0) and stays clear of fixed wing (X >= x_wing_in, Z >= 0)
                assert max(xs) <= v['x_wing_in'] - 0.1, (s, 'L-shape X interference', max(xs), v['x_wing_in'])
                assert max(zs) <= -0.1, (s, 'L-shape Z interference', max(zs))
            elif angle_deg == 180.0:
                # Moving leaf folds over barrel; its front face must sit strictly above fixed leaf front face (Z = h2)
                assert min(zs) > v['h_2'] + 1.0, (s, 'folded-back Z interference', min(zs), v['h_2'])

        # 6. Internal barrel radial & axial clearances (guide, spring, bore, barrel wall, key tab)
        assert 0.0 < v['R_guide'] < v['R_spring_in'] < v['R_spring_out'] < v['R_bore'] < v['R_barrel'] - 1.5, s
        assert v['l_spring'] > 0 and v['l_spring'] + 2.0 * v['t_cap'] < v['l_2'], s
        assert v['R_bore'] + v['l_key'] < v['R_barrel'] - 0.5, s
        assert v['w_key'] < v['D_barrel'] * 0.5, s

        # 7. Dimension map Euclidean distance verification
        for e in dim_entries(v):
            if e['p1'] is not None and e['p2'] is not None:
                dist = math.sqrt(sum((b - a) ** 2 for a, b in zip(e['p1'], e['p2'])))
                assert abs(dist - e['table_value']) < 1e-9, (s, e['symbol'], dist, e['table_value'])

    # 8. Return torque monotonicity
    angles = sorted(RETURN_TORQUE_NM.keys())
    torques = [RETURN_TORQUE_NM[a] for a in angles]
    assert torques == sorted(torques) and abs(RETURN_TORQUE_NM[270] - r0['MR_max_Nm']) < 1e-12

    print('INVARIANTS OK: %d size(s), %d orderable variants, all geometric/kinematic/dimension_map checks passed.' % (
        len(SIZES), len(desigs)))


# ---------------- FreeCAD 1.1 spreadsheet ----------------
def make_sheet(doc):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sh.set('A1', 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (l1-l2: 60-60)')
    sh.set('B2', DEFAULT_SIZE)
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Material (ZD = Zinc die-cast)')
    sh.set('B3', DEFAULT_MATERIAL)
    sh.setAlias('B3', 'Material')
    sh.set('A4', 'Type (L2 = closing spring return, R2 = opening spring return)')
    sh.set('B4', DEFAULT_TYPE)
    sh.setAlias('B4', 'Type')
    sh.set('A5', 'Color / Finish (SW = Black RAL 9005, SR = Silver RAL 9006; non-geometric)')
    sh.set('B5', DEFAULT_COLOR)
    sh.setAlias('B5', 'Color')

    sh.set('A7', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, MR in Nm)')

    def sel(col):
        if len(SIZES) == 1:
            return '%s%d' % (col, T0)
        parts = ['Size == <<%s>> ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])]
        return '(' + ' : '.join(parts) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    dim_rows = [
        ('l1 (overall width flat-open 180 deg)', 'l_1', 'l1'),
        ('l2 (overall hinge length along pivot axis)', 'l_2', 'l2'),
        ('d (mounting cylindrical through-bore for DIN 7991 M8)', 'd_bore', 'd'),
        ('h1 (overall height, mounting face to barrel crest)', 'h_1', 'h1'),
        ('h2 (flat outer leaf wing thickness)', 'h_2', 'h2'),
        ('h3 (pivot axis offset from flat mounting face)', 'h_3', 'h3'),
        ('l3 (flat outer wing width per leaf)', 'l_3', 'l3'),
        ('m1 (mounting hole spacing across pivot axis, flat-open)', 'm_1', 'm1'),
        ('m2 (mounting hole spacing along pivot axis)', 'm_2', 'm2'),
        ('MR_max (max spring return torque at 270 deg, Nm +/-10%)', 'MR_max', 'MR_max_Nm'),
    ]
    r = 8
    for lab, al, col in dim_rows:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % r, al)
        r += 1

    sh.set('A%d' % r, 'Free starting angle (deg relative to flat-open: -90 for L2, +180 for R2)')
    sh.set('B%d' % r, '=Type == <<L2>> ? -90 : 180')
    sh.setAlias('B%d' % r, 'angle_free_deg')
    r += 1

    r = 21
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for name, expr, desc in DERIVED:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (not numerically dimensioned in catalog; estimated)')
    r += 1
    for name, expr, desc in ASSUME:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 437.3 (mm, Nm) - applies to all Type (L2/R2) and Color (SW/SR) options')
    headers = ['Size', 'l1', 'l2', 'd', 'h1', 'h2', 'h3', 'l3', 'm1', 'm2', 'MR_max_Nm']
    for col_ch, h in zip('ABCDEFGHIJK', headers):
        sh.set('%s%d' % (col_ch, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col_ch in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col_ch, T0 + i), val if isinstance(val, str) else ('%g' % val))

    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'SPECIFICATION & PERFORMANCE DATA (non-geometric)')
    r += 1
    meta = [
        ('Body material', 'Zinc die-cast (ZD), powder coated textured (SW Black RAL 9005 / SR Silver RAL 9006)'),
        ('Spring guide / cover cap', 'Plastic Technopolymer (Polyacetal POM), temperature resistant up to 80 C'),
        ('Torsion spring', 'Spring steel, 100000 endurance cycles'),
        ('Return torque MR (+/-10%)', '0 deg: 0.25 Nm; 90 deg: 0.50 Nm; 180 deg: 0.75 Nm; 270 deg: 1.00 Nm'),
        ('Published weight', '0.324 lbs (~147 g)'),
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


def add_countersunk_holes(body, side_sign, v):
    """Add 2 DIN 7991 M8 countersunk mounting holes on one leaf (countersinks open on +Z face Z = h2)."""
    s = '' if side_sign > 0 else '-'
    # Cylindrical through-bores d = 8.3 mm
    sk_bore = body.newObject('Sketcher::SketchObject', 'SkMountBores')
    sk_bore.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_bore.MapMode = 'FlatFace'
    for ys in ('', '-'):
        cx_e, cy_e = s + 'x_hole', ys + 'y_hole'
        g = sk_bore.addGeometry(Part.Circle(V(ev(cx_e, v), ev(cy_e, v), 0), V(0, 0, 1), v['d_bore'] / 2.0))
        cons_point(sk_bore, g, 3, cx_e, cy_e)
        ci = sk_bore.addConstraint(Sketcher.Constraint('Diameter', g, v['d_bore']))
        sk_bore.setExpression('Constraints[%d]' % ci, fc_expr('d_bore'))
    pocket_through(body, 'MountingBores_d', sk_bore)

    # 90-deg conical countersinks opening on front face Z = h2 (two grooves about local hole axes via XZ sketches)
    for idx, ys in enumerate(('', '-')):
        y_expr = ys + 'y_hole'
        # XZ_Plane normal is -Y in FreeCAD, so AttachmentOffset.Base.z moves along -Y!
        # Use negated y_expr for AttachmentOffset.Base.z so sketch sits at Y = +y_hole / -y_hole.
        zoff_expr = ('-' + y_expr) if not y_expr.startswith('-') else y_expr[1:]
        sk_csk = body.newObject('Sketcher::SketchObject', 'SkCountersink_%d' % (idx + 1))
        sk_csk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
        sk_csk.MapMode = 'FlatFace'
        sk_csk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff_expr, v)), App.Rotation())
        sk_csk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff_expr))

        # Construction axis line along Z at X = side_sign * x_hole
        xh_e = s + 'x_hole'
        xh_val = ev(xh_e, v)
        ga = sk_csk.addGeometry(Part.LineSegment(V(xh_val, 0.0, 0.0), V(xh_val, v['h_2'] + 1.0, 0.0)), True)
        cons_point(sk_csk, ga, 1, xh_e, '0')
        cons_point(sk_csk, ga, 2, xh_e, 'h_2 + 1')

        # Conical countersink triangle in XZ: from (xh, h2 - h_csk) to (xh + D_csk/2, h2 + 0.2) to (xh, h2 + 0.2)
        verts = [
            (xh_e, 'h_2 - h_csk'),
            (xh_e + ' + d_bore / 2', 'h_2 - h_csk'),
            (xh_e + ' + D_csk / 2 + 0.2', 'h_2 + 0.2'),
            (xh_e, 'h_2 + 0.2'),
        ]
        pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
        gs = [sk_csk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4])) for i in range(4)]
        for i in range(4):
            sk_csk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
            cons_point(sk_csk, gs[i], 1, verts[i][0], verts[i][1])

        grv = body.newObject('PartDesign::Groove', 'Countersink_%d' % (idx + 1))
        grv.Profile = sk_csk
        grv.ReferenceAxis = (sk_csk, ['Axis0'])
        grv.Angle = 360.0
        sk_csk.Visibility = False


# ---------------- component body builders ----------------
def build_double_knuckle_leaf(body, v):
    """Right hinge leaf (grounded): flat outer wing + 2 outer knuckles + barrel bore + key notch + 2 countersunk holes."""
    # 1. Flat outer wing: X in [x_wing_in, l1/2], Y in [-l2/2, +l2/2], Z in [0, h2]
    sk_wing = poly_sketch(
        body, 'SkWing', 'XY_Plane',
        [('x_wing_in', '-l_2 / 2'), ('l_1 / 2', '-l_2 / 2'), ('l_1 / 2', 'l_2 / 2'), ('x_wing_in', 'l_2 / 2')],
        v,
    )
    pad_len(body, 'FlatWing', sk_wing, 'h_2', v)

    # 2. Barrel outer cylinder + leaf-to-barrel bridge for TOP and BOTTOM outer knuckles
    # Note: FreeCAD XZ_Plane has local X = +X, local Y = +Z, normal = -Y.
    # So AttachmentOffset.Base.z = z_off places the sketch at Y = -z_off, and Pad (+normal) extrudes in -Y.
    knuckle_specs = [
        ('Top', '-l_2 / 2', 'l_knuckle_out', False),      # starts at Y = +l2/2, extrudes -Y by l_knuckle_out -> [l2/2 - l_knuckle_out, l2/2]
        ('Bot', 'l_2 / 2', 'l_knuckle_out', True),        # starts at Y = -l2/2, extrudes +Y by l_knuckle_out -> [-l2/2, -l2/2 + l_knuckle_out]
    ]
    for tag, zoff_e, len_e, rev in knuckle_specs:
        # Knuckle cylinder
        sk_cyl = circle_sketch(body, 'SkKnuckleCyl_' + tag, 'XZ_Plane', '0', 'h_3', 'R_barrel', v, zoff=zoff_e)
        pad_len(body, 'KnuckleCyl_' + tag, sk_cyl, len_e, v, reversed_dir=rev)
        # Bridge web joining barrel to flat wing (stays Z >= 0 and X <= x_wing_in for Z > h2)
        sk_br = poly_sketch(
            body, 'SkKnuckleBridge_' + tag, 'XZ_Plane',
            [('0', 'z_barrel_bot'), ('x_wing_in', '0'), ('x_wing_in + 1', '0'),
             ('x_wing_in + 1', 'h_2'), ('x_wing_in', 'h_2'), ('0', 'h_1')],
            v, zoff=zoff_e,
        )
        pad_len(body, 'KnuckleBridge_' + tag, sk_br, len_e, v, reversed_dir=rev)

    # 3. Barrel through-bore along Y at (X = 0, Z = h3)
    sk_bb = circle_sketch(body, 'SkBarrelBore', 'XZ_Plane', '0', 'h_3', 'R_bore', v)
    pocket_through(body, 'BarrelBore', sk_bb)

    # 4. Radial key notch in top outer knuckle end (Y = +l2/2, depth t_cap) for POM cover cap tab
    sk_key = poly_sketch(
        body, 'SkCapKeyNotch', 'XZ_Plane',
        [('0', 'h_3 - w_key / 2'), ('R_bore + l_key', 'h_3 - w_key / 2'),
         ('R_bore + l_key', 'h_3 + w_key / 2'), ('0', 'h_3 + w_key / 2')],
        v, zoff='-l_2 / 2',
    )
    pocket_len(body, 'CapKeyNotch', sk_key, 't_cap', v, reversed_dir=False)

    # 5. Two DIN 7991 M8 countersunk mounting holes
    add_countersunk_holes(body, +1, v)


def build_single_knuckle_leaf(body, v):
    """Left hinge leaf (moving): flat outer wing + 1 central knuckle + barrel bore + 2 countersunk holes."""
    # 1. Flat outer wing: X in [-l1/2, -x_wing_in], Y in [-l2/2, +l2/2], Z in [0, h2]
    sk_wing = poly_sketch(
        body, 'SkWing', 'XY_Plane',
        [('-l_1 / 2', '-l_2 / 2'), ('-x_wing_in', '-l_2 / 2'), ('-x_wing_in', 'l_2 / 2'), ('-l_1 / 2', 'l_2 / 2')],
        v,
    )
    pad_len(body, 'FlatWing', sk_wing, 'h_2', v)

    # 2. Central knuckle cylinder + bridge web, symmetric about Y = 0, length l_knuckle_mid
    sk_cyl = circle_sketch(body, 'SkKnuckleCyl_Mid', 'XZ_Plane', '0', 'h_3', 'R_barrel', v)
    pad_len(body, 'KnuckleCyl_Mid', sk_cyl, 'l_knuckle_mid', v, symmetric=True)

    sk_br = poly_sketch(
        body, 'SkKnuckleBridge_Mid', 'XZ_Plane',
        [('-x_wing_in - 1', '0'), ('-x_wing_in', '0'), ('0', 'z_barrel_bot'),
         ('0', 'h_1'), ('-x_wing_in', 'h_2'), ('-x_wing_in - 1', 'h_2')],
        v,
    )
    pad_len(body, 'KnuckleBridge_Mid', sk_br, 'l_knuckle_mid', v, symmetric=True)

    # 3. Barrel through-bore along Y at (X = 0, Z = h3)
    sk_bb = circle_sketch(body, 'SkBarrelBore', 'XZ_Plane', '0', 'h_3', 'R_bore', v)
    pocket_through(body, 'BarrelBore', sk_bb)

    # 4. Two DIN 7991 M8 countersunk mounting holes
    add_countersunk_holes(body, -1, v)


def build_spring_guide_cover_cap(body, v):
    """POM technopolymer internal spring guide shaft + circular end cover caps + radial key tab."""
    # 1. Central spring guide shaft along Y at (X = 0, Z = h3), spanning full length l2
    sk_shaft = circle_sketch(body, 'SkGuideShaft', 'XZ_Plane', '0', 'h_3', 'R_guide', v)
    pad_len(body, 'GuideShaft', sk_shaft, 'l_2', v, symmetric=True)

    # 2. Top cover cap at Y = +l2/2 (depth t_cap inward in -Y)
    sk_cap_top = circle_sketch(body, 'SkCoverCap_Top', 'XZ_Plane', '0', 'h_3', 'R_bore', v, zoff='-l_2 / 2')
    pad_len(body, 'CoverCap_Top', sk_cap_top, 't_cap', v, reversed_dir=False)

    # 3. Bottom cover cap at Y = -l2/2 (depth t_cap inward in +Y)
    sk_cap_bot = circle_sketch(body, 'SkCoverCap_Bot', 'XZ_Plane', '0', 'h_3', 'R_bore', v, zoff='l_2 / 2')
    pad_len(body, 'CoverCap_Bot', sk_cap_bot, 't_cap', v, reversed_dir=True)

    # 4. Radial key tab on top cover cap engaging DoubleKnuckleLeaf notch (+X)
    sk_tab = poly_sketch(
        body, 'SkKeyTab', 'XZ_Plane',
        [('0', 'h_3 - w_key / 2'), ('R_bore + l_key', 'h_3 - w_key / 2'),
         ('R_bore + l_key', 'h_3 + w_key / 2'), ('0', 'h_3 + w_key / 2')],
        v, zoff='-l_2 / 2',
    )
    pad_len(body, 'KeyTab', sk_tab, 't_cap', v, reversed_dir=False)


def build_torsion_spring(body, v):
    """Internal spring-steel helical torsion spring envelope inside barrel annulus."""
    sk_out = circle_sketch(body, 'SkSpringOuter', 'XZ_Plane', '0', 'h_3', 'R_spring_out', v)
    pad_len(body, 'SpringCoilOuter', sk_out, 'l_spring', v, symmetric=True)

    sk_in = circle_sketch(body, 'SkSpringInner', 'XZ_Plane', '0', 'h_3', 'R_spring_in', v)
    pocket_through(body, 'SpringCoilBore', sk_in)


# ---------------- FreeCAD 1.1 assembly document ----------------
def build_doc():
    doc = App.newDocument('model')
    v = values(DEFAULT_SIZE)
    make_sheet(doc)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    bodies = {}
    specs = [
        ('DoubleKnuckleLeaf', build_double_knuckle_leaf),
        ('SingleKnuckleLeaf', build_single_knuckle_leaf),
        ('SpringGuideCoverCap', build_spring_guide_cover_cap),
        ('TorsionSpring', build_torsion_spring),
    ]
    for bname, fn in specs:
        b = asm.newObject('PartDesign::Body', bname)
        b.Label = bname
        fn(b, v)
        bodies[bname] = b
        doc.recompute()

    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['DoubleKnuckleLeaf'])
    gj.Label = 'Grounded_DoubleKnuckleLeaf'

    fixed_leaf = bodies['DoubleKnuckleLeaf']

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

    add_joint('Fixed_SpringGuideCoverCap', 'Fixed', bodies['SpringGuideCoverCap'])
    add_joint('Fixed_TorsionSpring', 'Fixed', bodies['TorsionSpring'])

    # Revolute joint about model +Y through (0, 0, h3): rotate local Z by -90 deg about X -> local Z = +Y
    hinge_offset = App.Placement(V(0, 0, v['h_3']), App.Rotation(V(1, 0, 0), -90))
    rev = add_joint('Revolute_Hinge', 'Revolute', bodies['SingleKnuckleLeaf'], hinge_offset, 'Sheet.h_3')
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


def set_selectors(doc, size_code, typ, color, material=DEFAULT_MATERIAL):
    sh = doc.getObject('Sheet')
    sh.set('B2', size_code)
    sh.set('B3', material)
    sh.set('B4', typ)
    sh.set('B5', color)
    doc.recompute()
    leaf = doc.getObject('SingleKnuckleLeaf')
    leaf.Placement = App.Placement()
    doc.getObject('Assembly').solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size_code, typ, color, bad)


def pose_hinge(doc, angle_deg, h3):
    """Rotate SingleKnuckleLeaf about pivot axis (X=0, Z=h3, parallel to +Y) and re-solve assembly."""
    leaf = doc.getObject('SingleKnuckleLeaf')
    asm = doc.getObject('Assembly')
    leaf.Placement = App.Placement(V(), App.Rotation(V(0, 1, 0), angle_deg), V(0, 0, h3))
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
        v = values(size_code)
        for typ in TYPES:
            for color in COLORS:
                set_selectors(doc, size_code, typ, color)
                desig = designation(size_code, typ, color)
                stem = file_stem(desig)
                sel = {
                    'Material': DEFAULT_MATERIAL,
                    'Size': size_code,
                    'Type': typ,
                    'Color': color,
                }

                # 1. Main flat-open 180-deg pose (0 deg joint angle)
                step_main = stem + '.step'
                Import.export(bodies_of(doc), os.path.join(variants_dir, step_main))
                index[step_main] = {
                    'designation': desig,
                    'document': 'model.FCStd',
                    'selectors': sel,
                    'state': 'main (flat_open_180, joint angle 0 deg)',
                }
                dmap['sizes'][stem] = dim_entries(v)

                # 2. Type-specific free starting position (0 deg spring angle)
                start_angle = -90.0 if typ == 'L2' else 180.0
                start_tag = 'L2_start_-90deg' if typ == 'L2' else 'R2_start_+180deg'
                pose_hinge(doc, start_angle, v['h_3'])
                step_start = '%s__%s.step' % (stem, start_tag)
                Import.export(bodies_of(doc), os.path.join(variants_dir, step_start))
                index[step_start] = {
                    'designation': desig,
                    'document': 'model.FCStd',
                    'selectors': sel,
                    'state': {'joint': 'Revolute_Hinge', 'value_deg': start_angle},
                    'note': 'free starting position (0 deg spring angle, MR = 0.25 Nm) for Type %s' % typ,
                }

                # 3. Far-end 270-deg spring wind-up limit
                limit_angle = 180.0 if typ == 'L2' else -90.0
                limit_tag = 'L2_limit_+180deg' if typ == 'L2' else 'R2_limit_-90deg'
                pose_hinge(doc, limit_angle, v['h_3'])
                step_limit = '%s__%s.step' % (stem, limit_tag)
                Import.export(bodies_of(doc), os.path.join(variants_dir, step_limit))
                index[step_limit] = {
                    'designation': desig,
                    'document': 'model.FCStd',
                    'selectors': sel,
                    'state': {'joint': 'Revolute_Hinge', 'value_deg': limit_angle},
                    'note': '270 deg spring wind-up limit (MR = 1.00 Nm) for Type %s' % typ,
                }

                # Reset to flat-open
                pose_hinge(doc, 0.0, v['h_3'])

    # Restore default selectors before closing
    set_selectors(doc, DEFAULT_SIZE, DEFAULT_TYPE, DEFAULT_COLOR)

    dmap['motions'] = [
        {
            'name': 'hinge_pivot_270deg',
            'joint': 'Revolute_Hinge',
            'kind': 'angle',
            'min': -90.0,
            'max': 180.0,
            'total_sweep_deg': 270.0,
            'type_specific_free_start_deg': {'L2': -90.0, 'R2': 180.0},
            'source': 'drawing.png (Type L2 and Type R2 motion diagrams), pdf_pages/page-1.png',
        }
    ]
    index['_notes'] = (
        'File names = catalog designation with spaces removed. '
        'External leaf geometry is identical across L2/R2 and SW/SR; Type L2 vs R2 changes the internal '
        'spring return direction and free starting position (-90 deg inward L-shape for L2, +180 deg folded-back stacked for R2). '
        'Color SW (RAL 9005 black) vs SR (RAL 9006 silver) is finish-only.'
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
    parser = argparse.ArgumentParser(description='GN 437.3 FreeCAD 1.1 parametric builder')
    parser.add_argument('--check-invariants', action='store_true',
                        help='Verify table numbers, algebraic relations, and kinematic invariants without FreeCAD')
    parser.add_argument('--mode', choices=['build', 'export', 'all'],
                        default=os.environ.get('GN_MODE', 'all'),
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

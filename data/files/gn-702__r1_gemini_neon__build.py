# GN 702 Stop Latches (Types A, B, C; Colors SW, RS, OS) - library entry generator.
#
# Usage:
#   python3 build.py --check-invariants   (plain Python, no FreeCAD required; verifies all tables & math)
#   freecadcmd build.py                   (builds model_A.FCStd, model_B.FCStd, model_C.FCStd & model.FCStd,
#                                          exports variants/*.step, component STLs, variants/index.json,
#                                          and dimension_map.json)
#
# Environment / mode:
#   Optional work/mode.txt or GN_MODE env var: build | export | all (default: all).

import os
import sys
import re
import json
import math
import shutil

try:
    import FreeCAD as App
    import Part
    import Sketcher
    HAS_FREECAD = True
    V = App.Vector
except ImportError:
    App = Part = Sketcher = None
    HAS_FREECAD = False
    V = None

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'family.json')) and os.path.exists(os.path.join(os.getcwd(), 'family.json')):
    HERE = os.getcwd()

_mode_file = os.path.join(HERE, 'work', 'mode.txt')
if os.path.exists(_mode_file):
    MODE = open(_mode_file).read().strip()
else:
    MODE = os.environ.get('GN_MODE', 'all').strip() or 'all'

# ---------------- catalog table (family.json / pdf_pages/page-1.png, millimetres) ----------------
COLS = ['d', 'r', 'b', 'l1', 'l2', 'l3', 'l4']
RAW = """17|40|10|5.5|16.5|21.5|11
17|55|10|5.5|16.5|21.5|11"""

TABLE = []
for _line in RAW.splitlines():
    _parts = _line.split('|')
    TABLE.append({k: float(val) for k, val in zip(COLS, _parts)})

SIZES = [int(row['r']) for row in TABLE]  # Lever radius r: 40 or 55 mm (d is fixed at 17 mm)
TYPES = ['A', 'B', 'C']
COLORS = ['SW', 'RS', 'OS']
DEFAULT_SIZE = 40
DEFAULT_COLOR = 'SW'
INDEX_ANGLE_DEG = 90.0

# Spreadsheet alias for each catalog symbol (avoid cell-address & single-letter collisions)
SYM_ALIAS = {
    'd': 'd_',
    'r': 'r_',
    'b': 'b_',
    'l1': 'l_1',
    'l2': 'l_2',
    'l3': 'l_3',
    'l4': 'l_4',
}
TCOL = {
    'd': 'A', 'r': 'B', 'b': 'C', 'l1': 'D', 'l2': 'E', 'l3': 'F', 'l4': 'G',
}

# Fixed catalog dimensions from drawing.png / family.json (mm, deg)
FIXED_DIMS = [
    ('clear_tip', 0.5, 'Rear clearance between raised lever tip and mounting plane Z=0 (l1+l2-l3)'),
    ('index_angle', INDEX_ANGLE_DEG, 'Indexing step angle (deg, 4x90 deg over 360 deg continuous rotation)'),
    ('flange_L', 45.0, 'Type A screw-on flange length (along Y, perpendicular to 0 deg lever)'),
    ('flange_W', 20.0, 'Type A screw-on flange width (along X)'),
    ('flange_pitch', 32.0, 'Type A mounting hole center-to-center spacing (along Y, symmetric +/-16)'),
    ('flange_bore_d', 5.3, 'Type A mounting through-hole diameter (2x, countersunk for DIN 7991-M5)'),
    ('hex_AF_B', 17.0, 'Type B hex base across flats (A/F 17)'),
    ('tap_d_B', 8.0, 'Type B central tapped hole nominal thread diameter (M8)'),
    ('tap_depth_B', 9.0, 'Type B central M8 tapped hole depth from rear mounting face Z=0'),
    ('pin_d_B', 2.0, 'Type B anti-rotation pin bore diameter (2 H11)'),
    ('pin_depth_B', 4.0, 'Type B anti-rotation pin bore depth from rear mounting face Z=0'),
    ('pin_offset_B', 7.0, 'Type B anti-rotation pin bore radial offset from rotation axis (-X vertex)'),
    ('stud_d_C', 16.0, 'Type C external thread major diameter (M16x1)'),
    ('stud_pitch_C', 1.0, 'Type C external thread pitch (M16x1 fine thread)'),
    ('stud_len_C', 9.0, 'Type C external threaded stud length below rear mounting face Z=0'),
    ('stud_flat_C', 14.0, 'Type C anti-rotation flats across opposite flats (square 14)'),
    ('nut_AF_C', 19.0, 'Type C thin hex nut across flats (A/F 19)'),
    ('nut_h_C', 3.0, 'Type C thin hex nut thickness'),
]

# ---------------- derived & assumed dimensions (Python syntax on Sheet aliases) ----------------
DERIVED = [
    ('z_front', 'l_1 + l_2', 'frontmost face Z of stop latch hub and lever arm'),
    ('z_tip_rear', 'l_1 + l_2 - l_3', 'rear face Z of raised lever tip (equals 0.5 mm clearance to Z=0)'),
    ('x_tip_start', 'r_ - l_4', 'radial X start of flat raised grip tip'),
    ('R_hex_B', 'hex_AF_B / (2 * cos(30))', 'circumradius of Type B A/F 17 hex base'),
    ('R_hex_C', 'nut_AF_C / (2 * cos(30))', 'circumradius of Type C A/F 19 hex nut'),
    ('ch_hex_B', '(R_hex_B - hex_AF_B / 2) * tan(30)', '30 deg washer-face corner chamfer depth on Type B hex base'),
    ('ch_hex_C', '(R_hex_C - nut_AF_C / 2) * tan(30)', '30 deg washer-face corner chamfer depth on Type C hex nut'),
    ('l_nut_travel_C', 'stud_len_C - nut_h_C', 'available axial clamping travel of Type C hex nut along M16x1 stud'),
]

ASSUME = [
    ('r_flange_corner', '4.0', 'Type A 45x20 flange corner fillet radius (undimensioned)'),
    ('d_csk_A', '10.0', 'Type A DIN 7991-M5 countersink outer diameter on front face Z=l1'),
    ('h_csk_A', '(d_csk_A - flange_bore_d) / 2', 'Type A 90 deg countersink axial depth from front face Z=l1'),
    ('d_tap_drill_B', '6.8', 'Type B ISO M8x1.25 tap drill diameter for central tapped hole'),
    ('d_spindle_B', '11.8', 'Type B internal stationary indexing spindle OD housing 9 mm M8 tapped hole'),
    ('h_spindle_B', '11.5', 'Type B internal stationary spindle top Z (2.5 mm solid cap above 9 mm hole)'),
    ('d_hub_bore', '12.2', 'Stop latch hub internal bore diameter (clears Type B spindle with 0.2 mm radial gap)'),
    ('z_hub_bore_top', '12.0', 'Stop latch hub internal bore top Z (clears Type B spindle with 0.5 mm axial gap)'),
    ('d_collar_C', 'd_', 'Type C l1 cylindrical collar outer diameter (visually matches hub d=17)'),
    ('ch_stud_C', '0.8', 'Type C M16x1 external stud bottom lead-in chamfer'),
    ('z_nut_mid_C', '-stud_len_C / 2', 'Type C nominal Z center of hex nut along M16x1 stud'),
    ('t_arm', '7.5', 'Stop latch thinned middle arm axial thickness (recessed forward from Z=0)'),
    ('l_ramp', '8.0', 'Stop latch ramp horizontal length transitioning from middle arm to raised tip'),
    ('p_rib', '2.0', 'Pitch of the 4 lateral grip grooves on each side of the raised lever tip'),
    ('w_rib', '0.8', 'Width of each lateral grip groove on the raised lever tip'),
    ('d_rib', '0.4', 'Depth of each lateral grip groove on each lateral face of the raised tip'),
]

# Dynamic catalog table row computation (never overlaps derived/assumed rows!)
CURRENT_ROWS = [
    ('d (stop latch hub outer diameter)', 'd_', 'd'),
    ('r (lever radius from rotation axis to outer tip edge)', 'r_', 'r'),
    ('b (lever arm width)', 'b_', 'b'),
    ('l1 (stationary base/flange/collar thickness, approx.)', 'l_1', 'l1'),
    ('l2 (stop latch hub height from base parting face to front face)', 'l_2', 'l2'),
    ('l3 (stop latch height at raised grip tip, min.)', 'l_3', 'l3'),
    ('l4 (stop latch raised grip tip radial length)', 'l_4', 'l4'),
]

IFACE_ROWS = [
    ('hub outer diameter d', 'iface_hub_d', 'd_'),
    ('lever radius r (40 or 55 mm)', 'iface_lever_r', 'r_'),
    ('lever arm width b', 'iface_lever_b', 'b_'),
    ('base thickness l1 (Z=0 to parting face)', 'iface_base_l1', 'l_1'),
    ('overall axial height l1 + l2 (Z=0 to lever front)', 'iface_overall_h', 'z_front'),
    ('raised tip rear clearance to mounting plane Z=0', 'iface_tip_clear', 'z_tip_rear'),
    ('indexing step angle (4x90 deg over 360 deg)', 'iface_index_angle', 'index_angle'),
]

# Exact row layout planner so T0 is ALWAYS dynamically below all preceding blocks
_ROW_SELECTORS_END = 4
_ROW_CURRENT_HDR = 6
_ROW_CURRENT_END = _ROW_CURRENT_HDR + len(CURRENT_ROWS)
_ROW_FIXED_HDR = _ROW_CURRENT_END + 2
_ROW_FIXED_END = _ROW_FIXED_HDR + len(FIXED_DIMS)
_ROW_IFACE_HDR = _ROW_FIXED_END + 2
_ROW_IFACE_END = _ROW_IFACE_HDR + len(IFACE_ROWS)
_ROW_DERIVED_HDR = _ROW_IFACE_END + 2
_ROW_DERIVED_END = _ROW_DERIVED_HDR + len(DERIVED)
_ROW_ASSUME_HDR = _ROW_DERIVED_END + 2
_ROW_ASSUME_END = _ROW_ASSUME_HDR + len(ASSUME)
T0 = _ROW_ASSUME_END + 4  # 2 blank/header rows (T0-2 title, T0-1 col headers), data starts at T0

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def row_of(size):
    matches = [row for row in TABLE if int(row['r']) == int(size)]
    if not matches:
        raise ValueError('Unknown GN 702 size r=%r (valid: %s)' % (size, SIZES))
    return matches[0]


def values(size):
    row = row_of(size)
    v = {
        'd_': row['d'],
        'r_': row['r'],
        'b_': row['b'],
        'l_1': row['l1'],
        'l_2': row['l2'],
        'l_3': row['l3'],
        'l_4': row['l4'],
    }
    for name, val, _ in FIXED_DIMS:
        v[name] = float(val)
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


def fc_expr(e):
    """Convert Python expression on Sheet aliases into a FreeCAD expression on Sheet."""
    e = e.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        e,
    )


def ev(e, v):
    return eval(e, dict(EXPR_FUNCS), dict(v))


# ---------------- invariant checks (works in plain Python without FreeCAD) ----------------
def check_invariants(verbose=False):
    # 1. Spreadsheet row layout non-overlap check
    assert _ROW_ASSUME_END < T0 - 2, (_ROW_ASSUME_END, T0)

    # 2. Alias collision check (no cell-address patterns like A1, D1, L1, R2)
    all_aliases = (
        ['Size', 'Type', 'Color']
        + [al for _, al, _ in CURRENT_ROWS]
        + [n for n, _, _ in FIXED_DIMS]
        + [al for _, al, _ in IFACE_ROWS]
        + [n for n, _, _ in DERIVED]
        + [n for n, _, _ in ASSUME]
    )
    assert len(all_aliases) == len(set(all_aliases)), 'Duplicate spreadsheet aliases found!'
    cell_re = re.compile(r'^[A-Za-z]{1,2}[0-9]+$')
    for al in all_aliases:
        assert not cell_re.match(al), 'Alias %r collides with a spreadsheet cell address!' % al

    # 3. Cross-check catalog table against family.json if present
    fam_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fam_path):
        with open(fam_path, 'r') as f:
            fam = json.load(f)
        fam_rows = fam['table']['rows']
        assert len(fam_rows) == len(TABLE), (len(fam_rows), len(TABLE))
        for fr, tr in zip(fam_rows, TABLE):
            for k in COLS:
                assert float(fr[k]) == tr[k], (k, fr[k], tr[k])

    # 4. Verify algebraic relations, clearances, and kinematics for every (size, type)
    for s in SIZES:
        v = values(s)
        # Dimension chain: l1 + l2 - l3 == 0.5 mm clearance
        assert abs(v['z_front'] - (v['l_1'] + v['l_2'])) < 1e-9, s
        assert abs(v['z_tip_rear'] - v['clear_tip']) < 1e-9, (s, v['z_tip_rear'], v['clear_tip'])
        assert abs(v['z_tip_rear'] - 0.5) < 1e-9, (s, v['z_tip_rear'])

        # Lever geometry & clearances
        assert v['d_'] > v['b_'] > 0, s
        assert v['x_tip_start'] == v['r_'] - v['l_4'] > v['d_'] / 2.0 + v['l_ramp'] + 2.0, s
        z_arm_rear = v['z_front'] - v['t_arm']
        assert v['l_1'] < z_arm_rear < v['z_front'], (s, z_arm_rear)
        assert z_arm_rear > v['z_tip_rear'] + 5.0, (s, z_arm_rear, v['z_tip_rear'])

        # 4 lateral grip grooves fit inside l4 raised tip with margin
        rib_span = 3.0 * v['p_rib'] + v['w_rib']
        assert rib_span < v['l_4'] - 2.0, (s, rib_span, v['l_4'])
        assert v['b_'] - 2.0 * v['d_rib'] > 5.0, (s, v['b_'], v['d_rib'])

        # Type A flange & countersunk bores
        assert v['flange_L'] > v['flange_pitch'] + v['d_csk_A'] + 1.0, s
        assert v['flange_W'] > v['d_csk_A'] + 2.0, s
        assert v['flange_pitch'] / 2.0 - v['d_csk_A'] / 2.0 > v['d_'] / 2.0 + 1.0, s  # clears hub
        assert 0 < v['h_csk_A'] < v['l_1'] - 1.0, (s, v['h_csk_A'], v['l_1'])
        assert 0 < v['r_flange_corner'] < v['flange_W'] / 2.0, s

        # Type B hex base, M8 tapped hole, internal spindle, and Ø2 H11 pin bore
        assert v['R_hex_B'] > v['hex_AF_B'] / 2.0 > v['pin_offset_B'] + v['pin_d_B'] / 2.0, s
        assert v['R_hex_B'] - (v['pin_offset_B'] + v['pin_d_B'] / 2.0) > 1.5, s  # vertex wall
        assert v['pin_offset_B'] - v['pin_d_B'] / 2.0 > v['tap_d_B'] / 2.0 + 1.5, s  # inner wall
        assert v['pin_depth_B'] < v['l_1'] - 0.5, (s, v['pin_depth_B'], v['l_1'])
        assert v['tap_depth_B'] > v['l_1'], s  # requires internal spindle
        assert v['h_spindle_B'] > v['tap_depth_B'] + 1.5, (s, v['h_spindle_B'], v['tap_depth_B'])
        assert v['d_tap_drill_B'] < v['tap_d_B'] < v['d_spindle_B'] < v['d_hub_bore'] < v['d_'], s
        assert v['h_spindle_B'] < v['z_hub_bore_top'] < v['z_front'] - 5.0, s
        ch_hex_B_ext = (v['R_hex_B'] + 0.5 - v['hex_AF_B'] / 2.0) * math.tan(math.radians(30.0))
        assert 0 < 2.0 * ch_hex_B_ext < v['l_1'], (s, ch_hex_B_ext, v['l_1'])

        # Type C externally threaded base & hex nut
        assert v['stud_flat_C'] < v['stud_d_C'] < v['d_collar_C'] < v['nut_AF_C'], s
        assert (v['stud_flat_C'] / 2.0) * math.sqrt(2.0) > v['stud_d_C'] / 2.0, s  # 4 flats intersect Ø16
        assert v['l_nut_travel_C'] > 2.0, (s, v['l_nut_travel_C'])
        z_nut_bot = v['z_nut_mid_C'] - v['nut_h_C'] / 2.0
        z_nut_top = v['z_nut_mid_C'] + v['nut_h_C'] / 2.0
        assert z_nut_bot > -v['stud_len_C'] + v['ch_stud_C'], (s, z_nut_bot)
        assert z_nut_top < 0.0, (s, z_nut_top)
        ch_hex_C_ext = (v['R_hex_C'] + 0.5 - v['nut_AF_C'] / 2.0) * math.tan(math.radians(30.0))
        assert 0 < 2.0 * ch_hex_C_ext < v['nut_h_C'], (s, ch_hex_C_ext, v['nut_h_C'])

    if verbose:
        print(
            'GN 702 invariant checks PASSED for all sizes r=%s, types=%s, colors=%s (catalog table at row T0=%d)'
            % (SIZES, TYPES, COLORS, T0)
        )
        for s in SIZES:
            v = values(s)
            print(
                '  d=%g, r=%g: b=%g, l1=%g, l2=%g, l3=%g (clear=%.2f), l4=%g, '
                'R_hex_B=%.2f, R_hex_C=%.2f, x_tip_start=%g, z_front=%g'
                % (
                    v['d_'], v['r_'], v['b_'], v['l_1'], v['l_2'], v['l_3'], v['z_tip_rear'],
                    v['l_4'], v['R_hex_B'], v['R_hex_C'], v['x_tip_start'], v['z_front'],
                )
            )


# ---------------- spreadsheet ----------------
def make_sheet(doc, typ):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'

    sh.set('A1', 'SELECTORS (change Size/Color, then Recompute; Assembly re-solves on recompute of joints)')
    sh.set('A2', 'Size (lever radius r: 40 or 55 mm; hub diameter d is fixed at 17 mm)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')

    sh.set('A3', 'Type (fixed per document: A = screw-on flange, B = tapped hole, C = external thread + hex nut)')
    sh.set('B3', typ)
    sh.setAlias('B3', 'Type')

    sh.set('A4', 'Color (SW = Black RAL 9005, RS = Red RAL 3000, OS = Orange RAL 2004; non-geometric)')
    sh.set('B4', DEFAULT_COLOR)
    sh.setAlias('B4', 'Color')

    def sel(col):
        return '(' + ' : '.join(
            'Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])
        ) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    # Current dimensions block
    r = _ROW_CURRENT_HDR
    sh.set('A%d' % r, 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm)')
    r += 1
    for lab, al, col in CURRENT_ROWS:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % r, al)
        r += 1
    assert r - 1 == _ROW_CURRENT_END, (r - 1, _ROW_CURRENT_END)

    # Fixed dimensions block
    r = _ROW_FIXED_HDR
    sh.set('A%d' % r, 'FIXED CATALOG DIMENSIONS (mm, deg; constant across r=40 and r=55)')
    r += 1
    for name, val, desc in FIXED_DIMS:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '%g' % val)
        sh.setAlias('B%d' % r, name)
        r += 1
    assert r - 1 == _ROW_FIXED_END, (r - 1, _ROW_FIXED_END)

    # Interface block
    r = _ROW_IFACE_HDR
    sh.set('A%d' % r, 'INTERFACE (design-around values; Z=0 is rear mounting plane, +Z is lever front)')
    r += 1
    for lab, al, src in IFACE_ROWS:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + src)
        sh.setAlias('B%d' % r, al)
        r += 1
    assert r - 1 == _ROW_IFACE_END, (r - 1, _ROW_IFACE_END)

    # Derived block
    r = _ROW_DERIVED_HDR
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for n, e, desc in DERIVED:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, n)
        r += 1
    assert r - 1 == _ROW_DERIVED_END, (r - 1, _ROW_DERIVED_END)

    # Assumptions block
    r = _ROW_ASSUME_HDR
    sh.set('A%d' % r, 'ASSUMPTIONS (undimensioned features estimated proportionally from drawing & photo)')
    r += 1
    for n, e, desc in ASSUME:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, n)
        r += 1
    assert r - 1 == _ROW_ASSUME_END, (r - 1, _ROW_ASSUME_END)
    assert r <= T0 - 2, (r, T0)

    # Catalog table (dynamically positioned at T0 below all derived/assumed rows)
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 702 (mm) - valid for Types A/B/C and Colors SW/RS/OS')
    for col_letter, h in zip('ABCDEFG', COLS):
        sh.set('%s%d' % (col_letter, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col in TCOL.items():
            sh.set('%s%d' % (col, T0 + i), '%g' % row[key])

    # Materials & metadata (data only)
    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'MATERIALS & METADATA (data only, drive no geometry)')
    r += 1
    mats = [
        ('Stop latch (lever/handle)', 'Zinc die-cast, powder coated textured finish (SW/RS/OS)'),
        ('Screw-on flange (Type A)', 'Zinc die-cast, powder coated black, matte finish'),
        ('Hex base / Indexing mechanism (Type B)', 'Steel zinc plated blue passivated / Plastic'),
        ('Externally threaded base (Type C)', 'Steel zinc plated blue passivated / Plastic'),
        ('Hex nut (Type C, included)', 'M16x1, A/F 19, thickness 3 mm, Steel zinc plated'),
        ('Indexing mechanism (internal)', '4x90 deg detent/spring mechanism (internal, non-rigid, omitted)'),
        ('Symbol to alias mapping', '; '.join('%s->%s' % kv for kv in SYM_ALIAS.items())),
    ]
    for k, val in mats:
        sh.set('A%d' % r, k)
        sh.set('B%d' % r, val)
        r += 1

    return sh


# ---------------- sketch & feature helpers ----------------
def plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def cons_point(sk, g, p, xe, ye, v=None):
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1))
        return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        val = ev(xe, v) if v is not None else 1.0
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, val))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(xe))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        val = ev(ye, v) if v is not None else 1.0
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, val))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(ye))


def profile_into(sk, verts, v):
    """Add a closed polygon to an existing sketch, every vertex fully constrained by expressions."""
    n = len(verts)
    pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
    gs = []
    for i in range(n):
        gs.append(sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])))
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1], v)
    return gs


def poly_sketch(body, name, role, verts, v, zoff=None):
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    profile_into(sk, verts, v)
    return sk


def circle_sketch(body, name, role, cx_expr, cy_expr, r_expr, v, zoff=None):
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


def rounded_rect_sketch(body, name, role, w_expr, h_expr, r_expr, v, zoff=None):
    """Centered rounded rectangle on XY_Plane with exact 0-DOF constraints.
    For each ArcOfCircle, both endpoints are constrained via Coincident (4 DOF) and ONLY Radius (1 DOF)
    is constrained (never center cx, cy), avoiding over-constraining."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))

    hx = '(%s) / 2' % w_expr
    hy = '(%s) / 2' % h_expr
    ix = '(%s) / 2 - (%s)' % (w_expr, r_expr)
    iy = '(%s) / 2 - (%s)' % (h_expr, r_expr)

    w_v, h_v, r_v = ev(w_expr, v), ev(h_expr, v), ev(r_expr, v)
    hx_v, hy_v = w_v / 2.0, h_v / 2.0
    ix_v, iy_v = hx_v - r_v, hy_v - r_v

    # 8 vertices CCW starting at bottom-right straight end, alternating line -> arc -> line -> arc
    # Lines: right (TR_start..BR_end?), let's order cleanly CCW:
    # L0 (bottom): (-ix, -hy) -> (+ix, -hy)
    # A0 (BR):     center (+ix, -iy), -pi/2 -> 0
    # L1 (right):  (+hx, -iy) -> (+hx, +iy)
    # A1 (TR):     center (+ix, +iy), 0 -> pi/2
    # L2 (top):    (+ix, +hy) -> (-ix, +hy)
    # A2 (TL):     center (-ix, +iy), pi/2 -> pi
    # L3 (left):   (-hx, +iy) -> (-hx, -iy)
    # A3 (BL):     center (-ix, -iy), pi -> 3*pi/2
    l0 = sk.addGeometry(Part.LineSegment(V(-ix_v, -hy_v, 0), V(ix_v, -hy_v, 0)))
    a0 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(ix_v, -iy_v, 0), V(0, 0, 1), r_v), -math.pi / 2.0, 0.0))
    l1 = sk.addGeometry(Part.LineSegment(V(hx_v, -iy_v, 0), V(hx_v, iy_v, 0)))
    a1 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(ix_v, iy_v, 0), V(0, 0, 1), r_v), 0.0, math.pi / 2.0))
    l2 = sk.addGeometry(Part.LineSegment(V(ix_v, hy_v, 0), V(-ix_v, hy_v, 0)))
    a2 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(-ix_v, iy_v, 0), V(0, 0, 1), r_v), math.pi / 2.0, math.pi))
    l3 = sk.addGeometry(Part.LineSegment(V(-hx_v, iy_v, 0), V(-hx_v, -iy_v, 0)))
    a3 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(-ix_v, -iy_v, 0), V(0, 0, 1), r_v), math.pi, 1.5 * math.pi))

    chain = [l0, a0, l1, a1, l2, a2, l3, a3]
    for i in range(8):
        sk.addConstraint(Sketcher.Constraint('Coincident', chain[i - 1], 2, chain[i], 1))

    # Constrain the 8 line endpoints (fixes both endpoints of every arc = 4 DOF per arc)
    cons_point(sk, l0, 1, '-(%s)' % ix, '-(%s)' % hy, v)
    cons_point(sk, l0, 2, ix, '-(%s)' % hy, v)
    cons_point(sk, l1, 1, hx, '-(%s)' % iy, v)
    cons_point(sk, l1, 2, hx, iy, v)
    cons_point(sk, l2, 1, ix, hy, v)
    cons_point(sk, l2, 2, '-(%s)' % ix, hy, v)
    cons_point(sk, l3, 1, '-(%s)' % hx, iy, v)
    cons_point(sk, l3, 2, '-(%s)' % hx, '-(%s)' % iy, v)

    # Constrain ONLY Radius on each arc (1 DOF per arc -> exact 0 DOF total)
    for ag in (a0, a1, a2, a3):
        ci = sk.addConstraint(Sketcher.Constraint('Radius', ag, r_v))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(r_expr))

    return sk


def hex_verts(af_expr, r_hex_expr):
    """Regular hexagon centered at origin, flats parallel to X (y = +/-AF/2), vertices at x = +/-R_hex."""
    return [
        (r_hex_expr, '0'),
        ('(%s) / 2' % r_hex_expr, '(%s) / 2' % af_expr),
        ('-(%s) / 2' % r_hex_expr, '(%s) / 2' % af_expr),
        ('-(%s)' % r_hex_expr, '0'),
        ('-(%s) / 2' % r_hex_expr, '-(%s) / 2' % af_expr),
        ('(%s) / 2' % r_hex_expr, '-(%s) / 2' % af_expr),
    ]


def hex_chamfer_sketch(body, name, af_expr, r_hex_expr, z_bot_expr, z_top_expr, v):
    """XZ_Plane sketch with two triangles cutting 30 deg washer-face chamfers on hex corners."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'
    x_in = '(%s) / 2' % af_expr
    x_out = '(%s) + 0.5' % r_hex_expr
    drop = '((%s) + 0.5 - (%s) / 2) * tan(30)' % (r_hex_expr, af_expr)
    top_tri = [
        (x_in, z_top_expr),
        (x_out, z_top_expr),
        (x_out, '(%s) - %s' % (z_top_expr, drop)),
    ]
    bot_tri = [
        (x_in, z_bot_expr),
        (x_out, '(%s) + %s' % (z_bot_expr, drop)),
        (x_out, z_bot_expr),
    ]
    profile_into(sk, top_tri, v)
    profile_into(sk, bot_tri, v)
    return sk


def revolve(body, name, sk, axis='V_Axis', sub=False):
    f = body.newObject('PartDesign::Groove' if sub else 'PartDesign::Revolution', name)
    f.Profile = sk
    f.ReferenceAxis = (sk, [axis])
    f.Angle = 360.0
    sk.Visibility = False
    return f


def pad(body, name, sk, length_expr, v, symmetric=False, reversed_=False):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    if symmetric:
        if 'SideType' in f.PropertiesList:
            f.SideType = 'Symmetric'
        else:
            f.Midplane = True
    if reversed_:
        f.Reversed = True
    sk.Visibility = False
    return f


def pocket(body, name, sk, length_expr, v, reversed_=False):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    if reversed_:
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


# ---------------- rigid component bodies ----------------
def build_base_A(body, v):
    """Type A stationary base: 45 x 20 mm rounded-corner screw-on flange (thickness l1 = 5.5 mm,
    length along Y, width along X), with 2 countersunk mounting bores (Ø5.3 through, DIN 7991-M5
    90 deg countersinks opening on front face Z = l1, SAME side as lever) at y = +/-16 mm."""
    # 1. Rounded rectangular flange (Z = 0..l1)
    sk_fl = rounded_rect_sketch(body, 'SkFlangeA', 'XY_Plane', 'flange_W', 'flange_L', 'r_flange_corner', v)
    pad(body, 'FlangePadA', sk_fl, 'l_1', v)

    # 2. Two Ø5.3 mm through-bores at (0, +flange_pitch/2) and (0, -flange_pitch/2)
    sk_holes = body.newObject('Sketcher::SketchObject', 'SkMountingBoresA')
    sk_holes.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_holes.MapMode = 'FlatFace'
    rad_v = ev('flange_bore_d / 2', v)
    for sign, y_expr in [(1.0, 'flange_pitch / 2'), (-1.0, '-flange_pitch / 2')]:
        g = sk_holes.addGeometry(Part.Circle(V(0.0, sign * ev('flange_pitch / 2', v), 0.0), V(0, 0, 1), rad_v))
        cons_point(sk_holes, g, 3, '0', y_expr)
        ci = sk_holes.addConstraint(Sketcher.Constraint('Radius', g, rad_v))
        sk_holes.setExpression('Constraints[%d]' % ci, fc_expr('flange_bore_d / 2'))
    pocket_through(body, 'MountingBoresA', sk_holes)

    # 3. Two 90 deg conical countersinks (DIN 7991-M5, Ø10.0 at front face Z = l1, tapering to Ø5.3 at Z = l1 - h_csk_A)
    # Revolved around local axis at y = +/-flange_pitch/2 using YZ_Plane sketches with Groove?
    # Even simpler and zero-axis-hassle: additive/subtractive Loft between Ø10.0 circle at Z=l1+0.01 and Ø5.3 circle at Z=l1-h_csk_A!
    # Wait: SubtractiveLoft requires 2 separate sketches per hole; let's check both holes cleanly.
    for tag, y_expr in [('Pos', 'flange_pitch / 2'), ('Neg', '-flange_pitch / 2')]:
        sk_top = circle_sketch(
            body, 'SkCskTop_' + tag, 'XY_Plane', '0', y_expr, 'd_csk_A / 2 + 0.05', v, zoff='l_1 + 0.05'
        )
        sk_bot = circle_sketch(
            body, 'SkCskBot_' + tag, 'XY_Plane', '0', y_expr, 'flange_bore_d / 2', v, zoff='l_1 - h_csk_A'
        )
        loft = body.newObject('PartDesign::SubtractiveLoft', 'Countersink_' + tag)
        loft.Profile = sk_top
        loft.Sections = [sk_bot]
        sk_top.Visibility = False
        sk_bot.Visibility = False


def build_base_B(body, v):
    """Type B stationary base: A/F 17 hex flange (thickness l1 = 5.5 mm, flats parallel to X,
    vertices on X) + internal coaxial indexing spindle (OD d_spindle_B, Z = l1..h_spindle_B)
    housing the central M8x9 tapped hole, plus 1 Ø2 H11 x 4 anti-rotation pin bore at (-7, 0)
    (180 deg opposite the 0 deg lever arm, aligned with the -X hex vertex). Both bores open on
    the rear mounting face Z = 0 (OPPOSITE side from lever)."""
    # 1. A/F 17 hex flange (Z = 0..l1)
    sk_hex = poly_sketch(body, 'SkHexBaseB', 'XY_Plane', hex_verts('hex_AF_B', 'R_hex_B'), v)
    pad(body, 'HexBaseB', sk_hex, 'l_1', v)

    # 2. 30 deg washer-face chamfers on hex base corners
    sk_ch = hex_chamfer_sketch(body, 'SkHexChamfersB', 'hex_AF_B', 'R_hex_B', '0', 'l_1', v)
    revolve(body, 'HexChamfersB', sk_ch, 'V_Axis', sub=True)

    # 3. Internal stationary coaxial spindle (Z = 0..h_spindle_B) housing the 9 mm deep M8 tapped hole
    sk_sp = circle_sketch(body, 'SkSpindleB', 'XY_Plane', '0', '0', 'd_spindle_B / 2', v, zoff='0')
    pad(body, 'SpindleB', sk_sp, 'h_spindle_B', v)

    # 4. Central M8 tapped hole (tap drill Ø6.8, depth 9 mm from rear face Z = 0..tap_depth_B)
    bore_verts = [
        ('0', '-0.2'),
        ('d_tap_drill_B / 2', '-0.2'),
        ('d_tap_drill_B / 2', 'tap_depth_B'),
        ('0', 'tap_depth_B'),
    ]
    sk_m8 = poly_sketch(body, 'SkTappedHoleM8', 'XZ_Plane', bore_verts, v)
    revolve(body, 'TappedHoleM8', sk_m8, 'V_Axis', sub=True)

    # 5. Anti-rotation pin bore Ø2 H11 x 4 mm deep at (-pin_offset_B, 0) opening on rear face Z = 0
    sk_pin = circle_sketch(body, 'SkPinBoreB', 'XY_Plane', '-pin_offset_B', '0', 'pin_d_B / 2', v, zoff='0')
    pocket(body, 'AntiRotPinBoreB', sk_pin, 'pin_depth_B', v, reversed_=True)


def build_base_C(body, v):
    """Type C stationary base: cylindrical collar (OD d_collar_C = 17, thickness l1 = 5.5 mm,
    Z = 0..l1) + coaxial M16x1 external threaded stud (Z = -9..0 mm, lead-in chamfer at Z = -9)
    with 4 anti-rotation flats (square 14 mm at x = +/-7, y = +/-7)."""
    # 1. Revolved collar (Z = 0..l1) + M16x1 stud (Z = -stud_len_C..0) with bottom chamfer
    verts = [
        ('0', '-stud_len_C'),
        ('stud_d_C / 2 - ch_stud_C', '-stud_len_C'),
        ('stud_d_C / 2', '-stud_len_C + ch_stud_C'),
        ('stud_d_C / 2', '0'),
        ('d_collar_C / 2', '0'),
        ('d_collar_C / 2', 'l_1'),
        ('0', 'l_1'),
    ]
    sk_rev = poly_sketch(body, 'SkBaseCProfile', 'XZ_Plane', verts, v)
    revolve(body, 'CollarAndStudC', sk_rev, 'V_Axis')

    # 2. Cut 4 anti-rotation flats (□14 mm) on the M16x1 stud (Z = -stud_len_C..0)
    # Use a hollow-square sketch on XY_Plane at Z = 0, pocketed downward by stud_len_C + 0.5
    sk_flats = body.newObject('Sketcher::SketchObject', 'SkStudFlatsC')
    sk_flats.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_flats.MapMode = 'FlatFace'
    outer = 'stud_d_C / 2 + 2.0'
    inner = 'stud_flat_C / 2'
    profile_into(sk_flats, [
        ('-(%s)' % outer, '-(%s)' % outer),
        (outer, '-(%s)' % outer),
        (outer, outer),
        ('-(%s)' % outer, outer),
    ], v)
    profile_into(sk_flats, [
        ('-(%s)' % inner, '-(%s)' % inner),
        (inner, '-(%s)' % inner),
        (inner, inner),
        ('-(%s)' % inner, inner),
    ], v)
    pocket(body, 'StudFlats14C', sk_flats, 'stud_len_C + 0.5', v)


def build_hex_nut_C(body, v):
    """Type C included M16x1 thin hex nut: A/F 19, thickness 3 mm, 30 deg washer-face chamfers,
    positioned on the M16x1 stud at z_nut_mid_C = -4.5 mm."""
    sk_hex = poly_sketch(
        body, 'SkHexNutC', 'XY_Plane', hex_verts('nut_AF_C', 'R_hex_C'), v,
        zoff='z_nut_mid_C - nut_h_C / 2',
    )
    pad(body, 'HexNutPadC', sk_hex, 'nut_h_C', v)

    sk_ch = hex_chamfer_sketch(
        body, 'SkHexNutChamfersC', 'nut_AF_C', 'R_hex_C',
        'z_nut_mid_C - nut_h_C / 2', 'z_nut_mid_C + nut_h_C / 2', v,
    )
    revolve(body, 'HexNutChamfersC', sk_ch, 'V_Axis', sub=True)

    bore_verts = [
        ('0', 'z_nut_mid_C - nut_h_C / 2 - 0.5'),
        ('stud_d_C / 2', 'z_nut_mid_C - nut_h_C / 2 - 0.5'),
        ('stud_d_C / 2', 'z_nut_mid_C + nut_h_C / 2 + 0.5'),
        ('0', 'z_nut_mid_C + nut_h_C / 2 + 0.5'),
    ]
    sk_bore = poly_sketch(body, 'SkHexNutBoreC', 'XZ_Plane', bore_verts, v)
    revolve(body, 'HexNutBoreM16', sk_bore, 'V_Axis', sub=True)


def build_stop_latch(body, v):
    """Rotating zinc die-cast stop latch (Types A, B, C):
    - Cylindrical hub Ød (17 mm), height l2 (16.5 mm) from Z = l1 to Z = l1 + l2, with internal
      coaxial indexing bore (Ø12.2, Z = l1..12.0) clearing Type B's internal spindle.
    - Radial lever arm (width b = 10 mm, radius r = 40 or 55 mm along +X) that thins in the middle
      and ramps back toward the mounting plane at the raised outer grip tip (length l4 = 11 mm,
      height l3 = 21.5 mm leaving 0.5 mm clearance to Z = 0).
    - 4 lateral grip grooves on each side (+Y and -Y) of the raised tip."""
    # 1. Cylindrical hub (Z = l1..z_front) with internal coaxial bore (Ød_hub_bore, Z = l1..z_hub_bore_top)
    hub_verts = [
        ('d_hub_bore / 2', 'l_1'),
        ('d_ / 2', 'l_1'),
        ('d_ / 2', 'z_front'),
        ('0', 'z_front'),
        ('0', 'z_hub_bore_top'),
        ('d_hub_bore / 2', 'z_hub_bore_top'),
    ]
    sk_hub = poly_sketch(body, 'SkLatchHub', 'XZ_Plane', hub_verts, v)
    revolve(body, 'LatchHub', sk_hub, 'V_Axis')

    # 2. Radial lever arm profile on XZ_Plane, padded symmetrically by b along Y
    arm_verts = [
        ('0', 'z_front - t_arm'),
        ('x_tip_start - l_ramp', 'z_front - t_arm'),
        ('x_tip_start', 'z_tip_rear'),
        ('r_', 'z_tip_rear'),
        ('r_', 'z_front'),
        ('0', 'z_front'),
    ]
    sk_arm = poly_sketch(body, 'SkLeverArm', 'XZ_Plane', arm_verts, v)
    pad(body, 'LeverArm', sk_arm, 'b_', v, symmetric=True)

    # 3. 4 lateral grip grooves on each side (+Y and -Y) of the raised tip (length l4)
    sk_ribs = body.newObject('Sketcher::SketchObject', 'SkGripGrooves')
    sk_ribs.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_ribs.MapMode = 'FlatFace'
    for idx in range(4):
        offset_k = idx - 1.5  # -1.5, -0.5, +0.5, +1.5
        xc_expr = 'r_ - l_4 / 2 + (%g) * p_rib' % offset_k
        x0 = '(%s) - w_rib / 2' % xc_expr
        x1 = '(%s) + w_rib / 2' % xc_expr
        # +Y side groove
        profile_into(sk_ribs, [
            (x0, 'b_ / 2 - d_rib'),
            (x1, 'b_ / 2 - d_rib'),
            (x1, 'b_ / 2 + 0.5'),
            (x0, 'b_ / 2 + 0.5'),
        ], v)
        # -Y side groove
        profile_into(sk_ribs, [
            (x0, '-b_ / 2 - 0.5'),
            (x1, '-b_ / 2 - 0.5'),
            (x1, '-b_ / 2 + d_rib'),
            (x0, '-b_ / 2 + d_rib'),
        ], v)
    pocket_through(body, 'GripGrooves', sk_ribs)


# ---------------- assembly document builder ----------------
JOINT_ROTATE = 'Revolute_Latch'


def build_doc(typ):
    assert typ in TYPES, typ
    name = 'model_' + typ
    doc = App.newDocument(name)
    v = values(DEFAULT_SIZE)
    make_sheet(doc, typ)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    if typ == 'A':
        base_label, base_fn = 'ScrewOnFlange_A', build_base_A
    elif typ == 'B':
        base_label, base_fn = 'HexBase_B', build_base_B
    else:
        base_label, base_fn = 'ThreadedBase_C', build_base_C

    body_specs = [
        ('Base', base_label, base_fn),
        ('StopLatch', 'StopLatch', build_stop_latch),
    ]
    if typ == 'C':
        body_specs.append(('HexNut', 'HexNut_C', build_hex_nut_C))

    bodies = {}
    for bn, label, fn in body_specs:
        b = asm.newObject('PartDesign::Body', bn)
        b.Label = label
        fn(b, v)
        bodies[bn] = b
        doc.recompute()

    import JointObject

    # Ground the stationary Base
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['Base'])
    gj.Label = 'Grounded_Base'

    def add_joint(label, jtype, b1, b2, offset=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        j.Proxy.setJointConnectors(j, [[b1, ['', '']], [b2, ['', '']]])
        return j

    # Primary operating motion: Revolute joint about central Z axis (360 deg continuous, 4x90 deg indexed)
    add_joint(JOINT_ROTATE, 'Revolute', bodies['Base'], bodies['StopLatch'])

    # Type C clamping hex nut fixed on externally threaded base in service
    if typ == 'C':
        add_joint('Fixed_HexNut_on_Base', 'Fixed', bodies['Base'], bodies['HexNut'])

    doc.recompute()
    asm.solve()
    doc.recompute()

    path = os.path.join(HERE, name + '.FCStd')
    doc.saveAs(path)
    return doc


# ---------------- export variants, component STLs, and dimension_map.json ----------------
def _sheet_vals(sh):
    keys = (
        ['d_', 'r_', 'b_', 'l_1', 'l_2', 'l_3', 'l_4']
        + [n for n, _, _ in FIXED_DIMS]
        + [n for n, _, _ in DERIVED]
        + [n for n, _, _ in ASSUME]
    )
    out = {}
    for k in keys:
        x = sh.get(k)
        out[k] = float(x.Value if hasattr(x, 'Value') else x)
    return out


def _bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def _set_latch_angle(doc, angle_deg):
    """Rotate StopLatch about central Z axis (Revolute_Latch) and solve assembly."""
    asm = doc.getObject('Assembly')
    latch = doc.getObject('StopLatch')
    expected_rot = App.Rotation(V(0, 0, 1), angle_deg)
    latch.Placement = App.Placement(V(0, 0, 0), expected_rot)
    rc = asm.solve()
    doc.recompute()
    assert latch.Placement.Base.Length < 1e-3, (angle_deg, latch.Placement.Base)
    assert latch.Placement.Rotation.isSame(expected_rot, 1e-3), (
        angle_deg,
        latch.Placement.Rotation.Angle * 180.0 / math.pi,
        latch.Placement.Rotation.Axis,
    )
    return rc


def _set_selectors(doc, size, color):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B4', color)
    doc.recompute()
    _set_latch_angle(doc, 0.0)
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (doc.Name, size, color, bad)


def _dims_for(v, typ):
    d_val, r_val, b_val = v['d_'], v['r_'], v['b_']
    l1, l2, l3, l4 = v['l_1'], v['l_2'], v['l_3'], v['l_4']
    z_front = v['z_front']
    z_tip_rear = v['z_tip_rear']
    z_hub_mid = l1 + l2 / 2.0

    L = []

    def add(sym, view, p1, p2, val, kind='length', state='indexed_0deg'):
        L.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': state,
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    add('d', 'top_0deg', [0.0, -d_val / 2.0, z_hub_mid], [0.0, d_val / 2.0, z_hub_mid], d_val, 'diameter')
    add('r', 'top_0deg', [0.0, 0.0, z_front], [r_val, 0.0, z_front], r_val, 'length')
    add('b', 'top_0deg', [r_val - l4 / 2.0, -b_val / 2.0, z_front], [r_val - l4 / 2.0, b_val / 2.0, z_front], b_val, 'length')
    add('l1', 'side_0deg', [0.0, 0.0, 0.0], [0.0, 0.0, l1], l1, 'length')
    add('l2', 'side_0deg', [0.0, 0.0, l1], [0.0, 0.0, z_front], l2, 'length')
    add('l3', 'side_0deg', [r_val, 0.0, z_tip_rear], [r_val, 0.0, z_front], l3, 'length')
    add('l4', 'side_0deg', [r_val - l4, 0.0, z_tip_rear], [r_val, 0.0, z_tip_rear], l4, 'length')
    add('tip_clearance', 'side_0deg', [r_val, 0.0, 0.0], [r_val, 0.0, z_tip_rear], v['clear_tip'], 'length')

    if typ == 'A':
        add('flange_L', 'top_0deg', [0.0, -v['flange_L'] / 2.0, l1], [0.0, v['flange_L'] / 2.0, l1], v['flange_L'])
        add('flange_W', 'top_0deg', [-v['flange_W'] / 2.0, 0.0, l1], [v['flange_W'] / 2.0, 0.0, l1], v['flange_W'])
        add('flange_pitch', 'top_0deg', [0.0, -v['flange_pitch'] / 2.0, l1], [0.0, v['flange_pitch'] / 2.0, l1], v['flange_pitch'])
        add('flange_bore_d', 'top_0deg', [-v['flange_bore_d'] / 2.0, v['flange_pitch'] / 2.0, 0.0], [v['flange_bore_d'] / 2.0, v['flange_pitch'] / 2.0, 0.0], v['flange_bore_d'], 'diameter')
    elif typ == 'B':
        add('hex_AF_B', 'top_0deg', [0.0, -v['hex_AF_B'] / 2.0, l1 / 2.0], [0.0, v['hex_AF_B'] / 2.0, l1 / 2.0], v['hex_AF_B'])
        add('tap_depth_B', 'side_0deg', [0.0, 0.0, 0.0], [0.0, 0.0, v['tap_depth_B']], v['tap_depth_B'])
        add('pin_offset_B', 'side_0deg', [0.0, 0.0, 0.0], [-v['pin_offset_B'], 0.0, 0.0], v['pin_offset_B'])
        add('pin_depth_B', 'side_0deg', [-v['pin_offset_B'], 0.0, 0.0], [-v['pin_offset_B'], 0.0, v['pin_depth_B']], v['pin_depth_B'])
    elif typ == 'C':
        add('stud_d_C', 'side_0deg', [-v['stud_d_C'] / 2.0, 0.0, -v['stud_len_C'] / 2.0], [v['stud_d_C'] / 2.0, 0.0, -v['stud_len_C'] / 2.0], v['stud_d_C'], 'diameter')
        add('stud_len_C', 'side_0deg', [0.0, 0.0, -v['stud_len_C']], [0.0, 0.0, 0.0], v['stud_len_C'])
        add('stud_flat_C', 'side_0deg', [-v['stud_flat_C'] / 2.0, 0.0, -v['stud_len_C'] / 2.0], [v['stud_flat_C'] / 2.0, 0.0, -v['stud_len_C'] / 2.0], v['stud_flat_C'])
        add('nut_AF_C', 'top_0deg', [0.0, -v['nut_AF_C'] / 2.0, v['z_nut_mid_C']], [0.0, v['nut_AF_C'] / 2.0, v['z_nut_mid_C']], v['nut_AF_C'])
        add('nut_h_C', 'side_0deg', [0.0, v['nut_AF_C'] / 2.0, v['z_nut_mid_C'] - v['nut_h_C'] / 2.0], [0.0, v['nut_AF_C'] / 2.0, v['z_nut_mid_C'] + v['nut_h_C'] / 2.0], v['nut_h_C'])

    L.append({
        'symbol': 'indexing_4x90',
        'view': 'top_90deg',
        'kind': 'angle',
        'state': {'joint': JOINT_ROTATE, 'rotation_deg': v['index_angle']},
        'p1': None,
        'p2': None,
        'table_value': v['index_angle'],
        'reason': '4x90 deg indexed rotation about Z axis over 360 deg continuous range on joint %s' % JOINT_ROTATE,
    })
    return L


def export_all():
    import Mesh
    import Import

    var_dir = os.path.join(HERE, 'variants')
    comp_dir = os.path.join(HERE, 'components')
    os.makedirs(var_dir, exist_ok=True)
    os.makedirs(comp_dir, exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}

    for typ in TYPES:
        dn = 'model_' + typ
        doc = App.openDocument(os.path.join(HERE, dn + '.FCStd'))
        sh = doc.getObject('Sheet')

        for size in SIZES:
            for color in COLORS:
                _set_selectors(doc, size, color)
                v = _sheet_vals(sh)
                desig = 'GN 702-17-%d-%s-%s' % (size, typ, color)
                stem = desig.replace(' ', '').replace('/', '_')
                sel = {'d': 17, 'Size': size, 'Type': typ, 'Color': color}

                # Primary drawn state (0 deg horizontal right)
                Import.export(_bodies_of(doc), os.path.join(var_dir, stem + '.step'))
                index[stem + '.step'] = {
                    'designation': desig,
                    'document': dn + '.FCStd',
                    'selectors': sel,
                    'state': 'indexed 0 deg',
                }
                dmap['sizes'][stem] = _dims_for(v, typ)

                # Component STLs for default size & SW color
                if size == DEFAULT_SIZE and color == DEFAULT_COLOR:
                    sub_dir = comp_dir if typ == 'A' else os.path.join(HERE, 'review', 'stl', typ)
                    os.makedirs(sub_dir, exist_ok=True)
                    for b in _bodies_of(doc):
                        Mesh.export([b], os.path.join(sub_dir, b.Label + '.stl'))

                # Alternate indexed state (90 deg rotated, matching dashed outline in drawing.png)
                if color == DEFAULT_COLOR:
                    _set_latch_angle(doc, -v['index_angle'])
                    rot_stem = stem + '__rot90'
                    Import.export(_bodies_of(doc), os.path.join(var_dir, rot_stem + '.step'))
                    index[rot_stem + '.step'] = {
                        'designation': desig,
                        'document': dn + '.FCStd',
                        'selectors': sel,
                        'state': {
                            'joint': JOINT_ROTATE,
                            'rotation_deg': -v['index_angle'],
                        },
                        'note': 'alternate indexed position rotated 90 deg clockwise from primary 0 deg state (4x90 deg indexing)',
                    }
                    if size == DEFAULT_SIZE and typ == 'A':
                        rd = os.path.join(HERE, 'review', 'stl', 'A_rot90')
                        os.makedirs(rd, exist_ok=True)
                        for b in _bodies_of(doc):
                            Mesh.export([b], os.path.join(rd, b.Label + '.stl'))
                    # Verify all 4x90 deg indexed poses solve cleanly
                    for deg in (0.0, 90.0, 180.0, 270.0):
                        _set_latch_angle(doc, deg)
                    _set_latch_angle(doc, 0.0)

        _set_selectors(doc, DEFAULT_SIZE, DEFAULT_COLOR)
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'Stop latch 4x90 deg indexed rotation',
            'joint': JOINT_ROTATE,
            'kind': 'revolute',
            'rotation_range_deg': [0.0, 360.0],
            'indexed_positions_deg': [0.0, 90.0, 180.0, 270.0],
            'source': 'drawing.png top row (Indexing positions 4x90 deg); pdf_pages/page-1.png',
        },
        {
            'name': 'Hex nut panel clamping adjustment (Type C only)',
            'joint': 'Fixed_HexNut_on_Base (clamped in service)',
            'kind': 'adjustment',
            'travel_mm': 6.0,
            'source': 'drawing.png Type C middle view (M16x1 x 9 stud, A/F 19 x 3 hex nut)',
        },
    ]

    index['_notes'] = (
        'File names = catalog designation with spaces removed (GN702-17-<r>-<Type>-<Color>). '
        'Color (SW/RS/OS) is non-geometric (powder coat finish only), so SW/RS/OS STEP files for the same (r, Type) '
        'are geometrically identical. Type A has screw-on flange, Type B has A/F 17 hex base with M8 tapped hole & '
        'Ø2 H11 pin bore, Type C has M16x1/square-14 external thread plus included A/F 19 x 3 hex nut.'
    )

    with open(os.path.join(var_dir, 'index.json'), 'w') as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w') as f:
        json.dump(dmap, f, indent=1)

    print('EXPORTED', len(index) - 1, 'variant STEP files')


# ---------------- entry point ----------------
def main():
    if '--check-invariants' in sys.argv:
        check_invariants(verbose=True)
        return

    check_invariants(verbose=False)
    if not HAS_FREECAD:
        raise RuntimeError(
            'FreeCAD Python modules not found. Run with `freecadcmd build.py` to build CAD files, '
            'or `python3 build.py --check-invariants` in plain Python.'
        )

    if MODE in ('build', 'all'):
        for typ in TYPES:
            doc = build_doc(typ)
            bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', doc.Name, 'bad:', bad)
            assert not bad, (doc.Name, bad)
            App.closeDocument(doc.Name)
        # Provide default model.FCStd (Type A) at family root alongside model_A/B/C.FCStd
        shutil.copyfile(os.path.join(HERE, 'model_A.FCStd'), os.path.join(HERE, 'model.FCStd'))

    if MODE in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build'):
    main()

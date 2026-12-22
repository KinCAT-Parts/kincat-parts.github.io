# GN 607.1 Short Indexing Plungers (Steel / Stainless Steel, Lock-Out) - library entry generator.
#
# Usage:
#   python3 build.py --check-invariants   (plain Python, no FreeCAD required; verifies all tables & math)
#   freecadcmd build.py                   (builds model_A.FCStd & model_AK.FCStd, exports variants,
#                                          component STLs, variants/index.json, and dimension_map.json)
#
# Environment / mode:
#   Optional work/mode.txt or GN_MODE env var: build | export | all (default: all).

import os
import sys
import re
import json
import math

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

# ---------------- catalog table (family.json / pdf_pages/page-1.png, millimetres & Newtons) ----------------
COLS = [
    'd1', 'b', 'd2_str', 'd2', 'P', 'd3', 'e',
    'l1', 'l2', 'l3', 'l4', 'l5', 'AF',
    'F_ST_i', 'F_ST_e', 'F_NI_i', 'F_NI_e', 'F_axial',
]
RAW = """6|4|M 12 x 1.5|12|1.5|25|19.6|45|6|10|5|3|17|11|28|9|25|400
8|4.5|M 16 x 1.5|16|1.5|31|21.9|54|8|12|6|3|19|15|29|13|26|500"""

TABLE = []
for _line in RAW.splitlines():
    _parts = _line.split('|')
    _row = {}
    for _k, _v in zip(COLS, _parts):
        _row[_k] = _v if _k == 'd2_str' else float(_v)
    TABLE.append(_row)

SIZES = [int(r['d1']) for r in TABLE]
TYPES = ['A', 'AK']
MATERIALS = ['ST', 'NI']
DEFAULT_SIZE = 6
LOCK_OUT_ANGLE_DEG = 90.0

# Spreadsheet alias for each catalog symbol (d1, l1, b, e ... collide with cell addresses in FreeCAD)
SYM_ALIAS = {
    'd1': 'd_1',
    'b': 'b_',
    'd2': 'd_2',
    'P': 'P',
    'd3': 'd_3',
    'e': 'e_',
    'l1': 'l_1',
    'l2': 'l_2',
    'l3': 'l_3',
    'l4': 'l_4',
    'l5': 'l_5',
    'A/F': 'AF',
}
TCOL = {
    'd1': 'A', 'b': 'B', 'd2_str': 'C', 'd2': 'D', 'P': 'E', 'd3': 'F', 'e': 'G',
    'l1': 'H', 'l2': 'I', 'l3': 'J', 'l4': 'K', 'l5': 'L', 'AF': 'M',
    'F_ST_i': 'N', 'F_ST_e': 'O', 'F_NI_i': 'P', 'F_NI_e': 'Q', 'F_axial': 'R',
}
T0 = 62  # first catalog table data row in Sheet

# ---------------- derived & assumed dimensions (Python syntax on Sheet aliases) ----------------
DERIVED = [
    ('l_thread', 'l_3 - l_5', 'actual threaded length below thread relief l5 (l3 includes l5)'),
    ('h_knob', 'l_1 - l_2 - l_3 - l_4', 'knob axial height above top face of hex flange in extended state'),
    ('R_hex', 'AF / (2 * cos(30))', 'circumradius of regular hex flange and lock nut'),
    ('e_calc', '2 * R_hex', 'theoretical across-corners of regular hexagon (matches catalog e approx.)'),
    ('l_nut_travel', 'l_3 - l_5 - b_', 'available axial travel of thin hex lock nut along thread d2'),
    ('z_nut_mid', '-(l_3 + l_5) / 2', 'nominal Z center of thin hex lock nut on threaded shank (Type AK)'),
]

ASSUME = [
    ('d_relief', 'd_2 - 1.4 * P', 'thread relief undercut diameter over length l5 (below minor diameter)'),
    ('ch_d2', '0.08 * d_2', 'lead-in chamfer at bottom end of threaded guide shank d2'),
    ('ch_pin', '0.15 * d_1', 'lead-in chamfer at protruding plunger pin tip d1'),
    ('d_sleeve', '0.78 * d_2', 'upper cylindrical guide sleeve outer diameter (exposed when retracted)'),
    ('h_sleeve', '1.55 * l_2', 'upper cylindrical guide sleeve height above top face of hex flange'),
    ('h_notch', '0.25 * l_2', 'lock-out rest-position notch depth at top of upper guide sleeve'),
    ('w_notch', '0.35 * d_1', 'lock-out rest-position notch width across upper guide sleeve'),
    ('d_skirt', '0.88 * AF', 'knob cylindrical telescoping skirt outer diameter'),
    ('d_skirt_id', 'd_sleeve + 0.4', 'knob skirt inner bore diameter (0.2 mm radial clearance over guide sleeve)'),
    ('h_skirt', '0.62 * h_knob', 'knob cylindrical skirt height above hex flange in extended state'),
    ('h_flare', '0.10 * h_knob', 'knob conical flare height from skirt d_skirt to knurled head d3'),
    ('ch_knob_top', '0.04 * d_3', 'knob head top outer rim bevel'),
    ('h_pin_embed', '0.72 * h_knob', 'plunger pin embedment height above hex flange inside non-removable knob'),
    ('ch_hex', '(R_hex - AF / 2) * tan(30)', '30 deg washer-face corner chamfer depth on hex flange and lock nut'),
]

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def row_of(size):
    matches = [r for r in TABLE if int(r['d1']) == int(size)]
    if not matches:
        raise ValueError('Unknown GN 607.1 size d1=%r (valid: %s)' % (size, SIZES))
    return matches[0]


def values(size, material='ST'):
    r = row_of(size)
    v = {
        'd_1': r['d1'],
        'b_': r['b'],
        'd_2': r['d2'],
        'P': r['P'],
        'd_3': r['d3'],
        'e_': r['e'],
        'l_1': r['l1'],
        'l_2': r['l2'],
        'l_3': r['l3'],
        'l_4': r['l4'],
        'l_5': r['l5'],
        'AF': r['AF'],
        'lock_angle': LOCK_OUT_ANGLE_DEG,
        'F_spring_initial': r['F_NI_i'] if material == 'NI' else r['F_ST_i'],
        'F_spring_end': r['F_NI_e'] if material == 'NI' else r['F_ST_e'],
        'F_axial': r['F_axial'],
    }
    for n, e, _ in DERIVED + ASSUME:
        v[n] = eval(e, dict(EXPR_FUNCS), dict(v))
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
    # 1. Cross-check catalog table against family.json if present
    fam_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fam_path):
        with open(fam_path, 'r') as f:
            fam = json.load(f)
        fam_rows = fam['table']['rows']
        assert len(fam_rows) == len(TABLE), (len(fam_rows), len(TABLE))
        for fr, tr in zip(fam_rows, TABLE):
            assert float(fr['d1']) == tr['d1'], (fr['d1'], tr['d1'])
            assert float(fr['b']) == tr['b'], (fr['b'], tr['b'])
            assert fr['d2'] == tr['d2_str'], (fr['d2'], tr['d2_str'])
            assert float(fr['d2_major']) == tr['d2'], (fr['d2_major'], tr['d2'])
            assert float(fr['d2_pitch']) == tr['P'], (fr['d2_pitch'], tr['P'])
            assert float(fr['d3']) == tr['d3'], (fr['d3'], tr['d3'])
            assert float(fr['e']) == tr['e'], (fr['e'], tr['e'])
            assert float(fr['l1']) == tr['l1'], (fr['l1'], tr['l1'])
            assert float(fr['l2']) == tr['l2'], (fr['l2'], tr['l2'])
            assert float(fr['l3']) == tr['l3'], (fr['l3'], tr['l3'])
            assert float(fr['l4']) == tr['l4'], (fr['l4'], tr['l4'])
            assert float(fr['l5']) == tr['l5'], (fr['l5'], tr['l5'])
            assert float(fr['A/F']) == tr['AF'], (fr['A/F'], tr['AF'])
            assert float(fr['Spring_load_ST_initial_N']) == tr['F_ST_i']
            assert float(fr['Spring_load_ST_end_N']) == tr['F_ST_e']
            assert float(fr['Spring_load_NI_initial_N']) == tr['F_NI_i']
            assert float(fr['Spring_load_NI_end_N']) == tr['F_NI_e']
            assert float(fr['Axial_load_N']) == tr['F_axial']

    # 2. Verify algebraic relations, clearances, and kinematics for every (size, type, material)
    for s in SIZES:
        for typ in TYPES:
            for mat in MATERIALS:
                v = values(s, mat)
                # Dimension chain: l1 = l2 + l3 + l4 + h_knob
                assert v['h_knob'] > 0, (s, v['h_knob'])
                assert abs((v['l_2'] + v['l_3'] + v['l_4'] + v['h_knob']) - v['l_1']) < 1e-9, s
                # Thread relief and threaded length
                assert v['l_5'] > 0 and v['l_thread'] == v['l_3'] - v['l_5'] > 0, s
                # Regular hexagon across-corners matches catalog e within 0.06 mm
                assert abs(v['e_calc'] - v['e_']) < 0.06, (s, v['e_calc'], v['e_'])
                # Radial monotonicity & wall thicknesses
                assert 0 < v['d_1'] < v['d_relief'] < v['d_2'] < v['AF'] < v['e_'] < v['d_3'], (s, v)
                assert v['d_1'] + 2.0 < v['d_sleeve'] < v['d_skirt_id'] < v['d_skirt'] < v['AF'] < v['d_3'], (s, v)
                # Skirt wall thickness >= 1.5 mm
                assert (v['d_skirt'] - v['d_skirt_id']) / 2.0 >= 1.5, (s, v['d_skirt'], v['d_skirt_id'])
                # Upper guide sleeve engagement in both extended and retracted states
                assert v['h_sleeve'] > v['l_2'] + 1.0, (s, v['h_sleeve'], v['l_2'])
                assert v['h_sleeve'] < v['h_skirt'] - 1.0, (s, v['h_sleeve'], v['h_skirt'])
                assert 0 < v['h_notch'] < v['h_sleeve'] / 2.0, s
                assert 0 < v['w_notch'] < v['d_1'], s
                # Knob profile heights
                h_head_cyl = v['h_knob'] - v['h_skirt'] - v['h_flare'] - v['ch_knob_top']
                assert h_head_cyl > 2.0, (s, h_head_cyl)
                # Pin embedment inside knob head with solid top cover
                assert v['h_pin_embed'] > v['h_skirt'] + 1.0, s
                assert v['h_knob'] - v['h_pin_embed'] > 3.0, s
                # Chamfers are positive and non-degenerate
                assert 0 < v['ch_pin'] < v['d_1'] / 3.0 and v['ch_pin'] < v['l_2'] / 3.0, s
                assert 0 < v['ch_d2'] < v['P'] and v['ch_d2'] < v['l_thread'] / 4.0, s
                ch_hex_ext = (v['R_hex'] + 0.5 - v['AF'] / 2.0) * math.tan(math.radians(30.0))
                assert 0 < 2.0 * ch_hex_ext < v['l_4'], (s, ch_hex_ext, v['l_4'])
                assert 0 < 2.0 * ch_hex_ext < v['b_'], (s, ch_hex_ext, v['b_'])
                # Type AK lock nut clearances on threaded shank
                if typ == 'AK':
                    assert v['l_nut_travel'] > 1.0, (s, v['l_nut_travel'])
                    z_nut_bot = v['z_nut_mid'] - v['b_'] / 2.0
                    z_nut_top = v['z_nut_mid'] + v['b_'] / 2.0
                    assert z_nut_bot > -v['l_3'] + v['ch_d2'], (s, z_nut_bot, -v['l_3'] + v['ch_d2'])
                    assert z_nut_top < -v['l_5'], (s, z_nut_top, -v['l_5'])
                # Kinematics: extended vs retracted
                z_pin_ext = -(v['l_3'] + v['l_2'])
                z_knob_ext = v['l_4'] + v['h_knob']
                assert abs((z_knob_ext - z_pin_ext) - v['l_1']) < 1e-9, s
                z_pin_ret = z_pin_ext + v['l_2']
                assert abs(z_pin_ret - (-v['l_3'])) < 1e-9, s  # flush with bottom end of threaded guide
                assert v['lock_angle'] == 90.0
                # Spring & axial load monotonicity
                assert 0 < v['F_spring_initial'] < v['F_spring_end'] < v['F_axial'], (s, mat)

    if verbose:
        print('GN 607.1 invariant checks PASSED for all sizes=%s, types=%s, materials=%s' % (SIZES, TYPES, MATERIALS))
        for s in SIZES:
            v = values(s, 'ST')
            print(
                '  d1=%g: d2=%s, l1=%g, l2=%g, l3=%g (l5=%g, l_thread=%g), l4=%g, h_knob=%g, '
                'AF=%g (e=%g, e_calc=%.2f), b=%g (nut_travel=%g), d_sleeve=%.2f, d_skirt=%.2f'
                % (
                    v['d_1'], row_of(s)['d2_str'], v['l_1'], v['l_2'], v['l_3'], v['l_5'], v['l_thread'],
                    v['l_4'], v['h_knob'], v['AF'], v['e_'], v['e_calc'], v['b_'], v['l_nut_travel'],
                    v['d_sleeve'], v['d_skirt'],
                )
            )


# ---------------- spreadsheet ----------------
def make_sheet(doc, typ):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'

    sh.set('A1', 'SELECTORS (change Size/Material, then Recompute; Assembly re-solves on recompute of joints)')
    sh.set('A2', 'Size (pin diameter d1: 6 or 8 mm)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')

    sh.set('A3', 'Type (fixed per document: A = without lock nut, AK = with thin hex lock nut)')
    sh.set('B3', typ)
    sh.setAlias('B3', 'Type')

    sh.set('A4', 'Material (ST = Steel blackened, NI = Stainless steel AISI 303; non-geometric, changes spring loads)')
    sh.set('B4', 'ST')
    sh.setAlias('B4', 'Material')

    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, forces in N, angle in deg)')

    def sel(col):
        return '(' + ' : '.join(
            'Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])
        ) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    rows = [
        ('d1 (plunger pin diameter, -0.02/-0.05; mating bore H7)', 'd_1', 'd1'),
        ('b (thin hex lock nut thickness, Type AK only)', 'b_', 'b'),
        ('d2 (nominal thread major diameter, mm)', 'd_2', 'd2'),
        ('P (metric fine thread pitch, mm)', 'P', 'P'),
        ('d3 (knurled knob head outer diameter)', 'd_3', 'd3'),
        ('e (hex across corners, approx.)', 'e_', 'e'),
        ('l1 (overall extended length, knob top to pin tip)', 'l_1', 'l1'),
        ('l2 (pin protrusion & nominal retraction stroke, +/-0.5)', 'l_2', 'l2'),
        ('l3 (total shank length below hex flange, -0.15; includes l5)', 'l_3', 'l3'),
        ('l4 (integral hex flange thickness)', 'l_4', 'l4'),
        ('l5 (unthreaded thread relief below hex flange)', 'l_5', 'l5'),
        ('A/F (integral hex flange & lock nut across flats)', 'AF', 'AF'),
    ]
    r = 7
    for lab, al, col in rows:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % r, al)
        r += 1

    sh.set('A%d' % r, 'd2 thread designation')
    sh.set('B%d' % r, '=' + sel(TCOL['d2_str']))
    sh.setAlias('B%d' % r, 'd2_designation')
    r += 1

    sh.set('A%d' % r, 'Lock-out rotation angle (deg, fixed)')
    sh.set('B%d' % r, '%g' % LOCK_OUT_ANGLE_DEG)
    sh.setAlias('B%d' % r, 'lock_angle')
    r += 1

    sh.set('A%d' % r, 'Spring load Initial (N, approx.; depends on Material ST/NI)')
    sh.set('B%d' % r, '=Material == <<NI>> ? %s : %s' % (sel(TCOL['F_NI_i']), sel(TCOL['F_ST_i'])))
    sh.setAlias('B%d' % r, 'F_spring_initial')
    r += 1

    sh.set('A%d' % r, 'Spring load End (N, approx.; depends on Material ST/NI)')
    sh.set('B%d' % r, '=Material == <<NI>> ? %s : %s' % (sel(TCOL['F_NI_e']), sel(TCOL['F_ST_e'])))
    sh.setAlias('B%d' % r, 'F_spring_end')
    r += 1

    sh.set('A%d' % r, 'Maximum axial load (N)')
    sh.set('B%d' % r, '=' + sel(TCOL['F_axial']))
    sh.setAlias('B%d' % r, 'F_axial')
    r += 1

    # Interface block
    r = 26
    sh.set('A%d' % r, 'INTERFACE (design-around values; Z=0 is bottom bearing face of hex flange)')
    r += 1
    iface = [
        ('plunger pin diameter d1 (recommended customer bore H7)', 'iface_pin_d', 'd_1'),
        ('nominal retraction stroke l2 (along +Z)', 'iface_stroke', 'l_2'),
        ('lock-out rotation angle at retracted end (deg, about Z)', 'iface_lock_angle', 'lock_angle'),
        ('external mounting thread major diameter d2', 'iface_thread_d', 'd_2'),
        ('external mounting thread pitch P', 'iface_thread_pitch', 'P'),
        ('total mounting shank length below bearing face l3', 'iface_shank_length', 'l_3'),
        ('usable threaded length l3 - l5', 'iface_thread_length', 'l_thread'),
        ('wrenching across flats A/F', 'iface_hex_AF', 'AF'),
        ('overall extended length l1', 'iface_overall_length', 'l_1'),
    ]
    for lab, al, src in iface:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + src)
        sh.setAlias('B%d' % r, al)
        r += 1

    # Derived block
    r = 37
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for n, e, d in DERIVED:
        sh.set('A%d' % r, d)
        sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, n)
        r += 1

    # Assumptions block
    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (undimensioned features estimated proportionally from drawing & photo)')
    r += 1
    for n, e, d in ASSUME:
        sh.set('A%d' % r, d)
        sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, n)
        r += 1

    # Catalog table
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 607.1 (mm, N) - valid for Types A/AK and Materials ST/NI')
    hdrs = [
        'd1', 'b', 'd2 thread', 'd2 mm', 'P mm', 'd3', 'e',
        'l1', 'l2', 'l3', 'l4', 'l5', 'A/F',
        'F_ST_i (N)', 'F_ST_e (N)', 'F_NI_i (N)', 'F_NI_e (N)', 'F_axial (N)',
    ]
    for col_letter, h in zip('ABCDEFGHIJKLMNOPQR', hdrs):
        sh.set('%s%d' % (col_letter, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col, T0 + i), val if isinstance(val, str) else ('%g' % val))

    # Materials & metadata (data only)
    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'MATERIALS (data only, drive no geometry)')
    r += 1
    mats = [
        ('Guide body (ST)', 'Steel, blackened finish'),
        ('Guide body (NI)', 'Stainless steel AISI 303'),
        ('Plunger pin (ST)', 'Steel, blackened finish, tip hardened'),
        ('Plunger pin (NI)', 'Stainless steel AISI 303, chemically nickel plated'),
        ('Knob (ST / NI)', 'Plastic, Polyamide (PA), black, matte finish, not removable'),
        ('Compression spring (ST / NI)', 'Stainless steel AISI 302 (internal, non-rigid, omitted from rigid bodies)'),
        ('Thin hex lock nut (Type AK, ST)', 'GN 909 Steel, blackened finish'),
        ('Thin hex lock nut (Type AK, NI)', 'GN 909.5 Stainless steel AISI 303'),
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


def profile_into(sk, verts, v):
    """Add a closed polygon to an existing sketch, every vertex fully constrained by expressions."""
    n = len(verts)
    pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
    gs = []
    for i in range(n):
        gs.append(sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])))
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1])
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


def hex_verts():
    """Regular hexagon centered at origin, flats parallel to X (y = +/-AF/2), corners at x = +/-R_hex."""
    return [
        ('R_hex', '0'),
        ('R_hex / 2', 'AF / 2'),
        ('-R_hex / 2', 'AF / 2'),
        ('-R_hex', '0'),
        ('-R_hex / 2', '-AF / 2'),
        ('R_hex / 2', '-AF / 2'),
    ]


def revolve(body, name, sk, axis='V_Axis', sub=False):
    f = body.newObject('PartDesign::Groove' if sub else 'PartDesign::Revolution', name)
    f.Profile = sk
    f.ReferenceAxis = (sk, [axis])
    f.Angle = 360.0
    sk.Visibility = False
    return f


def pad(body, name, sk, length_expr, v):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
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


def hex_chamfer_sketch(body, name, z_bot_expr, z_top_expr, v):
    """XZ_Plane sketch with two triangles cutting 30 deg washer-face chamfers on hex corners."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'
    x_in = 'AF / 2'
    x_out = 'R_hex + 0.5'
    drop = '(R_hex + 0.5 - AF / 2) * tan(30)'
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


# ---------------- rigid component bodies ----------------
def build_guide_body(body, v):
    """Fixed mounting guide: threaded shank d2, relief l5, integral hex flange A/F x l4,
    upper cylindrical guide sleeve with lock-out notch, and central pin bore d1."""
    # 1. Stepped cylindrical shank + relief + upper guide sleeve
    verts = [
        ('0', '-l_3'),
        ('d_2 / 2 - ch_d2', '-l_3'),
        ('d_2 / 2', '-l_3 + ch_d2'),
        ('d_2 / 2', '-l_5'),
        ('d_relief / 2', '-l_5'),
        ('d_relief / 2', '0'),
        ('d_sleeve / 2', '0'),
        ('d_sleeve / 2', 'l_4 + h_sleeve'),
        ('0', 'l_4 + h_sleeve'),
    ]
    sk = poly_sketch(body, 'SkGuideProfile', 'XZ_Plane', verts, v)
    revolve(body, 'GuideShankAndSleeve', sk, 'V_Axis')

    # 2. Integral hexagonal wrenching flange (z = 0 to l4)
    sk_hex = poly_sketch(body, 'SkHexFlange', 'XY_Plane', hex_verts(), v)
    pad(body, 'HexFlange', sk_hex, 'l_4', v)

    # 3. 30 deg washer-face chamfers on integral hex flange corners
    sk_ch = hex_chamfer_sketch(body, 'SkHexFlangeChamfers', '0', 'l_4', v)
    revolve(body, 'HexFlangeChamfers', sk_ch, 'V_Axis', sub=True)

    # 4. Lock-out rest-position notch across top of upper guide sleeve (along X, sketched on YZ_Plane)
    notch_verts = [
        ('-w_notch / 2', 'l_4 + h_sleeve - h_notch'),
        ('w_notch / 2', 'l_4 + h_sleeve - h_notch'),
        ('w_notch / 2', 'l_4 + h_sleeve + 1'),
        ('-w_notch / 2', 'l_4 + h_sleeve + 1'),
    ]
    sk_notch = poly_sketch(body, 'SkLockOutNotch', 'YZ_Plane', notch_verts, v)
    pocket_through(body, 'LockOutNotch', sk_notch)

    # 5. Central through-bore d1 for sliding plunger pin
    bore_verts = [
        ('0', '-l_3 - 0.5'),
        ('d_1 / 2', '-l_3 - 0.5'),
        ('d_1 / 2', 'l_4 + h_sleeve + 0.5'),
        ('0', 'l_4 + h_sleeve + 0.5'),
    ]
    sk_bore = poly_sketch(body, 'SkPinBore', 'XZ_Plane', bore_verts, v)
    revolve(body, 'PinBore_d1', sk_bore, 'V_Axis', sub=True)


def build_plunger_pin(body, v):
    """Moving cylindrical indexing pin (d1) with chamfered lead-in tip, protruding by l2 below -l3."""
    verts = [
        ('0', '-l_3 - l_2'),
        ('d_1 / 2 - ch_pin', '-l_3 - l_2'),
        ('d_1 / 2', '-l_3 - l_2 + ch_pin'),
        ('d_1 / 2', 'l_4 + h_pin_embed'),
        ('0', 'l_4 + h_pin_embed'),
    ]
    sk = poly_sketch(body, 'SkPlungerPin', 'XZ_Plane', verts, v)
    revolve(body, 'PlungerPin', sk, 'V_Axis')


def build_knob(body, v):
    """Non-removable Polyamide (PA) pull knob rigidly fixed to PlungerPin:
    telescoping cylindrical skirt, flared neck, knurled circular head d3, and pin mounting bore."""
    verts = [
        ('d_skirt_id / 2', 'l_4'),
        ('d_skirt / 2', 'l_4'),
        ('d_skirt / 2', 'l_4 + h_skirt'),
        ('d_3 / 2', 'l_4 + h_skirt + h_flare'),
        ('d_3 / 2', 'l_4 + h_knob - ch_knob_top'),
        ('d_3 / 2 - ch_knob_top', 'l_4 + h_knob'),
        ('0', 'l_4 + h_knob'),
        ('0', 'l_4 + h_pin_embed'),
        ('d_1 / 2', 'l_4 + h_pin_embed'),
        ('d_1 / 2', 'l_4 + h_skirt'),
        ('d_skirt_id / 2', 'l_4 + h_skirt'),
    ]
    sk = poly_sketch(body, 'SkKnob', 'XZ_Plane', verts, v)
    revolve(body, 'Knob', sk, 'V_Axis')


def build_lock_nut(body, v):
    """Thin hex lock nut GN 909 / GN 909.5 (Type AK only): A/F x b, matching thread d2."""
    sk_hex = poly_sketch(body, 'SkLockNutHex', 'XY_Plane', hex_verts(), v, zoff='z_nut_mid - b_ / 2')
    pad(body, 'LockNutHex', sk_hex, 'b_', v)

    sk_ch = hex_chamfer_sketch(
        body, 'SkLockNutChamfers', 'z_nut_mid - b_ / 2', 'z_nut_mid + b_ / 2', v
    )
    revolve(body, 'LockNutChamfers', sk_ch, 'V_Axis', sub=True)

    bore_verts = [
        ('0', 'z_nut_mid - b_ / 2 - 0.5'),
        ('d_2 / 2', 'z_nut_mid - b_ / 2 - 0.5'),
        ('d_2 / 2', 'z_nut_mid + b_ / 2 + 0.5'),
        ('0', 'z_nut_mid + b_ / 2 + 0.5'),
    ]
    sk_bore = poly_sketch(body, 'SkLockNutBore', 'XZ_Plane', bore_verts, v)
    revolve(body, 'LockNutBore_d2', sk_bore, 'V_Axis', sub=True)


# ---------------- assembly document builder ----------------
JOINT_RETRACT = 'Cylindrical_Retract_LockOut'


def build_doc(typ):
    assert typ in TYPES, typ
    has_nut = (typ == 'AK')
    name = 'model_' + typ
    doc = App.newDocument(name)
    v = values(DEFAULT_SIZE, 'ST')
    make_sheet(doc, typ)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    body_specs = [
        ('GuideBody', build_guide_body),
        ('PlungerPin', build_plunger_pin),
        ('Knob', build_knob),
    ]
    if has_nut:
        body_specs.append(('LockNut', build_lock_nut))

    bodies = {}
    for bn, fn in body_specs:
        b = asm.newObject('PartDesign::Body', bn)
        b.Label = bn
        fn(b, v)
        bodies[bn] = b
        doc.recompute()

    import JointObject

    # Ground the mounting GuideBody
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['GuideBody'])
    gj.Label = 'Grounded_GuideBody'

    def add_joint(label, jtype, b1, b2, offset=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        j.Proxy.setJointConnectors(j, [[b1, ['', '']], [b2, ['', '']]])
        return j

    # Primary operating motion: Cylindrical joint (retraction 0..l2 along +Z, lock-out rotation 0..90 deg about Z)
    cyl = add_joint(JOINT_RETRACT, 'Cylindrical', bodies['GuideBody'], bodies['PlungerPin'])
    cyl.EnableLengthMin = True
    cyl.EnableLengthMax = True
    cyl.LengthMin = 0.0
    cyl.LengthMax = v['l_2']
    cyl.setExpression('.LengthMax', 'Sheet.l_2')
    cyl.EnableAngleMin = True
    cyl.EnableAngleMax = True
    cyl.AngleMin = 0.0
    cyl.AngleMax = v['lock_angle']
    cyl.setExpression('.AngleMax', 'Sheet.lock_angle')

    # Non-removable Knob rigidly fixed to PlungerPin
    add_joint('Fixed_Knob_to_Pin', 'Fixed', bodies['PlungerPin'], bodies['Knob'])

    # Thin hex lock nut (Type AK only) fixed on GuideBody in service
    if has_nut:
        add_joint('Fixed_LockNut_on_Guide', 'Fixed', bodies['GuideBody'], bodies['LockNut'])

    doc.recompute()
    asm.solve()
    doc.recompute()

    path = os.path.join(HERE, name + '.FCStd')
    doc.saveAs(path)
    return doc


# ---------------- export variants, component STLs, and dimension_map.json ----------------
def _sheet_vals(sh):
    keys = [
        'd_1', 'b_', 'd_2', 'P', 'd_3', 'e_', 'l_1', 'l_2', 'l_3', 'l_4', 'l_5', 'AF',
        'lock_angle', 'l_thread', 'h_knob', 'R_hex', 'e_calc', 'l_nut_travel', 'z_nut_mid',
        'd_relief', 'd_sleeve', 'h_sleeve', 'd_skirt', 'h_skirt', 'h_flare', 'ch_knob_top',
    ]
    out = {}
    for k in keys:
        x = sh.get(k)
        out[k] = float(x.Value if hasattr(x, 'Value') else x)
    return out


def _bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def _set_selectors(doc, size, material):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B4', material)
    doc.recompute()
    _set_retraction(doc, 0.0, 0.0)
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (doc.Name, size, material, bad)


def _set_retraction(doc, dz, angle_deg):
    """Position PlungerPin + Knob along the Cylindrical joint axis (Z) and solve assembly."""
    asm = doc.getObject('Assembly')
    pin = doc.getObject('PlungerPin')
    knob = doc.getObject('Knob')
    pl = App.Placement(V(0, 0, dz), App.Rotation(V(0, 0, 1), angle_deg))
    pin.Placement = pl
    knob.Placement = pl
    rc = asm.solve()
    doc.recompute()
    got_z = pin.Placement.Base.z
    got_a = pin.Placement.Rotation.Angle * 180.0 / math.pi
    assert abs(got_z - dz) < 1e-3, (dz, got_z)
    assert abs(got_a - abs(angle_deg)) < 1e-2, (angle_deg, got_a)
    return rc


def _dims_for(v, has_nut):
    l1, l2, l3, l4, l5 = v['l_1'], v['l_2'], v['l_3'], v['l_4'], v['l_5']
    d1, d2, d3, af, e_val, b_val = v['d_1'], v['d_2'], v['d_3'], v['AF'], v['e_'], v['b_']
    z_pin_mid = -l3 - l2 / 2.0
    z_thr_mid = -(l3 + l5) / 2.0
    z_head_mid = l4 + v['h_skirt'] + v['h_flare'] + (v['h_knob'] - v['h_skirt'] - v['h_flare'] - v['ch_knob_top']) / 2.0
    z_hex_mid = l4 / 2.0

    L = []

    def add(sym, view, p1, p2, val, kind='length', state='extended'):
        L.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': state,
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    add('d1', 'elevation_extended', [-d1 / 2.0, 0.0, z_pin_mid], [d1 / 2.0, 0.0, z_pin_mid], d1, 'diameter')
    add('d2', 'elevation_extended', [-d2 / 2.0, 0.0, z_thr_mid], [d2 / 2.0, 0.0, z_thr_mid], d2, 'diameter')
    add('d3', 'elevation_extended', [-d3 / 2.0, 0.0, z_head_mid], [d3 / 2.0, 0.0, z_head_mid], d3, 'diameter')
    add('A/F', 'elevation_extended', [0.0, -af / 2.0, z_hex_mid], [0.0, af / 2.0, z_hex_mid], af, 'length')
    add('e', 'elevation_extended', [-v['R_hex'], 0.0, z_hex_mid], [v['R_hex'], 0.0, z_hex_mid], e_val, 'length')
    add('l1', 'elevation_extended', [0.0, 0.0, -l3 - l2], [0.0, 0.0, l4 + v['h_knob']], l1, 'length')
    add('l2', 'elevation_extended', [0.0, 0.0, -l3 - l2], [0.0, 0.0, -l3], l2, 'length')
    add('l3', 'elevation_extended', [d2 / 2.0, 0.0, -l3], [d2 / 2.0, 0.0, 0.0], l3, 'length')
    add('l4', 'elevation_extended', [0.0, af / 2.0, 0.0], [0.0, af / 2.0, l4], l4, 'length')
    add('l5', 'elevation_retracted', [v['d_relief'] / 2.0, 0.0, -l5], [v['d_relief'] / 2.0, 0.0, 0.0], l5, 'length')
    if has_nut:
        z_nb = v['z_nut_mid'] - b_val / 2.0
        z_nt = v['z_nut_mid'] + b_val / 2.0
        add('b', 'elevation_retracted', [0.0, af / 2.0, z_nb], [0.0, af / 2.0, z_nt], b_val, 'length')
    L.append({
        'symbol': 'lock_out_angle',
        'view': 'elevation_retracted',
        'kind': 'angle',
        'state': {'joint': JOINT_RETRACT, 'translation_mm': l2, 'rotation_deg': v['lock_angle']},
        'p1': None,
        'p2': None,
        'table_value': v['lock_angle'],
        'reason': '90 deg lock-out rotation about Z axis at retracted position +l2 on joint %s' % JOINT_RETRACT,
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
        has_nut = (typ == 'AK')

        for size in SIZES:
            for mat in MATERIALS:
                _set_selectors(doc, size, mat)
                v = _sheet_vals(sh)
                desig = 'GN 607.1-%d-%s-%s' % (size, typ, mat)
                stem = desig.replace(' ', '').replace('/', '_')
                sel = {'Size': size, 'Type': typ, 'Material': mat}

                # Extended (default) state
                Import.export(_bodies_of(doc), os.path.join(var_dir, stem + '.step'))
                index[stem + '.step'] = {
                    'designation': desig,
                    'document': dn + '.FCStd',
                    'selectors': sel,
                    'state': 'extended (0 mm, 0 deg)',
                }
                dmap['sizes'][stem] = _dims_for(v, has_nut)

                # Component STLs for default size & ST material
                if size == DEFAULT_SIZE and mat == 'ST':
                    sub_dir = comp_dir if typ == 'AK' else os.path.join(HERE, 'review', 'stl', 'A')
                    os.makedirs(sub_dir, exist_ok=True)
                    for b in _bodies_of(doc):
                        Mesh.export([b], os.path.join(sub_dir, b.Label + '.stl'))

                # Retracted & locked-out state (+l2 along Z, 90 deg rotation about Z)
                _set_retraction(doc, v['l_2'], v['lock_angle'])
                ret_stem = stem + '__retracted'
                Import.export(_bodies_of(doc), os.path.join(var_dir, ret_stem + '.step'))
                index[ret_stem + '.step'] = {
                    'designation': desig,
                    'document': dn + '.FCStd',
                    'selectors': sel,
                    'state': {
                        'joint': JOINT_RETRACT,
                        'translation_mm': v['l_2'],
                        'rotation_deg': v['lock_angle'],
                    },
                    'note': 'plunger pin retracted flush with bottom face of threaded guide d2 (+l2 along Z) and rotated 90 deg into lock-out rest position',
                }

                if size == DEFAULT_SIZE and mat == 'ST' and typ == 'AK':
                    rd = os.path.join(HERE, 'review', 'stl', 'AK_retracted')
                    os.makedirs(rd, exist_ok=True)
                    for b in _bodies_of(doc):
                        Mesh.export([b], os.path.join(rd, b.Label + '.stl'))

                # Reset to extended state
                _set_retraction(doc, 0.0, 0.0)

        _set_selectors(doc, DEFAULT_SIZE, 'ST')
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'Plunger retraction & 90 deg lock-out',
            'joint': JOINT_RETRACT,
            'kind': 'cylindrical',
            'translation_min_mm': 0.0,
            'translation_max_mm': 'per size: l2',
            'per_size_l2_mm': {str(int(r['d1'])): r['l2'] for r in TABLE},
            'rotation_min_deg': 0.0,
            'rotation_max_deg': LOCK_OUT_ANGLE_DEG,
            'source': 'pdf_pages/page-1.png (Description: rotated by 90 deg after being retracted; Metric table l2)',
        },
        {
            'name': 'Lock nut threading adjustment (Type AK only)',
            'joint': 'Fixed_LockNut_on_Guide (clamped in service)',
            'kind': 'adjustment',
            'travel_mm': {str(int(r['d1'])): r['l3'] - r['l5'] - r['b'] for r in TABLE},
            'source': 'pdf_pages/page-1.png (Metric table b, l3, l5; Assembly examples)',
        },
    ]

    index['_notes'] = (
        'File names = catalog designation with spaces removed (GN607.1-<d1>-<Type>-<Material>). '
        'Material ST vs NI is non-geometric (data/spring-load only), so ST and NI STEP files are geometrically identical. '
        'Type A omits the thin hex lock nut; Type AK includes it.'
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

    if MODE in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build'):
    main()

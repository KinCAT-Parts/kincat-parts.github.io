#!/usr/bin/env python3
"""
GN 648.5 Rod End Bearings — Stainless Steel, Tapped Type (JW Winco / Elesa+Ganter)
Parametric FreeCAD 1.1 build script and invariant checker.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verifies table,
                                        # algebraic relations, and assumptions for every size/type.
  freecadcmd build.py                   # Builds model_NH.FCStd and model_WH_WK.FCStd (all 12 sizes
                                        # d1=5..30), exports variants/*.step (+ tilt),
                                        # components/*.stl, variants/index.json, and dimension_map.json.
                                        # Env GN_MODE=build|export|all (default: all).
"""

import json
import math
import os
import re
import sys

try:
    import FreeCAD as App
    import Part
    import Sketcher
    HAS_FREECAD = True
except ImportError:
    App = None
    Part = None
    Sketcher = None
    HAS_FREECAD = False

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not (os.path.exists(os.path.join(HERE, 'family.json')) or os.path.exists(os.path.join(HERE, 'build.py'))):
    HERE = os.getcwd()

_mode_file = os.path.join(HERE, 'work', 'mode.txt')
if os.environ.get('GN_MODE'):
    MODE = os.environ['GN_MODE'].strip()
elif os.path.exists(_mode_file):
    with open(_mode_file, 'r', encoding='utf-8') as _f:
        MODE = _f.read().strip()
else:
    MODE = 'all'

V = App.Vector if HAS_FREECAD else None

# ---------------- catalog table (family.json / pdf_pages/page-2.png, millimetres) ----------------
FAMILY_CODE = 'GN 648.5'
FAMILY_TITLE = 'Rod End Bearings — Stainless Steel, Tapped Type'
DEFAULT_SIZE = 10
JOINT_NAME = 'Ball_InternalRing'

COLS = [
    'd1', 'd2_RH', 'd2_LH',
    'b1', 'b2', 'd3', 'd4', 'd5', 'd6', 'l1', 'l2', 'AF', 't', 'w',
]

# Columns: d1 | d2_RH | d2_LH | b1 | b2 | d3 | d4 | d5 | d6 | l1 | l2 | A/F | t | w
RAW = """5|M 5|M 5L|8|6|7.7|18|9|11|27|36|9|10|13
6|M 6|M 6L|9|6.75|8.9|20|10|13|30|40|11|12|13
8|M 8|M 8L|12|9|10.4|24|12.5|16|36|48|13|16|14
10|M 10|M 10L|14|10.5|12.9|28|15|19|43|57|17|20|13
12|M 12|M 12L|16|12|15.4|32|17.5|22|50|66|19|22|13
14|M 14|M 14L|19|13.5|16.8|36|20|25|57|75|22|25|16
16|M 16|M 16L|21|15|19.3|42|22|27|64|85|22|28|15
18|M 18 x 1.5|M 18 x 1.5L|23|16.5|21.8|46|25|31|71|94|27|32|15
20|M 20 x 1.5|M 20 x 1.5L|25|18|24.3|50|27.5|34|77|102|32|33|14
22|M 22 x 1.5|M 22 x 1.5L|28|20|25.8|54|30|37|84|111|32|37|15
25|M 24 x 2|M 24 x 2L|31|22|29.6|60|33.5|42|94|124|36|42|15
30|M 30 x 2|M 30 x 2L|37|25|34.8|70|40|51|110|145|41|51|17"""

# Internal metric thread nominal diameter and pitch (ISO 261/262; note d1=25 pairs with M24x2)
THREAD_STD = {
    5: (5.0, 0.8),
    6: (6.0, 1.0),
    8: (8.0, 1.25),
    10: (10.0, 1.5),
    12: (12.0, 1.75),
    14: (14.0, 2.0),
    16: (16.0, 2.0),
    18: (18.0, 1.5),
    20: (20.0, 1.5),
    22: (22.0, 1.5),
    25: (24.0, 2.0),
    30: (30.0, 2.0),
}

TYPES_ALL = ['NH', 'WH', 'WK']
THREADS_ALL = ['RH', 'LH']

TABLE = []
for _line in RAW.splitlines():
    _parts = _line.split('|')
    _row = {}
    for _k, _v in zip(COLS, _parts):
        if _k.startswith('d2_'):
            _row[_k] = _v
        else:
            _row[_k] = float(_v)
    _d1 = int(_row['d1'])
    _row['d2_mm'], _row['P_mm'] = THREAD_STD[_d1]
    TABLE.append(_row)

SIZES = [int(r['d1']) for r in TABLE]

# Spreadsheet alias for each catalog symbol (d1, b1, l1 ... are cell addresses in FreeCAD)
SYM_ALIAS = {
    'd1': 'd_1', 'd2': 'd_2', 'b1': 'b_1', 'b2': 'b_2', 'd3': 'd_3', 'd4': 'd_4',
    'd5': 'd_5', 'd6': 'd_6', 'l1': 'l_1', 'l2': 'l_2', 'A/F': 'AF', 't': 't_', 'w': 'w',
}

TCOL = {
    'd1': 'A', 'd2_RH': 'B', 'd2_LH': 'C',
    'b1': 'D', 'b2': 'E', 'd3': 'F', 'd4': 'G', 'd5': 'H', 'd6': 'I',
    'l1': 'J', 'l2': 'K', 'AF': 'L', 't': 'M', 'w': 'N',
    'd2_mm': 'O', 'P_mm': 'P',
}

# ---------------- derived & assumed dimensions (Python syntax on sheet aliases) ----------------
DERIVED = [
    ('R_ball', 'sqrt((d_3/2)**2 + (b_1/2)**2)',
     'sphere radius of internal ring, uniquely determined by d3 and b1 (D_ball = sqrt(d3^2 + b1^2))'),
    ('r_open', 'sqrt(R_ball**2 - (b_2/2)**2)',
     'bearing socket opening radius at housing eye faces, implied by R_ball and b2'),
]

ASSUME = [
    ('t_sock', '0.08*d_1 + 0.3', 'bearing socket radial wall thickness (not dimensioned)'),
    ('D_sock', '2*R_ball + 2*t_sock', 'bearing socket outer diameter = housing eye inner bore'),
    ('R_crown', '0.75*d_4', 'radius of crowned eye periphery in axial section (estimated from drawing)'),
    ('h_col', '0.115*l_1', 'axial height of bottom wrench-flat collar d6 (estimated from drawing vs l1)'),
    ('ch_col', '0.3*(d_6 - d_5)/2', 'chamfer at bottom collar shoulder transitioning from d6 to d5'),
    ('z_flare', 'l_1 - 0.675*d_4', 'axial height where shank d5 begins flaring into eye head d4 (estimated)'),
    ('z_taper', 'l_1 - 0.375*d_4', 'axial height where side taper reaches eye thickness b2 (estimated)'),
    ('d_core', 'd_2 - P', 'tap-drill / unthreaded bore diameter beyond thread depth t'),
    ('t_bore', 't_ + 0.4*d_2', 'blind drilled pocket depth beyond usable thread depth t (not dimensioned)'),
    ('h_cone', '(d_core/2)/tan(59)', '118 deg drill point cone height at blind hole end (Types WH/WK)'),
    ('d_lube', '0.2*d_2', 'internal vertical grease channel diameter from blind pocket to socket (Type NH only)'),
    ('z_nip', 't_ + 0.2*d_2', 'axial height of radial lubrication nipple centerline above bottom face (Type NH only)'),
    ('d_nip_pin', '0.18*d_5', 'lubrication nipple press-fit shank diameter = radial cross-hole diameter (Type NH only)'),
    ('d_nip_head', '0.25*d_5', 'lubrication nipple head outer diameter (Type NH only)'),
    ('h_nip_head', '0.12*d_5', 'lubrication nipple head protrusion above shank surface (Type NH only)'),
    ('d_nip_bore', '0.08*d_5', 'lubrication nipple internal grease bore diameter (Type NH only)'),
]

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'tan': lambda deg: math.tan(math.radians(deg)),
}


def row_of(size):
    for r in TABLE:
        if int(r['d1']) == int(size):
            return r
    raise KeyError('Unknown GN 648.5 size d1=%r' % (size,))


def values(size):
    r = row_of(size)
    v = {
        'd_1': r['d1'],
        'b_1': r['b1'],
        'b_2': r['b2'],
        'd_3': r['d3'],
        'd_4': r['d4'],
        'd_5': r['d5'],
        'd_6': r['d6'],
        'l_1': r['l1'],
        'l_2': r['l2'],
        'AF': r['AF'],
        't_': r['t'],
        'w': r['w'],
        'd_2': r['d2_mm'],
        'P': r['P_mm'],
    }
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


_ALIAS_NAMES = set(values(DEFAULT_SIZE).keys())


def fc_expr(e):
    """Convert a Python expression on sheet aliases into a FreeCAD Spreadsheet expression."""
    e = e.replace('**2', '^2')
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in _ALIAS_NAMES else m.group(1),
        e,
    )


def ev(e, v):
    return eval(e, dict(EXPR_FUNCS), dict(v))


# ---------------- invariant checks (runs in plain Python without FreeCAD) ----------------
def check_invariants(verbose=False):
    """Verify all catalog table values, algebraic relations, type availability, and assumptions."""
    assert len(TABLE) == 12, 'Expected 12 catalog sizes, got %d' % len(TABLE)
    assert SIZES == [5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 30], SIZES

    # Cross-check against family.json if present alongside build.py
    fam_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fam_path):
        with open(fam_path, 'r', encoding='utf-8') as f:
            fam = json.load(f)
        fam_rows = fam['table']['rows']
        assert len(fam_rows) == len(TABLE), 'Row count mismatch with family.json'
        for r, fr in zip(TABLE, fam_rows):
            for k_tab, k_fam in [
                ('d1', 'd1'), ('d2_RH', 'd2_RH'), ('d2_LH', 'd2_LH'),
                ('b1', 'b1'), ('b2', 'b2'), ('d3', 'd3'), ('d4', 'd4'), ('d5', 'd5'), ('d6', 'd6'),
                ('l1', 'l1'), ('l2', 'l2'), ('AF', 'A/F'), ('t', 't'), ('w', 'w'),
            ]:
                assert r[k_tab] == fr[k_fam], (
                    'Mismatch vs family.json at d1=%s key=%s: %r != %r'
                    % (r['d1'], k_tab, r[k_tab], fr[k_fam])
                )

    checked = 0
    for r in TABLE:
        s = int(r['d1'])
        v = values(s)
        for thread in THREADS_ALL:
            for typ in TYPES_ALL:
                # 1. Exact catalog identity: l2 == l1 + d4/2
                assert abs(v['l_2'] - (v['l_1'] + v['d_4'] / 2.0)) < 1e-9, (s, v['l_2'], v['l_1'], v['d_4'])
                # 2. Monotonicity / clearance of core catalog dimensions
                assert v['d_3'] > v['d_1'] > 0, (s, v['d_3'], v['d_1'])
                assert v['b_1'] > v['b_2'] > 0, (s, v['b_1'], v['b_2'])
                assert v['d_4'] > v['D_sock'] > 2.0 * v['R_ball'] > v['d_3'], (s, v['d_4'], v['D_sock'], v['R_ball'])
                assert v['d_4'] - v['D_sock'] > 2.0, (s, 'thin eye wall', v['d_4'], v['D_sock'])
                assert v['d_6'] > v['AF'] >= v['d_5'] - 1e-9, (s, v['d_6'], v['AF'], v['d_5'])
                assert v['d_5'] > v['b_2'], (s, 'side taper requires d5 > b2', v['d_5'], v['b_2'])
                assert v['d_5'] > v['d_2'] > v['d_core'] > 0, (s, thread, v['d_5'], v['d_2'], v['d_core'])
                # 3. Spherical ball diameter & tilt angle consistency
                d_ball = 2.0 * v['R_ball']
                w_geom = math.degrees(math.asin(v['b_1'] / d_ball) - math.asin(v['b_2'] / d_ball))
                assert abs(w_geom - v['w']) < 1.0, (s, 'tilt angle mismatch', w_geom, v['w'])
                # 4. Crowned eye geometry & positive face width
                assert v['R_crown'] > v['b_2'] / 2.0, (s, v['R_crown'], v['b_2'])
                r_eye_face = v['d_4'] / 2.0 - v['R_crown'] + math.sqrt(v['R_crown'] ** 2 - (v['b_2'] / 2.0) ** 2)
                assert r_eye_face > v['D_sock'] / 2.0 + 0.5, (s, r_eye_face, v['D_sock'] / 2.0)
                # 5. Shank, collar, flare, and blind bore non-interference
                assert v['h_col'] > v['ch_col'] > 0, (s, v['h_col'], v['ch_col'])
                assert v['z_flare'] > v['h_col'] + 1.0, (s, v['z_flare'], v['h_col'])
                assert v['z_taper'] > v['z_flare'], (s, v['z_taper'], v['z_flare'])
                eye_bottom = v['l_1'] - v['D_sock'] / 2.0
                if typ == 'NH':
                    assert v['t_bore'] + 0.1 < eye_bottom, (s, thread, typ, v['t_bore'], eye_bottom)
                    assert v['z_nip'] + v['d_nip_head'] / 2.0 < v['z_flare'] - 0.2, (s, thread, v['z_nip'], v['z_flare'])
                    assert v['z_nip'] - v['d_nip_head'] / 2.0 > v['h_col'] + 0.2, (s, thread, v['z_nip'], v['h_col'])
                    assert v['d_core'] > v['d_lube'] > 0, (s, thread, v['d_core'], v['d_lube'])
                    assert v['d_nip_head'] > v['d_nip_pin'] > v['d_nip_bore'] > 0, (s, v['d_nip_head'])
                else:
                    assert v['t_bore'] + v['h_cone'] + 0.1 < eye_bottom, (
                        s, thread, typ, v['t_bore'] + v['h_cone'], eye_bottom
                    )
                # 6. Tangent line from (d5/2, z_flare) to circle (0, l1, d4/2) exists (point outside circle)
                dist_to_eye = math.hypot(v['d_5'] / 2.0, v['z_flare'] - v['l_1'])
                assert dist_to_eye > v['d_4'] / 2.0 + 0.5, (s, dist_to_eye, v['d_4'] / 2.0)
                checked += 1

    if verbose:
        print(
            'INVARIANTS OK: %s (%d sizes, %d valid size/thread/type combinations verified)'
            % (FAMILY_CODE, len(TABLE), checked)
        )
        print('  Sizes (all types NH, WH, WK): %s' % SIZES)
        print('  Threads: %s (note d1=25 -> M 24 x 2 / M 24 x 2L)' % THREADS_ALL)
    return checked


# ---------------- spreadsheet ----------------
def make_sheet(doc, doc_kind):
    """Build Spreadsheet::Sheet with selectors, current dims, derived/assumed dims,
    and full catalog table dynamically placed below all derived/assumed rows (T0 = r + 3).
    doc_kind: 'NH' (lubricated, with nipple) or 'WH_WK' (self-lubricating, no nipple).
    """
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    default_type = 'NH' if doc_kind == 'NH' else 'WH'
    type_note = (
        'NH (lubrication nipple, bronze socket) - fixed by document'
        if doc_kind == 'NH'
        else 'WH (Bronze+PTFE/100Cr6) or WK (316Ti+PTFE/420SS); identical geometry, no nipple'
    )

    sh.set('A1', 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (bore d1 mm: 5,6,8,10,12,14,16,18,20,22,25,30)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Thread (RH or LH; data-only handedness at nominal cylinder level)')
    sh.set('B3', 'RH')
    sh.setAlias('B3', 'Thread')
    sh.set('A4', 'Type (%s)' % type_note)
    sh.set('B4', default_type)
    sh.setAlias('B4', 'Type')

    # Current dimensions block: record rows so formulas can reference dynamic T0 once computed
    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, w in degrees)')
    dim_rows = [
        ('d1 (bore, H7)', 'd_1', 'd1'),
        ('b1 (internal ring width, -0.12)', 'b_1', 'b1'),
        ('b2 (housing eye width)', 'b_2', 'b2'),
        ('d3 (internal ring end-face diameter)', 'd_3', 'd3'),
        ('d4 (housing eye outer diameter)', 'd_4', 'd4'),
        ('d5 (housing shank outer diameter)', 'd_5', 'd5'),
        ('d6 (housing bottom collar outer diameter)', 'd_6', 'd6'),
        ('l1 (bottom face to bore d1 centerline)', 'l_1', 'l1'),
        ('l2 (overall length = l1 + d4/2, not driving)', 'l_2', 'l2'),
        ('A/F (width across parallel wrench flats)', 'AF', 'AF'),
        ('t (usable internal thread depth)', 't_', 't'),
        ('w (max tilting angle per side, deg)', 'w', 'w'),
        ('d2 nominal thread diameter (mm)', 'd_2', 'd2_mm'),
        ('P thread pitch (ISO 261, mm)', 'P', 'P_mm'),
    ]
    r = 7
    pending_sel = []
    for lab, al, col in dim_rows:
        sh.set('A%d' % r, lab)
        pending_sel.append((r, al, col))
        r += 1

    r_desig = r
    sh.set('A%d' % r_desig, 'd2 thread designation (RH / LH)')
    r += 1

    sh.set('A%d' % r, 'thread length (full thread) = t')
    sh.set('B%d' % r, '=t_')
    sh.setAlias('B%d' % r, 'd2_length')
    r += 2

    sh.set('A%d' % r, 'INTERFACE (design-around values)')
    r += 1
    iface = [
        ('bore axis height above shank end face (= l1), bore axis along model Y', 'iface_bore_axis_z', 'l_1'),
        ('mounting bore diameter d1 (H7)', 'iface_bore_d', 'd_1'),
        ('clamping width of internal ring end faces b1 (-0.12)', 'iface_clamp_width', 'b_1'),
        ('internal thread d2 depth t (from bottom face z=0, axis = model Z)', 'iface_thread_depth', 't_'),
        ('wrench flats across A/F (normals along model Y)', 'iface_AF', 'AF'),
        ('tilt range +-w (deg), spherical joint about bore center (0, 0, l1)', 'iface_tilt', 'w'),
        ('overall length l2', 'iface_overall_length', 'l_2'),
    ]
    for lab, al, src in iface:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + src)
        sh.setAlias('B%d' % r, al)
        r += 1

    r += 1
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for name, expr, desc in DERIVED:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (undimensioned in catalog; estimated proportionally)')
    r += 1
    for name, expr, desc in ASSUME:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    # Dynamically place catalog table below all derived/assumed rows
    T0 = r + 3

    def sel(col):
        parts = ['Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])]
        return '(' + ' : '.join(parts) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    for row_idx, al, col in pending_sel:
        sh.set('B%d' % row_idx, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % row_idx, al)

    sh.set(
        'B%d' % r_desig,
        '=Thread == <<LH>> ? %s : %s' % (sel(TCOL['d2_LH']), sel(TCOL['d2_RH'])),
    )
    sh.setAlias('B%d' % r_desig, 'd2_designation')

    sh.set(
        'A%d' % (T0 - 2),
        'CATALOG TABLE GN 648.5 (mm) - all 12 sizes d1=5..30 (Types NH, WH, WK; RH and LH)',
    )
    hdrs = [
        'd1 H7 (Bore)', 'd2 Right hand', 'd2 Left hand',
        'b1 -0.12', 'b2', 'd3', 'd4', 'd5', 'd6', 'l1', 'l2', 'A/F', 't', 'w (deg)',
        'd2 mm', 'P mm',
    ]
    for col_letter, hdr in zip('ABCDEFGHIJKLMNOP', hdrs):
        sh.set('%s%d' % (col_letter, T0 - 1), hdr)

    for i, row in enumerate(TABLE):
        for key, col in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col, T0 + i), val if isinstance(val, str) else ('%g' % val))

    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'MATERIALS & SPECIFICATION (data, drive nothing)')
    r += 1
    sh.set('A%d' % r, 'Housing')
    sh.set('B%d' % r, 'Stainless steel AISI 431, forged, polished')
    r += 1
    if doc_kind == 'NH':
        sh.set('A%d' % r, 'Type NH pairing')
        sh.set('B%d' % r, 'Bronze CuSn8 bearing socket / 100Cr6 hard-chrome steel internal ring; lubrication nipple')
    else:
        sh.set('A%d' % r, 'Type WH pairing')
        sh.set('B%d' % r, 'Bronze CuSn8 + PTFE socket / 100Cr6 hard-chrome steel internal ring; self-lubricating')
        r += 1
        sh.set('A%d' % r, 'Type WK pairing')
        sh.set('B%d' % r, 'Stainless steel AISI 316Ti + PTFE socket / Stainless steel 420 internal ring; self-lubricating')
    r += 1
    sh.set('A%d' % r, 'Symbol to alias mapping')
    sh.set('B%d' % r, '; '.join('%s->%s' % kv for kv in SYM_ALIAS.items()))
    return sh


# ---------------- sketch & feature helpers (FreeCAD 1.1 Sketcher hygiene) ----------------
def plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def cons_point(sk, g, p, xe, ye, v):
    """Constrain point (g, p) using evaluated numeric values ev(xe, v)/ev(ye, v) before setExpression."""
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1))
        return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, ev(xe, v)))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(xe))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, ev(ye, v)))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(ye))


def profile(body, name, role, verts, segs, v, zoff=None):
    """Create a closed constrained sketch profile.
    verts: list of (xexpr|None, yexpr|None)
    segs[i]: joins verts[i] -> verts[(i+1)%n]: 'L' or ('A', cx, cy, rexpr).
    ArcOfCircle DOF rule:
      - If both endpoints are constrained (4 DOF):
          * For exact 180 deg semicircles (chord == 2*R): constrain center Y (or X) instead of Radius.
          * Otherwise: constrain ONLY Radius (1 DOF) and NEVER (cx, cy).
      - Otherwise (endpoints leave >=2 DOF free): constrain center (cx, cy) and Radius.
    """
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))

    n = len(verts)
    pts = [[None if xe is None else ev(xe, v), None if ye is None else ev(ye, v)] for xe, ye in verts]
    for i, s in enumerate(segs):
        if s != 'L':
            cx, cy = ev(s[1], v), ev(s[2], v)
            j = (i + 1) % n
            R = ev(s[3], v) if s[3] else math.hypot(pts[i][0] - cx, pts[i][1] - cy)
            for k in (i, j):
                if pts[k][0] is None:
                    pts[k][0] = cx + math.sqrt(R * R - (pts[k][1] - cy) ** 2)
                if pts[k][1] is None:
                    pts[k][1] = cy + math.sqrt(R * R - (pts[k][0] - cx) ** 2)

    geo = []
    for i, s in enumerate(segs):
        j = (i + 1) % n
        a, b = V(pts[i][0], pts[i][1], 0), V(pts[j][0], pts[j][1], 0)
        if s == 'L':
            g = sk.addGeometry(Part.LineSegment(a, b))
            geo.append((g, 1, 2))
        else:
            c = V(ev(s[1], v), ev(s[2], v), 0)
            R = (a - c).Length
            aa, ab = math.atan2(a.y - c.y, a.x - c.x), math.atan2(b.y - c.y, b.x - c.x)
            if (ab - aa) % (2 * math.pi) < math.pi:
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), aa, aa + (ab - aa) % (2 * math.pi))
                g = sk.addGeometry(arc)
                geo.append((g, 1, 2))
            else:
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), ab, ab + (aa - ab) % (2 * math.pi))
                g = sk.addGeometry(arc)
                geo.append((g, 2, 1))

            both_ends_fixed = (None not in verts[i] and None not in verts[j])
            if both_ends_fixed:
                chord = (a - b).Length
                if abs(chord - 2.0 * R) < 1e-6:
                    # Exact 180 deg semicircle: constrain center Y (horizontal chord) or X (vertical chord)
                    if abs(a.x - b.x) >= abs(a.y - b.y):
                        cons_point(sk, g, 3, None, s[2], v)
                    else:
                        cons_point(sk, g, 3, s[1], None, v)
                else:
                    # Both endpoints constrained (4 DOF): constrain ONLY Radius (1 DOF), never (cx, cy)
                    ci = sk.addConstraint(Sketcher.Constraint('Radius', g, R))
                    sk.setExpression('Constraints[%d]' % ci, fc_expr(s[3]))
            else:
                cons_point(sk, g, 3, s[1], s[2], v)
                if s[3]:
                    ci = sk.addConstraint(Sketcher.Constraint('Radius', g, R))
                    sk.setExpression('Constraints[%d]' % ci, fc_expr(s[3]))

    for i in range(n):
        gp, pp = geo[i - 1][0], geo[i - 1][2]
        gn, pn = geo[i][0], geo[i][1]
        sk.addConstraint(Sketcher.Constraint('Coincident', gp, pp, gn, pn))
        xe, ye = verts[i]
        cons_point(sk, gn, pn, xe, ye, v)
    return sk


def profile_into(sk, verts, v):
    """Add a closed polygon to an existing sketch with every vertex constrained by expressions."""
    n = len(verts)
    pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
    gs = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])) for i in range(n)]
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1], v)
    return gs


def revolve(body, name, sk, axis, sub=False):
    feat = body.newObject('PartDesign::Groove' if sub else 'PartDesign::Revolution', name)
    feat.Profile = sk
    feat.ReferenceAxis = (sk, [axis])
    feat.Angle = 360.0
    sk.Visibility = False
    return feat


def pocket_through(body, name, sk):
    feat = body.newObject('PartDesign::Pocket', name)
    feat.Profile = sk
    feat.Type = 'ThroughAll'
    if 'SideType' in feat.PropertiesList:
        feat.SideType = 'Symmetric'
    else:
        feat.Midplane = True
    sk.Visibility = False
    return feat


def neck_sketch(body, v):
    """Face-view flank: line from shank edge (d5/2, z_flare) tangent to eye circle d4; revolved about shank axis."""
    sk = body.newObject('Sketcher::SketchObject', 'SkNeck')
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'

    R, l1, px, pz = v['d_4'] / 2.0, v['l_1'], v['d_5'] / 2.0, v['z_flare']
    dx, dz = px, pz - l1
    D = math.hypot(dx, dz)
    phi = math.atan2(dz, dx)
    al = math.acos(R / D)
    T = max([(R * math.cos(phi + s * al), l1 + R * math.sin(phi + s * al)) for s in (1, -1)], key=lambda q: q[0])

    A, B, C, Dp = V(0, pz, 0), V(px, pz, 0), V(T[0], T[1], 0), V(0, T[1], 0)
    g0 = sk.addGeometry(Part.LineSegment(A, B))
    g1 = sk.addGeometry(Part.LineSegment(B, C))
    g2 = sk.addGeometry(Part.LineSegment(C, Dp))
    g3 = sk.addGeometry(Part.LineSegment(Dp, A))
    gc = sk.addGeometry(Part.Circle(V(0, l1, 0), V(0, 0, 1), R), True)

    for a, b in ((g0, g1), (g1, g2), (g2, g3), (g3, g0)):
        sk.addConstraint(Sketcher.Constraint('Coincident', a, 2, b, 1))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g0, 1, -2))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g2, 2, -2))
    sk.addConstraint(Sketcher.Constraint('Horizontal', g0))
    sk.addConstraint(Sketcher.Constraint('Horizontal', g2))

    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g0, 1, pz))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('z_flare'))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g0, 2, px))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('d_5/2'))

    sk.addConstraint(Sketcher.Constraint('PointOnObject', gc, 3, -2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, gc, 3, l1))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('l_1'))
    ci = sk.addConstraint(Sketcher.Constraint('Diameter', gc, 2 * R))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('d_4'))

    gr = sk.addGeometry(Part.LineSegment(V(0, l1, 0), C), True)
    sk.addConstraint(Sketcher.Constraint('Coincident', gr, 1, gc, 3))
    sk.addConstraint(Sketcher.Constraint('Coincident', gr, 2, g1, 2))
    sk.addConstraint(Sketcher.Constraint('Perpendicular', gr, g1))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g1, 2, gc))
    return sk


# ---------------- PartDesign bodies ----------------
def build_housing(body, v, has_nipple):
    # Eye head revolved about bore axis (model Y), crowned periphery R_crown, width b2
    sk = profile(
        body, 'SkEye', 'XY_Plane',
        [('0', '-b_2/2'), (None, '-b_2/2'), (None, 'b_2/2'), ('0', 'b_2/2')],
        ['L', ('A', 'd_4/2 - R_crown', '0', 'R_crown'), 'L', 'L'],
        v, zoff='l_1',
    )
    revolve(body, 'Eye', sk, 'V_Axis')

    # Shank (d5) and bottom cylindrical collar (d6) with shoulder chamfer
    sk = profile(
        body, 'SkShank', 'XZ_Plane',
        [
            ('0', '0'), ('d_6/2', '0'), ('d_6/2', 'h_col - ch_col'),
            ('d_6/2 - ch_col', 'h_col'), ('d_5/2', 'h_col'),
            ('d_5/2', 'z_flare'), ('0', 'z_flare'),
        ],
        ['L'] * 7, v,
    )
    revolve(body, 'ShankAndCollar', sk, 'V_Axis')

    # Eye-to-shank neck flare tangent to d4
    sk = neck_sketch(body, v)
    revolve(body, 'NeckFlare', sk, 'V_Axis')

    # Side taper from shank d5 at z_flare down to eye thickness b2 at z_taper
    sk = body.newObject('Sketcher::SketchObject', 'SkTaper')
    sk.AttachmentSupport = [(plane(body, 'YZ_Plane'), '')]
    sk.MapMode = 'FlatFace'
    for s in ('', '-'):
        profile_into(
            sk,
            [
                (s + 'd_5/2', 'z_flare'), (s + 'b_2/2', 'z_taper'),
                (s + 'b_2/2', 'l_1 + d_4'), (s + 'd_4', 'l_1 + d_4'), (s + 'd_4', 'z_flare'),
            ],
            v,
        )
    pocket_through(body, 'SideTaper', sk)

    # Through-bore in housing eye for bearing socket (diameter D_sock)
    sk = body.newObject('Sketcher::SketchObject', 'SkEyeBore')
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'
    g = sk.addGeometry(Part.Circle(V(0, v['l_1'], 0), V(0, 0, 1), v['D_sock'] / 2.0))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g, 3, -2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, 3, v['l_1']))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('l_1'))
    ci = sk.addConstraint(Sketcher.Constraint('Diameter', g, v['D_sock']))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('D_sock'))
    pocket_through(body, 'EyeBore', sk)

    # Two parallel wrench flats (A/F) on bottom collar d6, parallel to eye faces (normals along Y)
    sk = body.newObject('Sketcher::SketchObject', 'SkFlats')
    sk.AttachmentSupport = [(plane(body, 'YZ_Plane'), '')]
    sk.MapMode = 'FlatFace'
    for s in ('', '-'):
        profile_into(
            sk,
            [(s + 'AF/2', '-1'), (s + 'd_6', '-1'), (s + 'd_6', 'h_col + 1'), (s + 'AF/2', 'h_col + 1')],
            v,
        )
    pocket_through(body, 'WrenchFlats', sk)

    # Internal tapped hole d2 (depth t) + unthreaded pocket (+ vertical grease channel on Type NH,
    # or 118 deg conical drill point on Types WH/WK)
    if has_nipple:
        verts = [
            ('0', '0'), ('d_2/2', '0'), ('d_2/2', 't_'),
            ('d_core/2', 't_'), ('d_core/2', 't_bore'),
            ('d_lube/2', 't_bore'), ('d_lube/2', 'l_1'), ('0', 'l_1'),
        ]
    else:
        verts = [
            ('0', '0'), ('d_2/2', '0'), ('d_2/2', 't_'),
            ('d_core/2', 't_'), ('d_core/2', 't_bore'), ('0', 't_bore + h_cone'),
        ]
    sk = profile(body, 'SkThreadBore', 'XZ_Plane', verts, ['L'] * len(verts), v)
    revolve(body, 'ThreadBore_d2_LubeChannel' if has_nipple else 'ThreadBore_d2', sk, 'V_Axis', sub=True)

    # Radial cross-hole for lubrication nipple on +X side of shank (Type NH only)
    if has_nipple:
        sk = profile(
            body, 'SkNippleHole', 'XY_Plane',
            [('0', '0'), ('d_5', '0'), ('d_5', 'd_nip_pin/2'), ('0', 'd_nip_pin/2')],
            ['L'] * 4, v, zoff='z_nip',
        )
        revolve(body, 'NippleHole', sk, 'H_Axis', sub=True)


def build_socket(body, v):
    sk = profile(
        body, 'SkSocket', 'XY_Plane',
        [(None, '-b_2/2'), (None, 'b_2/2'), ('D_sock/2', 'b_2/2'), ('D_sock/2', '-b_2/2')],
        [('A', '0', '0', 'R_ball'), 'L', 'L', 'L'],
        v, zoff='l_1',
    )
    revolve(body, 'Socket', sk, 'V_Axis')


def build_ring(body, v):
    # Both arc endpoints are fixed at (d_3/2, +-b_1/2); profile() constrains ONLY Radius = R_ball
    sk = profile(
        body, 'SkRing', 'XY_Plane',
        [('d_1/2', '-b_1/2'), ('d_3/2', '-b_1/2'), ('d_3/2', 'b_1/2'), ('d_1/2', 'b_1/2')],
        ['L', ('A', '0', '0', 'R_ball'), 'L', 'L'],
        v, zoff='l_1',
    )
    revolve(body, 'Ring', sk, 'V_Axis')


def build_nipple(body, v):
    x0, x1 = 'd_core/2', 'd_5/2'
    x2, x3 = 'd_5/2 + 0.7*h_nip_head', 'd_5/2 + h_nip_head'
    verts = [
        (x0, 'd_nip_bore/2'), (x0, 'd_nip_pin/2'), (x1, 'd_nip_pin/2'),
        (x1, 'd_nip_head/2'), (x2, 'd_nip_head/2'), (x3, 'd_nip_head/4'), (x3, 'd_nip_bore/2'),
    ]
    sk = profile(body, 'SkNipple', 'XY_Plane', verts, ['L'] * len(verts), v, zoff='z_nip')
    revolve(body, 'Nipple', sk, 'H_Axis')


# ---------------- assembly document builder ----------------
def build_doc(doc_kind):
    assert doc_kind in ('NH', 'WH_WK'), doc_kind
    has_nipple = (doc_kind == 'NH')
    doc_name = 'model_NH' if has_nipple else 'model_WH_WK'
    doc = App.newDocument(doc_name)
    v = values(DEFAULT_SIZE)
    make_sheet(doc, doc_kind)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    part_specs = [
        ('Housing', lambda b: build_housing(b, v, has_nipple)),
        ('BearingSocket', lambda b: build_socket(b, v)),
        ('InternalRing', lambda b: build_ring(b, v)),
    ]
    if has_nipple:
        part_specs.append(('LubricationNipple', lambda b: build_nipple(b, v)))

    bodies = {}
    for bn, fn in part_specs:
        b = asm.newObject('PartDesign::Body', bn)
        b.Label = bn
        fn(b)
        bodies[bn] = b
        doc.recompute()

    import JointObject

    H = bodies['Housing']
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, H)
    gj.Label = 'Grounded_Housing'

    def add_joint(label, jtype, b2, offset=None, zexpr=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        if zexpr:
            j.setExpression('.Offset1.Base.z', zexpr)
            j.setExpression('.Offset2.Base.z', zexpr)
        j.Proxy.setJointConnectors(j, [[H, ['', '']], [b2, ['', '']]])
        return j

    add_joint('Fixed_Socket_in_Housing', 'Fixed', bodies['BearingSocket'])
    if has_nipple:
        add_joint('Fixed_Nipple_in_Housing', 'Fixed', bodies['LubricationNipple'])

    # 3-DOF Ball (spherical) joint centered at bore/shank intersection (0, 0, l1);
    # allows 360 deg spin about bore axis d1 and +-w omnidirectional tilt (documented in Sheet.w)
    ball = add_joint(
        JOINT_NAME, 'Ball', bodies['InternalRing'],
        App.Placement(V(0, 0, v['l_1']), App.Rotation()),
        'Sheet.l_1',
    )
    if 'EnableAngleMin' in ball.PropertiesList:
        ball.EnableAngleMin = True
        ball.EnableAngleMax = True
        ball.AngleMin = -v['w']
        ball.AngleMax = v['w']
        ball.setExpression('.AngleMin', '-Sheet.w')
        ball.setExpression('.AngleMax', 'Sheet.w')

    doc.recompute()
    asm.solve()
    doc.recompute()

    out_path = os.path.join(HERE, doc_name + '.FCStd')
    doc.saveAs(out_path)
    return doc


# ---------------- variant & dimension_map export ----------------
def sheet_vals(sh):
    keys = [
        'd_1', 'd_2', 'P', 'b_1', 'b_2', 'd_3', 'd_4', 'd_5', 'd_6',
        'l_1', 'l_2', 'AF', 't_', 'w', 'R_ball', 'D_sock',
        'h_col', 'ch_col', 'z_flare', 'z_nip', 'R_crown',
    ]
    out = {}
    for k in keys:
        x = sh.get(k)
        out[k] = float(x.Value if hasattr(x, 'Value') else x)
    return out


def bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def set_selectors(doc, size, thread, typ):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B3', thread)
    sh.set('B4', typ)
    doc.recompute()
    asm = doc.getObject('Assembly')
    ring = doc.getObject('InternalRing')
    ring.Placement = App.Placement()
    asm.solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size, thread, typ, bad)


def set_tilt(doc, angle_deg, l1):
    ring = doc.getObject('InternalRing')
    asm = doc.getObject('Assembly')
    ring.Placement = App.Placement(V(), App.Rotation(V(1, 0, 0), angle_deg), V(0, 0, l1))
    rc = asm.solve()
    doc.recompute()
    got = ring.Placement.Rotation.Angle * 180.0 / math.pi
    assert abs(got - abs(angle_deg)) < 1e-3, (angle_deg, got)
    return rc


def thread_code(sh):
    return str(sh.get('d2_designation')).replace(' ', '')


def dimension_entries(v, typ):
    l1, b1, b2, d1, d3, d4 = v['l_1'], v['b_1'], v['b_2'], v['d_1'], v['d_3'], v['d_4']
    zs = (v['h_col'] + v['z_flare']) / 2.0
    rface = (v['D_sock'] / 2.0 + d4 / 2.0 - 0.6) / 2.0
    zc = (v['h_col'] - v['ch_col']) / 2.0
    rb = (d1 / 2.0 + d3 / 2.0) / 2.0
    sec_view = 'section_%s' % typ

    entries = []

    def add(sym, view, p1, p2, val, kind='length'):
        entries.append({
            'symbol': sym, 'view': view, 'kind': kind, 'state': 'main',
            'p1': p1, 'p2': p2, 'table_value': val,
        })

    add('d1', sec_view, [-d1 / 2.0, b1 / 2.0, l1], [d1 / 2.0, b1 / 2.0, l1], d1, 'diameter')
    add('d2', sec_view, [-v['d_2'] / 2.0, 0.0, 0.0], [v['d_2'] / 2.0, 0.0, 0.0], v['d_2'], 'diameter')
    add('b1', sec_view, [0.0, -b1 / 2.0, l1 + rb], [0.0, b1 / 2.0, l1 + rb], b1)
    add('b2', sec_view, [0.0, -b2 / 2.0, l1 + rface], [0.0, b2 / 2.0, l1 + rface], b2)
    add('d3', sec_view, [-d3 / 2.0, b1 / 2.0, l1], [d3 / 2.0, b1 / 2.0, l1], d3, 'diameter')
    add('d4', 'face', [-d4 / 2.0, 0.0, l1], [d4 / 2.0, 0.0, l1], d4, 'diameter')
    add('d5', 'face', [0.0, -v['d_5'] / 2.0, zs], [0.0, v['d_5'] / 2.0, zs], v['d_5'], 'diameter')
    add('d6', 'face', [-v['d_6'] / 2.0, 0.0, zc], [v['d_6'] / 2.0, 0.0, zc], v['d_6'], 'diameter')
    add('l1', 'face', [0.0, 0.0, 0.0], [0.0, 0.0, l1], l1)
    add('l2', 'face', [0.0, 0.0, 0.0], [0.0, 0.0, v['l_2']], v['l_2'])
    add('A/F', 'face', [0.0, -v['AF'] / 2.0, zc], [0.0, v['AF'] / 2.0, zc], v['AF'])
    add('t', sec_view, [v['d_2'] / 2.0, 0.0, 0.0], [v['d_2'] / 2.0, 0.0, v['t_']], v['t_'])
    entries.append({
        'symbol': 'w', 'view': sec_view, 'kind': 'angle',
        'state': {'joint': JOINT_NAME, 'value': v['w']},
        'p1': None, 'p2': None, 'table_value': v['w'],
        'reason': (
            'documented max tilting angle +-w (2*w total cone) of 3-DOF spherical Ball joint %s; '
            'tilted variant exported at +w about model X through bore center (0, 0, l1)'
        ) % JOINT_NAME,
    })
    return entries


def export_all():
    import Import
    import Mesh

    os.makedirs(os.path.join(HERE, 'variants'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'components'), exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}
    doc_specs = [
        ('model_NH', ['NH']),
        ('model_WH_WK', ['WH', 'WK']),
    ]

    for dn, types_in_doc in doc_specs:
        doc = App.openDocument(os.path.join(HERE, dn + '.FCStd'))
        sh = doc.getObject('Sheet')
        for typ in types_in_doc:
            for size in SIZES:
                for thread in THREADS_ALL:
                    set_selectors(doc, size, thread, typ)
                    v = sheet_vals(sh)
                    tc = thread_code(sh)
                    desig = '%s-%d-%s-%s' % (FAMILY_CODE, size, tc, typ)
                    fname = desig.replace(' ', '').replace('/', '_')
                    sel = {'Size': size, 'Thread': thread, 'Type': typ}

                    Import.export(bodies_of(doc), os.path.join(HERE, 'variants', fname + '.step'))
                    index[fname + '.step'] = {
                        'designation': desig,
                        'document': dn + '.FCStd',
                        'selectors': sel,
                        'state': 'main (untilted)',
                    }
                    dmap['sizes'][fname] = dimension_entries(v, typ)

                    set_tilt(doc, v['w'], v['l_1'])
                    if size == DEFAULT_SIZE and thread == 'RH' and typ in ('NH', 'WH'):
                        rd = os.path.join(HERE, 'review', 'stl', typ + '_tilt')
                        os.makedirs(rd, exist_ok=True)
                        for b in bodies_of(doc):
                            Mesh.export([b], os.path.join(rd, b.Label + '.stl'))

                    tn = fname + '__tilt_w'
                    Import.export(bodies_of(doc), os.path.join(HERE, 'variants', tn + '.step'))
                    index[tn + '.step'] = {
                        'designation': desig,
                        'document': dn + '.FCStd',
                        'selectors': sel,
                        'state': {'joint': JOINT_NAME, 'value_deg': v['w']},
                        'note': 'internal ring tilted to +w about model X through bore center (0, 0, l1)',
                    }

                    # Reset to neutral and export component STLs for default size
                    doc.getObject('InternalRing').Placement = App.Placement()
                    doc.getObject('Assembly').solve()
                    doc.recompute()
                    if size == DEFAULT_SIZE and thread == 'RH' and typ in ('NH', 'WH'):
                        rd = os.path.join(HERE, 'components') if typ == 'NH' else os.path.join(HERE, 'review', 'stl', 'WH_WK')
                        os.makedirs(rd, exist_ok=True)
                        for b in bodies_of(doc):
                            Mesh.export([b], os.path.join(rd, b.Label + '.stl'))

        set_selectors(doc, DEFAULT_SIZE, 'RH', types_in_doc[0])
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'w (max. tilting angle, 2*w total cone)',
            'joint': JOINT_NAME,
            'kind': 'spherical_tilt',
            'min': 'per size: -w',
            'max': 'per size: +w',
            'per_size': {str(int(r['d1'])): r['w'] for r in TABLE},
            'source': 'pdf_pages/page-2.png Metric table column w; drawing 2x w in sections, w in detail view',
        },
        {
            'name': 'rotation of internal ring about bore axis d1',
            'joint': JOINT_NAME,
            'kind': 'spherical_spin',
            'min': None,
            'max': None,
            'source': 'continuous 360 deg spin about bore axis d1 via 3-DOF Ball joint',
        },
    ]
    index['_notes'] = (
        'File names = catalog designation (GN 648.5-<d1>-<d2>-<Type>) with spaces removed. '
        'All 12 sizes (d1=5..30) are available in RH and LH threads and Types NH, WH, and WK (72 catalog variants, '
        'each exported neutral and tilted to +w). Note d1=25 pairs with M24x2 / M24x2L. '
        'Thread handedness (RH vs LH) and WH vs WK bearing pairing materials are data-only at nominal geometry level.'
    )

    with open(os.path.join(HERE, 'variants', 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(index, f, indent=2)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w', encoding='utf-8') as f:
        json.dump(dmap, f, indent=2)
    print('EXPORTED %d STEP variants' % (len(index) - 1))


# ---------------- entry point ----------------
def main():
    if '--check-invariants' in sys.argv:
        check_invariants(verbose=True)
        return

    check_invariants(verbose=False)
    if not HAS_FREECAD:
        sys.stderr.write(
            'FreeCAD Python modules not found. Run with `freecadcmd build.py` to build .FCStd files, '
            'or `python3 build.py --check-invariants` in plain Python.\n'
        )
        sys.exit(1)

    if MODE in ('build', 'all'):
        for doc_kind in ('NH', 'WH_WK'):
            d = build_doc(doc_kind)
            bad = [o.Name for o in d.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', d.Name, 'bad:', bad)
            assert not bad, (d.Name, bad)
            App.closeDocument(d.Name)

    if MODE in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build') or HAS_FREECAD:
    main()

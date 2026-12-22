#!/usr/bin/env python3
"""
GN 851.2 Horizontal Latch-Type Toggle Clamps - FreeCAD 1.1 library entry generator.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verify table, math, and geometry invariants
  freecadcmd build.py                   # Build model_T4.FCStd & model_T.FCStd, export variants/*.step, variants/index.json, dimension_map.json
  GN_MODE=build freecadcmd build.py     # Build FCStd documents only
  GN_MODE=export freecadcmd build.py    # Export from existing FCStd documents only

Coordinate system (main clamped state at w2 = 0):
  X = 0          Flat vertical mounting face (catch-side face) of vertical mounting base flange
  +X             Toward handle grip (base flange X in [0, s], gussets & handle in +X)
  -X             Toward catch & U-bolt hook (catch right edge at X = -l2, left edge at X = -(l2 + b4))
  Y = 0          Vertical symmetry midplane of clamp (base width b2, catch width b5, U-bolt legs at +/- b3/2)
  Z = 0          Bottom edge of vertical mounting base flange (flange Z in [0, b1])
  +Z             Upward (catch bottom mounting face at Z = b1, U-bolt centerline at Z = b1 + a, handle top at Z = h1)
  Main pivot     Axis (X = x_piv, Z = z_piv) parallel to -Y; positive rotation swings handle UP and LEFT (counterclockwise in side view)
  Trunnion pivot Axis (X = x_trun, Z = z_trun) parallel to -Y; free hinge allowing U-bolt to stay horizontal during stroke w1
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
FAMILY = 'GN 851.2'
SIZES = ['160', '320', '700']
TYPES = ['T4', 'T']  # T4 = with U-bolt & catch; T = without U-bolt, with catch
DEFAULT_SIZE = '160'

COLS = [
    'Size', 'F_H', 'a', 'b1', 'b2', 'b3', 'b4', 'b5',
    'd1', 'd2', 'h1', 'h2', 'l1', 'l2',
    'm1', 'm2', 'm3', 'm4', 'm5', 'r', 's', 'w1', 'w2',
    's_hex', 'm_nut_front', 'm_nut_rear',
]

TABLE = [
    {
        'Size': '160',
        'F_H': 1600.0,
        'a': 5.0,
        'b1': 26.0,
        'b2': 35.0,
        'b3': 21.0,
        'b4': 25.5,
        'b5': 14.0,
        'd1': 4.0,       # M4
        'd2': 4.3,
        'h1': 40.0,
        'h2': 10.0,
        'l1': 104.0,
        'l2': 4.5,
        'm1': 22.0,
        'm2': 6.5,
        'm3': 13.0,
        'm4': 6.5,
        'm5': 14.3,
        'r': 52.0,
        's': 2.0,
        'w1': 32.0,
        'w2': 10.0,
        's_hex': 7.0,        # DIN 934 / DIN 985 M4 across flats
        'm_nut_front': 3.2,  # DIN 934 M4 height
        'm_nut_rear': 5.0,   # DIN 985 M4 locknut height
    },
    {
        'Size': '320',
        'F_H': 3200.0,
        'a': 8.0,
        'b1': 36.0,
        'b2': 44.0,
        'b3': 32.0,
        'b4': 37.0,
        'b5': 22.0,
        'd1': 6.0,       # M6
        'd2': 6.5,
        'h1': 57.5,
        'h2': 15.0,
        'l1': 159.0,
        'l2': 6.0,
        'm1': 25.5,
        'm2': 8.5,
        'm3': 19.0,
        'm4': 10.5,
        'm5': 20.5,
        'r': 78.0,
        's': 3.0,
        'w1': 53.0,
        'w2': 21.0,
        's_hex': 10.0,       # DIN 934 / DIN 985 M6 across flats
        'm_nut_front': 5.0,  # DIN 934 M6 height
        'm_nut_rear': 6.0,   # DIN 985 M6 locknut height
    },
    {
        'Size': '700',
        'F_H': 7500.0,
        'a': 13.0,
        'b1': 52.0,
        'b2': 54.0,
        'b3': 38.0,
        'b4': 48.5,
        'b5': 26.0,
        'd1': 8.0,       # M8
        'd2': 8.5,
        'h1': 82.0,
        'h2': 23.0,
        'l1': 225.0,
        'l2': 8.0,
        'm1': 36.5,
        'm2': 10.0,
        'm3': 32.0,
        'm4': 13.5,
        'm5': 27.0,
        'r': 102.0,
        's': 3.5,
        'w1': 64.0,
        'w2': 25.0,
        's_hex': 13.0,       # DIN 934 / DIN 985 M8 across flats
        'm_nut_front': 6.5,  # DIN 934 M8 height
        'm_nut_rear': 8.0,   # DIN 985 M8 locknut height
    },
]

# Safe Spreadsheet aliases (avoiding cell-address collisions like b1, d1, h1, l1, m1, w1)
SYM_ALIAS = {
    'F_H': 'F_H',
    'a': 'a_u',
    'b1': 'b_1',
    'b2': 'b_2',
    'b3': 'b_3',
    'b4': 'b_4',
    'b5': 'b_5',
    'd1': 'd_1',
    'd2': 'd_2',
    'h1': 'h_1',
    'h2': 'h_2',
    'l1': 'l_1',
    'l2': 'l_2',
    'm1': 'm_1',
    'm2': 'm_2',
    'm3': 'm_3',
    'm4': 'm_4',
    'm5': 'm_5',
    'r': 'r_u',
    's': 's_thk',
    'w1': 'w_1',
    'w2': 'w_2',
    's_hex': 's_hex',
    'm_nut_front': 'm_nut_front',
    'm_nut_rear': 'm_nut_rear',
}

TCOL = {k: col for k, col in zip(COLS, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')}

DIM_ROWS = [
    ('F_H (holding capacity, N)', 'F_H', 'F_H'),
    ('a (U-bolt centerline height above catch bottom face)', 'a_u', 'a'),
    ('b1 (vertical mounting base flange height)', 'b_1', 'b1'),
    ('b2 (vertical mounting base flange width)', 'b_2', 'b2'),
    ('b3 (U-bolt leg center-to-center spacing)', 'b_3', 'b3'),
    ('b4 (catch overall length)', 'b_4', 'b4'),
    ('b5 (catch outer width)', 'b_5', 'b5'),
    ('d1 (U-bolt nominal thread diameter M4/M6/M8)', 'd_1', 'd1'),
    ('d2 (mounting hole diameter, base 4x and catch 2x)', 'd_2', 'd2'),
    ('h1 (overall height in clamped state, approx)', 'h_1', 'h1'),
    ('h2 (catch overall height)', 'h_2', 'h2'),
    ('l1 (overall length in clamped state at w2=0, approx)', 'l_1', 'l1'),
    ('l2 (min horizontal gap between catch and mounting plane)', 'l_2', 'l2'),
    ('m1 (base mounting hole horizontal spacing)', 'm_1', 'm1'),
    ('m2 (base top/bottom edge to hole row)', 'm_2', 'm2'),
    ('m3 (base mounting hole vertical spacing)', 'm_3', 'm3'),
    ('m4 (catch outer left edge to first mounting hole)', 'm_4', 'm4'),
    ('m5 (catch mounting hole spacing)', 'm_5', 'm5'),
    ('r (U-bolt reach to trunnion axis at w2=0, approx)', 'r_u', 'r'),
    ('s (vertical mounting base flange sheet thickness)', 's_thk', 's'),
    ('w1 (U-bolt horizontal clamping stroke)', 'w_1', 'w1'),
    ('w2 (U-bolt axial adjustable range, approx)', 'w_2', 'w2'),
    ('s_hex (DIN 934 / DIN 985 hex nut across flats)', 's_hex', 's_hex'),
    ('m_nut_front (DIN 934 front hex nut height)', 'm_nut_front', 'm_nut_front'),
    ('m_nut_rear (DIN 985 rear polyamide locknut height)', 'm_nut_rear', 'm_nut_rear'),
]

# ---------------- derived & assumed dimensions (Python syntax on sheet aliases) ----------------
DERIVED = [
    ('x_catch_r', '-l_2', 'catch inner (right) edge X at minimum clearance l2'),
    ('x_catch_l', '-(l_2 + b_4)', 'catch outer (left/hooked) edge X'),
    ('x_u_left', 'x_catch_l', 'U-bolt leftmost outer surface X at w2 = 0'),
    ('x_trun', 'x_u_left + r_u', 'U-bolt latch pivot pin (trunnion) axis X at w2 = 0'),
    ('x_handle_tip', 'x_u_left + l_1', 'rightmost tip X of red plastic handle grip'),
    ('z_catch_bot', 'b_1', 'catch bottom mounting face Z (flush with top of vertical mounting plane)'),
    ('z_catch_top', 'z_catch_bot + h_2', 'catch top edge Z'),
    ('z_u', 'z_catch_bot + a_u', 'U-bolt horizontal centerline Z'),
    ('z_trun', 'z_u', 'U-bolt trunnion axis Z in clamped state'),
    ('y_base_hole', 'm_1 / 2', 'base mounting hole Y-offset from midplane'),
    ('z_base_hole_lo', 'm_2', 'base lower mounting hole row Z'),
    ('z_base_hole_hi', 'm_2 + m_3', 'base upper mounting hole row Z (equals b1 - m2)'),
    ('x_catch_h1', 'x_catch_l + m_4', 'catch outer (left) mounting hole X'),
    ('x_catch_h2', 'x_catch_l + m_4 + m_5', 'catch inner (right) mounting hole X'),
    ('y_ubolt_leg', 'b_3 / 2', 'U-bolt leg centerline Y-offset'),
    ('R_ubolt', 'd_1 / 2', 'U-bolt rod radius'),
    ('R_hole', 'd_2 / 2', 'mounting through-hole radius'),
    ('R_hex', 's_hex / (2 * cos(30))', 'hex nut circumradius (corner radius)'),
]

ASSUME = [
    ('angle_open_deg', '165.0', 'toggle lever opening angle in degrees (undimensioned, estimated ~150-165 deg)'),
    ('alpha_oc_deg', '5.0', 'over-center lock angle below horizontal in clamped state (deg, estimated)'),
    ('R_crank', 'w_1 / (cos(alpha_oc_deg) - cos(angle_open_deg - alpha_oc_deg))', 'crank radius from main pivot to trunnion producing exact horizontal stroke w1'),
    ('dx_crank', 'R_crank * cos(alpha_oc_deg)', 'horizontal offset from main pivot to trunnion in clamped state'),
    ('dz_oc', 'R_crank * sin(alpha_oc_deg)', 'vertical over-center drop from main pivot to trunnion in clamped state'),
    ('x_piv', 'x_trun - dx_crank', 'main pivot pin axis X'),
    ('z_piv', 'z_trun + dz_oc', 'main pivot pin axis Z'),
    ('s_catch', 's_thk', 'catch sheet-metal wall thickness (assumed equal to base thickness s)'),
    ('s_lev', 's_thk', 'toggle lever sheet-metal wall thickness (assumed equal to base thickness s)'),
    ('d_piv', 'd_1', 'main pivot pin diameter (estimated equal to d1)'),
    ('R_piv', 'd_piv / 2', 'main pivot pin radius'),
    ('R_piv_bore', 'R_piv + 0.1', 'main pivot bore radius in base and lever'),
    ('R_boss', 'R_piv + 1.2 * s_thk', 'pivot boss outer radius on base gusset and toggle lever'),
    ('d_trun', '1.8 * d_1', 'trunnion cylinder outer diameter (carries d1 U-bolt cross-holes)'),
    ('R_trun', 'd_trun / 2', 'trunnion cylinder radius'),
    ('R_trun_bore', 'R_trun + 0.1', 'trunnion bore radius in toggle lever'),
    ('R_trun_boss', 'R_trun + 0.8 * s_thk', 'trunnion boss outer radius on toggle lever'),
    ('l_trun', 'b_3 + d_1 + 2 * s_thk', 'trunnion pin overall length along Y'),
    ('w_gusset', '2 * s_thk', 'combined thickness of back-to-back vertical base gusset webs'),
    ('w_lev_in', 'w_gusset + 0.4', 'toggle lever U-channel inner clearance width'),
    ('w_lev_out', 'w_lev_in + 2 * s_lev', 'toggle lever U-channel outer width'),
    ('l_piv_pin', 'w_lev_out + 2.0', 'main pivot pin overall length along Y'),
    ('x_gusset_end', 'x_trun - R_trun - 1.5', 'rearward foot X of triangular base gusset (clears trunnion)'),
    ('x_grip_start', 'x_trun + R_trun_boss + 1.5 * s_thk', 'front start X of red plastic handle grip'),
    ('w_grip', 'w_lev_out + 1.5 * s_thk', 'red plastic handle grip outer width along Y'),
    ('z_grip_top', 'h_1', 'handle grip top Z (exact overall height h1)'),
    ('z_grip_bot', 'z_trun - 0.5 * s_thk', 'handle grip bottom Z'),
    ('z_lev_spine_top', 'z_piv + R_boss', 'toggle lever upper spine top Z'),
    ('z_lev_spine_bot', 'z_piv + R_boss - s_lev', 'toggle lever upper spine bottom Z'),
    ('x_u_right', 'x_trun + R_trun + w_2 + m_nut_rear + 2.0', 'rightmost threaded end X of U-bolt legs (accommodates full w2 range)'),
    ('x_nut_f_start', 'x_trun - R_trun - m_nut_front', 'front hex nut left face X'),
    ('x_nut_r_start', 'x_trun + R_trun', 'rear DIN 985 locknut left face X'),
    ('hook_clear', '0.2', 'clearance around U-bolt crossbar inside catch hook pocket'),
]

# Dynamic Sheet row layout so catalog table NEVER overlaps derived/assumed rows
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


def row_of(size_code):
    matches = [r for r in TABLE if r['Size'] == size_code]
    if not matches:
        raise KeyError('Unknown Size: %s' % size_code)
    return matches[0]


def values(size_code=DEFAULT_SIZE):
    r = row_of(size_code)
    v = {SYM_ALIAS[k]: r[k] for k in SYM_ALIAS}
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = float(eval(expr, dict(EXPR_FUNCS), dict(v)))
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


def designation(size_code, type_code):
    return '%s-%s-%s' % (FAMILY, size_code, type_code)


def file_stem(desig):
    return desig.replace(' ', '').replace('/', '_')


def dim_entries(v, type_code='T4'):
    """Exact 3D measurement endpoints (p1, p2) for dimension_map.json."""
    entries = []

    def add(sym, view, p1, p2, val, kind='length', state='main (clamped_w2_0)'):
        entries.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': state,
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    b1, b2, b3, b4, b5 = v['b_1'], v['b_2'], v['b_3'], v['b_4'], v['b_5']
    d1, d2 = v['d_1'], v['d_2']
    h1, h2 = v['h_1'], v['h_2']
    l1, l2 = v['l_1'], v['l_2']
    m1, m2, m3, m4, m5 = v['m_1'], v['m_2'], v['m_3'], v['m_4'], v['m_5']
    r_u, s_thk, a_u = v['r_u'], v['s_thk'], v['a_u']
    w1 = v['w_1']

    x_cl, x_cr = v['x_catch_l'], v['x_catch_r']
    z_cb, z_u = v['z_catch_bot'], v['z_u']
    x_trun, x_htip = v['x_trun'], v['x_handle_tip']
    yh = v['y_base_hole']
    zh_lo, zh_hi = v['z_base_hole_lo'], v['z_base_hole_hi']
    xc1, xc2 = v['x_catch_h1'], v['x_catch_h2']

    # Base dimensions
    add('b1', 'left_end_view', [0.0, b2 / 2.0, 0.0], [0.0, b2 / 2.0, b1], b1)
    add('b2', 'left_end_view', [0.0, -b2 / 2.0, 0.0], [0.0, b2 / 2.0, 0.0], b2)
    add('s', 'top_plan_view', [0.0, b2 / 2.0, b1], [s_thk, b2 / 2.0, b1], s_thk)
    add('m1', 'left_end_view', [0.0, -yh, zh_hi], [0.0, yh, zh_hi], m1)
    add('m2', 'left_end_view', [0.0, yh, zh_hi], [0.0, yh, b1], m2)
    add('m3', 'left_end_view', [0.0, yh, zh_lo], [0.0, yh, zh_hi], m3)
    add('d2', 'left_end_view', [0.0, yh - d2 / 2.0, zh_hi], [0.0, yh + d2 / 2.0, zh_hi], d2, 'diameter')

    # Catch dimensions
    add('b4', 'top_plan_view', [x_cl, 0.0, z_cb], [x_cr, 0.0, z_cb], b4)
    add('b5', 'top_plan_view', [x_cr, -b5 / 2.0, z_cb], [x_cr, b5 / 2.0, z_cb], b5)
    add('h2', 'side_elevation', [x_cl, b5 / 2.0, z_cb], [x_cl, b5 / 2.0, z_cb + h2], h2)
    add('a', 'side_elevation', [x_cl, 0.0, z_cb], [x_cl, 0.0, z_u], a_u)
    add('m4', 'top_plan_view', [x_cl, 0.0, z_cb], [xc1, 0.0, z_cb], m4)
    add('m5', 'top_plan_view', [xc1, 0.0, z_cb], [xc2, 0.0, z_cb], m5)
    add('l2', 'top_plan_view', [x_cr, 0.0, z_cb], [0.0, 0.0, z_cb], l2)

    # Overall height h1
    add('h1', 'main_side_view', [x_htip, 0.0, 0.0], [x_htip, 0.0, h1], h1)

    # U-bolt & stroke dimensions (Type T4)
    if type_code == 'T4':
        add('b3', 'top_plan_view', [x_trun, -b3 / 2.0, z_u], [x_trun, b3 / 2.0, z_u], b3)
        add('d1', 'top_plan_view', [x_trun, b3 / 2.0 - d1 / 2.0, z_u], [x_trun, b3 / 2.0 + d1 / 2.0, z_u], d1, 'diameter')
        add('r', 'main_side_view', [v['x_u_left'], 0.0, z_u], [x_trun, 0.0, z_u], r_u)
        add('l1', 'main_side_view', [v['x_u_left'], 0.0, z_u], [x_htip, 0.0, z_u], l1)
        add('w1', 'main_side_view', [v['x_u_left'] - w1, 0.0, z_u], [v['x_u_left'], 0.0, z_u], w1,
            state={'joint': 'Revolute_ToggleLever', 'value_deg': v['angle_open_deg']})
    return entries


# ---------------- invariant checks (plain Python, no FreeCAD needed) ----------------
def check_invariants():
    assert len(TABLE) == 3
    expected = {
        '160': {'F_H': 1600, 'a': 5, 'b1': 26, 'b2': 35, 'b3': 21, 'b4': 25.5, 'b5': 14, 'd1': 4, 'd2': 4.3, 'h1': 40, 'h2': 10, 'l1': 104, 'l2': 4.5, 'm1': 22, 'm2': 6.5, 'm3': 13, 'm4': 6.5, 'm5': 14.3, 'r': 52, 's': 2, 'w1': 32, 'w2': 10},
        '320': {'F_H': 3200, 'a': 8, 'b1': 36, 'b2': 44, 'b3': 32, 'b4': 37, 'b5': 22, 'd1': 6, 'd2': 6.5, 'h1': 57.5, 'h2': 15, 'l1': 159, 'l2': 6, 'm1': 25.5, 'm2': 8.5, 'm3': 19, 'm4': 10.5, 'm5': 20.5, 'r': 78, 's': 3, 'w1': 53, 'w2': 21},
        '700': {'F_H': 7500, 'a': 13, 'b1': 52, 'b2': 54, 'b3': 38, 'b4': 48.5, 'b5': 26, 'd1': 8, 'd2': 8.5, 'h1': 82, 'h2': 23, 'l1': 225, 'l2': 8, 'm1': 36.5, 'm2': 10, 'm3': 32, 'm4': 13.5, 'm5': 27, 'r': 102, 's': 3.5, 'w1': 64, 'w2': 25},
    }
    for sc, exp in expected.items():
        r = row_of(sc)
        for k, val in exp.items():
            assert abs(r[k] - val) < 1e-12, (sc, k, r[k], val)

    # Verify all 6 SKUs
    desigs = [designation(s, t) for t in TYPES for s in SIZES]
    assert desigs == [
        'GN 851.2-160-T4', 'GN 851.2-320-T4', 'GN 851.2-700-T4',
        'GN 851.2-160-T', 'GN 851.2-320-T', 'GN 851.2-700-T',
    ], desigs

    # Verify dynamic spreadsheet row layout has no overlap
    last_assume_row = ROW_ASSUME_HEADER + len(ASSUME)
    assert last_assume_row < T0 - 2, (last_assume_row, T0)

    # Verify no spreadsheet alias collides with a cell address (A1..ZZ999)
    cell_re = re.compile(r'^[A-Za-z]{1,2}[0-9]+$')
    all_aliases = ['Size', 'Type'] + [al for _, al, _ in DIM_ROWS] + [n for n, _, _ in DERIVED + ASSUME]
    assert len(all_aliases) == len(set(all_aliases)), 'Duplicate spreadsheet alias'
    for al in all_aliases:
        assert not cell_re.match(al), ('Alias collides with cell address:', al)

    for sc in SIZES:
        v = values(sc)

        # 1. Base flange hole symmetry and gusset clearance
        assert abs(2.0 * v['m_2'] + v['m_3'] - v['b_1']) < 1e-9, (sc, 'base hole vertical symmetry')
        assert v['y_base_hole'] + v['R_hole'] < v['b_2'] / 2.0 - 1.0, (sc, 'base hole hits outer Y edge')
        assert v['y_base_hole'] - v['R_hole'] > v['w_gusset'] / 2.0 + 1.0, (sc, 'base hole hits gusset web')

        # 2. Catch hole pattern, U-bolt hook pocket, and side-wall clearance
        assert v['x_catch_h2'] + v['R_hole'] < v['x_catch_r'] - 1.0, (sc, 'catch inner hole hits right edge')
        assert v['m_4'] - v['R_hole'] > v['d_1'] + 0.1, (sc, 'catch outer hole hits U-bolt crossbar')
        assert v['b_5'] - 2.0 * v['s_catch'] > v['d_2'] + 3.0, (sc, 'catch side walls hit catch holes')
        assert v['a_u'] - v['R_ubolt'] - v['hook_clear'] > v['s_catch'] + 0.3, (sc, 'U-bolt hits catch bottom plate')
        assert v['h_2'] > v['a_u'] + v['R_ubolt'] + v['hook_clear'] + 1.5, (sc, 'catch top hook lip too thin')

        # 3. U-bolt inner width clears catch, toggle lever, hex nuts, and handle grip
        assert v['b_3'] - v['d_1'] > v['b_5'] + 2.0, (sc, 'U-bolt inner width too narrow for catch')
        assert v['y_ubolt_leg'] - v['R_hex'] > v['w_lev_out'] / 2.0 + 1.0, (sc, 'hex nuts collide with toggle lever')
        assert v['y_ubolt_leg'] - v['R_hex'] > v['w_grip'] / 2.0 + 0.5, (sc, 'hex nuts collide with handle grip')
        assert v['x_nut_f_start'] > v['s_thk'] + 5.0, (sc, 'front hex nuts hit mounting flange')
        assert v['x_u_right'] < v['x_handle_tip'] - 10.0, (sc, 'U-bolt legs protrude past handle tip')

        # 4. Pivot geometry, mounting wall clearance, over-center lock, and exact stroke w1
        assert v['x_piv'] - v['R_piv'] > v['s_thk'] + 1.0, (sc, 'main pivot pin hits mounting flange')
        assert v['x_piv'] - v['R_boss'] > 0.5, (sc, 'pivot boss protrudes past mounting plane X=0')
        assert v['z_piv'] + v['R_boss'] < v['h_1'] - 1.0, (sc, 'pivot boss exceeds overall height h1')
        assert v['z_trun'] + v['R_trun_boss'] < v['h_1'] - 1.0, (sc, 'trunnion boss exceeds overall height h1')
        assert v['x_gusset_end'] > v['x_piv'] + v['R_boss'], (sc, 'base gusset too short for pivot boss')

        # Verify exact horizontal stroke w1 when toggle lever opens by angle_open_deg
        th = math.radians(v['angle_open_deg'])
        # Rotate trunnion vector (dx_crank, -dz_oc) CCW in XZ by th:
        # x' = dx * cos(th) - (-dz) * sin(th) = dx * cos(th) + dz * sin(th)
        # Wait: CCW in side view (+X right, +Z up): x' = x*cos(th) - z*sin(th)
        dx0 = v['x_trun'] - v['x_piv']
        dz0 = v['z_trun'] - v['z_piv']
        dx_open = dx0 * math.cos(th) - dz0 * math.sin(th)
        stroke = dx0 - dx_open
        assert abs(stroke - v['w_1']) < 1e-9, (sc, 'stroke mismatch', stroke, v['w_1'])

        # 5. Overall envelope l1, h1, r
        assert abs((v['x_handle_tip'] - v['x_u_left']) - v['l_1']) < 1e-9, (sc, 'l1 mismatch')
        assert abs((v['x_trun'] - v['x_u_left']) - v['r_u']) < 1e-9, (sc, 'r mismatch')
        assert abs(v['z_grip_top'] - v['h_1']) < 1e-9, (sc, 'h1 mismatch')
        assert v['x_handle_tip'] - v['x_grip_start'] > 30.0, (sc, 'handle grip too short')

        # 6. Dimension map Euclidean distance verification
        for tc in TYPES:
            for e in dim_entries(v, tc):
                dist = math.sqrt(sum((b_ - a_) ** 2 for a_, b_ in zip(e['p1'], e['p2'])))
                assert abs(dist - e['table_value']) < 1e-9, (sc, tc, e['symbol'], dist, e['table_value'])

    print('INVARIANTS OK: %d sizes x %d types = %d SKUs, T0=%d, all geometric/kinematic/dimension_map checks passed.' % (
        len(SIZES), len(TYPES), len(SIZES) * len(TYPES), T0))


# ---------------- FreeCAD 1.1 spreadsheet ----------------
def make_sheet(doc, type_code):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sh.set('A%d' % ROW_SELECTORS_HEADER, 'SELECTORS (change Size, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (160 | 320 | 700)')
    sh.set('B2', DEFAULT_SIZE)
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Type (T4 = with U-bolt & catch | T = without U-bolt, with catch)')
    sh.set('B3', type_code)
    sh.setAlias('B3', 'Type')

    sh.set('A%d' % ROW_DIM_HEADER, 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, N, deg)')

    def sel(col):
        # Rows T0+0: 160, T0+1: 320, T0+2: 700
        # FreeCAD Spreadsheet parses '160'/'320' as numbers, so compare numerically (not <<160>>)!
        return '(Size == 160 ? %s%d : (Size == 320 ? %s%d : %s%d))' % (
            col, T0, col, T0 + 1, col, T0 + 2,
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

    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 851.2 (mm, N) - 3 sizes x 2 types (T4, T) = 6 SKUs')
    for col_ch, h in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', COLS):
        sh.set('%s%d' % (col_ch, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col_ch in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col_ch, T0 + i), val if isinstance(val, str) else ('%g' % val))

    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'SPECIFICATION & MATERIAL DATA (non-geometric)')
    r += 1
    meta = [
        ('Base, lever & catch material', 'Case hardening steel C10, zinc plated, blue passivated'),
        ('Square U-bolt material', 'Steel St 37, zinc plated, blue passivated (included in Type T4 only)'),
        ('Handle grip', 'Plastic, red, oil resistant'),
        ('Locknuts', 'Hex nuts + DIN 985 hex locknuts with polyamide insert (Type T4)'),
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


def cons_point(sk, g, p, xe, ye, v):
    """Constrain sketch point (g, p) with evaluated numeric values before setExpression."""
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
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1], v)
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
    cons_point(sk, g, 3, cx_expr, cy_expr, v)
    ci = sk.addConstraint(Sketcher.Constraint('Radius', g, rad))
    sk.setExpression('Constraints[%d]' % ci, fc_expr(r_expr))
    return sk


def multi_circle_sketch(body, name, role, circles, v, zoff=None):
    """Create a fully expression-constrained multi-circle sketch: circles = [(cx_e, cy_e, r_e), ...]."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    for cx_e, cy_e, r_e in circles:
        cx, cy, rad = ev(cx_e, v), ev(cy_e, v), ev(r_e, v)
        g = sk.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), rad))
        cons_point(sk, g, 3, cx_e, cy_e, v)
        ci = sk.addConstraint(Sketcher.Constraint('Radius', g, rad))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(r_e))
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


# ---------------- component body builders ----------------
def build_mounting_base(body, v):
    """Vertical mounting base: flat flange (b1 x b2 x s, 4x d2 holes) + back-to-back gusset webs + main pivot bore."""
    # 1. Flat vertical mounting flange on YZ_Plane (normal +X), X in [0, s_thk]
    flange_verts = [
        ('-b_2 / 2', '0'),
        ('b_2 / 2', '0'),
        ('b_2 / 2', 'b_1'),
        ('-b_2 / 2', 'b_1'),
    ]
    sk_fl = poly_sketch(body, 'SkBaseFlange', 'YZ_Plane', flange_verts, v)
    pad_len(body, 'BaseFlange', sk_fl, 's_thk', v)

    # 2. 4x plain cylindrical mounting through-holes d2 (symmetric 2x2 grid: m1 x m3, m2 from top/bottom)
    holes = [
        ('-y_base_hole', 'z_base_hole_lo', 'R_hole'),
        ('y_base_hole', 'z_base_hole_lo', 'R_hole'),
        ('-y_base_hole', 'z_base_hole_hi', 'R_hole'),
        ('y_base_hole', 'z_base_hole_hi', 'R_hole'),
    ]
    sk_h = multi_circle_sketch(body, 'SkBaseHoles', 'YZ_Plane', holes, v)
    pocket_through(body, 'BaseMountingHoles', sk_h)

    # 3. Rearward triangular gusset web (2*s thick, centered at Y=0) in XZ_Plane
    gusset_verts = [
        ('s_thk - 0.5', '0'),
        ('x_gusset_end', '0'),
        ('x_piv + R_boss', 'z_piv'),
        ('x_piv', 'z_piv + R_boss'),
        ('s_thk - 0.5', 'b_1'),
    ]
    sk_g = poly_sketch(body, 'SkBaseGusset', 'XZ_Plane', gusset_verts, v)
    pad_len(body, 'BaseGusset', sk_g, 'w_gusset', v, symmetric=True)

    # 4. Rounded pivot boss cylinder at (x_piv, z_piv)
    sk_boss = circle_sketch(body, 'SkBasePivotBoss', 'XZ_Plane', 'x_piv', 'z_piv', 'R_boss', v)
    pad_len(body, 'BasePivotBoss', sk_boss, 'w_gusset', v, symmetric=True)

    # 5. Main pivot through-bore at (x_piv, z_piv)
    sk_pb = circle_sketch(body, 'SkBasePivotBore', 'XZ_Plane', 'x_piv', 'z_piv', 'R_piv_bore', v)
    pocket_through(body, 'BasePivotBore', sk_pb)


def build_main_pivot_pin(body, v):
    """Transverse steel main pivot pin along Y at (x_piv, z_piv)."""
    sk = circle_sketch(body, 'SkMainPivotPin', 'XZ_Plane', 'x_piv', 'z_piv', 'R_piv', v)
    pad_len(body, 'MainPivotPin', sk, 'l_piv_pin', v, symmetric=True)


def build_toggle_lever(body, v):
    """Stamped steel U-channel toggle lever straddling the base gusset, carrying main pivot & trunnion bores."""
    # Note: FreeCAD XZ_Plane normal = -Y -> AttachmentOffset.Base.z = zoff places sketch at Y = -zoff,
    # and Pad(reversed_dir=False) extrudes in -Y, Pad(reversed_dir=True) extrudes in +Y.
    cheek_verts = [
        ('x_piv', 'z_piv - R_boss'),
        ('x_trun', 'z_trun - R_trun_boss'),
        ('x_grip_start + 5 * s_thk', 'z_grip_bot + 1.0'),
        ('x_grip_start + 5 * s_thk', 'z_lev_spine_top'),
        ('x_piv', 'z_piv + R_boss'),
    ]
    # Positive-Y cheek: Y in [w_lev_in/2, w_lev_out/2] -> zoff = -w_lev_in/2, extrude in +Y (reversed=True)
    sk_cp = poly_sketch(body, 'SkLeverCheekPos', 'XZ_Plane', cheek_verts, v, zoff='-w_lev_in / 2')
    pad_len(body, 'LeverCheekPos', sk_cp, 's_lev', v, reversed_dir=True)

    # Negative-Y cheek: Y in [-w_lev_out/2, -w_lev_in/2] -> zoff = +w_lev_in/2, extrude in -Y (reversed=False)
    sk_cn = poly_sketch(body, 'SkLeverCheekNeg', 'XZ_Plane', cheek_verts, v, zoff='w_lev_in / 2')
    pad_len(body, 'LeverCheekNeg', sk_cn, 's_lev', v, reversed_dir=False)

    # Rounded pivot & trunnion bosses on both cheeks
    for tag, zoff_e, rev in [('Pos', '-w_lev_in / 2', True), ('Neg', 'w_lev_in / 2', False)]:
        sk_b1 = circle_sketch(body, 'SkLevPivBoss_' + tag, 'XZ_Plane', 'x_piv', 'z_piv', 'R_boss', v, zoff=zoff_e)
        pad_len(body, 'LevPivBoss_' + tag, sk_b1, 's_lev', v, reversed_dir=rev)
        sk_b2 = circle_sketch(body, 'SkLevTrunBoss_' + tag, 'XZ_Plane', 'x_trun', 'z_trun', 'R_trun_boss', v, zoff=zoff_e)
        pad_len(body, 'LevTrunBoss_' + tag, sk_b2, 's_lev', v, reversed_dir=rev)

    # Top spine connecting the two cheeks (U-channel bridge) + rear handle tang
    spine_verts = [
        ('x_piv', 'z_lev_spine_bot'),
        ('x_handle_tip - 2 * s_thk', 'z_lev_spine_bot'),
        ('x_handle_tip - 2 * s_thk', 'z_lev_spine_top'),
        ('x_piv', 'z_lev_spine_top'),
    ]
    sk_sp = poly_sketch(body, 'SkLeverSpine', 'XZ_Plane', spine_verts, v)
    pad_len(body, 'LeverSpine', sk_sp, 'w_lev_out', v, symmetric=True)

    # Through-bores for main pivot pin and trunnion pin
    bores = [
        ('x_piv', 'z_piv', 'R_piv_bore'),
        ('x_trun', 'z_trun', 'R_trun_bore'),
    ]
    sk_br = multi_circle_sketch(body, 'SkLeverBores', 'XZ_Plane', bores, v)
    pocket_through(body, 'LeverPivotBores', sk_br)


def build_handle_grip(body, v):
    """Red oil-resistant plastic handle grip fitted over rear tang of toggle lever (top at h1, tip at l1)."""
    grip_verts = [
        ('x_grip_start', 'z_grip_bot'),
        ('x_handle_tip', 'z_grip_bot + 1.0'),
        ('x_handle_tip', 'z_grip_top - 1.5'),
        ('x_handle_tip - 2.0', 'z_grip_top'),
        ('x_grip_start + 2.0', 'z_grip_top'),
        ('x_grip_start', 'z_grip_top - 1.5'),
    ]
    sk = poly_sketch(body, 'SkHandleGrip', 'XZ_Plane', grip_verts, v)
    pad_len(body, 'HandleGrip', sk, 'w_grip', v, symmetric=True)


def build_trunnion_pin(body, v):
    """Transverse cylindrical U-bolt latch pivot pin (trunnion) with two cross-holes spaced b3."""
    sk_cyl = circle_sketch(body, 'SkTrunnionCyl', 'XZ_Plane', 'x_trun', 'z_trun', 'R_trun', v)
    pad_len(body, 'TrunnionCyl', sk_cyl, 'l_trun', v, symmetric=True)

    # Two cross-holes along X at Y = +/- b_3/2, Z = z_trun
    xh = [
        ('-y_ubolt_leg', 'z_trun', 'R_ubolt + 0.2'),
        ('y_ubolt_leg', 'z_trun', 'R_ubolt + 0.2'),
    ]
    sk_xh = multi_circle_sketch(body, 'SkTrunnionCrossHoles', 'YZ_Plane', xh, v)
    pocket_through(body, 'TrunnionCrossHoles', sk_xh)


def build_catch(body, v):
    """Separate stamped sheet-metal catch (b4 x b5 x h2, 2x d2 holes at m4 & m5, front hook pocket at height a)."""
    # 1. Flat horizontal bottom mounting plate on XY_Plane at Z = z_catch_bot, padded +Z by s_catch
    bot_verts = [
        ('x_catch_l', '-b_5 / 2'),
        ('x_catch_r', '-b_5 / 2'),
        ('x_catch_r', 'b_5 / 2'),
        ('x_catch_l', 'b_5 / 2'),
    ]
    sk_bot = poly_sketch(body, 'SkCatchBase', 'XY_Plane', bot_verts, v, zoff='z_catch_bot')
    pad_len(body, 'CatchBase', sk_bot, 's_catch', v)

    # 2. Two side walls with front C-hook pocket engaging the U-bolt crossbar at height a
    wall_verts = [
        ('x_catch_l', 'z_catch_bot'),
        ('x_catch_r', 'z_catch_bot'),
        ('x_catch_r', 'z_catch_bot + s_catch'),
        ('x_catch_l + d_1 + 3 * s_catch', 'z_catch_top'),
        ('x_catch_l', 'z_catch_top'),
        ('x_catch_l', 'z_u + R_ubolt + hook_clear'),
        ('x_catch_l + d_1 + hook_clear', 'z_u + R_ubolt + hook_clear'),
        ('x_catch_l + d_1 + hook_clear', 'z_u - R_ubolt - hook_clear'),
        ('x_catch_l', 'z_u - R_ubolt - hook_clear'),
    ]
    # Positive-Y wall: Y in [b_5/2 - s_catch, b_5/2] -> zoff = -b_5/2, extrude in -Y (reversed=False)
    sk_wp = poly_sketch(body, 'SkCatchWallPos', 'XZ_Plane', wall_verts, v, zoff='-b_5 / 2')
    pad_len(body, 'CatchWallPos', sk_wp, 's_catch', v, reversed_dir=False)

    # Negative-Y wall: Y in [-b_5/2, -b_5/2 + s_catch] -> zoff = +b_5/2, extrude in +Y (reversed=True)
    sk_wn = poly_sketch(body, 'SkCatchWallNeg', 'XZ_Plane', wall_verts, v, zoff='b_5 / 2')
    pad_len(body, 'CatchWallNeg', sk_wn, 's_catch', v, reversed_dir=True)

    # 3. Two in-line plain cylindrical mounting through-holes d2 along Y = 0
    choles = [
        ('x_catch_h1', '0', 'R_hole'),
        ('x_catch_h2', '0', 'R_hole'),
    ]
    sk_ch = multi_circle_sketch(body, 'SkCatchHoles', 'XY_Plane', choles, v, zoff='z_catch_bot')
    pocket_through(body, 'CatchMountingHoles', sk_ch)


def build_square_ubolt(body, v):
    """Square U-bolt (Type T4): crossbar at X = x_u_left + R_ubolt + two parallel legs spaced b3."""
    # 1. Crossbar cylinder along Y at (x_u_left + R_ubolt, z_u), length b_3 + d_1
    sk_bar = circle_sketch(body, 'SkUBoltBar', 'XZ_Plane', 'x_u_left + R_ubolt', 'z_u', 'R_ubolt', v)
    pad_len(body, 'UBoltCrossbar', sk_bar, 'b_3 + d_1', v, symmetric=True)

    # 2. Two parallel threaded legs along +X from X = x_u_left + R_ubolt to x_u_right
    legs = [
        ('-y_ubolt_leg', 'z_u', 'R_ubolt'),
        ('y_ubolt_leg', 'z_u', 'R_ubolt'),
    ]
    sk_legs = multi_circle_sketch(body, 'SkUBoltLegs', 'YZ_Plane', legs, v, zoff='x_u_left + R_ubolt')
    pad_len(body, 'UBoltLegs', sk_legs, 'x_u_right - (x_u_left + R_ubolt)', v)


def build_hex_nut(body, name_tag, y_sign, x_start_expr, height_expr, v):
    """Single metric hex nut (front DIN 934 or rear DIN 985 locknut) on one U-bolt leg."""
    ys = '' if y_sign > 0 else '-'
    yc = ys + 'y_ubolt_leg'
    hex_verts = []
    for k in range(6):
        ang = 60 * k
        c_str = 'cos(%d)' % ang
        s_str = 'sin(%d)' % ang
        hex_verts.append(('(%s) + R_hex * %s' % (yc, c_str), 'z_u + R_hex * %s' % s_str))
    sk_hex = poly_sketch(body, 'SkHex_' + name_tag, 'YZ_Plane', hex_verts, v, zoff=x_start_expr)
    pad_len(body, 'HexBody_' + name_tag, sk_hex, height_expr, v)

    sk_bore = circle_sketch(body, 'SkHexBore_' + name_tag, 'YZ_Plane', yc, 'z_u', 'R_ubolt', v, zoff=x_start_expr)
    pocket_through(body, 'HexBore_' + name_tag, sk_bore)


# ---------------- FreeCAD 1.1 assembly document ----------------
def build_doc(type_code):
    doc_name = 'model_%s' % type_code
    doc = App.newDocument(doc_name)
    v = values(DEFAULT_SIZE)
    make_sheet(doc, type_code)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    bodies = {}
    specs = [
        ('MountingBase', build_mounting_base),
        ('MainPivotPin', build_main_pivot_pin),
        ('ToggleLever', build_toggle_lever),
        ('HandleGrip', build_handle_grip),
        ('TrunnionPin', build_trunnion_pin),
        ('Catch', build_catch),
    ]
    if type_code == 'T4':
        specs.extend([
            ('SquareUBolt', build_square_ubolt),
            ('NutFrontPos', lambda b, vv: build_hex_nut(b, 'FP', +1, 'x_nut_f_start', 'm_nut_front', vv)),
            ('NutFrontNeg', lambda b, vv: build_hex_nut(b, 'FN', -1, 'x_nut_f_start', 'm_nut_front', vv)),
            ('NutRearPos', lambda b, vv: build_hex_nut(b, 'RP', +1, 'x_nut_r_start', 'm_nut_rear', vv)),
            ('NutRearNeg', lambda b, vv: build_hex_nut(b, 'RN', -1, 'x_nut_r_start', 'm_nut_rear', vv)),
        ])

    for bname, fn in specs:
        b = asm.newObject('PartDesign::Body', bname)
        b.Label = bname
        fn(b, v)
        bodies[bname] = b
        doc.recompute()

    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['MountingBase'])
    gj.Label = 'Grounded_MountingBase'

    def add_joint(label, jtype, parent_body, child_body, offset=None, xexpr=None, zexpr=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        if xexpr:
            j.setExpression('.Offset1.Base.x', xexpr)
            j.setExpression('.Offset2.Base.x', xexpr)
        if zexpr:
            j.setExpression('.Offset1.Base.z', zexpr)
            j.setExpression('.Offset2.Base.z', zexpr)
        j.Proxy.setJointConnectors(j, [[parent_body, ['', '']], [child_body, ['', '']]])
        return j

    add_joint('Fixed_MainPivotPin', 'Fixed', bodies['MountingBase'], bodies['MainPivotPin'])
    add_joint('Fixed_Catch', 'Fixed', bodies['MountingBase'], bodies['Catch'])

    # Revolute joint about -Y through (x_piv, 0, z_piv): local Z = -Y via +90 deg rotation about X
    piv_offset = App.Placement(V(v['x_piv'], 0, v['z_piv']), App.Rotation(V(1, 0, 0), 90))
    rev_lev = add_joint('Revolute_ToggleLever', 'Revolute', bodies['MountingBase'], bodies['ToggleLever'],
                        piv_offset, 'Sheet.x_piv', 'Sheet.z_piv')
    rev_lev.EnableAngleMin = True
    rev_lev.EnableAngleMax = True
    rev_lev.AngleMin = 0.0
    rev_lev.AngleMax = v['angle_open_deg']
    rev_lev.setExpression('.AngleMax', 'Sheet.angle_open_deg')

    add_joint('Fixed_HandleGrip', 'Fixed', bodies['ToggleLever'], bodies['HandleGrip'])

    # Revolute joint for U-bolt trunnion about -Y through (x_trun, 0, z_trun)
    trun_offset = App.Placement(V(v['x_trun'], 0, v['z_trun']), App.Rotation(V(1, 0, 0), 90))
    add_joint('Revolute_Trunnion', 'Revolute', bodies['ToggleLever'], bodies['TrunnionPin'],
              trun_offset, 'Sheet.x_trun', 'Sheet.z_trun')

    if type_code == 'T4':
        add_joint('Fixed_SquareUBolt', 'Fixed', bodies['TrunnionPin'], bodies['SquareUBolt'])
        for nname in ('NutFrontPos', 'NutFrontNeg', 'NutRearPos', 'NutRearNeg'):
            add_joint('Fixed_' + nname, 'Fixed', bodies['SquareUBolt'], bodies[nname])

    doc.recompute()
    asm.solve()
    doc.recompute()

    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (type_code, 'Document build errors:', bad)

    out_path = os.path.join(HERE, '%s.FCStd' % doc_name)
    doc.saveAs(out_path)
    print('BUILT', out_path, 'objects:', len(doc.Objects), 'bad:', bad)
    return doc


# ---------------- variant & dimension_map export ----------------
def bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def reset_placements(doc):
    for b in bodies_of(doc):
        b.Placement = App.Placement()


def set_size(doc, size_code):
    sh = doc.getObject('Sheet')
    sh.set('B2', size_code)
    doc.recompute()
    reset_placements(doc)
    doc.getObject('Assembly').solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (doc.Name, size_code, bad)


def pose_clamp(doc, open_deg, v):
    """Pose ToggleLever (and HandleGrip) rotated CCW by open_deg around (x_piv, z_piv),
    while keeping TrunnionPin (and SquareUBolt + HexNuts) horizontal as it translates by stroke.
    """
    asm = doc.getObject('Assembly')
    if abs(open_deg) < 1e-6:
        reset_placements(doc)
        asm.solve()
        doc.recompute()
        return

    # Rotation about -Y by +open_deg (CCW in side view) around (x_piv, 0, z_piv)
    rot_lev = App.Rotation(V(0, -1, 0), open_deg)
    pl_lev = App.Placement(V(), rot_lev, V(v['x_piv'], 0, v['z_piv']))
    for name in ('ToggleLever', 'HandleGrip'):
        obj = doc.getObject(name)
        if obj is not None:
            obj.Placement = pl_lev

    # Trunnion translates from (x_trun, 0, z_trun) to rotated position while staying horizontal
    p_trun_0 = V(v['x_trun'], 0, v['z_trun'])
    p_trun_1 = pl_lev.multVec(p_trun_0)
    pl_trun = App.Placement(p_trun_1 - p_trun_0, App.Rotation())
    for name in ('TrunnionPin', 'SquareUBolt', 'NutFrontPos', 'NutFrontNeg', 'NutRearPos', 'NutRearNeg'):
        obj = doc.getObject(name)
        if obj is not None:
            obj.Placement = pl_trun

    asm.solve()
    doc.recompute()


def export_all(docs=None):
    close_list = []
    if docs is None:
        docs = {}
        for tc in TYPES:
            d = App.openDocument(os.path.join(HERE, 'model_%s.FCStd' % tc))
            docs[tc] = d
            close_list.append(d)

    variants_dir = os.path.join(HERE, 'variants')
    os.makedirs(variants_dir, exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}

    for tc in TYPES:
        doc = docs[tc]
        doc_file = 'model_%s.FCStd' % tc
        for size_code in SIZES:
            v = values(size_code)
            set_size(doc, size_code)
            desig = designation(size_code, tc)
            stem = file_stem(desig)
            sel = {'Size': size_code, 'Type': tc}

            # 1. Main clamped state (w2 = 0)
            step_main = stem + '.step'
            Import.export(bodies_of(doc), os.path.join(variants_dir, step_main))
            index[step_main] = {
                'designation': desig,
                'document': doc_file,
                'selectors': sel,
                'state': 'main (clamped, w2 = 0)',
            }
            dmap['sizes'][stem] = dim_entries(v, tc)

            # 2. Unclamped (open) state showing stroke w1
            pose_clamp(doc, v['angle_open_deg'], v)
            step_open = '%s__open.step' % stem
            Import.export(bodies_of(doc), os.path.join(variants_dir, step_open))
            index[step_open] = {
                'designation': desig,
                'document': doc_file,
                'selectors': sel,
                'state': {'joint': 'Revolute_ToggleLever', 'value_deg': v['angle_open_deg']},
                'note': 'unclamped open state (U-bolt horizontal clamping stroke w1 = %g mm)' % v['w_1'],
            }

            # Reset to clamped
            pose_clamp(doc, 0.0, v)

        set_size(doc, DEFAULT_SIZE)

    dmap['motions'] = [
        {
            'name': 'toggle_lever_clamping',
            'joint': 'Revolute_ToggleLever',
            'kind': 'angle',
            'min': 0.0,
            'max': 165.0,
            'stroke_w1_mm': {'160': 32.0, '320': 53.0, '700': 64.0},
            'source': 'pdf_pages/page-1.png main side view (w1 Stroke, unclamped dash-dot state)',
        },
        {
            'name': 'ubolt_trunnion_hinge',
            'joint': 'Revolute_Trunnion',
            'kind': 'angle',
            'min': None,
            'max': None,
            'source': 'pdf_pages/page-1.png main side view (U-bolt latch pivot point)',
        },
    ]
    index['_notes'] = (
        'File names = catalog designation with spaces removed. '
        '6 SKUs: 3 sizes (160, 320, 700) x 2 types (T4 = with U-bolt & catch -> model_T4.FCStd; '
        'T = without U-bolt, with catch -> model_T.FCStd). '
        'Each SKU is exported in clamped (w2 = 0) and unclamped (open, stroke w1) states.'
    )

    with open(os.path.join(variants_dir, 'index.json'), 'w') as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w') as f:
        json.dump(dmap, f, indent=1)
    print('EXPORTED', len(index) - 1, 'STEP files -> variants/index.json & dimension_map.json')

    for d in close_list:
        App.closeDocument(d.Name)


# ---------------- entrypoint ----------------
def main(argv=None):
    parser = argparse.ArgumentParser(description='GN 851.2 FreeCAD 1.1 parametric builder')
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

    docs = None
    if args.mode in ('build', 'all'):
        docs = {tc: build_doc(tc) for tc in TYPES}
    if args.mode in ('export', 'all'):
        export_all(docs)
    if docs is not None:
        for d in docs.values():
            App.closeDocument(d.Name)
    return 0


if __name__ in ('__main__', 'build'):
    rc = main()
    if __name__ == '__main__' and not HAS_FREECAD:
        sys.exit(rc)

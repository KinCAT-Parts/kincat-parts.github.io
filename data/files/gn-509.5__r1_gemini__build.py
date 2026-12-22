# GN 509.5 Ball Transfer Units — Steel / Stainless Steel Housing, with Threaded Stud
# FreeCAD 1.1 parametric library entry generator.
#
# Usage:
#   python3 build.py --check-invariants   (plain Python; no FreeCAD required)
#   freecadcmd build.py                   (builds model_A.FCStd & model_B.FCStd,
#                                          exports variants/*.step, components/*.stl,
#                                          variants/index.json, and dimension_map.json)
#
# Environment / work/mode.txt:
#   GN_MODE=build|export|all (default: all)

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
except ImportError:
    App = None
    Part = None
    Sketcher = None
    HAS_FREECAD = False

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'family.json')):
    HERE = os.getcwd()


def _get_mode():
    env_mode = os.environ.get('GN_MODE', '').strip()
    if env_mode:
        return env_mode
    mode_file = os.path.join(HERE, 'work', 'mode.txt')
    if os.path.exists(mode_file):
        return open(mode_file).read().strip()
    return 'all'


# ---------------- catalog table (family.json / pdf_pages/page-1.png, millimetres) ----------------
# ISO 261/262 coarse metric pitches for d2 (M6 -> 1.0 mm, M8 -> 1.25 mm)
THREAD_ISO = {
    'M6': (6.0, 1.0),
    'M8': (8.0, 1.25),
}

TABLE = [
    {
        'Size': 8,
        'available_materials': ['SBL', 'SNI', 'SKU'],
        'available_types': ['A'],
        'd2_str': 'M6',
        'd2': 6.0,
        'P': 1.0,
        'l': 15.0,
        'd1': 7.9,
        'd3': 18.0,
        'd4': None,
        'h1_A': 10.0,
        'h1_B': None,
        'h2_A': 2.0,
        'h2_B': None,
        'h3': None,
        'Load_C_SBL_N': 120,
        'Load_C_SNI_N': 100,
        'Load_C_SKU_N': 30,
        'Load_C_NNI_N': None,
    },
    {
        'Size': 12,
        'available_materials': ['SBL', 'SNI', 'SKU', 'NNI'],
        'available_types': ['A'],
        'd2_str': 'M8',
        'd2': 8.0,
        'P': 1.25,
        'l': 15.0,
        'd1': 12.7,
        'd3': 22.0,
        'd4': None,
        'h1_A': 13.7,
        'h1_B': None,
        'h2_A': 3.8,
        'h2_B': None,
        'h3': None,
        'Load_C_SBL_N': 250,
        'Load_C_SNI_N': 250,
        'Load_C_SKU_N': 50,
        'Load_C_NNI_N': 200,
    },
    {
        'Size': 15,
        'available_materials': ['SBL', 'SNI', 'SKU', 'NNI'],
        'available_types': ['A', 'B'],
        'd2_str': 'M8',
        'd2': 8.0,
        'P': 1.25,
        'l': 15.0,
        'd1': 15.8,
        'd3': 24.0,
        'd4': 31.0,
        'h1_A': 16.0,
        'h1_B': 11.5,
        'h2_A': 5.0,
        'h2_B': 9.5,
        'h3': 4.8,
        'Load_C_SBL_N': 600,
        'Load_C_SNI_N': 600,
        'Load_C_SKU_N': 130,
        'Load_C_NNI_N': 400,
    },
]

SIZES_BY_TYPE = {
    'A': [8, 12, 15],
    'B': [15],
}
DEFAULT_SIZE = 15

MATERIALS = {
    'SBL': {
        'housing': 'Steel, turned, zinc plated, blue passivated finish',
        'load_ball': 'Steel, plain finish',
        'bearing_balls': 'Steel, plain finish',
        'load_key': 'Load_C_SBL_N',
    },
    'SNI': {
        'housing': 'Steel, turned, zinc plated, blue passivated finish',
        'load_ball': 'Stainless steel AISI 420C',
        'bearing_balls': 'Stainless steel AISI 420C',
        'load_key': 'Load_C_SNI_N',
    },
    'SKU': {
        'housing': 'Steel, turned, zinc plated, blue passivated finish',
        'load_ball': 'Plastic, polyacetal (POM)',
        'bearing_balls': 'Steel, plain finish',
        'load_key': 'Load_C_SKU_N',
    },
    'NNI': {
        'housing': 'Stainless steel AISI 420C, turned',
        'load_ball': 'Stainless steel AISI 420C',
        'bearing_balls': 'Stainless steel AISI 420C',
        'load_key': 'Load_C_NNI_N',
    },
}

# Spreadsheet alias mapping (d1, d2, d3, d4, h1, h2, h3, l collide with cell addresses in FreeCAD)
SYM_ALIAS_A = {'d1': 'd_1', 'd2': 'd_2', 'd3': 'd_3', 'h1': 'h_1', 'h2': 'h_2', 'l': 'l_'}
SYM_ALIAS_B = {'d1': 'd_1', 'd2': 'd_2', 'd3': 'd_3', 'd4': 'd_4', 'h1': 'h_1', 'h2': 'h_2', 'h3': 'h_3', 'l': 'l_'}

# Catalog table columns in Spreadsheet::Sheet (starting at row T0)
TCOL_A = {
    'Size': 'A', 'd2_str': 'B', 'd2': 'C', 'P': 'D', 'l': 'E',
    'd1': 'F', 'd3': 'G', 'h1_A': 'H', 'h2_A': 'I',
    'Load_C_SBL_N': 'J', 'Load_C_SNI_N': 'K', 'Load_C_SKU_N': 'L', 'Load_C_NNI_N': 'M',
}
TCOL_B = {
    'Size': 'A', 'd2_str': 'B', 'd2': 'C', 'P': 'D', 'l': 'E',
    'd1': 'F', 'd3': 'G', 'd4': 'H', 'h1_B': 'I', 'h2_B': 'J', 'h3': 'K',
    'Load_C_SBL_N': 'L', 'Load_C_SNI_N': 'M', 'Load_C_SKU_N': 'N', 'Load_C_NNI_N': 'O',
}
T0 = 52  # first catalog data row in Sheet (leaves clean margin below ASSUMPTIONS)


# ---------------- derived and assumed expressions (Python syntax on sheet aliases) ----------------
DERIVED_A = [
    ('R_ball', 'd_1 / 2', 'load ball radius (d1 / 2)'),
    ('H_total', 'h_1 + h_2', 'total height from flat housing base (z=0) to load ball apex'),
    ('z_ball', 'h_1 + h_2 - d_1 / 2', 'load ball center height above housing base (z=0)'),
    ('z_top', 'h_1', 'height of top flat housing rim above housing base (z=0)'),
    ('h_prot', 'h_2', 'ball protrusion above top flat housing rim'),
    ('r_chord', 'sqrt(R_ball**2 - (z_top - z_ball)**2)', 'load ball cross-section radius at top housing plane z_top'),
]

DERIVED_B = [
    ('R_ball', 'd_1 / 2', 'load ball radius (d1 / 2)'),
    ('H_total', 'h_1 + h_2', 'total height from lower housing base (z=0) to load ball apex'),
    ('z_ball', 'h_1 + h_2 - d_1 / 2', 'load ball center height above lower housing base (z=0)'),
    ('z_top', 'h_1 + h_3', 'height of top flat flange cap face above lower housing base (z=0)'),
    ('h_prot', 'h_2 - h_3', 'ball protrusion above top flat face of flange cap'),
    ('r_chord', 'sqrt(R_ball**2 - (z_top - z_ball)**2)', 'load ball cross-section radius at top flange cap plane z_top'),
]

ASSUME_COMMON = [
    ('ch_stud', '0.8 * P_', '45-deg tip chamfer on bottom threaded stud d2 (ISO standard ~0.8*pitch; not dimensioned)'),
    ('ch_base', '0.05 * d_3', '45-deg outer chamfer on flat bottom housing base d3 (estimated from drawing.png)'),
    ('clr_ball', '0.25', 'radial clearance between ball chord at z_top and retaining aperture edge (estimated)'),
    ('r_open', 'r_chord + clr_ball', 'top ball-retaining aperture radius (r_chord < r_open < R_ball)'),
    ('t_bearing', '0.20 * R_ball', 'radial space for internal bearing balls in hemispherical cup (estimated from drawing.png)'),
    ('R_cup', 'R_ball + t_bearing', 'internal hemispherical raceway cup radius centered at (0, z_ball)'),
]

ASSUME_B_EXTRA = [
    ('h_rim', '0.375 * h_3', 'vertical cylindrical outer rim height of Type B flange at d4 (~37.5% of h3, estimated from drawing.png)'),
    ('d_cap_top', '0.70 * d_4', 'outer diameter of flat top face on Type B conical flange cap (~21.7 mm, estimated from drawing.png)'),
]

EXPR_FUNCS = {'sqrt': math.sqrt}


def row_of(size):
    for r in TABLE:
        if r['Size'] == size:
            return r
    raise KeyError('Unknown GN 509.5 size: %r' % (size,))


def derived_and_assume(typ):
    if typ == 'A':
        return DERIVED_A, ASSUME_COMMON
    if typ == 'B':
        return DERIVED_B, ASSUME_COMMON + ASSUME_B_EXTRA
    raise ValueError('Unknown type: %r' % (typ,))


def values(size, typ):
    r = row_of(size)
    if typ not in r['available_types']:
        raise ValueError('Type %s is not available for Size %d' % (typ, size))
    v = {
        'd_1': r['d1'],
        'd_2': r['d2'],
        'P_': r['P'],
        'l_': r['l'],
        'd_3': r['d3'],
        'h_1': r['h1_A'] if typ == 'A' else r['h1_B'],
        'h_2': r['h2_A'] if typ == 'A' else r['h2_B'],
    }
    if typ == 'B':
        v['d_4'] = r['d4']
        v['h_3'] = r['h3']
    derived, assume = derived_and_assume(typ)
    for name, expr, _ in derived + assume:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


def fc_expr(expr, typ):
    """Convert Python expression on sheet aliases to FreeCAD expression referencing Sheet.<alias>."""
    expr = expr.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE, typ).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        expr,
    )


def ev(expr, v):
    return eval(expr, dict(EXPR_FUNCS), dict(v))


def all_skus():
    """Return all 15 orderable catalog SKUs as dicts."""
    skus = []
    for r in TABLE:
        for typ in r['available_types']:
            for mat in r['available_materials']:
                load_c = r[MATERIALS[mat]['load_key']]
                desig = 'GN 509.5-%d-%s-%s-%s-%d' % (
                    r['Size'], mat, typ, r['d2_str'], int(r['l'])
                )
                skus.append({
                    'Size': r['Size'],
                    'Material': mat,
                    'Type': typ,
                    'd2_str': r['d2_str'],
                    'l': int(r['l']),
                    'Load_C_N': load_c,
                    'designation': desig,
                    'filename': desig.replace(' ', ''),
                    'document': 'model_%s.FCStd' % typ,
                })
    return skus


def dimension_entries(v, typ):
    """Build dimension_map.json entries for a given geometric configuration."""
    d1, d2, d3 = v['d_1'], v['d_2'], v['d_3']
    h1, h2, l_val = v['h_1'], v['h_2'], v['l_']
    zb = v['z_ball']
    view = 'front_section_type_%s' % typ
    plan = 'plan_type_%s' % typ
    entries = []

    def add(sym, vw, p1, p2, val, kind='length'):
        entries.append({
            'symbol': sym,
            'view': vw,
            'kind': kind,
            'state': 'assembled_operating',
            'p1': [round(x, 6) for x in p1],
            'p2': [round(x, 6) for x in p2],
            'table_value': val,
        })

    add('d1', view, [-d1 / 2, 0.0, zb], [d1 / 2, 0.0, zb], d1, 'diameter')
    add('d2', view, [-d2 / 2, 0.0, -l_val / 2], [d2 / 2, 0.0, -l_val / 2], d2, 'diameter')
    add('d3', plan if typ == 'A' else view, [-d3 / 2, 0.0, h1 / 2], [d3 / 2, 0.0, h1 / 2], d3, 'diameter')
    if typ == 'B':
        d4, h3, h_rim = v['d_4'], v['h_3'], v['h_rim']
        add('d4', plan, [-d4 / 2, 0.0, h1 + h_rim / 2], [d4 / 2, 0.0, h1 + h_rim / 2], d4, 'diameter')
    add('h1', view, [d3 / 2, 0.0, 0.0], [d3 / 2, 0.0, h1], h1, 'length')
    add('h2', view, [0.0, 0.0, h1], [0.0, 0.0, h1 + h2], h2, 'length')
    if typ == 'B':
        add('h3', view, [v['d_4'] / 2, 0.0, h1], [v['d_4'] / 2, 0.0, h1 + v['h_3']], v['h_3'], 'length')
    add('l', view, [d2 / 2, 0.0, 0.0], [d2 / 2, 0.0, -l_val], l_val, 'length')
    return entries


# ---------------- invariant checker (plain Python, no FreeCAD required) ----------------
def check_invariants(verbose=True):
    # 1. Cross-check TABLE against family.json if present
    fj_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fj_path):
        with open(fj_path) as f:
            fj = json.load(f)
        fj_rows = fj['table']['rows']
        assert len(fj_rows) == len(TABLE), 'Row count mismatch with family.json'
        for r, fr in zip(TABLE, fj_rows):
            assert r['Size'] == fr['Size']
            assert r['available_materials'] == fr['available_materials']
            assert r['available_types'] == fr['available_types']
            assert r['d2_str'] == fr['d2']
            for k in ('l', 'd1', 'd3', 'd4', 'h1_A', 'h1_B', 'h2_A', 'h2_B', 'h3',
                      'Load_C_SBL_N', 'Load_C_SNI_N', 'Load_C_SKU_N', 'Load_C_NNI_N'):
                assert r[k] == fr[k], 'Mismatch on Size %d key %s: %r vs %r' % (r['Size'], k, r[k], fr[k])

    # 2. Verify SKU availability rules (Q5)
    skus = all_skus()
    assert len(skus) == 15, 'Expected 15 orderable SKUs, got %d' % len(skus)
    assert [r['Size'] for r in TABLE if 'B' in r['available_types']] == [15], 'Type B must be Size 15 only'
    assert [r['Size'] for r in TABLE if 'NNI' in r['available_materials']] == [12, 15], 'NNI must be Sizes 12 and 15 only'
    for sku in skus:
        assert sku['Load_C_N'] is not None and sku['Load_C_N'] > 0, sku

    # 3. Verify all geometric & algebraic invariants for every valid (size, type)
    expected_z_ball = {(8, 'A'): 8.05, (12, 'A'): 11.15, (15, 'A'): 13.10, (15, 'B'): 13.10}
    expected_h_tot = {(8, 'A'): 12.0, (12, 'A'): 17.5, (15, 'A'): 21.0, (15, 'B'): 21.0}

    summary = []
    for typ in ('A', 'B'):
        for size in SIZES_BY_TYPE[typ]:
            v = values(size, typ)
            r = row_of(size)

            # Q2: actual ball diameter d1 differs from nominal Size code
            assert abs(v['d_1'] - size) > 0.05, 'd1 must not equal nominal Size code'

            # Q3 & Q4: total height and ball center z_ball
            assert abs(v['H_total'] - expected_h_tot[(size, typ)]) < 1e-9, (size, typ, v['H_total'])
            assert abs(v['z_ball'] - expected_z_ball[(size, typ)]) < 1e-9, (size, typ, v['z_ball'])

            # Positive ball retention at z_top
            dz_top = v['z_top'] - v['z_ball']
            assert 0 < dz_top < v['R_ball'], (size, typ, dz_top, v['R_ball'])
            assert v['r_chord'] < v['r_open'] < v['R_ball'], (size, typ, v['r_chord'], v['r_open'], v['R_ball'])
            assert v['h_prot'] > 0, (size, typ, v['h_prot'])

            # Retaining lip line from (R_cup, z_ball) to (r_open, z_top) must clear ball sphere of radius R_ball
            dx_lip = v['R_cup'] - v['r_open']
            dy_lip = dz_top
            d_perp = (v['R_cup'] * dy_lip) / math.hypot(dx_lip, dy_lip)
            assert d_perp > v['R_ball'] + 0.02, (size, typ, d_perp, v['R_ball'])

            # Internal cup and housing wall thicknesses
            cup_bottom = v['z_ball'] - v['R_cup']
            side_wall = v['d_3'] / 2.0 - v['R_cup']
            assert v['R_cup'] > v['R_ball'], (size, typ)
            assert cup_bottom > 2.0, 'Housing bottom wall too thin: %r' % ((size, typ, cup_bottom),)
            assert side_wall > 2.0, 'Housing side wall too thin: %r' % ((size, typ, side_wall),)

            # Threaded stud and bottom housing chamfer
            assert 0 < v['ch_stud'] < v['d_2'] / 2.0 and v['ch_stud'] < v['l_'], (size, typ)
            assert 0 < v['ch_base'] < v['h_1'] / 2.0, (size, typ)
            assert v['d_2'] < v['d_3'] - 2.0 * v['ch_base'] - 2.0, (size, typ)
            assert abs(v['l_'] - 15.0) < 1e-9

            # Type B flange checks
            if typ == 'B':
                assert v['d_4'] > v['d_3'] > v['d_cap_top'] > 2.0 * v['r_open'], (size, typ, v)
                assert 0 < v['h_rim'] < v['h_3'], (size, typ)
                assert abs(v['h_prot'] - 4.7) < 1e-9, (size, typ, v['h_prot'])
                assert abs((v['z_ball'] - v['h_1']) - 1.60) < 1e-9, 'Type B ball center must be 1.60 mm above flange underside'

            # Verify dimension_map anchor distances equal table_value
            for de in dimension_entries(v, typ):
                p1, p2 = de['p1'], de['p2']
                dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(p1, p2)))
                assert abs(dist - de['table_value']) < 1e-5, (size, typ, de['symbol'], dist, de['table_value'])

            summary.append(
                '  Size %2d Type %s | d1=%4.1f d2=%s(%3.1f)x%2.0f d3=%4.1f | h1=%4.1f h2=%3.1f H=%4.1f z_ball=%5.2f | '
                'r_open=%5.2f < R=%4.2f | lip_clr=%4.2f | base_wall=%4.2f side_wall=%4.2f'
                % (
                    size, typ, v['d_1'], r['d2_str'], v['d_2'], v['l_'], v['d_3'],
                    v['h_1'], v['h_2'], v['H_total'], v['z_ball'],
                    v['r_open'], v['R_ball'], d_perp - v['R_ball'], cup_bottom, side_wall,
                )
            )

    # Size 15 Type A and Type B share identical total height, ball center, ball diameter, body diameter, and stud
    va15, vb15 = values(15, 'A'), values(15, 'B')
    for k in ('H_total', 'z_ball', 'd_1', 'd_2', 'd_3', 'l_'):
        assert abs(va15[k] - vb15[k]) < 1e-9, 'Size 15 A vs B mismatch on %s' % k

    # Verify Sheet row layout never collides with catalog table header at T0 - 2
    for typ in ('A', 'B'):
        der, ass = derived_and_assume(typ)
        n_dim = 7 if typ == 'A' else 9
        n_iface = 7 if typ == 'A' else 9
        last_assume_row = 7 + n_dim + 2 + 1 + n_iface + 2 + len(der) + 2 + len(ass) - 1
        assert last_assume_row < T0 - 2, 'Sheet row overlap in Type %s: last_assume_row=%d >= T0-2=%d' % (
            typ, last_assume_row, T0 - 2
        )

    if verbose:
        print('GN 509.5 invariant checks PASSED (4 geometric configs, 15 orderable SKUs):')
        for line in summary:
            print(line)


# ---------------- FreeCAD 1.1 spreadsheet builder ----------------
def make_sheet(doc, typ):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sizes = SIZES_BY_TYPE[typ]
    tcol = TCOL_A if typ == 'A' else TCOL_B
    sym_alias = SYM_ALIAS_A if typ == 'A' else SYM_ALIAS_B
    derived, assume = derived_and_assume(typ)

    sh.set('A1', 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (%s)' % ','.join(str(s) for s in sizes))
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Material (SBL/SNI/SKU/NNI; Size 8 excludes NNI) - non-geometric data only')
    sh.set('B3', 'SBL')
    sh.setAlias('B3', 'Material')
    sh.set('A4', 'Type (fixed for this document: %s)' % ('A = Cylindrical' if typ == 'A' else 'B = With flange'))
    sh.set('B4', typ)
    sh.setAlias('B4', 'Type')

    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm)')

    def sel(col):
        if len(sizes) == 1:
            return '%s%d' % (col, T0)
        parts = ['Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(sizes[:-1])]
        return '(' + ' : '.join(parts) + ' : %s%d)' % (col, T0 + len(sizes) - 1)

    if typ == 'A':
        dim_rows = [
            ('d1 (load ball diameter)', 'd_1', 'd1'),
            ('d2 (nominal thread diameter, mm)', 'd_2', 'd2'),
            ('P (ISO coarse thread pitch, mm)', 'P_', 'P'),
            ('l (bottom threaded stud length)', 'l_', 'l'),
            ('d3 (cylindrical housing outer diameter)', 'd_3', 'd3'),
            ('h1 (housing height, +-0.3)', 'h_1', 'h1_A'),
            ('h2 (ball protrusion above top rim, +-0.3)', 'h_2', 'h2_A'),
        ]
    else:
        dim_rows = [
            ('d1 (load ball diameter)', 'd_1', 'd1'),
            ('d2 (nominal thread diameter, mm)', 'd_2', 'd2'),
            ('P (ISO coarse thread pitch, mm)', 'P_', 'P'),
            ('l (bottom threaded stud length)', 'l_', 'l'),
            ('d3 (lower cylindrical housing outer diameter)', 'd_3', 'd3'),
            ('d4 (upper flange collar outer diameter)', 'd_4', 'd4'),
            ('h1 (lower housing height below flange underside, +-0.3)', 'h_1', 'h1_B'),
            ('h2 (height from flange underside to ball apex, +-0.3)', 'h_2', 'h2_B'),
            ('h3 (flange collar cap height)', 'h_3', 'h3'),
        ]

    r = 7
    for lab, alias, colkey in dim_rows:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(tcol[colkey]))
        sh.setAlias('B%d' % r, alias)
        r += 1

    sh.set('A%d' % r, 'd2 thread designation')
    sh.set('B%d' % r, '=' + sel(tcol['d2_str']))
    sh.setAlias('B%d' % r, 'd2_designation')
    r += 2

    sh.set('A%d' % r, 'INTERFACE (design-around mounting & rolling datums)')
    r += 1
    iface = [
        ('load ball diameter d1', 'iface_ball_d', 'd_1'),
        ('ball center Z above housing base (z=0)', 'iface_ball_center_z', 'z_ball'),
        ('ball apex Z above housing base (z=0)', 'iface_ball_apex_z', 'H_total'),
        ('housing outer body diameter d3', 'iface_body_d', 'd_3'),
        ('seating plane Z (Type A: base z=0; Type B: flange underside z=h1)', 'iface_seating_z', '0' if typ == 'A' else 'h_1'),
        ('threaded stud nominal diameter d2', 'iface_stud_d', 'd_2'),
        ('threaded stud length l (extends along -Z from z=0 to z=-l)', 'iface_stud_l', 'l_'),
    ]
    if typ == 'B':
        iface.append(('flange outer diameter d4', 'iface_flange_d', 'd_4'))
        iface.append(('flange height h3 above seating plane', 'iface_flange_h', 'h_3'))
    for lab, alias, src in iface:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + src)
        sh.setAlias('B%d' % r, alias)
        r += 1

    r += 1
    sh.set('A%d' % r, 'DERIVED (exact from catalog dimensions)')
    r += 1
    for name, expr, desc in derived:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr, typ).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (undimensioned features estimated from drawing.png & photo.jpg)')
    r += 1
    for name, expr, desc in assume:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr, typ).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    # Catalog table section
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 509.5 Type %s (mm, Load C in N)' % typ)
    if typ == 'A':
        hdrs = ['Size', 'd2 thread', 'd2 mm', 'P mm', 'l', 'd1', 'd3', 'h1 (+-0.3)', 'h2 (+-0.3)',
                'Load C SBL (N)', 'Load C SNI (N)', 'Load C SKU (N)', 'Load C NNI (N)']
        cols = 'ABCDEFGHIJKLM'
    else:
        hdrs = ['Size', 'd2 thread', 'd2 mm', 'P mm', 'l', 'd1', 'd3', 'd4', 'h1 (+-0.3)', 'h2 (+-0.3)', 'h3',
                'Load C SBL (N)', 'Load C SNI (N)', 'Load C SKU (N)', 'Load C NNI (N)']
        cols = 'ABCDEFGHIJKLMNO'
    for col, hdr in zip(cols, hdrs):
        sh.set('%s%d' % (col, T0 - 1), hdr)

    table_rows = [row_of(s) for s in sizes]
    for i, row in enumerate(table_rows):
        for key, col in tcol.items():
            val = row[key]
            if val is None:
                sh.set('%s%d' % (col, T0 + i), 'N/A')
            elif isinstance(val, str):
                sh.set('%s%d' % (col, T0 + i), val)
            else:
                sh.set('%s%d' % (col, T0 + i), '%g' % val)

    r = T0 + len(table_rows) + 2
    sh.set('A%d' % r, 'MATERIALS (data only; do not drive geometry)')
    r += 1
    for code, info in MATERIALS.items():
        sh.set('A%d' % r, code)
        sh.set('B%d' % r, 'Housing: %s | Ball: %s | Bearing balls: %s' % (
            info['housing'], info['load_ball'], info['bearing_balls']
        ))
        r += 1
    sh.set('A%d' % r, 'Symbol to alias mapping')
    sh.set('B%d' % r, '; '.join('%s->%s' % kv for kv in sym_alias.items()))
    return sh


# ---------------- FreeCAD 1.1 sketch & feature helpers ----------------
def _plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def _cons_point(sk, g, p, xe, ye, typ):
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1))
        return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, 1.0))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(xe, typ))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, 1.0))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(ye, typ))


def _revolve(body, name, sk, axis='V_Axis'):
    f = body.newObject('PartDesign::Revolution', name)
    f.Profile = sk
    f.ReferenceAxis = (sk, [axis])
    f.Angle = 360.0
    sk.Visibility = False
    return f


def build_housing(body, v, typ):
    """Build revolved housing (cylindrical Type A or flanged Type B) with coaxial bottom stud and internal cup."""
    V = App.Vector
    sk = body.newObject('Sketcher::SketchObject', 'SkHousing')
    sk.AttachmentSupport = [(_plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'

    # Ordered closed profile in XZ_Plane (sketch X = radial r >= 0, sketch Y = model Z)
    # Segments 0..N-2 are straight lines; the last segment before closing on Z axis is the
    # quarter-circle hemispherical cup arc from (R_cup, z_ball) to (0, z_ball - R_cup).
    verts = [
        ('0', '-l_'),
        ('d_2/2 - ch_stud', '-l_'),
        ('d_2/2', '-l_ + ch_stud'),
        ('d_2/2', '0'),
        ('d_3/2 - ch_base', '0'),
        ('d_3/2', 'ch_base'),
    ]
    if typ == 'A':
        verts += [
            ('d_3/2', 'h_1'),
            ('r_open', 'h_1'),
        ]
    else:
        verts += [
            ('d_3/2', 'h_1'),
            ('d_4/2', 'h_1'),
            ('d_4/2', 'h_1 + h_rim'),
            ('d_cap_top/2', 'h_1 + h_3'),
            ('r_open', 'h_1 + h_3'),
        ]
    idx_cup_top = len(verts)
    verts += [
        ('R_cup', 'z_ball'),
        ('0', 'z_ball - R_cup'),
    ]

    pts = [V(ev(xe, v), ev(ye, v), 0.0) for xe, ye in verts]
    n = len(verts)
    geo = []  # (geom_idx, start_pos, end_pos)

    for i in range(n):
        j = (i + 1) % n
        if i == idx_cup_top:
            # Quarter-circle arc centered at (0, z_ball), radius R_cup, from -pi/2 to 0
            # Start of arc (pos 1) is (0, z_ball - R_cup) = verts[j]; end of arc (pos 2) is (R_cup, z_ball) = verts[i]
            c = V(0.0, v['z_ball'], 0.0)
            arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), v['R_cup']), -math.pi / 2.0, 0.0)
            g = sk.addGeometry(arc)
            geo.append((g, 2, 1))
            _cons_point(sk, g, 3, '0', 'z_ball', typ)
            ci = sk.addConstraint(Sketcher.Constraint('Radius', g, v['R_cup']))
            sk.setExpression('Constraints[%d]' % ci, fc_expr('R_cup', typ))
        else:
            g = sk.addGeometry(Part.LineSegment(pts[i], pts[j]))
            geo.append((g, 1, 2))

    for i in range(n):
        gp, pp = geo[i - 1][0], geo[i - 1][2]
        gn, pn = geo[i][0], geo[i][1]
        sk.addConstraint(Sketcher.Constraint('Coincident', gp, pp, gn, pn))
        xe, ye = verts[i]
        # Endpoints of the quarter-circle arc already have radius + center constrained;
        # constrain (R_cup, z_ball) on y=z_ball and (0, z_ball - R_cup) on x=0 to avoid over-constraining.
        if i == idx_cup_top:
            _cons_point(sk, gn, pn, None, 'z_ball', typ)
        elif i == idx_cup_top + 1:
            _cons_point(sk, gn, pn, '0', None, typ)
        else:
            _cons_point(sk, gn, pn, xe, ye, typ)

    _revolve(body, 'Housing_Type%s' % typ, sk, 'V_Axis')


def build_load_ball(body, v, typ):
    """Build spherical load ball (diameter d1) centered at (0, 0, z_ball)."""
    V = App.Vector
    sk = body.newObject('Sketcher::SketchObject', 'SkLoadBall')
    sk.AttachmentSupport = [(_plane(body, 'XZ_Plane'), '')]
    sk.MapMode = 'FlatFace'

    zb, R = v['z_ball'], v['R_ball']
    c = V(0.0, zb, 0.0)
    arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), -math.pi / 2.0, math.pi / 2.0)
    g_arc = sk.addGeometry(arc)
    g_axis = sk.addGeometry(Part.LineSegment(V(0.0, zb + R, 0.0), V(0.0, zb - R, 0.0)))

    sk.addConstraint(Sketcher.Constraint('Coincident', g_arc, 2, g_axis, 1))
    sk.addConstraint(Sketcher.Constraint('Coincident', g_axis, 2, g_arc, 1))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g_arc, 3, -2))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g_arc, 1, -2))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g_arc, 2, -2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g_arc, 3, zb))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('z_ball', typ))
    ci = sk.addConstraint(Sketcher.Constraint('Radius', g_arc, R))
    sk.setExpression('Constraints[%d]' % ci, fc_expr('R_ball', typ))

    _revolve(body, 'LoadBall', sk, 'V_Axis')


# ---------------- FreeCAD 1.1 document & assembly builder ----------------
def build_doc(typ):
    V = App.Vector
    name = 'model_%s' % typ
    doc = App.newDocument(name)
    v = values(DEFAULT_SIZE, typ)

    make_sheet(doc, typ)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    housing = asm.newObject('PartDesign::Body', 'Housing')
    housing.Label = 'Housing'
    build_housing(housing, v, typ)
    doc.recompute()

    load_ball = asm.newObject('PartDesign::Body', 'LoadBall')
    load_ball.Label = 'LoadBall'
    build_load_ball(load_ball, v, typ)
    doc.recompute()

    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, housing)
    gj.Label = 'Grounded_Housing'

    bj = jg.newObject('App::FeaturePython', 'Joint')
    JointObject.Joint(bj, JointObject.JointTypes.index('Ball'))
    bj.Label = 'Ball_LoadBall_in_Housing'
    ball_offset = App.Placement(V(0, 0, v['z_ball']), App.Rotation())
    bj.Offset1 = ball_offset
    bj.Offset2 = ball_offset
    bj.setExpression('.Offset1.Base.z', 'Sheet.z_ball')
    bj.setExpression('.Offset2.Base.z', 'Sheet.z_ball')
    bj.Proxy.setJointConnectors(bj, [[housing, ['', '']], [load_ball, ['', '']]])

    doc.recompute()
    asm.solve()
    doc.recompute()

    out_path = os.path.join(HERE, name + '.FCStd')
    doc.saveAs(out_path)
    return doc


# ---------------- FreeCAD 1.1 variant export & dimension_map.json ----------------
def _sheet_vals(sh, typ):
    derived, assume = derived_and_assume(typ)
    keys = ['d_1', 'd_2', 'P_', 'l_', 'd_3', 'h_1', 'h_2']
    if typ == 'B':
        keys += ['d_4', 'h_3']
    keys += [n for n, _, _ in derived + assume]
    out = {}
    for k in keys:
        val = sh.get(k)
        out[k] = float(val.Value if hasattr(val, 'Value') else val)
    return out


def _set_selectors(doc, size, mat, typ):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B3', mat)
    sh.set('B4', typ)
    doc.recompute()
    asm = doc.getObject('Assembly')
    ball = doc.getObject('LoadBall')
    ball.Placement = App.Placement()
    asm.solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size, mat, typ, bad)


def export_all():
    import Mesh
    import Import

    os.makedirs(os.path.join(HERE, 'variants'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'components'), exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}
    skus = all_skus()

    for typ in ('A', 'B'):
        dn = 'model_%s' % typ
        doc = App.openDocument(os.path.join(HERE, dn + '.FCStd'))
        sh = doc.getObject('Sheet')
        bodies = [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']

        for sku in [s for s in skus if s['Type'] == typ]:
            size, mat = sku['Size'], sku['Material']
            _set_selectors(doc, size, mat, typ)
            v = _sheet_vals(sh, typ)

            step_name = sku['filename'] + '.step'
            Import.export(bodies, os.path.join(HERE, 'variants', step_name))
            index[step_name] = {
                'designation': sku['designation'],
                'document': sku['document'],
                'selectors': {'Size': size, 'Material': mat, 'Type': typ},
                'Load_C_N': sku['Load_C_N'],
                'state': 'assembled_operating',
            }
            dmap['sizes'][sku['filename']] = dimension_entries(v, typ)

            # Export component STLs for default Size 15 SBL of each Type
            if size == DEFAULT_SIZE and mat == 'SBL':
                for b in bodies:
                    Mesh.export([b], os.path.join(HERE, 'components', '%s_%s.stl' % (b.Label, typ)))

        _set_selectors(doc, DEFAULT_SIZE, 'SBL', typ)
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'load_ball_rolling',
            'joint': 'Ball_LoadBall_in_Housing',
            'kind': 'spherical',
            'min': None,
            'max': None,
            'center_z_formula': 'h1 + h2 - d1 / 2',
            'center_z_per_size_mm': {'8_A': 8.05, '12_A': 11.15, '15_A': 13.10, '15_B': 13.10},
            'source': 'family.json states_and_motion.motions[0] (continuous unlimited 360-deg omnidirectional rolling)',
        }
    ]
    index['_notes'] = (
        'File names = catalog order code with spaces removed (15 orderable SKUs across 4 geometric configurations: '
        'Size 8 A, Size 12 A, Size 15 A, Size 15 B). Material codes (SBL/SNI/SKU/NNI) are non-geometric data only.'
    )

    with open(os.path.join(HERE, 'variants', 'index.json'), 'w') as f:
        json.dump(index, f, indent=2)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w') as f:
        json.dump(dmap, f, indent=2)
    print('EXPORTED', len(index) - 1, 'variants')


def main():
    if '--check-invariants' in sys.argv:
        check_invariants(verbose=True)
        return

    check_invariants(verbose=False)
    if not HAS_FREECAD:
        sys.stderr.write('FreeCAD not available; run with freecadcmd build.py or pass --check-invariants.\n')
        sys.exit(1)

    mode = _get_mode()
    if mode in ('build', 'all'):
        for typ in ('A', 'B'):
            doc = build_doc(typ)
            bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', doc.Name, 'bad:', bad)
            assert not bad, (doc.Name, bad)
            App.closeDocument(doc.Name)
    if mode in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build') or HAS_FREECAD:
    main()

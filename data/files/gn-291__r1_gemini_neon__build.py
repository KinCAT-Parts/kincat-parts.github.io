# GN 291 Linear Actuators (Chrome-plated Steel / Stainless Steel) - library entry generator.
#
# Usage:
#   python3 build.py --check-invariants   (plain Python, no FreeCAD required; verifies all tables & math)
#   freecadcmd build.py                   (builds model_1end.FCStd & model_2end.FCStd, exports variants,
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

# ---------------- catalog table (family.json / pdf_pages/page-1.png, millimetres) ----------------
COLS = [
    'd1', 'l1_max', 'spindle_spec', 'd_spindle', 'pitch', 'd2',
    'd3_spec', 'd3', 'l2_offset', 'l3', 'l4', 'm1', 'm2',
    'key_spec', 'b_key', 'h_key', 'l_key',
]
RAW = """18|350|TR10x3|10|3|6|M3|3|140|70|16|17|24|A2x2x12|2|2|12
30|1250|TR14x4|14|4|8|M4|4|205|102.5|16|23|38|A2x2x12|2|2|12
40|1570|TR20x4|20|4|12|M5|5|235|117.5|17|42|54|A4x4x12|4|4|12
50|1565|TR20x4|20|4|12|M6|6|240|120|18|42|54|A4x4x12|4|4|12
60|1520|TR24x5|24|5|14|M8|8|285|142.5|19|58|70|A5x5x16|5|5|16"""

STR_COLS = {'spindle_spec', 'd3_spec', 'key_spec'}

STANDARD_STROKES = {
    18: [65, 165, 265],
    30: [100, 150, 200, 300],
    40: [70, 170, 220, 270, 320],
    50: [65, 115, 215, 265, 315],
    60: [220, 720],
}

TABLE = []
for _line in RAW.splitlines():
    _parts = _line.split('|')
    _row = {}
    for _k, _v in zip(COLS, _parts):
        _row[_k] = _v if _k in STR_COLS else float(_v)
    TABLE.append(_row)

SIZES = [int(r['d1']) for r in TABLE]
TYPES = ['R1', 'R2', 'L1', 'L2']
TOPOLOGIES = [
    ('1end', 'R1', ['R1', 'L1']),
    ('2end', 'R2', ['R2', 'L2']),
]
MATERIALS = ['SCR', 'NI']
DEFAULT_SIZE = 30
DEFAULT_STROKE = 200
END_PLUG_FLANGE_MM = 2.5

# Spreadsheet alias for each catalog symbol (d1, d2, d3, l1, l2, l3, l4, m1, m2 collide with cell addresses)
SYM_ALIAS = {
    'd1': 'd_1',
    'l1': 'l_1',
    'd2': 'd_2',
    'd3': 'd_3',
    'l2': 'l_2',
    'l3': 'l_3',
    'l4': 'l_4',
    'm1': 'm_1',
    'm2': 'm_2',
}
TCOL = {col: chr(ord('A') + i) for i, col in enumerate(COLS)}

# ---------------- derived & assumed dimensions (Python syntax on Sheet aliases) ----------------
DERIVED = [
    ('l_tube', 'l_2 - 2 * t_plug', 'metallic guide tube length between the two 2.5 mm end plugs'),
    ('l_overall', 'l_2 + n_journals * l_4', 'overall tip-to-tip length including protruding shaft journal(s)'),
    ('stroke_min', '-l_1 / 2', 'minimum carriage Z coordinate relative to mid-stroke'),
    ('stroke_max', 'l_1 / 2', 'maximum carriage Z coordinate relative to mid-stroke'),
    ('turns_full_stroke', 'l_1 / pitch', 'number of lead screw revolutions for full stroke l1'),
]

ASSUME = [
    ('t_wall', '0.05 * d_1 + 0.6', 'guide tube wall thickness (DIN 2391 / DIN 2462, estimated proportionally)'),
    ('d_tube_id', 'd_1 - 2 * t_wall', 'guide tube inner bore diameter'),
    ('d_nut_od', 'd_tube_id - 0.6', 'gunmetal lead nut cylindrical outer diameter (0.3 mm radial clearance)'),
    ('l_nut', 'm_2 + 4', 'gunmetal lead nut internal cylindrical body axial length'),
    ('w_key', '2 * d_3 + 1', 'drive key tangential width across Y (accommodates d3 tapped holes)'),
    ('w_slot', 'w_key + 0.4', 'longitudinal guide tube slot width (0.2 mm sliding clearance per side)'),
    ('l_slot_straight', 'l_1 + m_2 + 2', 'straight length of longitudinal tube slot between semicircular end centers'),
    ('x_key_top', 'sqrt((d_1 / 2)**2 - (w_key / 2)**2)', 'radial X position of flat drive key outer face (flush inside d1 OD)'),
    ('h_d3', '0.65 * (x_key_top - d_spindle / 2)', 'radial blind tapped hole depth for d3 mounting holes'),
    ('l_plug_insert', '0.35 * d_1 + 4', 'internal insertion depth of plastic end plugs into guide tube bore'),
    ('ch_plug', '0.5', 'outer edge chamfer on exposed plastic end plug flange'),
    ('l_spindle', 'l_2 - 2 * t_plug - 2 * l_plug_insert', 'internal trapezoidal threaded spindle section length'),
    ('ch_journal', '0.06 * d_2', 'lead-in chamfer at tip of protruding shaft journal d2'),
    ('t_key_shaft', '0.55 * h_key', 'DIN 6885-1 keyway seat depth into shaft journal d2'),
    ('z_key_center', 'l_2 / 2 + l_4 / 2', 'axial Z center of DIN 6885-1 parallel key along protruding journal l4'),
    ('d_plug_bore', 'd_2 + 0.4', 'end plug central bore diameter for shaft journal d2 (0.2 mm radial clearance)'),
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
        raise ValueError('Unknown GN 291 size d1=%r (valid: %s)' % (size, SIZES))
    return matches[0]


def values(size, stroke=None, typ='R1'):
    r = row_of(size)
    if stroke is None:
        stroke = DEFAULT_STROKE if int(size) == DEFAULT_SIZE else STANDARD_STROKES[int(size)][0]
    stroke = float(stroke)
    v = {
        'd_1': r['d1'],
        'l_1': stroke,
        'l1_max': r['l1_max'],
        'd_spindle': r['d_spindle'],
        'pitch': r['pitch'],
        'd_2': r['d2'],
        'd_3': r['d3'],
        'l2_offset': r['l2_offset'],
        'l_2': stroke + r['l2_offset'],
        'l_3': r['l3'],
        'l_4': r['l4'],
        'm_1': r['m1'],
        'm_2': r['m2'],
        'b_key': r['b_key'],
        'h_key': r['h_key'],
        'l_key': r['l_key'],
        't_plug': END_PLUG_FLANGE_MM,
        'thread_hand': -1.0 if typ in ('L1', 'L2') else 1.0,
        'n_journals': 2.0 if typ in ('R2', 'L2') else 1.0,
    }
    for n, e, _ in DERIVED + ASSUME:
        v[n] = eval(e, dict(EXPR_FUNCS), dict(v))
    return v


ALL_NUMERIC_ALIASES = set(values(DEFAULT_SIZE, DEFAULT_STROKE, 'R1').keys())


def fc_expr(e):
    """Convert Python expression on Sheet aliases into a FreeCAD expression on Sheet."""
    e = e.replace('**2', '^2')
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in ALL_NUMERIC_ALIASES else m.group(1),
        e,
    )


def ev(e, v):
    return eval(e, dict(EXPR_FUNCS), dict(v))


# ---------------- invariant checks (works in plain Python without FreeCAD) ----------------
def check_invariants(verbose=False):
    # 0. Verify no spreadsheet alias collides with FreeCAD cell addresses (e.g. d1, l2, m1)
    cell_addr_re = re.compile(r'^[A-Za-z]{1,3}[0-9]+$')
    all_aliases = (
        {'Size', 'Stroke', 'Type', 'Material', 'spindle_spec', 'd3_spec', 'key_spec'}
        | ALL_NUMERIC_ALIASES
    )
    for al in sorted(all_aliases):
        assert not cell_addr_re.match(al), 'Alias collides with cell address: %s' % al

    # 1. Cross-check catalog table against family.json if present
    fam_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fam_path):
        with open(fam_path, 'r') as f:
            fam = json.load(f)
        fam_rows = fam['table']['rows']
        assert len(fam_rows) == len(TABLE), (len(fam_rows), len(TABLE))
        for fr, tr in zip(fam_rows, TABLE):
            d1_int = int(fr['d1'])
            assert float(fr['d1']) == tr['d1'], (fr['d1'], tr['d1'])
            assert fr['l1_standard_strokes'] == STANDARD_STROKES[d1_int], (d1_int, fr['l1_standard_strokes'])
            assert float(fr['l1_max_stroke']) == tr['l1_max']
            assert fr['threaded_spindle'] == tr['spindle_spec']
            assert float(fr['pitch_mm']) == tr['pitch']
            assert float(fr['d2']) == tr['d2']
            assert fr['d3'] == tr['d3_spec']
            assert float(fr['l2_offset']) == tr['l2_offset']
            assert float(fr['l3']) == tr['l3']
            assert float(fr['l4']) == tr['l4']
            assert float(fr['m1']) == tr['m1']
            assert float(fr['m2']) == tr['m2']
            assert fr['parallel_key'] == tr['key_spec']

    # 2. Verify algebraic relations, clearances, and kinematics for every (size, stroke, type)
    total_combos = 0
    for s in SIZES:
        r = row_of(s)
        # l2_offset == 2 * l3 identically
        assert abs(r['l2_offset'] - 2.0 * r['l3']) < 1e-9, (s, r['l2_offset'], r['l3'])
        # Test all standard strokes plus max stroke
        test_strokes = list(STANDARD_STROKES[s]) + [int(r['l1_max'])]
        for l1 in test_strokes:
            for typ in TYPES:
                v = values(s, l1, typ)
                total_combos += 1
                # Length chain
                assert abs(v['l_2'] - (v['l_1'] + 2.0 * v['l_3'])) < 1e-9, (s, l1)
                assert abs(v['l_tube'] - (v['l_2'] - 5.0)) < 1e-9, (s, l1)
                expected_overall = v['l_2'] + (2.0 if typ in ('R2', 'L2') else 1.0) * v['l_4']
                assert abs(v['l_overall'] - expected_overall) < 1e-9, (s, l1, typ)
                # Radial nesting & clearances
                assert 0 < v['d_2'] < v['d_plug_bore'] < v['d_spindle'] < v['d_nut_od'] < v['d_tube_id'] < v['d_1'], (s, v)
                assert v['t_wall'] >= 1.5, (s, v['t_wall'])
                assert (v['d_nut_od'] - v['d_spindle']) / 2.0 >= 2.0, (s, v['d_nut_od'], v['d_spindle'])
                # Drive key & slot geometry
                assert 0 < v['d_3'] + 3.0 < v['w_key'] < v['w_slot'] < v['d_nut_od'], (s, v['w_key'], v['w_slot'])
                assert v['x_key_top'] > v['d_spindle'] / 2.0 + 3.0, (s, v['x_key_top'], v['d_spindle'])
                assert 0 < v['h_d3'] < (v['x_key_top'] - v['d_spindle'] / 2.0 - 0.5), (s, v['h_d3'])
                # Two d3 holes fit inside m2 with >= 2 mm end margin
                assert (v['m_2'] - v['m_1']) / 2.0 >= v['d_3'] / 2.0 + 2.0, (s, v['m_1'], v['m_2'], v['d_3'])
                # Longitudinal slot stays well clear of end plugs and internal spigots at full stroke
                z_slot_tip = v['l_slot_straight'] / 2.0 + v['w_slot'] / 2.0
                z_spindle_end = v['l_spindle'] / 2.0
                assert z_slot_tip < z_spindle_end - 5.0, (s, l1, z_slot_tip, z_spindle_end)
                # Nut body stays on threaded spindle across full stroke [-l1/2, +l1/2]
                z_nut_extreme = v['l_1'] / 2.0 + v['l_nut'] / 2.0
                assert z_nut_extreme < z_spindle_end - 5.0, (s, l1, z_nut_extreme, z_spindle_end)
                # Parallel key fits cleanly along protruding shaft journal l4
                assert 0 < v['b_key'] < v['l_key'] < v['l_4'] - 2.0 * v['ch_journal'], (s, v['l_key'], v['l_4'], v['ch_journal'])
                assert v['d_2'] / 2.0 - v['t_key_shaft'] >= 1.5, (s, v['d_2'], v['t_key_shaft'])
                # End plug flange & chamfer
                assert 0 < v['ch_plug'] < v['t_plug'] / 2.0, s
                assert v['l_plug_insert'] > 8.0, s
                # Stroke limits & turns
                assert abs((v['stroke_max'] - v['stroke_min']) - v['l_1']) < 1e-9, (s, l1)
                assert v['turns_full_stroke'] > 10.0, (s, l1, v['turns_full_stroke'])

    if verbose:
        n_std = sum(len(v) for v in STANDARD_STROKES.values())
        print(
            'GN 291 invariant checks PASSED for %d sizes, %d standard (d1,l1) combos (+ max strokes), '
            '%d checked states' % (len(SIZES), n_std, total_combos)
        )
        for s in SIZES:
            l1_0 = STANDARD_STROKES[s][0]
            v = values(s, l1_0, 'R1')
            r = row_of(s)
            print(
                '  d1=%g (l1=%g): %s (pitch=%g), d2=%g, d3=%s, l2=%g (l3=%g, l_tube=%g), l4=%g, '
                'm1=%g, m2=%g, key=%s, t_wall=%.2f, w_slot=%.1f, x_key_top=%.2f, h_d3=%.2f'
                % (
                    v['d_1'], v['l_1'], r['spindle_spec'], v['pitch'], v['d_2'], r['d3_spec'],
                    v['l_2'], v['l_3'], v['l_tube'], v['l_4'], v['m_1'], v['m_2'], r['key_spec'],
                    v['t_wall'], v['w_slot'], v['x_key_top'], v['h_d3'],
                )
            )


# ---------------- spreadsheet ----------------
def make_sheet(doc, default_typ):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'

    sh.set('A1', 'SELECTORS (change Size/Stroke/Type/Material, then Recompute; Assembly re-solves on recompute)')
    sh.set('A2', 'Size (guide tube outer diameter d1: 18, 30, 40, 50, or 60 mm)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')

    sh.set('A3', 'Stroke (carriage travel l1 in mm; standard per d1 or custom up to l1_max)')
    sh.set('B3', str(DEFAULT_STROKE))
    sh.setAlias('B3', 'Stroke')

    sh.set('A4', 'Type (R1/L1 = 1 shaft journal; R2/L2 = 2 shaft journals; R=RH thread, L=LH thread)')
    sh.set('B4', default_typ)
    sh.setAlias('B4', 'Type')

    sh.set('A5', 'Material (SCR = Chrome-plated steel DIN 2391, NI = Stainless steel AISI 304 DIN 2462; non-geometric)')
    sh.set('B5', 'SCR')
    sh.setAlias('B5', 'Material')

    # Current dimensions block (record lookup cells; fill formulas after dynamic T0 is known)
    r = 7
    sh.set('A%d' % r, 'CURRENT DIMENSIONS (catalog symbol -> cell alias; all lengths in mm)')
    r += 1

    lookup_specs = [
        ('d1 (guide tube outer diameter)', 'd_1', 'd1'),
        ('l1_max (maximum available stroke length on request)', 'l1_max', 'l1_max'),
        ('d_spindle (trapezoidal lead screw nominal diameter)', 'd_spindle', 'd_spindle'),
        ('pitch (lead screw travel per revolution, mm/rev)', 'pitch', 'pitch'),
        ('d2 (shaft journal outer diameter)', 'd_2', 'd2'),
        ('d3 (carriage mounting tapped hole nominal diameter)', 'd_3', 'd3'),
        ('l2_offset (constant 2*l3 added to l1 to obtain l2)', 'l2_offset', 'l2_offset'),
        ('l3 (end plug outer face to nearest stroke limit)', 'l_3', 'l3'),
        ('l4 (shaft journal protruding length beyond end plug)', 'l_4', 'l4'),
        ('m1 (center-to-center spacing of the two d3 holes)', 'm_1', 'm1'),
        ('m2 (axial length of drive key riding in slot)', 'm_2', 'm2'),
        ('b_key (DIN 6885-1 parallel key width)', 'b_key', 'b_key'),
        ('h_key (DIN 6885-1 parallel key height)', 'h_key', 'h_key'),
        ('l_key (DIN 6885-1 parallel key length)', 'l_key', 'l_key'),
        ('Threaded spindle designation', 'spindle_spec', 'spindle_spec'),
        ('d3 thread designation', 'd3_spec', 'd3_spec'),
        ('Parallel key DIN 6885-1 designation', 'key_spec', 'key_spec'),
    ]
    lookup_cells = []
    for lab, al, col in lookup_specs:
        sh.set('A%d' % r, lab)
        lookup_cells.append((r, al, col))
        r += 1

    # Direct / formula current dimensions
    direct_dims = [
        ('l1 (active carriage stroke length, from Stroke selector)', 'l_1', '=Stroke'),
        ('l2 (total length between outer faces of end plugs = l1 + l2_offset)', 'l_2', '=l_1 + l2_offset'),
        ('t_plug (exposed axial flange thickness of each plastic end plug, fixed)', 't_plug', '%g' % END_PLUG_FLANGE_MM),
        ('thread_hand (+1 for RH R1/R2, -1 for LH L1/L2)', 'thread_hand', '=Type == <<L1>> ? -1 : (Type == <<L2>> ? -1 : 1)'),
        ('n_journals (number of protruding shaft journals: 1 for R1/L1, 2 for R2/L2)', 'n_journals', '=Type == <<R2>> ? 2 : (Type == <<L2>> ? 2 : 1)'),
    ]
    for lab, al, expr in direct_dims:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, expr)
        sh.setAlias('B%d' % r, al)
        r += 1

    # Interface block
    r += 1
    sh.set('A%d' % r, 'INTERFACE (design-around values; origin Z=0 is mid-stroke midpoint of guide tube)')
    r += 1
    iface = [
        ('guide tube clamping outer diameter d1', 'iface_od', 'd_1'),
        ('carriage linear stroke l1 (along Z, +/-l1/2)', 'iface_stroke', 'l_1'),
        ('tube + end-plugs length l2', 'iface_total_length', 'l_2'),
        ('overall tip-to-tip length including shaft journal(s)', 'iface_overall_length', 'l_overall'),
        ('drive shaft journal diameter d2', 'iface_journal_d', 'd_2'),
        ('drive shaft journal projection l4', 'iface_journal_l', 'l_4'),
        ('carriage mounting hole nominal thread d3', 'iface_mount_thread', 'd_3'),
        ('carriage mounting hole spacing m1', 'iface_mount_spacing', 'm_1'),
        ('drive key axial length m2', 'iface_key_length', 'm_2'),
        ('lead screw pitch (mm/rev)', 'iface_pitch', 'pitch'),
    ]
    for lab, al, src in iface:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + src)
        sh.setAlias('B%d' % r, al)
        r += 1

    # Derived block
    r += 1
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

    # Dynamically place catalog table below all derived/assumed rows (never overlapping!)
    T0 = r + 3
    assert r <= T0 - 3, (r, T0)

    def sel(col):
        return '(' + ' : '.join(
            'Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])
        ) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    for row_idx, al, col in lookup_cells:
        sh.set('B%d' % row_idx, '=' + sel(TCOL[col]))
        sh.setAlias('B%d' % row_idx, al)

    # Catalog table header & data
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 291 (mm) - valid for Types R1/R2/L1/L2 and Materials SCR/NI')
    hdrs = [
        'd1', 'l1_max', 'spindle', 'd_spindle', 'pitch', 'd2',
        'd3_spec', 'd3', 'l2_offset', 'l3', 'l4', 'm1', 'm2',
        'key_spec', 'b_key', 'h_key', 'l_key',
    ]
    for col_key, h in zip(COLS, hdrs):
        sh.set('%s%d' % (TCOL[col_key], T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key in COLS:
            val = row[key]
            sh.set('%s%d' % (TCOL[key], T0 + i), val if isinstance(val, str) else ('%g' % val))

    # Materials & metadata (data only)
    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'MATERIALS & METADATA (data only, drive no geometry)')
    r += 1
    mats = [
        ('Guide tube (SCR)', 'Steel, chrome plated finish, Tube DIN 2391'),
        ('Guide tube (NI)', 'Stainless steel AISI 304, Tube DIN 2462'),
        ('End plugs (2x)', 'Plastic, black (2.5 mm exposed axial flange each)'),
        ('Trapezoidal lead screw (SCR)', 'Steel, rolled trapezoidal thread'),
        ('Trapezoidal lead screw (NI)', 'Stainless steel AISI 303'),
        ('Parallel key DIN 6885-1', 'Steel / Stainless steel (1x for R1/L1, 2x for R2/L2)'),
        ('Lead nut / Drive key', 'Gunmetal (single carriage with 2x d3 radial mounting holes)'),
        ('Ball bearing(s)', 'Steel (internal, named-only in catalog; supported inside end-plug seats)'),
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


def stadium_sketch(body, name, role, w_expr, ls_expr, y_center_expr, v, zoff=None):
    """Rounded-end slot (stadium) centered at (0, y_center), width w along sketch X,
    straight side length ls along sketch Y, semicircular ends of radius w/2.
    Sketcher hygiene: both endpoints of each ArcOfCircle are constrained via the 4 corners (4 DOF),
    plus ONLY Radius (1 DOF) per arc — never constraining center (cx, cy) — giving exact 0 DOF."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))

    w_val = ev(w_expr, v)
    ls_val = ev(ls_expr, v)
    yc_val = ev(y_center_expr, v)
    r_val = w_val / 2.0
    y_bot = yc_val - ls_val / 2.0
    y_top = yc_val + ls_val / 2.0

    # Left vertical edge (bottom -> top)
    g0 = sk.addGeometry(Part.LineSegment(V(-r_val, y_bot, 0), V(-r_val, y_top, 0)))
    # Top semicircle (CCW 0 -> pi: start=1 at +r, end=2 at -r)
    g1 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, y_top, 0), V(0, 0, 1), r_val), 0.0, math.pi))
    # Right vertical edge (top -> bottom)
    g2 = sk.addGeometry(Part.LineSegment(V(r_val, y_top, 0), V(r_val, y_bot, 0)))
    # Bottom semicircle (CCW pi -> 2*pi: start=1 at -r, end=2 at +r)
    g3 = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, y_bot, 0), V(0, 0, 1), r_val), math.pi, 2.0 * math.pi))

    # 4 corner coincidences (8 DOF)
    sk.addConstraint(Sketcher.Constraint('Coincident', g0, 2, g1, 2))
    sk.addConstraint(Sketcher.Constraint('Coincident', g1, 1, g2, 1))
    sk.addConstraint(Sketcher.Constraint('Coincident', g2, 2, g3, 2))
    sk.addConstraint(Sketcher.Constraint('Coincident', g3, 1, g0, 1))

    # 4 corner positions (8 DOF)
    x_neg = '-(%s) / 2' % w_expr
    x_pos = '(%s) / 2' % w_expr
    y_top_e = '(%s) + (%s) / 2' % (y_center_expr, ls_expr) if y_center_expr != '0' else '(%s) / 2' % ls_expr
    y_bot_e = '(%s) - (%s) / 2' % (y_center_expr, ls_expr) if y_center_expr != '0' else '-(%s) / 2' % ls_expr
    cons_point(sk, g0, 1, x_neg, y_bot_e, v)
    cons_point(sk, g0, 2, x_neg, y_top_e, v)
    cons_point(sk, g2, 1, x_pos, y_top_e, v)
    cons_point(sk, g2, 2, x_pos, y_bot_e, v)

    # 1 DOF per 180-deg semicircle: constrain center Y = y_top / y_bot (non-singular Jacobian,
    # unlike Radius=w/2 which is tangent-singular when chord == 2*R).
    c_y1 = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g1, 3, y_top))
    sk.setExpression('Constraints[%d]' % c_y1, fc_expr(y_top_e))
    c_y3 = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g3, 3, y_bot))
    sk.setExpression('Constraints[%d]' % c_y3, fc_expr(y_bot_e))
    return sk


def circles_sketch(body, name, role, centers_and_radii, v, zoff=None):
    """Sketch with one or more circles, each fully constrained (center + radius = 3 DOF)."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    for xe, ye, re_expr in centers_and_radii:
        cx, cy, rv = ev(xe, v), ev(ye, v), ev(re_expr, v)
        g = sk.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), rv))
        cons_point(sk, g, 3, xe, ye, v)
        ci = sk.addConstraint(Sketcher.Constraint('Radius', g, rv))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(re_expr))
    return sk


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


def pocket(body, name, sk, length_expr, v):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    sk.Visibility = False
    return f


# ---------------- rigid component bodies ----------------
def build_guide_tube(body, v):
    """Stationary cylindrical guide tube (OD d1, ID d_tube_id, metallic length l2 - 5.0 mm)
    with a longitudinal rounded-end slot on the +X side to guide the drive key over stroke l1."""
    verts = [
        ('d_tube_id / 2', '-l_tube / 2'),
        ('d_1 / 2', '-l_tube / 2'),
        ('d_1 / 2', 'l_tube / 2'),
        ('d_tube_id / 2', 'l_tube / 2'),
    ]
    sk_tube = poly_sketch(body, 'SkGuideTube', 'XZ_Plane', verts, v)
    revolve(body, 'GuideTubeShell', sk_tube, 'V_Axis')

    # Longitudinal rounded-end slot on +X wall only (YZ_Plane offset to +X = d_1/2 + 2, pocket -X)
    sk_slot = stadium_sketch(
        body, 'SkGuideSlot', 'YZ_Plane', 'w_slot', 'l_slot_straight', '0', v, zoff='d_1 / 2 + 2'
    )
    pocket(body, 'LongitudinalSlot', sk_slot, 't_wall + 4', v)


def build_end_plug_right(body, v):
    """Right (+Z) plastic end plug: 2.5 mm exposed flange flush with d1, internal spigot & bearing seat,
    bored for protruding shaft journal d2."""
    verts = [
        ('d_plug_bore / 2', 'l_2 / 2 - t_plug - l_plug_insert'),
        ('d_tube_id / 2', 'l_2 / 2 - t_plug - l_plug_insert'),
        ('d_tube_id / 2', 'l_2 / 2 - t_plug'),
        ('d_1 / 2', 'l_2 / 2 - t_plug'),
        ('d_1 / 2', 'l_2 / 2 - ch_plug'),
        ('d_1 / 2 - ch_plug', 'l_2 / 2'),
        ('d_plug_bore / 2', 'l_2 / 2'),
    ]
    sk = poly_sketch(body, 'SkEndPlugRight', 'XZ_Plane', verts, v)
    revolve(body, 'EndPlugRight', sk, 'V_Axis')


def build_end_plug_left(body, v, two_ended):
    """Left (-Z) plastic end plug: 2.5 mm exposed flange flush with d1, internal spigot & bearing seat.
    Closed outer face for Types R1/L1; bored for shaft journal d2 for Types R2/L2."""
    if two_ended:
        verts = [
            ('d_plug_bore / 2', '-l_2 / 2'),
            ('d_1 / 2 - ch_plug', '-l_2 / 2'),
            ('d_1 / 2', '-l_2 / 2 + ch_plug'),
            ('d_1 / 2', '-l_2 / 2 + t_plug'),
            ('d_tube_id / 2', '-l_2 / 2 + t_plug'),
            ('d_tube_id / 2', '-l_2 / 2 + t_plug + l_plug_insert'),
            ('d_plug_bore / 2', '-l_2 / 2 + t_plug + l_plug_insert'),
        ]
    else:
        verts = [
            ('0', '-l_2 / 2'),
            ('d_1 / 2 - ch_plug', '-l_2 / 2'),
            ('d_1 / 2', '-l_2 / 2 + ch_plug'),
            ('d_1 / 2', '-l_2 / 2 + t_plug'),
            ('d_tube_id / 2', '-l_2 / 2 + t_plug'),
            ('d_tube_id / 2', '-l_2 / 2 + t_plug + l_plug_insert'),
            ('d_plug_bore / 2', '-l_2 / 2 + t_plug + l_plug_insert'),
            ('d_plug_bore / 2', '-l_2 / 2 + t_plug + 1'),
            ('0', '-l_2 / 2 + t_plug + 1'),
        ]
    sk = poly_sketch(body, 'SkEndPlugLeft', 'XZ_Plane', verts, v)
    revolve(body, 'EndPlugLeft', sk, 'V_Axis')


def build_lead_screw(body, v, two_ended):
    """Trapezoidal lead screw (spindle diameter d_spindle) with shaft journal(s) d2 x l4
    and DIN 6885-1 keyway(s)."""
    if two_ended:
        verts = [
            ('0', '-l_2 / 2 - l_4'),
            ('d_2 / 2 - ch_journal', '-l_2 / 2 - l_4'),
            ('d_2 / 2', '-l_2 / 2 - l_4 + ch_journal'),
            ('d_2 / 2', '-l_spindle / 2'),
            ('d_spindle / 2', '-l_spindle / 2'),
            ('d_spindle / 2', 'l_spindle / 2'),
            ('d_2 / 2', 'l_spindle / 2'),
            ('d_2 / 2', 'l_2 / 2 + l_4 - ch_journal'),
            ('d_2 / 2 - ch_journal', 'l_2 / 2 + l_4'),
            ('0', 'l_2 / 2 + l_4'),
        ]
    else:
        verts = [
            ('0', '-l_2 / 2 + t_plug + 1.5'),
            ('d_2 / 2', '-l_2 / 2 + t_plug + 1.5'),
            ('d_2 / 2', '-l_spindle / 2'),
            ('d_spindle / 2', '-l_spindle / 2'),
            ('d_spindle / 2', 'l_spindle / 2'),
            ('d_2 / 2', 'l_spindle / 2'),
            ('d_2 / 2', 'l_2 / 2 + l_4 - ch_journal'),
            ('d_2 / 2 - ch_journal', 'l_2 / 2 + l_4'),
            ('0', 'l_2 / 2 + l_4'),
        ]
    sk = poly_sketch(body, 'SkLeadScrew', 'XZ_Plane', verts, v)
    revolve(body, 'LeadScrewShaft', sk, 'V_Axis')

    # Right (+Z) DIN 6885-1 keyway
    sk_kr = stadium_sketch(
        body, 'SkKeywayRight', 'YZ_Plane', 'b_key', 'l_key - b_key', 'z_key_center', v, zoff='d_2 / 2 + 1'
    )
    pocket(body, 'KeywayRight', sk_kr, '1 + t_key_shaft', v)

    # Left (-Z) DIN 6885-1 keyway (Types R2/L2 only)
    if two_ended:
        sk_kl = stadium_sketch(
            body, 'SkKeywayLeft', 'YZ_Plane', 'b_key', 'l_key - b_key', '-z_key_center', v, zoff='d_2 / 2 + 1'
        )
        pocket(body, 'KeywayLeft', sk_kl, '1 + t_key_shaft', v)


def build_parallel_key(body, v, side):
    """DIN 6885-1 Form A parallel key seated in shaft journal keyway (side: 'right' or 'left')."""
    yc_expr = 'z_key_center' if side == 'right' else '-z_key_center'
    sk = stadium_sketch(
        body, 'SkParallelKey_' + side, 'YZ_Plane', 'b_key', 'l_key - b_key', yc_expr, v, zoff='d_2 / 2 - t_key_shaft'
    )
    pad(body, 'ParallelKey_' + side, sk, 'h_key', v)


def build_carriage(body, v):
    """Gunmetal Lead nut / Drive key carriage: internal cylindrical threaded nut + integral
    rectangular drive key of length m2 protruding radially in +X into the guide tube slot,
    with two radial d3 blind tapped mounting holes spaced m1 apart."""
    # 1. Internal cylindrical gunmetal nut riding on spindle
    nut_verts = [
        ('d_spindle / 2', '-l_nut / 2'),
        ('d_nut_od / 2', '-l_nut / 2'),
        ('d_nut_od / 2', 'l_nut / 2'),
        ('d_spindle / 2', 'l_nut / 2'),
    ]
    sk_nut = poly_sketch(body, 'SkLeadNut', 'XZ_Plane', nut_verts, v)
    revolve(body, 'LeadNutBody', sk_nut, 'V_Axis')

    # 2. Integral rectangular drive key protruding along +X into guide tube slot
    key_verts = [
        ('-w_key / 2', '-m_2 / 2'),
        ('w_key / 2', '-m_2 / 2'),
        ('w_key / 2', 'm_2 / 2'),
        ('-w_key / 2', 'm_2 / 2'),
    ]
    sk_key = poly_sketch(body, 'SkDriveKey', 'YZ_Plane', key_verts, v, zoff='d_spindle / 2 + 0.5')
    pad(body, 'DriveKey', sk_key, 'x_key_top - (d_spindle / 2 + 0.5)', v)

    # 3. Two radial blind tapped mounting holes d3 spaced m1 apart on outer +X face
    sk_holes = circles_sketch(
        body,
        'SkMountingHoles_d3',
        'YZ_Plane',
        [('0', '-m_1 / 2', 'd_3 / 2'), ('0', 'm_1 / 2', 'd_3 / 2')],
        v,
        zoff='x_key_top',
    )
    pocket(body, 'MountingHoles_d3', sk_holes, 'h_d3', v)


# ---------------- assembly document builder ----------------
JOINT_REVOLUTE = 'Revolute_LeadScrew'
JOINT_SLIDER = 'Slider_Carriage_Stroke'


def build_doc(topo_name, default_typ):
    two_ended = (topo_name == '2end')
    doc_name = 'model_' + topo_name
    doc = App.newDocument(doc_name)
    v = values(DEFAULT_SIZE, DEFAULT_STROKE, default_typ)
    make_sheet(doc, default_typ)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    body_specs = [
        ('GuideTube', lambda b, vv: build_guide_tube(b, vv)),
        ('EndPlug_Right', lambda b, vv: build_end_plug_right(b, vv)),
        ('EndPlug_Left', lambda b, vv: build_end_plug_left(b, vv, two_ended)),
        ('LeadScrew', lambda b, vv: build_lead_screw(b, vv, two_ended)),
        ('ParallelKey_Right', lambda b, vv: build_parallel_key(b, vv, 'right')),
        ('Carriage', lambda b, vv: build_carriage(b, vv)),
    ]
    if two_ended:
        body_specs.append(('ParallelKey_Left', lambda b, vv: build_parallel_key(b, vv, 'left')))

    bodies = {}
    for bn, fn in body_specs:
        b = asm.newObject('PartDesign::Body', bn)
        b.Label = bn
        fn(b, v)
        bodies[bn] = b
        doc.recompute()

    import JointObject

    # Ground the stationary GuideTube
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['GuideTube'])
    gj.Label = 'Grounded_GuideTube'

    def add_joint(label, jtype, b1, b2, offset=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        j.Proxy.setJointConnectors(j, [[b1, ['', '']], [b2, ['', '']]])
        return j

    # Fixed end plugs on GuideTube
    add_joint('Fixed_EndPlug_Right', 'Fixed', bodies['GuideTube'], bodies['EndPlug_Right'])
    add_joint('Fixed_EndPlug_Left', 'Fixed', bodies['GuideTube'], bodies['EndPlug_Left'])

    # Revolute joint: LeadScrew rotates continuously about central Z axis of GuideTube
    add_joint(JOINT_REVOLUTE, 'Revolute', bodies['GuideTube'], bodies['LeadScrew'])

    # Parallel key(s) rigidly fixed to LeadScrew
    add_joint('Fixed_ParallelKey_Right', 'Fixed', bodies['LeadScrew'], bodies['ParallelKey_Right'])
    if two_ended:
        add_joint('Fixed_ParallelKey_Left', 'Fixed', bodies['LeadScrew'], bodies['ParallelKey_Left'])

    # Slider (prismatic) joint: Carriage translates along GuideTube Z axis with exact stroke limits [-l1/2, +l1/2]
    sl = add_joint(JOINT_SLIDER, 'Slider', bodies['GuideTube'], bodies['Carriage'])
    sl.EnableLengthMin = True
    sl.EnableLengthMax = True
    sl.LengthMin = v['stroke_min']
    sl.LengthMax = v['stroke_max']
    sl.setExpression('.LengthMin', 'Sheet.stroke_min')
    sl.setExpression('.LengthMax', 'Sheet.stroke_max')

    doc.recompute()
    asm.solve()
    doc.recompute()

    path = os.path.join(HERE, doc_name + '.FCStd')
    doc.saveAs(path)
    return doc


# ---------------- export variants, component STLs, and dimension_map.json ----------------
def _sheet_vals(sh):
    out = {}
    for k in sorted(ALL_NUMERIC_ALIASES):
        x = sh.get(k)
        out[k] = float(x.Value if hasattr(x, 'Value') else x)
    return out


def _bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def _set_state(doc, dz, two_ended):
    """Position Carriage at stroke offset dz in [-l1/2, +l1/2] and rotate LeadScrew helically."""
    sh = doc.getObject('Sheet')
    v = _sheet_vals(sh)
    asm = doc.getObject('Assembly')
    carriage = doc.getObject('Carriage')
    screw = doc.getObject('LeadScrew')
    key_r = doc.getObject('ParallelKey_Right')

    theta_deg = v['thread_hand'] * (dz / v['pitch']) * 360.0
    carriage.Placement = App.Placement(V(0, 0, dz), App.Rotation())
    screw_pl = App.Placement(V(0, 0, 0), App.Rotation(V(0, 0, 1), theta_deg))
    screw.Placement = screw_pl
    key_r.Placement = screw_pl
    if two_ended:
        doc.getObject('ParallelKey_Left').Placement = screw_pl

    rc = asm.solve()
    doc.recompute()
    got_z = carriage.Placement.Base.z
    assert abs(got_z - dz) < 1e-3, (dz, got_z)
    return rc


def _set_selectors(doc, size, stroke, typ, material, two_ended):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B3', str(stroke))
    sh.set('B4', typ)
    sh.set('B5', material)
    doc.recompute()
    _set_state(doc, 0.0, two_ended)
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (doc.Name, size, stroke, typ, material, bad)


def _dims_for(v, two_ended):
    d1, d2, d3 = v['d_1'], v['d_2'], v['d_3']
    l1, l2, l3, l4 = v['l_1'], v['l_2'], v['l_3'], v['l_4']
    m1, m2 = v['m_1'], v['m_2']
    t_plug = v['t_plug']
    x_kt = v['x_key_top']

    L = []

    def add(sym, view, p1, p2, val, kind='length', state='mid_stroke'):
        L.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': state,
            'p1': p1,
            'p2': p2,
            'table_value': val,
        })

    add('d1', 'elevation', [-d1 / 2.0, 0.0, -l2 / 2.0 + t_plug + 5.0], [d1 / 2.0, 0.0, -l2 / 2.0 + t_plug + 5.0], d1, 'diameter')
    add('d2', 'elevation', [-d2 / 2.0, 0.0, l2 / 2.0 + l4 / 2.0], [d2 / 2.0, 0.0, l2 / 2.0 + l4 / 2.0], d2, 'diameter')
    add('d3', 'cross_section', [x_kt, -d3 / 2.0, m1 / 2.0], [x_kt, d3 / 2.0, m1 / 2.0], d3, 'diameter')
    add('l1', 'elevation', [x_kt, 0.0, -l1 / 2.0], [x_kt, 0.0, l1 / 2.0], l1, 'length')
    add('l2', 'elevation', [0.0, 0.0, -l2 / 2.0], [0.0, 0.0, l2 / 2.0], l2, 'length')
    add('l3', 'elevation', [x_kt, 0.0, l1 / 2.0], [x_kt, 0.0, l2 / 2.0], l3, 'length')
    add('l4', 'elevation', [d2 / 2.0, 0.0, l2 / 2.0], [d2 / 2.0, 0.0, l2 / 2.0 + l4], l4, 'length')
    if two_ended:
        add('l4_left', 'elevation', [d2 / 2.0, 0.0, -l2 / 2.0 - l4], [d2 / 2.0, 0.0, -l2 / 2.0], l4, 'length')
    add('m1', 'elevation', [x_kt, 0.0, -m1 / 2.0], [x_kt, 0.0, m1 / 2.0], m1, 'length')
    add('m2', 'elevation', [x_kt, 0.0, -m2 / 2.0], [x_kt, 0.0, m2 / 2.0], m2, 'length')
    add('end_plug_flange_right', 'elevation', [d1 / 2.0, 0.0, l2 / 2.0 - t_plug], [d1 / 2.0, 0.0, l2 / 2.0], t_plug, 'length')
    add('end_plug_flange_left', 'elevation', [d1 / 2.0, 0.0, -l2 / 2.0], [d1 / 2.0, 0.0, -l2 / 2.0 + t_plug], t_plug, 'length')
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

    for topo_name, default_typ, _topo_types in TOPOLOGIES:
        two_ended = (topo_name == '2end')
        dn = 'model_' + topo_name
        doc = App.openDocument(os.path.join(HERE, dn + '.FCStd'))
        sh = doc.getObject('Sheet')

        for size in SIZES:
            for stroke in STANDARD_STROKES[size]:
                mat = 'SCR'
                _set_selectors(doc, size, stroke, default_typ, mat, two_ended)
                v = _sheet_vals(sh)
                desig = 'GN 291-%d-%d-%s-%s' % (size, stroke, default_typ, mat)
                stem = desig.replace(' ', '').replace('/', '_')
                sel = {'Size': size, 'Stroke': stroke, 'Type': default_typ, 'Material': mat}

                # Nominal mid-stroke state (Z = 0)
                Import.export(_bodies_of(doc), os.path.join(var_dir, stem + '.step'))
                index[stem + '.step'] = {
                    'designation': desig,
                    'document': dn + '.FCStd',
                    'selectors': sel,
                    'state': 'mid_stroke (0 mm)',
                }
                dmap['sizes'][stem] = _dims_for(v, two_ended)

                # Component STLs & extreme stroke states for default size/stroke
                if size == DEFAULT_SIZE and stroke == DEFAULT_STROKE:
                    sub_dir = comp_dir if topo_name == '1end' else os.path.join(HERE, 'review', 'stl', '2end')
                    os.makedirs(sub_dir, exist_ok=True)
                    for b in _bodies_of(doc):
                        Mesh.export([b], os.path.join(sub_dir, b.Label + '.stl'))

                    if topo_name == '1end':
                        for tag, dz in [('min_stroke', v['stroke_min']), ('max_stroke', v['stroke_max'])]:
                            _set_state(doc, dz, two_ended)
                            st_stem = stem + '__' + tag
                            Import.export(_bodies_of(doc), os.path.join(var_dir, st_stem + '.step'))
                            index[st_stem + '.step'] = {
                                'designation': desig,
                                'document': dn + '.FCStd',
                                'selectors': sel,
                                'state': {
                                    'joint': JOINT_SLIDER,
                                    'translation_mm': dz,
                                },
                                'note': 'carriage positioned at %s (%g mm from mid-stroke)' % (tag, dz),
                            }
                        _set_state(doc, 0.0, two_ended)

        _set_selectors(doc, DEFAULT_SIZE, DEFAULT_STROKE, default_typ, 'SCR', two_ended)
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'Lead screw rotation',
            'joint': JOINT_REVOLUTE,
            'kind': 'revolute',
            'axis': 'Z',
            'range_deg': 'continuous (full stroke l1 requires l1 / pitch revolutions)',
            'per_size_pitch_mm_per_rev': {str(int(r['d1'])): r['pitch'] for r in TABLE},
            'source': 'pdf_pages/page-1.png (Metric table Threaded spindle, Type table)',
        },
        {
            'name': 'Carriage (Lead nut / Drive key) linear translation',
            'joint': JOINT_SLIDER,
            'kind': 'prismatic',
            'axis': 'Z',
            'translation_min_mm': '-l1 / 2',
            'translation_max_mm': '+l1 / 2',
            'standard_strokes_mm': {str(k): v_list for k, v_list in STANDARD_STROKES.items()},
            'max_strokes_mm': {str(int(r['d1'])): r['l1_max'] for r in TABLE},
            'source': 'drawing.png (l1 Stroke, l3); pdf_pages/page-1.png (Metric table)',
        },
    ]

    index['_notes'] = (
        'File names = catalog designation with spaces removed (GN291-<d1>-<l1>-<Type>-<Material>). '
        'Covers all 19 standard (d1, l1) combinations across both shaft-end topologies: R1 (1-ended, model_1end.FCStd) '
        'and R2 (2-ended, model_2end.FCStd), plus min/max stroke states for default GN291-30-200-R1-SCR. '
        'Types L1/L2 match R1/R2 geometrically (differing only in left-hand thread sense); '
        'Material NI matches SCR geometrically (chrome-plated steel vs AISI 304 stainless steel).'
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
        for topo_name, default_typ, _ in TOPOLOGIES:
            doc = build_doc(topo_name, default_typ)
            bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', doc.Name, 'bad:', bad)
            assert not bad, (doc.Name, bad)
            App.closeDocument(doc.Name)

    if MODE in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build'):
    main()

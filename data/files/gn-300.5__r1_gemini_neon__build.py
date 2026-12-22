# GN 300.5 Adjustable Levers (Stainless Steel, Matte Shot-Blasted, Tapped or Plain Bore)
# Parametric FreeCAD 1.1 library entry generator.
#
# Plain Python (no FreeCAD required):
#   python3 build.py --check-invariants
#
# FreeCAD 1.1 headless:
#   freecadcmd build.py                (env GN_MODE=build|export|all, default all)
#   Regenerates model_AS.FCStd (external hex domed retaining screw) and
#   model_IS.FCStd (cylindrical head with internal 6-lobe Torx drive),
#   exports variants/*.step (engaged + lifted +h4), components/*.stl,
#   variants/index.json, and dimension_map.json.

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
    App = Part = Sketcher = None
    HAS_FREECAD = False

try:
    import Mesh
    import Import
except ImportError:
    Mesh = Import = None

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'family.json')):
    HERE = os.getcwd()

MODE = os.environ.get('GN_MODE', '').strip()
if not MODE:
    mode_file = os.path.join(HERE, 'work', 'mode.txt')
    MODE = open(mode_file).read().strip() if os.path.exists(mode_file) else 'all'

V = App.Vector if HAS_FREECAD else None


# ---------------- catalog tables (strictly from family.json / pdf_pages/page-2.png, mm) ----------------

# 5 lever body sizes (l1 in mm). l1=30 and l1=45 share hub dimensions and differ in l1 and h3.
BODY_SIZES = [
    # l1,   d3,   d4,   h1,   h2,   h3,   h4,  t_default
    (30,  10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    (45,  10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    (63,  13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    (78,  16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    (92,  19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
]
SIZES = [r[0] for r in BODY_SIZES]
BODY_BY_SIZE = {
    r[0]: {'l1': float(r[0]), 'd3': r[1], 'd4': r[2], 'h1': r[3], 'h2': r[4], 'h3': r[5], 'h4': r[6], 't_default': r[7]}
    for r in BODY_SIZES
}

# 22 distinct mounting interface codes (Metric threads, Metric H7 bores, Inch threads, Inch H7 bores).
# Format: (order_code, unit_system, interface_kind, catalog_label, nominal_bore_mm)
INTERFACES = [
    ('M3',     'metric', 'thread', 'M 3',       3.0),
    ('M4',     'metric', 'thread', 'M 4',       4.0),
    ('M5',     'metric', 'thread', 'M 5',       5.0),
    ('M6',     'metric', 'thread', 'M 6',       6.0),
    ('M8',     'metric', 'thread', 'M 8',       8.0),
    ('M10',    'metric', 'thread', 'M 10',     10.0),
    ('M12',    'metric', 'thread', 'M 12',     12.0),
    ('B5',     'metric', 'bore',   'B 5',       5.0),
    ('B6',     'metric', 'bore',   'B 6',       6.0),
    ('B8',     'metric', 'bore',   'B 8',       8.0),
    ('B10',    'metric', 'bore',   'B 10',     10.0),
    ('B12',    'metric', 'bore',   'B 12',     12.0),
    ('10x32',  'inch',   'thread', '10 x 32',   4.826),
    ('10x24',  'inch',   'thread', '10 x 24',   4.826),
    ('1/4x20', 'inch',   'thread', '1/4 x 20',  6.35),
    ('5/16x18','inch',   'thread', '5/16 x 18', 7.9375),
    ('3/8x16', 'inch',   'thread', '3/8 x 16',  9.525),
    ('1/2x13', 'inch',   'thread', '1/2 x 13', 12.7),
    ('B1/4',   'inch',   'bore',   'B 1/4',     6.35),
    ('B5/16',  'inch',   'bore',   'B 5/16',    7.9375),
    ('B3/8',   'inch',   'bore',   'B 3/8',     9.525),
    ('B1/2',   'inch',   'bore',   'B 1/2',    12.7),
]
IFACE_CODES = [r[0] for r in INTERFACES]
IFACE_BY_CODE = {
    r[0]: {'code': r[0], 'unit_system': r[1], 'interface_kind': r[2], 'label': r[3], 'nominal_bore_mm': r[4]}
    for r in INTERFACES
}

# Complete 41-row catalog table (22 Metric + 19 Inch; each available in Type AS and Type IS = 82 part numbers).
# Columns: unit_system, l1, interface_code, interface_kind, d1, d2, nominal_bore_mm, d3, d4, h1, h2, h3, h4, t
CATALOG_ROWS = [
    # Metric (22 rows)
    ('metric', 30, 'M3',      'thread', 'M 3',       None,    3.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  7.0),
    ('metric', 30, 'M4',      'thread', 'M 4',       None,    4.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('metric', 30, 'M5',      'thread', 'M 5',       None,    5.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('metric', 30, 'M6',      'thread', 'M 6',       None,    6.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('metric', 30, 'B5',      'bore',   None,       'B 5',    5.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('metric', 30, 'B6',      'bore',   None,       'B 6',    6.0,    10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),

    ('metric', 45, 'M4',      'thread', 'M 4',       None,    4.0,    10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('metric', 45, 'M5',      'thread', 'M 5',       None,    5.0,    10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('metric', 45, 'M6',      'thread', 'M 6',       None,    6.0,    10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('metric', 45, 'B5',      'bore',   None,       'B 5',    5.0,    10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('metric', 45, 'B6',      'bore',   None,       'B 6',    6.0,    10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),

    ('metric', 63, 'M6',      'thread', 'M 6',       None,    6.0,    13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    ('metric', 63, 'M8',      'thread', 'M 8',       None,    8.0,    13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    ('metric', 63, 'B8',      'bore',   None,       'B 8',    8.0,    13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),

    ('metric', 78, 'M8',      'thread', 'M 8',       None,    8.0,    16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('metric', 78, 'M10',     'thread', 'M 10',      None,   10.0,    16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('metric', 78, 'M12',     'thread', 'M 12',      None,   12.0,    16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('metric', 78, 'B8',      'bore',   None,       'B 8',    8.0,    16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('metric', 78, 'B10',     'bore',   None,       'B 10',  10.0,    16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),

    ('metric', 92, 'M10',     'thread', 'M 10',      None,   10.0,    19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
    ('metric', 92, 'M12',     'thread', 'M 12',      None,   12.0,    19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
    ('metric', 92, 'B12',     'bore',   None,       'B 12',  12.0,    19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),

    # Inch (19 rows)
    ('inch',   30, '10x32',   'thread', '10 x 32',   None,    4.826,  10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('inch',   30, '10x24',   'thread', '10 x 24',   None,    4.826,  10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('inch',   30, '1/4x20',  'thread', '1/4 x 20',  None,    6.35,   10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),
    ('inch',   30, 'B1/4',    'bore',   None,       'B 1/4',  6.35,   10.0, 13.0, 24.5,  4.0, 31.0, 3.5,  8.0),

    ('inch',   45, '10x32',   'thread', '10 x 32',   None,    4.826,  10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('inch',   45, '10x24',   'thread', '10 x 24',   None,    4.826,  10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('inch',   45, '1/4x20',  'thread', '1/4 x 20',  None,    6.35,   10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),
    ('inch',   45, 'B1/4',    'bore',   None,       'B 1/4',  6.35,   10.0, 13.0, 24.5,  4.0, 34.0, 3.5,  8.0),

    ('inch',   63, '1/4x20',  'thread', '1/4 x 20',  None,    6.35,   13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    ('inch',   63, '5/16x18', 'thread', '5/16 x 18', None,    7.9375, 13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    ('inch',   63, 'B1/4',    'bore',   None,       'B 1/4',  6.35,   13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),
    ('inch',   63, 'B5/16',   'bore',   None,       'B 5/16', 7.9375, 13.5, 17.5, 31.0,  6.5, 45.0, 4.0, 11.0),

    ('inch',   78, '5/16x18', 'thread', '5/16 x 18', None,    7.9375, 16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('inch',   78, '3/8x16',  'thread', '3/8 x 16',  None,    9.525,  16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('inch',   78, 'B5/16',   'bore',   None,       'B 5/16', 7.9375, 16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),
    ('inch',   78, 'B3/8',    'bore',   None,       'B 3/8',  9.525,  16.0, 21.0, 36.0,  8.0, 54.0, 4.0, 14.0),

    ('inch',   92, '3/8x16',  'thread', '3/8 x 16',  None,    9.525,  19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
    ('inch',   92, '1/2x13',  'thread', '1/2 x 13',  None,   12.7,    19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
    ('inch',   92, 'B1/2',    'bore',   None,       'B 1/2', 12.7,    19.0, 24.0, 43.0, 11.0, 64.0, 4.0, 17.0),
]

TYPES = ('AS', 'IS')
DEFAULT_SIZE = 63
DEFAULT_IFACE = 'M8'
LEVER_OFFSET_DEG = 20.0

# Spreadsheet alias mapping (avoiding FreeCAD cell address collisions like d3, d4, h1, l1, t)
SYM_ALIAS = {
    'l1': 'l_1',
    'd1/d2': 'd_bore',
    'd3': 'd_3',
    'd4': 'd_4',
    'h1': 'h_1',
    'h2': 'h_2',
    'h3': 'h_3',
    'h4': 'h_4',
    't': 't_',
    '20 deg': 'alpha_deg',
}

# Spreadsheet row anchors (placed cleanly below DERIVED + ASSUME rows)
ROW_BODY_T0 = 92    # 5-row body size lookup table (rows 92..96)
ROW_IFACE_T0 = 102  # 22-row interface lookup table (rows 102..123)
ROW_CAT_T0 = 128    # full 41-row catalog table (rows 128..168)

# ---------------- derived & assumed dimensions (Python syntax on Sheet aliases) ----------------
DERIVED = [
    ('h_hub_span', 'h_1 - h_2', 'axial span from lever hub bottom face (h2) to retaining screw top (h1)'),
    ('h_cone', '(d_bore / 2) / tan(59)', 'blind bore 118 deg drill-point cone height above full-diameter depth t'),
]

ASSUME = [
    # Hub, serrations, and internal stackup (estimated proportionally from drawing.png cutaway)
    ('h_scr_protr', '0.12 * h_hub_span', 'retaining screw head protrusion above lever hub top rim (drawing elevation)'),
    ('z_hub_top', 'h_1 - h_scr_protr', 'height of lever body hub top rim above insert bottom face'),
    ('d_hub_top', '0.94 * d_4', 'outer diameter of lever body hub at top rim (slight casting draft)'),
    ('h_scr_hd', '0.18 * h_hub_span', 'total axial height of retaining screw head (head sits partly in hub recess)'),
    ('z_scr_bot', 'h_1 - h_scr_hd', 'underside of retaining screw head (upper seat of pressure spring)'),
    ('z_ser_bot', 'h_2 + 0.40 * h_hub_span', 'bottom plane of insert/lever serration zone (clears max blind bore cone)'),
    ('h_ser', '0.65 * h_4', 'axial engagement height of serration teeth (< h4 so lift disengages cleanly)'),
    ('z_ser_top', 'z_ser_bot + h_ser', 'top plane of serration zone'),
    ('t_shldr', '0.05 * h_hub_span', 'axial thickness of lever body internal spring-seat shoulder'),
    ('z_shldr_top', 'z_ser_top + t_shldr', 'top face of lever body internal spring-seat shoulder'),

    # Concentric diameters and clearances
    ('cl_fit', '0.1', 'radial slip clearance between insert outer diameter d3 and hub lower bore'),
    ('d_hub_bore', 'd_3 + 2 * cl_fit', 'lever body lower internal bore diameter guiding on insert d3'),
    ('d_cbore', '0.68 * d_4', 'lever body upper counterbore diameter housing spring and screw head'),
    ('d_scr_hd', '0.62 * d_4', 'retaining screw head outer diameter (Type IS cylinder / Type AS washer flange)'),
    ('d_scr_shk', '0.30 * d_3', 'retaining screw threaded shank diameter'),
    ('d_shldr_bore', 'd_scr_shk + 0.4', 'lever body internal shoulder bore diameter (clears retaining screw shank)'),
    ('z_scr_end', 'z_ser_bot + 0.5', 'bottom end of retaining screw shank threaded into upper insert boss'),
    ('d_spr_id', 'd_scr_shk + 0.6', 'pressure spring inner diameter (clears retaining screw shank)'),
    ('d_spr_od', '0.56 * d_4', 'pressure spring outer diameter (clears hub counterbore)'),
    ('ch_ins', '0.03 * d_3', 'bottom outer edge chamfer on insert cylinder d3'),
    ('ch_bore', '0.04 * d_bore', 'lead-in chamfer on bottom internal thread/bore opening'),

    # Type AS (external hex with domed top) and Type IS (internal 6-lobe Torx drive)
    ('af_scr', '0.50 * d_4', 'Type AS retaining screw external hex across-flats'),
    ('r_hex_circ', 'af_scr / sqrt(3)', 'Type AS retaining screw external hex circumradius (across corners / 2)'),
    ('h_dome', '0.28 * h_scr_hd', 'Type AS domed top crown height above hex shoulder (apex strictly at h1)'),
    ('R_dome', '(r_hex_circ**2 + h_dome**2) / (2 * h_dome)', 'Type AS spherical dome radius peaking at z = h1'),
    ('r_torx_out', '0.20 * d_4', 'Type IS internal 6-lobe Torx outer lobe radius'),
    ('r_torx_in', '0.13 * d_4', 'Type IS internal 6-lobe Torx inner flute radius'),
    ('t_torx', '0.50 * h_scr_hd', 'Type IS internal Torx socket recess depth from z = h1'),
    ('ch_scr_top', '0.05 * d_scr_hd', 'Type IS top outer rim chamfer on cylindrical screw head'),

    # Lever arm ergonomic profile (honors l1, h3, d4, and exact 20 deg underside angle)
    ('r_tip', '0.20 * h_hub_span', 'handle bulbous tip elevation profile radius (exact envelope x=l1, z=h3)'),
    ('x_tip_c', 'l_1 - r_tip', 'X coordinate of handle tip elevation circle center'),
    ('z_tip_c', 'h_3 - r_tip', 'Z coordinate of handle tip elevation circle center'),
    ('x_u1', 'x_tip_c + r_tip * sin(alpha_deg)', 'X of tangent point where 20 deg underside meets handle tip arc'),
    ('z_u1', 'z_tip_c - r_tip * cos(alpha_deg)', 'Z of tangent point where 20 deg underside meets handle tip arc'),
    ('x_u0', '0.45 * d_4', 'X where 20 deg arm underside starts inside hub wall'),
    ('z_u0', 'z_u1 - (x_u1 - x_u0) * tan(alpha_deg)', 'Z where 20 deg arm underside starts inside hub wall'),
    ('x_top0', '0.45 * d_4', 'X where arm top profile meets hub upper wall'),
    ('z_top0', 'z_hub_top - 0.04 * h_hub_span', 'Z where arm top profile meets hub upper wall'),
    ('w_arm_hub', '0.62 * d_4', 'handle arm plan-view width at hub transition (drawing Type IS top view)'),
    ('w_arm_tip', '0.48 * d_4', 'handle arm plan-view width at tip (tapered ergonomic grip)'),
    ('x_plan_c', 'l_1 - w_arm_tip / 2', 'X center of semicircular handle tip rounding in XY plan view'),
]

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def catalog_row(size, iface):
    matches = [r for r in CATALOG_ROWS if r[1] == size and r[2] == iface]
    if not matches:
        raise ValueError(f'No catalog row for l1={size}, interface={iface}')
    return matches[0]


def values(size, iface):
    """Evaluate all catalog, derived, and assumed numeric values (mm / deg) for (size, iface)."""
    row = catalog_row(size, iface)
    v = {
        'l_1': float(row[1]),
        'd_bore': float(row[6]),
        'd_3': float(row[7]),
        'd_4': float(row[8]),
        'h_1': float(row[9]),
        'h_2': float(row[10]),
        'h_3': float(row[11]),
        'h_4': float(row[12]),
        't_': float(row[13]),
        'alpha_deg': LEVER_OFFSET_DEG,
    }
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = eval(expr, dict(EXPR_FUNCS), dict(v))
    return v


ALL_ALIAS_NAMES = set(values(DEFAULT_SIZE, DEFAULT_IFACE).keys())


def fc_expr(expr):
    """Convert Python expression on Sheet aliases into FreeCAD expression referencing Sheet.<alias>."""
    expr = expr.replace('**2', '^2')
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in ALL_ALIAS_NAMES else m.group(1),
        expr,
    )


def ev(expr, v):
    return eval(expr, dict(EXPR_FUNCS), dict(v))


def part_designation(size, iface, typ):
    """Catalog order code: GN 300.5-<l1>-<iface>-<AS|IS> (e.g. GN 300.5-30-10X32-AS)."""
    return f'GN 300.5-{size}-{iface.upper()}-{typ}'


def variant_stem(size, iface, typ):
    """Filesystem-safe variant filename stem."""
    return part_designation(size, iface, typ).replace(' ', '').replace('/', '_')


# ---------------- pure-Python invariant checks ----------------
def check_invariants():
    """Verify every catalog row, lookup consistency, algebraic relation, and clearance across all 82 variants."""
    assert len(BODY_SIZES) == 5, f'Expected 5 body sizes, got {len(BODY_SIZES)}'
    assert len(INTERFACES) == 22, f'Expected 22 interfaces, got {len(INTERFACES)}'
    assert len(CATALOG_ROWS) == 41, f'Expected 41 catalog rows, got {len(CATALOG_ROWS)}'

    metric_rows = [r for r in CATALOG_ROWS if r[0] == 'metric']
    inch_rows = [r for r in CATALOG_ROWS if r[0] == 'inch']
    assert len(metric_rows) == 22, f'Expected 22 metric rows, got {len(metric_rows)}'
    assert len(inch_rows) == 19, f'Expected 19 inch rows, got {len(inch_rows)}'

    # Verify against family.json if present in the same directory
    fj_path = os.path.join(HERE, 'family.json')
    if os.path.exists(fj_path):
        with open(fj_path, 'r', encoding='utf-8') as f:
            fj = json.load(f)
        fj_rows = fj['table']['rows']
        assert len(fj_rows) == len(CATALOG_ROWS), f'Row count mismatch vs family.json: {len(fj_rows)} vs {len(CATALOG_ROWS)}'
        for r_code, r_json in zip(CATALOG_ROWS, fj_rows):
            assert r_code[0] == r_json['unit_system']
            assert r_code[1] == r_json['l1']
            assert r_code[3] == r_json['interface_kind']
            assert r_code[4] == r_json['d1']
            assert r_code[5] == r_json['d2']
            assert abs(r_code[6] - r_json['nominal_bore_mm']) < 1e-9
            assert abs(r_code[7] - r_json['d3']) < 1e-9
            assert abs(r_code[8] - r_json['d4']) < 1e-9
            assert abs(r_code[9] - r_json['h1']) < 1e-9
            assert abs(r_code[10] - r_json['h2']) < 1e-9
            assert abs(r_code[11] - r_json['h3']) < 1e-9
            assert abs(r_code[12] - r_json['h4']) < 1e-9
            assert abs(r_code[13] - r_json['t']) < 1e-9

    # Verify spreadsheet lookup logic matches every single catalog row exactly
    for row in CATALOG_ROWS:
        unit_sys, l1, iface, kind, d1, d2, d_bore, d3, d4, h1, h2, h3, h4, t_val = row
        b = BODY_BY_SIZE[l1]
        ifc = IFACE_BY_CODE[iface]
        assert b['d3'] == d3 and b['d4'] == d4 and b['h1'] == h1
        assert b['h2'] == h2 and b['h3'] == h3 and b['h4'] == h4
        assert ifc['unit_system'] == unit_sys and ifc['interface_kind'] == kind
        assert abs(ifc['nominal_bore_mm'] - d_bore) < 1e-9
        t_lookup = 7.0 if (l1 == 30 and iface == 'M3') else b['t_default']
        assert abs(t_lookup - t_val) < 1e-9, (l1, iface, t_lookup, t_val)
        assert (d1 is not None) ^ (d2 is not None), (l1, iface, d1, d2)

    # Verify geometric & algebraic invariants for every (row, type) combination (82 variants)
    checked = 0
    for row in CATALOG_ROWS:
        _, l1, iface, _, _, _, _, _, _, _, _, _, _, _ = row
        v = values(l1, iface)

        # Documented dimensional ordering
        assert v['d_bore'] < v['d_3'] < v['d_4'], (l1, iface)
        assert (v['d_3'] - v['d_bore']) / 2.0 >= 1.5, (l1, iface, 'thin insert wall')
        assert v['h_2'] < v['t_'], (l1, iface, 'blind bore must extend past hub bottom h2')
        assert v['h_2'] < v['h_1'] < v['h_3'], (l1, iface)
        assert v['h_4'] > 0.0

        # Axial stackup and disengagement clearances
        assert v['t_'] + v['h_cone'] < v['z_ser_bot'] - 1.0, (l1, iface, 'bore cone approaches serration zone')
        assert v['z_ser_bot'] < v['z_ser_top'] < v['z_shldr_top'] < v['z_scr_bot'] < v['z_hub_top'] < v['h_1'], (l1, iface)
        assert v['h_ser'] < v['h_4'] - 0.5, (l1, iface, 'serrations must fully disengage within stroke h4')
        assert (v['z_scr_bot'] - v['z_shldr_top']) > v['h_4'] + 1.0, (l1, iface, 'spring cavity too short for stroke h4')
        assert v['z_scr_end'] > v['t_'] + v['h_cone'] + 1.0, (l1, iface, 'screw shank interferes with blind bore')

        # Radial concentric clearances
        assert v['d_scr_shk'] < v['d_shldr_bore'] < v['d_spr_id'] < v['d_spr_od'] < v['d_cbore'] < v['d_hub_top'] < v['d_4'], (l1, iface)
        assert v['d_3'] < v['d_hub_bore'] < v['d_4'] - 2.0, (l1, iface)
        assert 2.0 * v['r_hex_circ'] < v['d_scr_hd'] < v['d_cbore'], (l1, iface, 'AS hex head clearance')
        assert v['r_torx_in'] < v['r_torx_out'] < v['d_scr_hd'] / 2.0 - 0.5, (l1, iface, 'IS Torx drive wall')
        assert v['t_torx'] < v['h_scr_hd'] - 0.5, (l1, iface, 'IS Torx depth breaks through head')
        assert v['R_dome'] > v['r_hex_circ'], (l1, iface, 'AS dome geometry invalid')

        # Lever arm 20-deg angle and exact (l1, h3) envelope
        assert v['x_u0'] < v['x_u1'] < v['l_1'], (l1, iface)
        assert v['h_2'] + 1.0 < v['z_u0'] < v['z_top0'] < v['z_hub_top'] < v['h_3'], (l1, iface)
        angle_deg = math.degrees(math.atan2(v['z_u1'] - v['z_u0'], v['x_u1'] - v['x_u0']))
        assert abs(angle_deg - LEVER_OFFSET_DEG) < 1e-9, (l1, iface, angle_deg)
        assert abs((v['x_tip_c'] + v['r_tip']) - v['l_1']) < 1e-9, (l1, iface)
        assert abs((v['z_tip_c'] + v['r_tip']) - v['h_3']) < 1e-9, (l1, iface)
        assert abs(math.hypot(v['x_u1'] - v['x_tip_c'], v['z_u1'] - v['z_tip_c']) - v['r_tip']) < 1e-9, (l1, iface)
        assert v['w_arm_tip'] / 2.0 < v['r_tip'], (l1, iface, 'plan tip arc would clip h3 top point')
        assert v['w_arm_tip'] < v['w_arm_hub'] < v['d_hub_top'], (l1, iface)

        # Ensure no alias looks like a spreadsheet cell reference (e.g. A1..ZZ99)
        for alias in v.keys():
            assert not re.match(r'^[A-Za-z]{1,2}\d+$', alias), f'Unsafe alias name: {alias}'

        for typ in TYPES:
            assert part_designation(l1, iface, typ).startswith('GN 300.5-')
            checked += 1

    assert checked == 82, f'Expected 82 variants checked, got {checked}'
    print(f'INVARIANTS OK: {len(BODY_SIZES)} body sizes, {len(INTERFACES)} interfaces, '
          f'{len(CATALOG_ROWS)} catalog rows, {checked} AS/IS variants verified.')


# ---------------- spreadsheet ----------------
def _size_ternary(col):
    parts = [f'Size == {s} ? {col}{ROW_BODY_T0 + i}' for i, s in enumerate(SIZES[:-1])]
    return '(' + ' : '.join(parts) + f' : {col}{ROW_BODY_T0 + len(SIZES) - 1})'


def _iface_ternary(col):
    parts = [f'Interface == <<{code}>> ? {col}{ROW_IFACE_T0 + i}' for i, code in enumerate(IFACE_CODES[:-1])]
    return '(' + ' : '.join(parts) + f' : {col}{ROW_IFACE_T0 + len(IFACE_CODES) - 1})'


def make_sheet(doc, screw_type):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'

    sh.set('A1', 'SELECTORS (change Size and Interface, then Recompute; re-solve Assembly joints)')
    sh.set('A2', 'Size (lever length l1 in mm: 30, 45, 63, 78, 92)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')

    sh.set('A3', 'Interface (thread d1 or plain bore d2 code, e.g. M8, B8, 1/4x20, B1/4)')
    sh.set('B3', DEFAULT_IFACE)
    sh.setAlias('B3', 'Interface')

    sh.set('A4', f'Type ({screw_type} in this document: AS=external hex, IS=internal Torx)')
    sh.set('B4', screw_type)
    sh.setAlias('B4', 'Type')

    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, angles in deg)')
    cur_rows = [
        ('l1 (horizontal lever length)', 'l_1', '=' + _size_ternary('A')),
        ('d1/d2 nominal bore diameter (mm)', 'd_bore', '=' + _iface_ternary('E')),
        ('d3 (insert lower outer diameter)', 'd_3', '=' + _size_ternary('B')),
        ('d4 (lever hub bottom outer diameter)', 'd_4', '=' + _size_ternary('C')),
        ('h1 (insert bottom to retaining screw top)', 'h_1', '=' + _size_ternary('D')),
        ('h2 (insert protrusion below hub, engaged)', 'h_2', '=' + _size_ternary('E')),
        ('h3 (insert bottom to handle tip top, engaged)', 'h_3', '=' + _size_ternary('F')),
        ('h4 (axial lift stroke to disengage serrations)', 'h_4', '=' + _size_ternary('G')),
        ('t min. (usable blind bore/thread depth; 7 mm for l1=30 M3)', 't_',
         f'=(Size == 30 ? (Interface == <<M3>> ? 7 : H{ROW_BODY_T0}) : ' + _size_ternary('H') + ')'),
        ('lever offset angle (deg, upward from horizontal)', 'alpha_deg', str(LEVER_OFFSET_DEG)),
        ('interface kind (thread or bore)', 'interface_kind', '=' + _iface_ternary('C')),
        ('unit system (metric or inch)', 'unit_system', '=' + _iface_ternary('B')),
        ('catalog d1/d2 label', 'interface_label', '=' + _iface_ternary('D')),
    ]
    r = 7
    for lab, alias, formula in cur_rows:
        sh.set(f'A{r}', lab)
        sh.set(f'B{r}', formula)
        sh.setAlias(f'B{r}', alias)
        r += 1

    # Interface / design-around summary
    r = 22
    sh.set(f'A{r}', 'INTERFACE (design-around values)'); r += 1
    iface_rows = [
        ('mounting face plane (insert bottom flat face)', 'iface_mount_z', '=0'),
        ('insert outer diameter d3', 'iface_insert_od', '=d_3'),
        ('blind bore/thread nominal diameter d1/d2', 'iface_bore_d', '=d_bore'),
        ('blind bore/thread min depth t', 'iface_bore_depth', '=t_'),
        ('overall height h1 (invariant under lift)', 'iface_overall_h1', '=h_1'),
        ('lever swing radius l1', 'iface_lever_l1', '=l_1'),
        ('lift disengagement stroke h4 (along +Z)', 'iface_stroke_h4', '=h_4'),
    ]
    for lab, alias, formula in iface_rows:
        sh.set(f'A{r}', lab)
        sh.set(f'B{r}', formula)
        sh.setAlias(f'B{r}', alias)
        r += 1

    # Derived dimensions
    r = 31
    sh.set(f'A{r}', 'DERIVED (implied by documented dimensions)'); r += 1
    for name, expr, desc in DERIVED:
        sh.set(f'A{r}', desc)
        sh.set(f'B{r}', '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias(f'B{r}', name)
        r += 1

    # Assumed dimensions
    r += 1
    sh.set(f'A{r}', 'ASSUMPTIONS (undocumented dimensions estimated from drawing.png and photo.jpg)'); r += 1
    for name, expr, desc in ASSUME:
        sh.set(f'A{r}', desc)
        sh.set(f'B{r}', '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias(f'B{r}', name)
        r += 1

    # Body size lookup table (5 rows)
    sh.set(f'A{ROW_BODY_T0 - 2}', 'BODY SIZE TABLE (5 lever sizes, mm)')
    for col, hdr in zip('ABCDEFGH', ['l1', 'd3', 'd4', 'h1', 'h2', 'h3', 'h4', 't_default']):
        sh.set(f'{col}{ROW_BODY_T0 - 1}', hdr)
    for i, row in enumerate(BODY_SIZES):
        for col, val in zip('ABCDEFGH', row):
            sh.set(f'{col}{ROW_BODY_T0 + i}', f'{val:g}')

    # Interface lookup table (22 rows)
    sh.set(f'A{ROW_IFACE_T0 - 2}', 'INTERFACE TABLE (22 Metric & Inch thread/bore codes)')
    for col, hdr in zip('ABCDE', ['Code', 'UnitSystem', 'Kind', 'Label', 'NominalBore_mm']):
        sh.set(f'{col}{ROW_IFACE_T0 - 1}', hdr)
    for i, row in enumerate(INTERFACES):
        for col, val in zip('ABCDE', row):
            sh.set(f'{col}{ROW_IFACE_T0 + i}', val if isinstance(val, str) else f'{val:g}')

    # Full 41-row catalog table for reference
    sh.set(f'A{ROW_CAT_T0 - 2}', 'CATALOG TABLE GN 300.5 (41 rows x 2 Types AS/IS = 82 part numbers; exact mm from pdf_pages/page-2.png)')
    cat_hdrs = ['unit_system', 'l1', 'code', 'kind', 'd1', 'd2', 'nominal_bore_mm', 'd3', 'd4', 'h1', 'h2', 'h3', 'h4', 't']
    for col, hdr in zip('ABCDEFGHIJKLMN', cat_hdrs):
        sh.set(f'{col}{ROW_CAT_T0 - 1}', hdr)
    for i, row in enumerate(CATALOG_ROWS):
        for col, val in zip('ABCDEFGHIJKLMN', row):
            sh.set(f'{col}{ROW_CAT_T0 + i}', '' if val is None else (val if isinstance(val, str) else f'{val:g}'))

    # Materials & metadata
    r = ROW_CAT_T0 + len(CATALOG_ROWS) + 2
    sh.set(f'A{r}', 'MATERIALS & SPECIFICATION (data, drive nothing)'); r += 1
    mats = [
        ('Lever body', 'Stainless steel AISI CF-8 precision casting, matte shot-blasted finish'),
        ('Insert', 'Stainless steel AISI 303'),
        ('Retaining screw', f'Stainless steel AISI 303 (Type {screw_type})'),
        ('Pressure spring', 'Stainless steel AISI 301'),
        ('Compliance', 'RoHS compliant'),
        ('Symbol to alias mapping', '; '.join(f'{k}->{al}' for k, al in SYM_ALIAS.items())),
    ]
    for k, val in mats:
        sh.set(f'A{r}', k)
        sh.set(f'B{r}', val)
        r += 1

    return sh


# ---------------- sketch & feature helpers (FreeCAD 1.1) ----------------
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
        sk.setExpression(f'Constraints[{ci}]', fc_expr(xe))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        val = ev(ye, v) if v is not None else 1.0
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, val))
        sk.setExpression(f'Constraints[{ci}]', fc_expr(ye))


def profile(body, name, role, verts, segs, v, zoff=None):
    """Create a fully constrained closed sketch on `role` plane (with optional Z offset expression)."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))

    n = len(verts)
    pts = [[None if xe is None else ev(xe, v), None if ye is None else ev(ye, v)] for xe, ye in verts]

    geo = []  # (geo_idx, start_pos, end_pos)
    for i, s in enumerate(segs):
        j = (i + 1) % n
        a = V(pts[i][0], pts[i][1], 0)
        b = V(pts[j][0], pts[j][1], 0)
        if s == 'L':
            g = sk.addGeometry(Part.LineSegment(a, b))
            geo.append((g, 1, 2))
        else:
            # ('A', cx_expr, cy_expr, r_expr) - counter-clockwise arc from a to b if sweep < pi
            cx, cy = ev(s[1], v), ev(s[2], v)
            c = V(cx, cy, 0)
            R = ev(s[3], v) if s[3] else (a - c).Length
            aa = math.atan2(a.y - cy, a.x - cx)
            ab = math.atan2(b.y - cy, b.x - cx)
            sweep = (ab - aa) % (2.0 * math.pi)
            if sweep <= math.pi + 1e-6:
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), aa, aa + sweep)
                g = sk.addGeometry(arc)
                geo.append((g, 1, 2))
            else:
                rev_sweep = (aa - ab) % (2.0 * math.pi)
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), ab, ab + rev_sweep)
                g = sk.addGeometry(arc)
                geo.append((g, 2, 1))
            # An ArcOfCircle has 5 DOF: both endpoints are constrained via verts (4 DOF),
            # so constraining only the Radius (1 DOF) yields 5/5 DOF with zero redundancy.
            if s[3]:
                ci = sk.addConstraint(Sketcher.Constraint('Radius', g, R))
                sk.setExpression(f'Constraints[{ci}]', fc_expr(s[3]))

    for i in range(n):
        gp, pp = geo[i - 1][0], geo[i - 1][2]
        gn, pn = geo[i][0], geo[i][1]
        sk.addConstraint(Sketcher.Constraint('Coincident', gp, pp, gn, pn))
        xe, ye = verts[i]
        cons_point(sk, gn, pn, xe, ye, v)

    return sk


def revolve(body, name, sk, axis='V_Axis', sub=False):
    f = body.newObject('PartDesign::Groove' if sub else 'PartDesign::Revolution', name)
    f.Profile = sk
    f.ReferenceAxis = (sk, [axis])
    f.Angle = 360.0
    sk.Visibility = False
    return f


def pad_sym(body, name, sk, length_expr, v):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Type = 'Length'
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    if 'SideType' in f.PropertiesList:
        f.SideType = 'Symmetric'
    else:
        f.Midplane = True
    sk.Visibility = False
    return f


def pad_one(body, name, sk, length_expr, v, reversed_dir=False):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Type = 'Length'
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    f.Reversed = reversed_dir
    sk.Visibility = False
    return f


def pocket_len(body, name, sk, length_expr, v, reversed_dir=False):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Type = 'Length'
    f.Length = ev(length_expr, v)
    f.setExpression('Length', fc_expr(length_expr))
    f.Reversed = reversed_dir
    sk.Visibility = False
    return f


def pocket_through(body, name, sk, symmetric=True):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Type = 'ThroughAll'
    if symmetric:
        if 'SideType' in f.PropertiesList:
            f.SideType = 'Symmetric'
        else:
            f.Midplane = True
    sk.Visibility = False
    return f


# ---------------- component builders ----------------
def build_insert(body, v):
    """Machined AISI 303 cylindrical insert: outer cylinder d3, upper serrated collar, blind bore d1/d2 of depth t."""
    # Outer profile revolved about Z (V_Axis in XZ_Plane)
    verts = [
        ('0', '0'),
        ('d_3/2 - ch_ins', '0'),
        ('d_3/2', 'ch_ins'),
        ('d_3/2', 'z_ser_top'),
        ('d_scr_shk/2 + 0.6', 'z_ser_top'),
        ('d_scr_shk/2 + 0.6', 'z_ser_top + 0.4'),
        ('0', 'z_ser_top + 0.4'),
    ]
    sk = profile(body, 'SkInsertOuter', 'XZ_Plane', verts, ['L'] * len(verts), v)
    revolve(body, 'InsertBody', sk, 'V_Axis', sub=False)

    # Blind internal thread d1 or plain H7 bore d2 opening on bottom face z=0, depth t + 118 deg cone
    bore_verts = [
        ('0', '0'),
        ('d_bore/2 + ch_bore', '0'),
        ('d_bore/2', 'ch_bore'),
        ('d_bore/2', 't_'),
        ('0', 't_ + h_cone'),
    ]
    sk_bore = profile(body, 'SkInsertBore', 'XZ_Plane', bore_verts, ['L'] * len(bore_verts), v)
    revolve(body, 'BlindBore_d1_d2', sk_bore, 'V_Axis', sub=True)

    # Top central tapped hole receiving retaining screw shank
    tap_verts = [
        ('0', 'z_scr_end'),
        ('d_scr_shk/2', 'z_scr_end'),
        ('d_scr_shk/2', 'z_ser_top + 0.5'),
        ('0', 'z_ser_top + 0.5'),
    ]
    sk_tap = profile(body, 'SkInsertScrewTap', 'XZ_Plane', tap_verts, ['L'] * len(tap_verts), v)
    revolve(body, 'RetainingScrewTap', sk_tap, 'V_Axis', sub=True)


def build_lever_body(body, v):
    """Precision-cast AISI CF-8 hub (d4 at z=h2) + 20 deg upward-angled ergonomic handle arm to (l1, h3)."""
    # 1. Outer hub revolved about Z (V_Axis in XZ_Plane), from z = h_2 to z = z_hub_top
    hub_verts = [
        ('0', 'h_2'),
        ('d_4/2', 'h_2'),
        ('d_hub_top/2', 'z_hub_top'),
        ('0', 'z_hub_top'),
    ]
    sk_hub = profile(body, 'SkHubOuter', 'XZ_Plane', hub_verts, ['L'] * len(hub_verts), v)
    revolve(body, 'HubOuter', sk_hub, 'V_Axis', sub=False)

    # 2. Lever handle arm elevation profile in XZ_Plane, padded symmetrically in Y by w_arm_hub.
    #    - Straight underside at exact 20 deg from (x_u0, z_u0) to (x_u1, z_u1)
    #    - Circular bulbous tip arc of radius r_tip centered at (x_tip_c, z_tip_c) passing through
    #      exact rightmost point (l_1, z_tip_c) and exact highest point (x_tip_c, h_3)
    #    - Straight upper spine from (x_tip_c, h_3) back to (x_top0, z_top0) inside hub
    arm_verts = [
        ('x_u0', 'z_u0'),
        ('x_u1', 'z_u1'),
        ('x_tip_c', 'h_3'),
        ('x_top0', 'z_top0'),
    ]
    arm_segs = ['L', ('A', 'x_tip_c', 'z_tip_c', 'r_tip'), 'L', 'L']
    sk_arm = profile(body, 'SkArmElevation', 'XZ_Plane', arm_verts, arm_segs, v)
    pad_sym(body, 'HandleArm', sk_arm, 'w_arm_hub', v)

    # 3. Plan-view ergonomic side taper & semicircular tip rounding (pocket outside the tapered XY outline)
    #    Symmetric left/right trim pockets in XY_Plane (through all in Z)
    for side, sgn in (('PosY', ''), ('NegY', '-')):
        trim_verts = [
            ('0.40 * d_4', f'{sgn}(w_arm_hub / 2)'),
            ('x_plan_c', f'{sgn}(w_arm_tip / 2)'),
            ('l_1', '0'),
            ('l_1 + 2', '0'),
            ('l_1 + 2', f'{sgn}(d_4)'),
            ('0.40 * d_4', f'{sgn}(d_4)'),
        ]
        # Arc from (x_plan_c, +-w_arm_tip/2) to (l_1, 0) centered at (x_plan_c, 0), radius w_arm_tip/2
        trim_segs = ['L', ('A', 'x_plan_c', '0', 'w_arm_tip / 2'), 'L', 'L', 'L', 'L']
        sk_trim = profile(body, f'SkArmPlanTrim_{side}', 'XY_Plane', trim_verts, trim_segs, v)
        pocket_through(body, f'ArmPlanTaper_{side}', sk_trim, symmetric=True)

    # 4. Internal hub stepped bore: lower guide + serration pocket, spring-seat shoulder, upper counterbore
    bore_verts = [
        ('0', 'h_2 - 0.5'),
        ('d_hub_bore/2', 'h_2 - 0.5'),
        ('d_hub_bore/2', 'z_ser_top'),
        ('d_shldr_bore/2', 'z_ser_top'),
        ('d_shldr_bore/2', 'z_shldr_top'),
        ('d_cbore/2', 'z_shldr_top'),
        ('d_cbore/2', 'z_hub_top + 0.5'),
        ('0', 'z_hub_top + 0.5'),
    ]
    sk_hbore = profile(body, 'SkHubInternalBore', 'XZ_Plane', bore_verts, ['L'] * len(bore_verts), v)
    revolve(body, 'HubInternalBore', sk_hbore, 'V_Axis', sub=True)


def build_retaining_screw(body, v, screw_type):
    """AISI 303 retaining screw: shank into insert + Type AS (domed external hex) or Type IS (internal Torx)."""
    if screw_type == 'AS':
        # 1. Revolved shank + washer base flange
        shank_verts = [
            ('0', 'z_scr_end'),
            ('d_scr_shk/2', 'z_scr_end'),
            ('d_scr_shk/2', 'z_scr_bot'),
            ('d_scr_hd/2', 'z_scr_bot'),
            ('d_scr_hd/2', 'z_scr_bot + 0.25 * h_scr_hd'),
            ('0', 'z_scr_bot + 0.25 * h_scr_hd'),
        ]
        sk_shk = profile(body, 'SkScrewShank', 'XZ_Plane', shank_verts, ['L'] * len(shank_verts), v)
        revolve(body, 'ScrewShankAndBase', sk_shk, 'V_Axis', sub=False)

        # 2. External hexagon head (6 vertices at circumradius r_hex_circ) padded up to z = h_1
        hex_verts = []
        for k in range(6):
            ang = k * 60.0
            ca = f'{math.cos(math.radians(ang)):.12f}'
            sa = f'{math.sin(math.radians(ang)):.12f}'
            xe = 'r_hex_circ' if k == 0 else ('-r_hex_circ' if k == 3 else f'({ca}) * r_hex_circ')
            ye = '0' if k in (0, 3) else f'({sa}) * r_hex_circ'
            hex_verts.append((xe, ye))
        sk_hex = profile(body, 'SkHexHead', 'XY_Plane', hex_verts, ['L'] * 6, v, zoff='z_scr_bot')
        pad_one(body, 'ExternalHexHead', sk_hex, 'h_scr_hd', v, reversed_dir=False)

        # 3. Hygienic domed top groove (exact apex at z = h_1)
        dome_verts = [
            ('0', 'h_1'),
            ('r_hex_circ', 'h_1 - h_dome'),
            ('d_scr_hd', 'h_1 - h_dome'),
            ('d_scr_hd', 'h_1 + 1'),
            ('0', 'h_1 + 1'),
        ]
        dome_segs = [('A', '0', 'h_1 - R_dome', 'R_dome'), 'L', 'L', 'L', 'L']
        sk_dome = profile(body, 'SkHexDomeTop', 'XZ_Plane', dome_verts, dome_segs, v)
        revolve(body, 'DomedHexTop', sk_dome, 'V_Axis', sub=True)

    elif screw_type == 'IS':
        # 1. Revolved shank + cylindrical head with top rim chamfer (top flat face strictly at z = h_1)
        head_verts = [
            ('0', 'z_scr_end'),
            ('d_scr_shk/2', 'z_scr_end'),
            ('d_scr_shk/2', 'z_scr_bot'),
            ('d_scr_hd/2', 'z_scr_bot'),
            ('d_scr_hd/2', 'h_1 - ch_scr_top'),
            ('d_scr_hd/2 - ch_scr_top', 'h_1'),
            ('0', 'h_1'),
        ]
        sk_hd = profile(body, 'SkScrewCylHead', 'XZ_Plane', head_verts, ['L'] * len(head_verts), v)
        revolve(body, 'ScrewCylindricalHead', sk_hd, 'V_Axis', sub=False)

        # 2. Internal 6-lobe Torx drive recess pocketed downward from z = h_1 by t_torx
        torx_verts = []
        for k in range(12):
            ang = k * 30.0
            rad = 'r_torx_out' if (k % 2 == 0) else 'r_torx_in'
            ca = f'{math.cos(math.radians(ang)):.12f}'
            sa = f'{math.sin(math.radians(ang)):.12f}'
            if k == 0:
                xe, ye = rad, '0'
            elif k == 3:
                xe, ye = '0', rad
            elif k == 6:
                xe, ye = f'-{rad}', '0'
            elif k == 9:
                xe, ye = '0', f'-{rad}'
            else:
                xe, ye = f'({ca}) * {rad}', f'({sa}) * {rad}'
            torx_verts.append((xe, ye))
        sk_torx = profile(body, 'SkTorxDrive', 'XY_Plane', torx_verts, ['L'] * 12, v, zoff='h_1')
        pocket_len(body, 'InternalTorxDrive', sk_torx, 't_torx', v, reversed_dir=False)
    else:
        raise ValueError(f'Unknown screw_type: {screw_type}')


def build_pressure_spring(body, v):
    """Schematic AISI 301 helical compression spring envelope seated between lever shoulder and screw head."""
    spr_verts = [
        ('d_spr_id/2', 'z_shldr_top + 0.1'),
        ('d_spr_od/2', 'z_shldr_top + 0.1'),
        ('d_spr_od/2', 'z_scr_bot - 0.1'),
        ('d_spr_id/2', 'z_scr_bot - 0.1'),
    ]
    sk_spr = profile(body, 'SkPressureSpring', 'XZ_Plane', spr_verts, ['L'] * 4, v)
    revolve(body, 'PressureSpringEnvelope', sk_spr, 'V_Axis', sub=False)


# ---------------- assembly document builder ----------------
def build_doc(screw_type):
    name = f'model_{screw_type}'
    doc = App.newDocument(name)
    v = values(DEFAULT_SIZE, DEFAULT_IFACE)
    make_sheet(doc, screw_type)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    bodies = {}
    specs = [
        ('Insert', lambda b: build_insert(b, v)),
        ('LeverBody', lambda b: build_lever_body(b, v)),
        ('RetainingScrew', lambda b: build_retaining_screw(b, v, screw_type)),
        ('PressureSpring', lambda b: build_pressure_spring(b, v)),
    ]
    for bn, fn in specs:
        b = asm.newObject('PartDesign::Body', bn)
        b.Label = bn
        fn(b)
        bodies[bn] = b
        doc.recompute()

    import JointObject

    # Ground the Insert (mounting interface to mating shaft/stud)
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['Insert'])
    gj.Label = 'Grounded_Insert'
    ins = bodies['Insert']

    def add_joint(label, typ, b2):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(typ))
        j.Label = label
        j.Proxy.setJointConnectors(j, [[ins, ['', '']], [b2, ['', '']]])
        return j

    add_joint('Fixed_Screw_in_Insert', 'Fixed', bodies['RetainingScrew'])
    add_joint('Fixed_Spring_in_Insert', 'Fixed', bodies['PressureSpring'])

    cyl = add_joint('Cylindrical_Lift_h4', 'Cylindrical', bodies['LeverBody'])
    cyl.EnableLengthMin = True
    cyl.EnableLengthMax = True
    cyl.LengthMin = 0.0
    cyl.LengthMax = v['h_4']
    cyl.setExpression('.LengthMin', '0')
    cyl.setExpression('.LengthMax', 'Sheet.h_4')
    if 'EnableAngleMin' in cyl.PropertiesList:
        cyl.EnableAngleMin = False
    if 'EnableAngleMax' in cyl.PropertiesList:
        cyl.EnableAngleMax = False

    doc.recompute()
    asm.solve()
    doc.recompute()

    out_path = os.path.join(HERE, name + '.FCStd')
    doc.saveAs(out_path)
    return doc


# ---------------- variant & dimension_map exporter ----------------
def sheet_vals(sh):
    out = {}
    for k in ALL_ALIAS_NAMES:
        x = sh.get(k)
        out[k] = float(x.Value if hasattr(x, 'Value') else x)
    return out


def bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def set_selectors(doc, size, iface, screw_type):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B3', iface)
    sh.set('B4', screw_type)
    doc.recompute()
    asm = doc.getObject('Assembly')
    doc.getObject('LeverBody').Placement = App.Placement()
    asm.solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size, iface, screw_type, bad)


def lift_lever(doc, stroke_h4):
    """Move Cylindrical_Lift_h4 joint to disengaged lifted state (+h4 along +Z) and re-solve."""
    lb = doc.getObject('LeverBody')
    asm = doc.getObject('Assembly')
    lb.Placement = App.Placement(V(0, 0, stroke_h4), App.Rotation())
    rc = asm.solve()
    doc.recompute()
    got = lb.Placement.Base.z
    assert abs(got - stroke_h4) < 1e-3, (stroke_h4, got)
    return rc


def build_dims_entry(v, row):
    _, l1, iface, kind, d1, d2, d_bore, d3, d4, h1, h2, h3, h4, t_val = row
    bore_sym = 'd1' if kind == 'thread' else 'd2'
    L = []

    def add(sym, view, p1, p2, val, dkind='length', state='engaged'):
        L.append({
            'symbol': sym, 'view': view, 'kind': dkind, 'state': state,
            'p1': p1, 'p2': p2, 'table_value': val,
        })

    add('l1', 'elevation', [0.0, 0.0, v['z_tip_c']], [l1, 0.0, v['z_tip_c']], float(l1))
    add(bore_sym, 'section', [-d_bore / 2.0, 0.0, 0.0], [d_bore / 2.0, 0.0, 0.0], float(d_bore), 'diameter')
    add('d3', 'elevation', [-d3 / 2.0, 0.0, h2 / 2.0], [d3 / 2.0, 0.0, h2 / 2.0], float(d3), 'diameter')
    add('d4', 'elevation', [-d4 / 2.0, 0.0, h2], [d4 / 2.0, 0.0, h2], float(d4), 'diameter')
    add('h1', 'elevation', [0.0, 0.0, 0.0], [0.0, 0.0, h1], float(h1))
    add('h2', 'elevation', [0.0, 0.0, 0.0], [0.0, 0.0, h2], float(h2))
    add('h3', 'elevation', [v['x_tip_c'], 0.0, 0.0], [v['x_tip_c'], 0.0, h3], float(h3))
    add('t', 'section', [d_bore / 2.0, 0.0, 0.0], [d_bore / 2.0, 0.0, t_val], float(t_val))
    L.append({
        'symbol': 'h4', 'view': 'elevation', 'kind': 'stroke',
        'state': {'joint': 'Cylindrical_Lift_h4', 'value_mm': float(h4)},
        'p1': [v['x_tip_c'], 0.0, h3], 'p2': [v['x_tip_c'], 0.0, h3 + h4],
        'table_value': float(h4),
        'reason': 'axial lift stroke of Cylindrical_Lift_h4 (LengthMin=0, LengthMax=h4); lifted variant exported at +h4',
    })
    L.append({
        'symbol': '20 deg', 'view': 'elevation', 'kind': 'angle', 'state': 'engaged',
        'p1': [v['x_u0'], 0.0, v['z_u0']], 'p2': [v['x_u1'], 0.0, v['z_u1']],
        'table_value': LEVER_OFFSET_DEG,
    })
    return L


def export_all():
    os.makedirs(os.path.join(HERE, 'variants'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'components'), exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}

    for screw_type in TYPES:
        doc_name = f'model_{screw_type}'
        doc = App.openDocument(os.path.join(HERE, doc_name + '.FCStd'))
        sh = doc.getObject('Sheet')

        for row in CATALOG_ROWS:
            unit_sys, l1, iface, kind, d1, d2, d_bore, d3, d4, h1, h2, h3, h4, t_val = row
            set_selectors(doc, l1, iface, screw_type)
            v = sheet_vals(sh)

            desig = part_designation(l1, iface, screw_type)
            stem = variant_stem(l1, iface, screw_type)
            sel = {'Size': l1, 'Interface': iface, 'Type': screw_type}

            # Engaged state STEP
            Import.export(bodies_of(doc), os.path.join(HERE, 'variants', stem + '.step'))
            index[stem + '.step'] = {
                'designation': desig,
                'document': doc_name + '.FCStd',
                'selectors': sel,
                'unit_system': unit_sys,
                'interface_kind': kind,
                'state': 'engaged (axial 0)',
            }
            dmap['sizes'][stem] = build_dims_entry(v, row)

            # Component STLs for default configuration
            if l1 == DEFAULT_SIZE and iface == DEFAULT_IFACE:
                comp_dir = os.path.join(HERE, 'components') if screw_type == 'AS' else os.path.join(HERE, 'components', 'IS')
                os.makedirs(comp_dir, exist_ok=True)
                for b in bodies_of(doc):
                    Mesh.export([b], os.path.join(comp_dir, b.Label + '.stl'))

            # Disengaged (lifted +h4) state STEP
            lift_lever(doc, v['h_4'])
            lifted_stem = stem + '__lift_h4'
            Import.export(bodies_of(doc), os.path.join(HERE, 'variants', lifted_stem + '.step'))
            index[lifted_stem + '.step'] = {
                'designation': desig,
                'document': doc_name + '.FCStd',
                'selectors': sel,
                'unit_system': unit_sys,
                'interface_kind': kind,
                'state': {'joint': 'Cylindrical_Lift_h4', 'value_mm': v['h_4']},
                'note': 'lever body lifted axially upward by stroke h4 along +Z to disengage serrations',
            }

            # Reset to engaged state
            doc.getObject('LeverBody').Placement = App.Placement()
            doc.getObject('Assembly').solve()

        set_selectors(doc, DEFAULT_SIZE, DEFAULT_IFACE, screw_type)
        App.closeDocument(doc.Name)

    dmap['motions'] = [
        {
            'name': 'h4 (axial lift disengagement stroke)',
            'joint': 'Cylindrical_Lift_h4',
            'kind': 'length',
            'min': 0.0,
            'max': 'per size: h4',
            'per_size': {str(r[0]): r[6] for r in BODY_SIZES},
            'source': 'pdf_pages/page-2.png column h4 "Stroke"; drawing.png main elevation dash-dot outline',
        },
        {
            'name': 'repositioning rotation about hub axis (while lifted at +h4)',
            'joint': 'Cylindrical_Lift_h4',
            'kind': 'angle',
            'min': 0.0,
            'max': 360.0,
            'source': 'pdf_pages/page-1.png product description; continuous 360 deg while disengaged',
        },
    ]
    index['_notes'] = (
        'GN 300.5 Adjustable Levers (Tapped or Plain Bore Type): 41 catalog rows '
        '(22 Metric + 19 Inch) x 2 Types (AS external hex, IS internal Torx) = 82 part numbers, '
        'exported in both engaged (0) and disengaged lifted (+h4) states.'
    )

    with open(os.path.join(HERE, 'variants', 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w', encoding='utf-8') as f:
        json.dump(dmap, f, indent=1)
    print(f'EXPORTED {len(index) - 1} STEP files and dimension_map.json')


# ---------------- entry point ----------------
def main():
    if '--check-invariants' in sys.argv:
        check_invariants()
        return

    check_invariants()
    if not HAS_FREECAD:
        raise RuntimeError(
            'FreeCAD Python modules not available. Run with `freecadcmd build.py` '
            'to build .FCStd/STEP files, or `python3 build.py --check-invariants` in plain Python.'
        )

    if MODE in ('build', 'all'):
        for screw_type in TYPES:
            doc = build_doc(screw_type)
            bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', doc.Name, 'bad:', bad)
            assert not bad, (doc.Name, bad)
            App.closeDocument(doc.Name)

    if MODE in ('export', 'all'):
        export_all()


if __name__ in ('__main__', 'build') or HAS_FREECAD:
    main()

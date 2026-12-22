#!/usr/bin/env python3
"""
GN 237 Heavy-Duty Hinges (Zinc die-cast ZD, Stainless steel NI / A4, Aluminum AL) - FreeCAD 1.1 library entry generator.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verify table, math, and geometry invariants
  freecadcmd build.py                   # Build model.FCStd (Type A) & model_TypeC.FCStd (Type C), export variants/*.step, variants/index.json, dimension_map.json
  GN_MODE=build freecadcmd build.py     # Build FCStd documents only
  GN_MODE=export freecadcmd build.py    # Export from existing FCStd documents only

Coordinate system (main flat-open 0-deg pose):
  Z = 0          Flat continuous mounting back face (flush against door and frame)
  +Z             Barrel-protruding (exposed front) side:
                   - Type A: DIN 7991 90-deg conical countersinks open on Z = h2; cylindrical bores d2 exit Z = 0
                   - Outer leaf front edges beveled on +Z side
  -Z             Type C threaded studs (d1, length l4) protrude perpendicular from flat mounting face Z = 0 into -Z
  Y              Hinge pin axis direction (length l2, centered at Y = 0)
  X              Width across both leaves (l1, centered at X = 0)
                   HingeLeaf1 (right, grounded): X in [x_wing_in, +l1/2], knuckles 1 and 3 from +Y (top to bottom viewed from +Z)
                   HingeLeaf2 (left, moving):    X in [-l1/2, -x_wing_in], knuckles 2 and 4 from +Y
  Pivot axis     Line (X = 0, Z = z_pin = h3) parallel to +Y
  Revolute range 270 deg total from flat-open (0 deg):
                   -90 deg (toward flat mounting back face -Z) to +180 deg (toward barrel-protruding front face +Z, folded height h4 = 2*h3)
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

# ---------------- catalog table (family.json / pdf_pages/page-1.png Metric table, mm) ----------------
FAMILY = 'GN 237'
SIZES_TYPE_A = ['30-30', '40-40', '50-50', '60-60']
SIZES_TYPE_C = ['40-40', '50-50', '60-60']
MATERIALS_TYPE_A = ['ZD', 'NI', 'A4', 'AL']
MATERIALS_TYPE_C = ['ZD', 'NI']
DEFAULT_SIZE = '40-40'
DEFAULT_MATERIAL = 'ZD'

FINISHES_BY_MATERIAL = {
    'ZD': ['SW', 'SR', 'CR'],
    'NI': ['GS'],
    'A4': ['GS'],
    'AL': ['EL'],
}

# Master catalog table (one row per square hinge size l1 x l2)
TABLE = [
    {
        'size_code': '30-30',
        'l1': 30.0,
        'l2': 30.0,
        'd1_nom': None,
        'd1': None,
        'd2': 4.3,
        'd3': 3.0,
        'h1': 7.5,
        'h2': 4.0,
        'h3': 4.3,
        'h4': 8.6,
        'l3_ZD': 10.7,
        'l3_NI_A4_AL': 10.7,
        'l4_ZD': None,
        'l4_NI': None,
        'm1': 18.0,
        'm2': 18.0,
        'D_csk': 8.4,   # DIN 7991 M4 90-deg countersink outer diameter (standard clearance)
        'screw_din7991': 'M4',
        'materials_type_A': ['ZD', 'NI', 'A4', 'AL'],
        'materials_type_C': [],
    },
    {
        'size_code': '40-40',
        'l1': 40.0,
        'l2': 40.0,
        'd1_nom': 'M5',
        'd1': 5.0,
        'd2': 5.3,
        'd3': 4.0,
        'h1': 9.0,
        'h2': 5.0,
        'h3': 5.5,
        'h4': 11.0,
        'l3_ZD': 14.0,
        'l3_NI_A4_AL': 16.0,
        'l4_ZD': 12.0,
        'l4_NI': 11.0,
        'm1': 25.0,
        'm2': 25.0,
        'D_csk': 10.4,  # DIN 7991 M5 90-deg countersink outer diameter (standard clearance)
        'screw_din7991': 'M5',
        'materials_type_A': ['ZD', 'NI', 'A4', 'AL'],
        'materials_type_C': ['ZD', 'NI'],
    },
    {
        'size_code': '50-50',
        'l1': 50.0,
        'l2': 50.0,
        'd1_nom': 'M6',
        'd1': 6.0,
        'd2': 6.4,
        'd3': 6.0,
        'h1': 11.5,
        'h2': 6.0,
        'h3': 6.5,
        'h4': 13.0,
        'l3_ZD': 18.5,
        'l3_NI_A4_AL': 21.0,
        'l4_ZD': 12.0,
        'l4_NI': 13.0,
        'm1': 30.0,
        'm2': 30.0,
        'D_csk': 12.4,  # DIN 7991 M6 90-deg countersink outer diameter (standard clearance)
        'screw_din7991': 'M6',
        'materials_type_A': ['ZD', 'NI', 'A4', 'AL'],
        'materials_type_C': ['ZD', 'NI'],
    },
    {
        'size_code': '60-60',
        'l1': 60.0,
        'l2': 60.0,
        'd1_nom': 'M8',
        'd1': 8.0,
        'd2': 8.3,
        'd3': 8.0,
        'h1': 15.0,
        'h2': 8.0,
        'h3': 8.5,
        'h4': 17.0,
        'l3_ZD': 21.5,
        'l3_NI_A4_AL': 26.0,
        'l4_ZD': 14.0,
        'l4_NI': 17.0,
        'm1': 36.0,
        'm2': 36.0,
        'D_csk': 16.4,  # DIN 7991 M8 90-deg countersink outer diameter (standard clearance)
        'screw_din7991': 'M8',
        'materials_type_A': ['ZD', 'NI', 'A4', 'AL'],
        'materials_type_C': ['ZD', 'NI'],
    },
]

# Spreadsheet alias for each catalog symbol (l1, d1, h1, m1 ... collide with cell addresses in FreeCAD)
SYM_ALIAS_A = {
    'l1': 'l_1',
    'l2': 'l_2',
    'd2': 'd_2',
    'd3': 'd_3',
    'h1': 'h_1',
    'h2': 'h_2',
    'h3': 'h_3',
    'h4': 'h_4',
    'l3': 'l_3',
    'm1': 'm_1',
    'm2': 'm_2',
    'D_csk': 'D_csk',
}
SYM_ALIAS_C = {
    'l1': 'l_1',
    'l2': 'l_2',
    'd1': 'd_1',
    'd3': 'd_3',
    'h1': 'h_1',
    'h2': 'h_2',
    'h3': 'h_3',
    'h4': 'h_4',
    'l3': 'l_3',
    'l4': 'l_4',
    'm1': 'm_1',
    'm2': 'm_2',
}

TCOL_A = {
    'size_code': 'A',
    'l1': 'B',
    'l2': 'C',
    'd2': 'D',
    'd3': 'E',
    'h1': 'F',
    'h2': 'G',
    'h3': 'H',
    'h4': 'I',
    'l3_ZD': 'J',
    'l3_NI_A4_AL': 'K',
    'm1': 'L',
    'm2': 'M',
    'D_csk': 'N',
    'screw_din7991': 'O',
}
TCOL_C = {
    'size_code': 'A',
    'l1': 'B',
    'l2': 'C',
    'd1': 'D',
    'd3': 'E',
    'h1': 'F',
    'h2': 'G',
    'h3': 'H',
    'h4': 'I',
    'l3_ZD': 'J',
    'l3_NI_A4_AL': 'K',
    'l4_ZD': 'L',
    'l4_NI': 'M',
    'm1': 'N',
    'm2': 'O',
    'd1_nom': 'P',
}

DIM_ROWS_A = [
    ('l1 (overall width flat-open 0 deg)', 'l_1', 'l1'),
    ('l2 (overall length along pin axis)', 'l_2', 'l2'),
    ('d2 (Type A mounting through-bore diameter)', 'd_2', 'd2'),
    ('d3 (hinge pin diameter)', 'd_3', 'd3'),
    ('h1 (overall height flat-open, back face to barrel crest)', 'h_1', 'h1'),
    ('h2 (leaf plate thickness)', 'h_2', 'h2'),
    ('h3 (flat mounting face to pivot axis)', 'h_3', 'h3'),
    ('h4 (folded stack height at 180 deg, +0.5/0 mm)', 'h_4', 'h4'),
    ('l3 (flat leaf bearing width; differs ZD vs NI/A4/AL)', 'l_3', 'l3_mat'),
    ('m1 (mounting hole spacing across leaves)', 'm_1', 'm1'),
    ('m2 (mounting hole spacing along pin axis)', 'm_2', 'm2'),
    ('D_csk (DIN 7991 90-deg countersink outer diameter, assumed)', 'D_csk', 'D_csk'),
]

DIM_ROWS_C = [
    ('l1 (overall width flat-open 0 deg)', 'l_1', 'l1'),
    ('l2 (overall length along pin axis)', 'l_2', 'l2'),
    ('d1 (Type C threaded stud nominal diameter)', 'd_1', 'd1'),
    ('d3 (hinge pin diameter)', 'd_3', 'd3'),
    ('h1 (overall height flat-open, back face to barrel crest)', 'h_1', 'h1'),
    ('h2 (leaf plate thickness)', 'h_2', 'h2'),
    ('h3 (flat mounting face to pivot axis)', 'h_3', 'h3'),
    ('h4 (folded stack height at 180 deg, +0.5/0 mm)', 'h_4', 'h4'),
    ('l3 (flat leaf bearing width; differs ZD vs NI)', 'l_3', 'l3_mat'),
    ('l4 (Type C stud protruding length; differs ZD vs NI)', 'l_4', 'l4_mat'),
    ('m1 (mounting stud spacing across leaves)', 'm_1', 'm1'),
    ('m2 (mounting stud spacing along pin axis)', 'm_2', 'm2'),
]

# ---------------- derived & assumed dimensions (python syntax on sheet aliases) ----------------
DERIVED_COMMON = [
    ('z_pin', 'h_3', 'pin centerline height above flat mounting face Z=0 (gives folded height h4 = 2*h3)'),
    ('R_barrel', 'h_1 - z_pin', 'barrel protrusion half-height above pin axis so flat crest sits at Z = h1'),
    ('z_barrel_bot', 'z_pin - R_barrel', 'lowest Z of barrel exterior (> 0, clear of mounting face Z=0)'),
    ('x_wing_in', 'l_1 / 2 - l_3', 'inner X edge of leaf flat mounting face at Z=0'),
    ('x_hole', 'm_1 / 2', 'mounting hole/stud X-distance from pin axis'),
    ('y_hole', 'm_2 / 2', 'mounting hole/stud Y-distance from hinge midplane'),
    ('R_pin', 'd_3 / 2', 'hinge pin radius'),
    ('angle_min', '-90', 'revolute joint minimum angle (deg, toward flat mounting face -Z)'),
    ('angle_max', '180', 'revolute joint maximum angle (deg, toward barrel-protruding face +Z)'),
    ('sweep_deg', 'angle_max - angle_min', 'total documented swiveling range (270 deg)'),
]

DERIVED_A = DERIVED_COMMON + [
    ('R_bore', 'd_2 / 2', 'Type A through-bore radius'),
    ('R_csk', 'D_csk / 2', 'Type A 90-deg countersink outer radius on front face Z=h2'),
    ('t_csk', '(D_csk - d_2) / 2', 'Type A 90-deg countersink conical depth from front face Z=h2'),
]

DERIVED_C = DERIVED_COMMON + [
    ('R_stud', 'd_1 / 2', 'Type C threaded stud outer radius'),
]

ASSUME_COMMON = [
    ('gap_ax', '0.3', 'axial clearance gap between alternating knuckles along Y (3 gaps total, estimated)'),
    ('l_knuckle', '(l_2 - 3 * gap_ax) / 4', 'axial length of each of the 4 equal alternating knuckles'),
    ('y_k2_top', 'gap_ax / 2 + l_knuckle', 'upper Y end of knuckle 2 (HingeLeaf2 upper-mid knuckle)'),
    ('y_k3_top', '-gap_ax / 2', 'upper Y end of knuckle 3 (HingeLeaf1 lower-mid knuckle)'),
    ('w_fac', '0.30 * R_barrel', 'half-width of barrel flat crest at Z=h1 (creates 45-deg side facets)'),
    ('x_wing_top', 'max(x_wing_in, R_barrel + 1.0)', 'inner X edge of leaf front face Z=h2 (clears opposing barrel)'),
    ('c_outer', '0.15 * h_2', 'outer leaf front-edge bevel width/height on +Z side (estimated)'),
    ('pin_recess', '0.6', 'axial recess of stainless pin ends inside outer knuckles (estimated from photo)'),
    ('l_pin', 'l_2 - 2 * pin_recess', 'hinge pin overall length'),
    ('pin_bore_clear', '0.1', 'radial running clearance between pin d3 and knuckle bore (estimated)'),
    ('R_pin_bore', 'R_pin + pin_bore_clear', 'knuckle pin-bore radius'),
    ('d_recess', '0.20 * h_2', 'back-face lightening recess depth on Z=0 (estimated from drawing)'),
    ('w_recess_half', '0.22 * l_3', 'back-face lightening recess half-width in X (estimated)'),
]

ASSUME_A = ASSUME_COMMON + [
    ('y_recess', 'y_hole - R_bore - 2.0', 'back-face lightening recess half-length in Y between holes'),
]

ASSUME_C = ASSUME_COMMON + [
    ('y_recess', 'y_hole - R_stud - 2.0', 'back-face lightening recess half-length in Y between studs'),
]


def sheet_layout(hinge_type):
    """Compute Sheet row indices dynamically so the catalog table NEVER overlaps derived/assumed rows."""
    dim_rows = DIM_ROWS_A if hinge_type == 'A' else DIM_ROWS_C
    derived = DERIVED_A if hinge_type == 'A' else DERIVED_C
    assume = ASSUME_A if hinge_type == 'A' else ASSUME_C
    row_sel_hdr = 1
    row_dim_hdr = 5
    row_dim_start = 6
    row_der_hdr = row_dim_start + len(dim_rows) + 1
    row_ass_hdr = row_der_hdr + 1 + len(derived) + 1
    t0 = row_ass_hdr + 1 + len(assume) + 3
    return {
        'ROW_SELECTORS_HEADER': row_sel_hdr,
        'ROW_DIM_HEADER': row_dim_hdr,
        'ROW_DIM_START': row_dim_start,
        'ROW_DERIVED_HEADER': row_der_hdr,
        'ROW_ASSUME_HEADER': row_ass_hdr,
        'T0': t0,
    }


EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
    'max': max,
    'min': min,
}


def row_of(size_code):
    matches = [r for r in TABLE if r['size_code'] == size_code]
    if not matches:
        raise KeyError('Unknown size_code: %s' % size_code)
    return matches[0]


def values(hinge_type='A', size_code=DEFAULT_SIZE, material=DEFAULT_MATERIAL):
    r = row_of(size_code)
    if hinge_type == 'A':
        assert material in r['materials_type_A'], (hinge_type, size_code, material)
        v = {
            'l_1': r['l1'],
            'l_2': r['l2'],
            'd_2': r['d2'],
            'd_3': r['d3'],
            'h_1': r['h1'],
            'h_2': r['h2'],
            'h_3': r['h3'],
            'h_4': r['h4'],
            'l_3': r['l3_ZD'] if material == 'ZD' else r['l3_NI_A4_AL'],
            'm_1': r['m1'],
            'm_2': r['m2'],
            'D_csk': r['D_csk'],
        }
        derived, assume = DERIVED_A, ASSUME_A
    elif hinge_type == 'C':
        assert material in r['materials_type_C'], (hinge_type, size_code, material)
        v = {
            'l_1': r['l1'],
            'l_2': r['l2'],
            'd_1': r['d1'],
            'd_3': r['d3'],
            'h_1': r['h1'],
            'h_2': r['h2'],
            'h_3': r['h3'],
            'h_4': r['h4'],
            'l_3': r['l3_ZD'] if material == 'ZD' else r['l3_NI_A4_AL'],
            'l_4': r['l4_ZD'] if material == 'ZD' else r['l4_NI'],
            'm_1': r['m1'],
            'm_2': r['m2'],
        }
        derived, assume = DERIVED_C, ASSUME_C
    else:
        raise ValueError('Unknown hinge_type: %s' % hinge_type)
    for name, expr, _ in derived + assume:
        v[name] = float(eval(expr, dict(EXPR_FUNCS), dict(v)))
    return v


def ev(expr, v):
    return float(eval(expr, dict(EXPR_FUNCS), dict(v)))


def _expand_max_min(expr):
    """Convert max(a, b) / min(a, b) into FreeCAD ternary expressions ((a) > (b) ? (a) : (b))."""
    pattern = re.compile(r'\b(max|min)\(([^(),]+),([^(),]+)\)')
    while True:
        m = pattern.search(expr)
        if not m:
            break
        fn, a, b = m.group(1), m.group(2).strip(), m.group(3).strip()
        op = '>' if fn == 'max' else '<'
        repl = '((%s) %s (%s) ? (%s) : (%s))' % (a, op, b, a, b)
        expr = expr[:m.start()] + repl + expr[m.end():]
    return expr


def fc_expr(expr, hinge_type='A'):
    """Convert Python expression on sheet aliases to a FreeCAD expression on Sheet."""
    e = _expand_max_min(expr).replace('**2', '^2')
    names = set(values(hinge_type, DEFAULT_SIZE, DEFAULT_MATERIAL).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        e,
    )


def designation(material, size_code, hinge_type):
    return '%s-%s-%s-%s' % (FAMILY, material, size_code, hinge_type)


def file_stem(desig):
    return desig.replace(' ', '').replace('/', '_')


def geometric_variants():
    """Return all distinct geometric (hinge_type, size_code, material, equiv_materials) tuples."""
    out = []
    # Type A: size 30-30 has identical geometry across ZD/NI/A4/AL; sizes 40..60 differ between ZD and NI/A4/AL
    for s in SIZES_TYPE_A:
        r = row_of(s)
        if abs(r['l3_ZD'] - r['l3_NI_A4_AL']) < 1e-9:
            out.append(('A', s, 'ZD', ['ZD', 'NI', 'A4', 'AL']))
        else:
            out.append(('A', s, 'ZD', ['ZD']))
            out.append(('A', s, 'NI', ['NI', 'A4', 'AL']))
    # Type C: sizes 40..60, materials ZD and NI (both l3 and l4 differ)
    for s in SIZES_TYPE_C:
        out.append(('C', s, 'ZD', ['ZD']))
        out.append(('C', s, 'NI', ['NI']))
    return out


def dim_entries(hinge_type, v):
    """Exact 3D measurement endpoints (p1, p2) for dimension_map.json."""
    l1, l2, l3 = v['l_1'], v['l_2'], v['l_3']
    d3 = v['d_3']
    h1, h2, h3, h4 = v['h_1'], v['h_2'], v['h_3'], v['h_4']
    m1, m2 = v['m_1'], v['m_2']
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

    add('l1', 'top_left_front', [-l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, 0.0], l1)
    add('l2', 'top_left_front', [l1 / 2.0, -l2 / 2.0, 0.0], [l1 / 2.0, l2 / 2.0, 0.0], l2)
    add('l3', 'top_middle_edge', [x_wing_in, 0.0, 0.0], [l1 / 2.0, 0.0, 0.0], l3)
    add('m1', 'top_right_back', [-xh, yh, 0.0], [xh, yh, 0.0], m1)
    add('m2', 'top_right_back', [xh, -yh, 0.0], [xh, yh, 0.0], m2)
    add('d3', 'top_middle_edge', [-d3 / 2.0, 0.0, z_pin], [d3 / 2.0, 0.0, z_pin], d3, 'diameter')
    add('h1', 'top_middle_edge', [0.0, 0.0, 0.0], [0.0, 0.0, h1], h1)
    add('h2', 'top_middle_edge', [xh, 0.0, 0.0], [xh, 0.0, h2], h2)
    add('h3', 'top_middle_edge', [0.0, 0.0, 0.0], [0.0, 0.0, h3], h3)
    add('h4', 'bottom_center_swivel', [l1 / 2.0, 0.0, 0.0], [l1 / 2.0, 0.0, h4], h4,
        state={'joint': 'Revolute_Hinge', 'value_deg': 180.0})
    if hinge_type == 'A':
        d2 = v['d_2']
        add('d2', 'bottom_left_type_A', [xh - d2 / 2.0, yh, 0.0], [xh + d2 / 2.0, yh, 0.0], d2, 'diameter')
    else:
        d1, l4 = v['d_1'], v['l_4']
        add('d1', 'bottom_right_type_C', [xh - d1 / 2.0, yh, -l4], [xh + d1 / 2.0, yh, -l4], d1, 'diameter')
        add('l4', 'bottom_right_type_C', [xh, yh, 0.0], [xh, yh, -l4], l4)
    return entries


# ---------------- invariant checks (plain Python, no FreeCAD needed) ----------------
def check_invariants():
    expected_rows = [
        ('30-30', {'l1': 30.0, 'l2': 30.0, 'd2': 4.3, 'd3': 3.0, 'h1': 7.5, 'h2': 4.0, 'h3': 4.3, 'h4': 8.6, 'l3_ZD': 10.7, 'l3_NI_A4_AL': 10.7, 'm1': 18.0, 'm2': 18.0}),
        ('40-40', {'l1': 40.0, 'l2': 40.0, 'd1': 5.0, 'd2': 5.3, 'd3': 4.0, 'h1': 9.0, 'h2': 5.0, 'h3': 5.5, 'h4': 11.0, 'l3_ZD': 14.0, 'l3_NI_A4_AL': 16.0, 'l4_ZD': 12.0, 'l4_NI': 11.0, 'm1': 25.0, 'm2': 25.0}),
        ('50-50', {'l1': 50.0, 'l2': 50.0, 'd1': 6.0, 'd2': 6.4, 'd3': 6.0, 'h1': 11.5, 'h2': 6.0, 'h3': 6.5, 'h4': 13.0, 'l3_ZD': 18.5, 'l3_NI_A4_AL': 21.0, 'l4_ZD': 12.0, 'l4_NI': 13.0, 'm1': 30.0, 'm2': 30.0}),
        ('60-60', {'l1': 60.0, 'l2': 60.0, 'd1': 8.0, 'd2': 8.3, 'd3': 8.0, 'h1': 15.0, 'h2': 8.0, 'h3': 8.5, 'h4': 17.0, 'l3_ZD': 21.5, 'l3_NI_A4_AL': 26.0, 'l4_ZD': 14.0, 'l4_NI': 17.0, 'm1': 36.0, 'm2': 36.0}),
    ]
    assert len(TABLE) == 4
    for sc, exp in expected_rows:
        r = row_of(sc)
        for k, val in exp.items():
            assert abs(r[k] - val) < 1e-12, (sc, k, r[k], val)
    assert row_of('30-30')['materials_type_C'] == []

    # Verify dynamic spreadsheet row layout & zero alias collisions for both Type A and Type C
    cell_re = re.compile(r'^[A-Za-z]{1,2}[0-9]+$')
    for ht, dim_rows, derived, assume in (
        ('A', DIM_ROWS_A, DERIVED_A, ASSUME_A),
        ('C', DIM_ROWS_C, DERIVED_C, ASSUME_C),
    ):
        lay = sheet_layout(ht)
        last_assume_row = lay['ROW_ASSUME_HEADER'] + len(assume)
        assert last_assume_row < lay['T0'] - 2, (ht, last_assume_row, lay['T0'])
        all_aliases = ['Size', 'Material'] + [al for _, al, _ in dim_rows] + [n for n, _, _ in derived + assume]
        assert len(all_aliases) == len(set(all_aliases)), (ht, 'Duplicate spreadsheet alias')
        for al in all_aliases:
            assert not cell_re.match(al), (ht, 'Alias collides with cell address:', al)

    # Verify geometric, kinematic, and dimension_map invariants across EVERY valid (type, size, material)
    checked = 0
    for ht, s, mat, _ in geometric_variants():
        v = values(ht, s, mat)
        tag = (ht, s, mat)
        checked += 1

        # 1. Barrel height h1, pivot axis h3, folded height h4 = 2*h3, mounting-face clearance
        assert abs(2.0 * v['z_pin'] - v['h_4']) < 1e-9, tag
        assert abs((v['z_pin'] + v['R_barrel']) - v['h_1']) < 1e-9, tag
        assert v['R_barrel'] > v['R_pin_bore'] + 1.0, (tag, v['R_barrel'], v['R_pin_bore'])
        assert v['z_barrel_bot'] > 0.5, (tag, 'barrel protrudes past mounting plane Z=0')
        assert v['h_4'] >= 2.0 * v['h_2'] + 0.5, (tag, 'leaves collide when folded 180 deg')
        assert v['z_pin'] + v['w_fac'] > v['h_2'] + 0.5, (tag, 'barrel chamfer below leaf front face')

        # 2. Octagonal barrel corner radius clears opposing leaf wing inner edge
        R_corner = math.hypot(v['R_barrel'], v['w_fac'])
        assert v['z_pin'] - R_corner > 0.5, (tag, 'barrel corner protrudes past Z=0')
        dx = v['x_wing_top'] - v['x_wing_in']
        dy = v['h_2']
        seg_len = math.hypot(dx, dy)
        cross = abs(dx * v['z_pin'] - dy * (-v['x_wing_in']))
        dist_pin_to_wing = cross / seg_len
        assert dist_pin_to_wing > R_corner + 0.2, (tag, dist_pin_to_wing, R_corner)
        assert v['x_wing_top'] >= v['x_wing_in'] - 1e-9, tag
        assert v['x_wing_top'] >= v['R_barrel'] + 0.5, tag
        assert v['x_wing_in'] > v['w_fac'] + 1.5, tag

        # 3. 4 alternating knuckles + 3 axial gaps sum exactly to l2 and are 180-deg symmetric
        axial_sum = 4.0 * v['l_knuckle'] + 3.0 * v['gap_ax']
        assert abs(axial_sum - v['l_2']) < 1e-9, (tag, axial_sum, v['l_2'])
        assert v['l_knuckle'] > 5.0 and v['gap_ax'] > 0.0, tag
        k1 = (v['l_2'] / 2.0 - v['l_knuckle'], v['l_2'] / 2.0)           # HingeLeaf1 (+X, top)
        k2 = (v['gap_ax'] / 2.0, v['y_k2_top'])                           # HingeLeaf2 (-X, upper-mid)
        k3 = (v['y_k3_top'] - v['l_knuckle'], v['y_k3_top'])              # HingeLeaf1 (+X, lower-mid)
        k4 = (-v['l_2'] / 2.0, -v['l_2'] / 2.0 + v['l_knuckle'])          # HingeLeaf2 (-X, bottom)
        assert abs((k1[0] - k2[1]) - v['gap_ax']) < 1e-9, (tag, k1, k2)
        assert abs((k2[0] - k3[1]) - v['gap_ax']) < 1e-9, (tag, k2, k3)
        assert abs((k3[0] - k4[1]) - v['gap_ax']) < 1e-9, (tag, k3, k4)
        assert abs(k1[0] + k4[1]) < 1e-9 and abs(k2[0] + k3[1]) < 1e-9, (tag, 'not 180-deg symmetric')

        # 4. Pin length & clearance
        assert v['l_pin'] > 2.0 * v['l_knuckle'] + 2.0 * v['gap_ax'], (tag, 'pin too short')
        assert v['l_pin'] < v['l_2'], tag

        # 5. Mounting features (Type A countersunk bores / Type C studs) fit cleanly inside wings
        if ht == 'A':
            assert v['D_csk'] > v['d_2'] + 3.0, tag
            assert v['t_csk'] > 1.5 and v['t_csk'] < v['h_2'] - 1.0, (tag, v['t_csk'], v['h_2'])
            assert v['x_hole'] - v['R_csk'] > v['x_wing_top'] + 0.4, (tag, 'countersink hits inner wing edge')
            assert v['x_hole'] + v['R_csk'] < v['l_1'] / 2.0 - v['c_outer'] - 0.5, (tag, 'countersink hits outer bevel')
            assert v['y_hole'] + v['R_csk'] < v['l_2'] / 2.0 - 1.0, (tag, 'countersink hits outer Y edge')
            assert v['R_bore'] - 0.2 > 1.0, (tag, 'groove inner radius too close to axis')
        else:
            assert v['l_4'] >= 10.0, tag
            assert v['x_hole'] - v['R_stud'] > v['x_wing_in'] + 1.5, (tag, 'stud hits inner wing edge')
            assert v['x_hole'] + v['R_stud'] < v['l_1'] / 2.0 - 2.0, (tag, 'stud hits outer X edge')
            assert v['y_hole'] + v['R_stud'] < v['l_2'] / 2.0 - 2.0, (tag, 'stud hits outer Y edge')

        # 6. Back-face lightening recess stays inside leaf and between mounting features
        assert v['y_recess'] > 3.0, (tag, 'recess too short in Y')
        assert v['x_hole'] - v['w_recess_half'] > v['x_wing_in'] + 1.0, (tag, 'recess hits inner X edge')
        assert v['x_hole'] + v['w_recess_half'] < v['l_1'] / 2.0 - 1.5, (tag, 'recess hits outer X edge')
        assert v['d_recess'] > 0.4 and v['d_recess'] < 0.3 * v['h_2'], tag

        # 7. Swivel range = 270 deg (-90 to +180)
        assert abs(v['angle_min'] - (-90.0)) < 1e-9, tag
        assert abs(v['angle_max'] - 180.0) < 1e-9, tag
        assert abs(v['sweep_deg'] - 270.0) < 1e-9, tag

        # 8. Dimension map Euclidean distance verification
        for e in dim_entries(ht, v):
            if e['p1'] is not None and e['p2'] is not None:
                dist = math.sqrt(sum((b_ - a_) ** 2 for a_, b_ in zip(e['p1'], e['p2'])))
                assert abs(dist - e['table_value']) < 1e-9, (tag, e['symbol'], dist, e['table_value'])

    print('INVARIANTS OK: %d geometric variants (Type A: %d, Type C: %d), T0_A=%d, T0_C=%d, all checks passed.' % (
        checked,
        sum(1 for g in geometric_variants() if g[0] == 'A'),
        sum(1 for g in geometric_variants() if g[0] == 'C'),
        sheet_layout('A')['T0'],
        sheet_layout('C')['T0'],
    ))


# ---------------- FreeCAD 1.1 spreadsheet ----------------
def make_sheet(doc, hinge_type):
    lay = sheet_layout(hinge_type)
    T0 = lay['T0']
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'

    if hinge_type == 'A':
        rows = TABLE
        tcol = TCOL_A
        dim_rows = DIM_ROWS_A
        derived = DERIVED_A
        assume = ASSUME_A
        sym_alias = SYM_ALIAS_A
        size_hint = 'Size (l1-l2: 30-30 | 40-40 | 50-50 | 60-60)'
        mat_hint = 'Material (ZD | NI | A4 | AL)'
    else:
        rows = [r for r in TABLE if r['size_code'] in SIZES_TYPE_C]
        tcol = TCOL_C
        dim_rows = DIM_ROWS_C
        derived = DERIVED_C
        assume = ASSUME_C
        sym_alias = SYM_ALIAS_C
        size_hint = 'Size (l1-l2: 40-40 | 50-50 | 60-60)'
        mat_hint = 'Material (ZD | NI)'

    sh.set('A%d' % lay['ROW_SELECTORS_HEADER'], 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', size_hint)
    sh.set('B2', DEFAULT_SIZE)
    sh.setAlias('B2', 'Size')
    sh.set('A3', mat_hint)
    sh.set('B3', DEFAULT_MATERIAL)
    sh.setAlias('B3', 'Material')

    sh.set('A%d' % lay['ROW_DIM_HEADER'], 'CURRENT DIMENSIONS (GN 237 Type %s; catalog symbol -> cell alias; mm, deg)' % hinge_type)

    def sel_size(col):
        if hinge_type == 'A':
            return '(Size == <<30-30>> ? %s%d : (Size == <<40-40>> ? %s%d : (Size == <<50-50>> ? %s%d : %s%d)))' % (
                col, T0, col, T0 + 1, col, T0 + 2, col, T0 + 3,
            )
        return '(Size == <<40-40>> ? %s%d : (Size == <<50-50>> ? %s%d : %s%d))' % (
            col, T0, col, T0 + 1, col, T0 + 2,
        )

    r = lay['ROW_DIM_START']
    for lab, al, col_key in dim_rows:
        sh.set('A%d' % r, lab)
        if col_key == 'l3_mat':
            formula = '=(Material == <<ZD>> ? %s : %s)' % (sel_size(tcol['l3_ZD']), sel_size(tcol['l3_NI_A4_AL']))
        elif col_key == 'l4_mat':
            formula = '=(Material == <<ZD>> ? %s : %s)' % (sel_size(tcol['l4_ZD']), sel_size(tcol['l4_NI']))
        else:
            formula = '=' + sel_size(tcol[col_key])
        sh.set('B%d' % r, formula)
        sh.setAlias('B%d' % r, al)
        r += 1

    r = lay['ROW_DERIVED_HEADER']
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)')
    r += 1
    for name, expr, desc in derived:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr, hinge_type).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    r = lay['ROW_ASSUME_HEADER']
    sh.set('A%d' % r, 'ASSUMPTIONS (not numerically dimensioned in catalog; estimated)')
    r += 1
    for name, expr, desc in assume:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr, hinge_type).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    assert r <= T0 - 2, ('Catalog table overlaps assumptions rows:', r, T0)

    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 237 Type %s (mm)' % hinge_type)
    for key, col_ch in tcol.items():
        sh.set('%s%d' % (col_ch, T0 - 1), key)
    for i, row in enumerate(rows):
        for key, col_ch in tcol.items():
            val = row[key]
            sh.set('%s%d' % (col_ch, T0 + i), val if isinstance(val, str) else ('%g' % val))

    r = T0 + len(rows) + 2
    sh.set('A%d' % r, 'SPECIFICATION & MATERIAL DATA (non-geometric)')
    r += 1
    meta = [
        ('Family / Type', 'GN 237 Type %s (%s)' % (
            hinge_type,
            '2x2 countersunk bores for DIN 7991 screws' if hinge_type == 'A' else '2x2 threaded studs on flat mounting back face',
        )),
        ('Body materials', 'ZD (Zinc die-cast), NI (AISI CF-8), A4 (AISI 316L), AL (Aluminum)' if hinge_type == 'A' else 'ZD (Zinc die-cast), NI (AISI CF-8)'),
        ('Pin material', 'Stainless steel AISI 303 (ZD) or AISI 316L (NI, A4, AL)'),
        ('Finishes', 'ZD: SW/SR/CR; NI & A4: GS; AL: EL'),
        ('Swiveling range', '270 deg total (-90 deg toward flat mounting back face; +180 deg toward barrel front face)'),
        ('Mounting orientation',
         'DIN 7991 countersinks open on front (+Z, barrel-protruding) face; d2 exits flat back face Z=0'
         if hinge_type == 'A' else
         'Threaded studs (d1, length l4) protrude from flat mounting back face Z=0 into -Z (opposite barrel)'),
        ('Symbol to alias mapping', '; '.join('%s->%s' % kv for kv in sym_alias.items())),
    ]
    for k, val in meta:
        sh.set('A%d' % r, k)
        sh.set('B%d' % r, val)
        r += 1
    return sh


# ---------------- FreeCAD 1.1 sketch & PartDesign helpers ----------------
def plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def cons_point(sk, g, p, xe, ye, v, hinge_type='A'):
    """Constrain point (g, p) with evaluated numeric values BEFORE setExpression (FreeCAD 1.1 hygiene)."""
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1))
        return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, ev(xe, v)))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(xe, hinge_type))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, ev(ye, v)))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(ye, hinge_type))


def poly_sketch(body, name, role, verts, v, hinge_type='A', zoff=None):
    """Create a fully expression-constrained closed polygon sketch on an origin plane."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff, hinge_type))
    n = len(verts)
    pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]
    gs = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])) for i in range(n)]
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1], v, hinge_type)
    return sk


def circle_sketch(body, name, role, cx_expr, cy_expr, r_expr, v, hinge_type='A', zoff=None):
    """Create a fully expression-constrained single-circle sketch on an origin plane."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]
    sk.MapMode = 'FlatFace'
    if zoff is not None:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff, hinge_type))
    cx, cy, rad = ev(cx_expr, v), ev(cy_expr, v), ev(r_expr, v)
    g = sk.addGeometry(Part.Circle(V(cx, cy, 0), V(0, 0, 1), rad))
    cons_point(sk, g, 3, cx_expr, cy_expr, v, hinge_type)
    ci = sk.addConstraint(Sketcher.Constraint('Radius', g, rad))
    sk.setExpression('Constraints[%d]' % ci, fc_expr(r_expr, hinge_type))
    return sk


def pad_len(body, name, sk, len_expr, v, hinge_type='A', symmetric=False, reversed_dir=False):
    f = body.newObject('PartDesign::Pad', name)
    f.Profile = sk
    f.Length = ev(len_expr, v)
    f.setExpression('Length', fc_expr(len_expr, hinge_type))
    if symmetric:
        if 'SideType' in f.PropertiesList:
            f.SideType = 'Symmetric'
        else:
            f.Midplane = True
    if reversed_dir:
        f.Reversed = True
    sk.Visibility = False
    return f


def pocket_len(body, name, sk, len_expr, v, hinge_type='A', symmetric=False, reversed_dir=False):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk
    f.Length = ev(len_expr, v)
    f.setExpression('Length', fc_expr(len_expr, hinge_type))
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
    """Add 2 DIN 7991 90-deg countersunk mounting holes on one Type A leaf:
    - Cylindrical through-bore d2 exits flat mounting back face Z = 0.
    - 90-deg conical countersink (outer dia D_csk) opens on front (barrel-protruding) face Z = h2.
    """
    s = '' if side_sign > 0 else '-'

    # 1. Cylindrical through-bores d2
    sk_bore = body.newObject('Sketcher::SketchObject', 'SkMountBores')
    sk_bore.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_bore.MapMode = 'FlatFace'
    for ys in ('', '-'):
        cx_e, cy_e = s + 'x_hole', ys + 'y_hole'
        g = sk_bore.addGeometry(Part.Circle(V(ev(cx_e, v), ev(cy_e, v), 0), V(0, 0, 1), v['R_bore']))
        cons_point(sk_bore, g, 3, cx_e, cy_e, v, 'A')
        ci = sk_bore.addConstraint(Sketcher.Constraint('Diameter', g, v['d_2']))
        sk_bore.setExpression('Constraints[%d]' % ci, fc_expr('d_2', 'A'))
    pocket_through(body, 'MountingBores_d2', sk_bore)

    # 2. 90-deg conical countersinks opening on front face Z = h2 via PartDesign::Groove
    #    XZ_Plane normal = -Y -> AttachmentOffset.Base.z = -y_hole puts sketch at Y = +y_hole.
    for tag, zoff_e in (('Top', '-y_hole'), ('Bot', 'y_hole')):
        sk = body.newObject('Sketcher::SketchObject', 'SkCsk_' + tag)
        sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]
        sk.MapMode = 'FlatFace'
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff_e, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff_e, 'A'))

        cx_e = s + 'x_hole'
        # Right triangle with exact 45-deg hypotenuse passing through (cx + R_bore, h_2 - t_csk) and (cx + R_csk, h_2),
        # extended by 0.2 mm above Z = h_2 and 0.2 mm inside the d2 bore to eliminate coplanar grazing.
        tri = [
            (cx_e + ' + R_bore - 0.2', 'h_2 - t_csk - 0.2'),
            (cx_e + ' + R_csk + 0.2', 'h_2 + 0.2'),
            (cx_e + ' + R_bore - 0.2', 'h_2 + 0.2'),
        ]
        pts = [V(ev(x, v), ev(y, v), 0) for x, y in tri]
        gs = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 3])) for i in range(3)]
        for i in range(3):
            sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
            cons_point(sk, gs[i], 1, tri[i][0], tri[i][1], v, 'A')

        # Construction revolution axis along hole centerline X = cx_e (becomes Axis0)
        cx_val = ev(cx_e, v)
        g_ax = sk.addGeometry(Part.LineSegment(V(cx_val, 0.0, 0.0), V(cx_val, v['h_2'], 0.0)), True)
        cons_point(sk, g_ax, 1, cx_e, '0', v, 'A')
        cons_point(sk, g_ax, 2, cx_e, 'h_2', v, 'A')

        grv = body.newObject('PartDesign::Groove', 'Countersink_' + tag)
        grv.Profile = sk
        grv.ReferenceAxis = (sk, ['Axis0'])
        grv.Angle = 360.0
        sk.Visibility = False


# ---------------- component body builders ----------------
def build_hinge_leaf(body, side_sign, hinge_type, v):
    """Build one GN 237 hinge leaf (2 interlocking faceted knuckles + outer bevel + back recess + Type A countersinks).
    side_sign = +1 -> HingeLeaf1 (grounded, +X, knuckles 1 and 3 from +Y when viewed from +Z front)
    side_sign = -1 -> HingeLeaf2 (moving, -X, knuckles 2 and 4 from +Y when viewed from +Z front)
    """
    # 1. Flat leaf wing in XZ_Plane (with front-edge outer bevel c_outer), padded symmetrically along Y by l_2
    if side_sign > 0:
        wing_verts = [
            ('x_wing_in', '0'),
            ('l_1 / 2', '0'),
            ('l_1 / 2', 'h_2 - c_outer'),
            ('l_1 / 2 - c_outer', 'h_2'),
            ('x_wing_top', 'h_2'),
        ]
        # Single closed polygon combining the 3-facet barrel exterior (flat crest at Z=h1 + 45-deg side facets)
        # and the leaf-to-barrel bridge overlapping 0.5 mm into the +X wing.
        knuckle_verts = [
            ('-w_fac', 'h_1'),
            ('-R_barrel', 'z_pin + w_fac'),
            ('-R_barrel', 'z_pin - w_fac'),
            ('-w_fac', 'z_barrel_bot'),
            ('w_fac', 'z_barrel_bot'),
            ('x_wing_in', '0'),
            ('x_wing_top + 0.5', '0'),
            ('x_wing_top + 0.5', 'h_2'),
            ('x_wing_top', 'h_2'),
            ('R_barrel', 'h_2'),
            ('R_barrel', 'z_pin + w_fac'),
            ('w_fac', 'h_1'),
        ]
        # FreeCAD XZ_Plane normal = -Y -> AttachmentOffset.Base.z = zoff puts sketch at Y = -zoff,
        # and Pad(reversed_dir=False) extrudes in -Y.
        knuckle_specs = [
            ('K1', '-l_2 / 2', 'l_knuckle', False),   # Y in [l_2/2 - l_knuckle, l_2/2]
            ('K3', '-y_k3_top', 'l_knuckle', False),  # Y in [-gap_ax/2 - l_knuckle, -gap_ax/2]
        ]
    else:
        wing_verts = [
            ('-l_1 / 2', '0'),
            ('-x_wing_in', '0'),
            ('-x_wing_top', 'h_2'),
            ('-l_1 / 2 + c_outer', 'h_2'),
            ('-l_1 / 2', 'h_2 - c_outer'),
        ]
        knuckle_verts = [
            ('w_fac', 'h_1'),
            ('-w_fac', 'h_1'),
            ('-R_barrel', 'z_pin + w_fac'),
            ('-R_barrel', 'h_2'),
            ('-x_wing_top', 'h_2'),
            ('-x_wing_top - 0.5', 'h_2'),
            ('-x_wing_top - 0.5', '0'),
            ('-x_wing_in', '0'),
            ('-w_fac', 'z_barrel_bot'),
            ('w_fac', 'z_barrel_bot'),
            ('R_barrel', 'z_pin - w_fac'),
            ('R_barrel', 'z_pin + w_fac'),
        ]
        knuckle_specs = [
            ('K2', '-y_k2_top', 'l_knuckle', False),  # Y in [gap_ax/2, gap_ax/2 + l_knuckle]
            ('K4', 'l_2 / 2', 'l_knuckle', True),     # Y in [-l_2/2, -l_2/2 + l_knuckle]
        ]

    sk_wing = poly_sketch(body, 'SkWing', 'XZ_Plane', wing_verts, v, hinge_type)
    pad_len(body, 'FlatWing', sk_wing, 'l_2', v, hinge_type, symmetric=True)

    # 2. Two interlocking faceted barrel knuckles
    for tag, zoff_e, len_e, rev in knuckle_specs:
        sk_k = poly_sketch(body, 'SkKnuckle_' + tag, 'XZ_Plane', knuckle_verts, v, hinge_type, zoff=zoff_e)
        pad_len(body, 'Knuckle_' + tag, sk_k, len_e, v, hinge_type, reversed_dir=rev)

    # 3. Pin through-bore along Y at (X = 0, Z = z_pin)
    sk_pb = circle_sketch(body, 'SkPinBore', 'XZ_Plane', '0', 'z_pin', 'R_pin_bore', v, hinge_type)
    pocket_through(body, 'PinBore', sk_pb)

    # 4. Shallow back-face lightening recess on Z = 0 between the two mounting holes/studs
    cx_e = 'x_hole' if side_sign > 0 else '-x_hole'
    rec_verts = [
        (cx_e + ' - w_recess_half', '-y_recess'),
        (cx_e + ' + w_recess_half', '-y_recess'),
        (cx_e + ' + w_recess_half', 'y_recess'),
        (cx_e + ' - w_recess_half', 'y_recess'),
    ]
    sk_rec = poly_sketch(body, 'SkBackRecess', 'XY_Plane', rec_verts, v, hinge_type)
    pocket_len(body, 'BackRecess', sk_rec, 'd_recess', v, hinge_type, reversed_dir=True)

    # 5. Type A: 2 DIN 7991 90-deg countersunk mounting holes opening on front face Z = h_2
    if hinge_type == 'A':
        add_countersunk_holes(body, side_sign, v)


def build_hinge_pin(body, hinge_type, v):
    """Stainless steel cylindrical hinge pin of diameter d3, slightly recessed at both barrel ends."""
    sk_pin = circle_sketch(body, 'SkPin', 'XZ_Plane', '0', 'z_pin', 'R_pin', v, hinge_type)
    pad_len(body, 'PinShaft', sk_pin, 'l_pin', v, hinge_type, symmetric=True)


def build_threaded_stud(body, side_sign, y_sign, v):
    """Type C threaded stud (nominal diameter d1, protruding length l4 from flat mounting back face Z=0 into -Z)."""
    cx_e = 'x_hole' if side_sign > 0 else '-x_hole'
    cy_e = 'y_hole' if y_sign > 0 else '-y_hole'
    sk_stud = circle_sketch(body, 'SkStud', 'XY_Plane', cx_e, cy_e, 'R_stud', v, 'C')
    pad_len(body, 'StudShaft', sk_stud, 'l_4', v, 'C', reversed_dir=True)


# ---------------- FreeCAD 1.1 assembly document ----------------
def doc_filename(hinge_type):
    return 'model.FCStd' if hinge_type == 'A' else 'model_TypeC.FCStd'


def build_doc(hinge_type):
    doc_name = 'model' if hinge_type == 'A' else 'model_TypeC'
    doc = App.newDocument(doc_name)
    v = values(hinge_type, DEFAULT_SIZE, DEFAULT_MATERIAL)
    make_sheet(doc, hinge_type)
    doc.recompute()

    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')

    bodies = {}
    specs = [
        ('HingeLeaf1', lambda b, vv: build_hinge_leaf(b, +1, hinge_type, vv)),
        ('HingeLeaf2', lambda b, vv: build_hinge_leaf(b, -1, hinge_type, vv)),
        ('HingePin', lambda b, vv: build_hinge_pin(b, hinge_type, vv)),
    ]
    if hinge_type == 'C':
        specs.extend([
            ('Stud1_Top', lambda b, vv: build_threaded_stud(b, +1, +1, vv)),
            ('Stud1_Bot', lambda b, vv: build_threaded_stud(b, +1, -1, vv)),
            ('Stud2_Top', lambda b, vv: build_threaded_stud(b, -1, +1, vv)),
            ('Stud2_Bot', lambda b, vv: build_threaded_stud(b, -1, -1, vv)),
        ])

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

    def add_joint(label, jtype, parent_body, moving_body, offset=None, zexpr=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset
            j.Offset2 = offset
        if zexpr:
            j.setExpression('.Offset1.Base.z', zexpr)
            j.setExpression('.Offset2.Base.z', zexpr)
        j.Proxy.setJointConnectors(j, [[parent_body, ['', '']], [moving_body, ['', '']]])
        return j

    add_joint('Fixed_HingePin', 'Fixed', bodies['HingeLeaf1'], bodies['HingePin'])

    if hinge_type == 'C':
        add_joint('Fixed_Stud1_Top', 'Fixed', bodies['HingeLeaf1'], bodies['Stud1_Top'])
        add_joint('Fixed_Stud1_Bot', 'Fixed', bodies['HingeLeaf1'], bodies['Stud1_Bot'])
        add_joint('Fixed_Stud2_Top', 'Fixed', bodies['HingeLeaf2'], bodies['Stud2_Top'])
        add_joint('Fixed_Stud2_Bot', 'Fixed', bodies['HingeLeaf2'], bodies['Stud2_Bot'])

    # Revolute joint about model +Y through (0, 0, z_pin): rotate local Z by -90 deg about X -> local Z = +Y
    hinge_offset = App.Placement(V(0, 0, v['z_pin']), App.Rotation(V(1, 0, 0), -90))
    rev = add_joint('Revolute_Hinge', 'Revolute', bodies['HingeLeaf1'], bodies['HingeLeaf2'], hinge_offset, 'Sheet.z_pin')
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
    assert not bad, (hinge_type, 'Document build errors:', bad)

    out_path = os.path.join(HERE, doc_filename(hinge_type))
    doc.saveAs(out_path)
    print('BUILT', out_path, 'objects:', len(doc.Objects), 'bad:', bad)
    return doc


# ---------------- variant & dimension_map export ----------------
def bodies_of(doc):
    return [o for o in doc.Objects if o.TypeId == 'PartDesign::Body']


def _moving_bodies(doc):
    names = ('HingeLeaf2', 'Stud2_Top', 'Stud2_Bot')
    return [doc.getObject(n) for n in names if doc.getObject(n) is not None]


def set_selectors(doc, size_code, material):
    sh = doc.getObject('Sheet')
    sh.set('B2', size_code)
    sh.set('B3', material)
    doc.recompute()
    for b in _moving_bodies(doc):
        b.Placement = App.Placement()
    doc.getObject('Assembly').solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size_code, material, bad)


def pose_hinge(doc, angle_deg, z_pin):
    """Rotate HingeLeaf2 (and any attached Type C studs) about pivot axis (X=0, Z=z_pin, parallel to +Y) and re-solve."""
    pl = App.Placement(V(), App.Rotation(V(0, 1, 0), angle_deg), V(0, 0, z_pin))
    for b in _moving_bodies(doc):
        b.Placement = pl
    asm = doc.getObject('Assembly')
    rc = asm.solve()
    doc.recompute()
    leaf = doc.getObject('HingeLeaf2')
    expected_rot = App.Rotation(V(0, 1, 0), angle_deg)
    got = leaf.Placement.Rotation.Angle * 180.0 / math.pi
    got_norm = min(got, 360.0 - got)
    assert leaf.Placement.Rotation.isSame(expected_rot, 1e-2) or abs(got_norm - abs(angle_deg)) < 1e-2, (angle_deg, got)
    return rc


def export_all(docs=None):
    close_after = False
    if docs is None:
        docs = {
            'A': App.openDocument(os.path.join(HERE, doc_filename('A'))),
            'C': App.openDocument(os.path.join(HERE, doc_filename('C'))),
        }
        close_after = True

    variants_dir = os.path.join(HERE, 'variants')
    os.makedirs(variants_dir, exist_ok=True)

    index = {}
    dmap = {'sizes': {}, 'motions': []}

    for ht, size_code, mat, equiv_mats in geometric_variants():
        doc = docs[ht]
        v = values(ht, size_code, mat)
        set_selectors(doc, size_code, mat)
        desig = designation(mat, size_code, ht)
        stem = file_stem(desig)
        sel = {
            'Size': size_code,
            'Material': mat,
            'Type': ht,
        }
        doc_file = doc_filename(ht)

        # 1. Main flat-open 0-deg pose
        step_main = stem + '.step'
        Import.export(bodies_of(doc), os.path.join(variants_dir, step_main))
        index[step_main] = {
            'designation': desig,
            'document': doc_file,
            'selectors': sel,
            'equivalent_materials': equiv_mats,
            'available_finishes': {m: FINISHES_BY_MATERIAL[m] for m in equiv_mats},
            'state': 'main (flat_open_0deg, joint angle 0 deg)',
        }
        dmap['sizes'][stem] = dim_entries(ht, v)

        # 2. Folded 180 deg toward barrel-protruding front side (overall folded stack height h4 = 2*h3)
        pose_hinge(doc, v['angle_max'], v['z_pin'])
        step_folded = '%s__folded_180deg.step' % stem
        Import.export(bodies_of(doc), os.path.join(variants_dir, step_folded))
        index[step_folded] = {
            'designation': desig,
            'document': doc_file,
            'selectors': sel,
            'equivalent_materials': equiv_mats,
            'state': {'joint': 'Revolute_Hinge', 'value_deg': v['angle_max']},
            'note': 'folded 180 deg toward barrel-protruding front side (stack height h4 = %g mm)' % v['h_4'],
        }

        # 3. Swiveled -90 deg toward flat mounting back side
        pose_hinge(doc, v['angle_min'], v['z_pin'])
        step_flat = '%s__swivel_flat_-90deg.step' % stem
        Import.export(bodies_of(doc), os.path.join(variants_dir, step_flat))
        index[step_flat] = {
            'designation': desig,
            'document': doc_file,
            'selectors': sel,
            'equivalent_materials': equiv_mats,
            'state': {'joint': 'Revolute_Hinge', 'value_deg': v['angle_min']},
            'note': 'swiveled 90 deg toward flat mounting back side (total sweep 270 deg)',
        }

        # Reset to flat-open
        pose_hinge(doc, 0.0, v['z_pin'])

    # Restore default selectors before closing
    for ht, doc in docs.items():
        set_selectors(doc, DEFAULT_SIZE, DEFAULT_MATERIAL)

    dmap['motions'] = [
        {
            'name': 'hinge_swivel',
            'joint': 'Revolute_Hinge',
            'kind': 'angle',
            'min': -90.0,
            'max': 180.0,
            'total_sweep_deg': 270.0,
            'source': 'drawing.png and pdf_pages/page-1.png (Swiveling range diagram: 90 deg back / 180 deg front)',
        },
    ]
    index['_notes'] = (
        'File names = catalog designation (without finish suffix) with spaces removed. '
        '13 distinct geometric variants across Type A (model.FCStd: sizes 30-30..60-60, materials ZD vs NI/A4/AL) '
        'and Type C (model_TypeC.FCStd: sizes 40-40..60-60, materials ZD vs NI; size 30-30 and AL/A4 are Type A only). '
        'Type A DIN 7991 90-deg countersinks open on the front (+Z, barrel-protruding) face; '
        'Type C threaded studs (d1, length l4) protrude from the flat mounting back face (Z=0 into -Z). '
        'Swiveling range is 270 deg (-90 deg toward flat back face to +180 deg toward barrel front face, folded height h4 = 2*h3).'
    )

    with open(os.path.join(variants_dir, 'index.json'), 'w') as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(HERE, 'dimension_map.json'), 'w') as f:
        json.dump(dmap, f, indent=1)
    print('EXPORTED', len(index) - 1, 'STEP files -> variants/index.json & dimension_map.json')

    if close_after:
        for doc in docs.values():
            App.closeDocument(doc.Name)


# ---------------- entrypoint ----------------
def main(argv=None):
    parser = argparse.ArgumentParser(description='GN 237 FreeCAD 1.1 parametric builder')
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
        docs = {
            'A': build_doc('A'),
            'C': build_doc('C'),
        }
    if args.mode in ('export', 'all'):
        export_all(docs)
    if docs is not None:
        for doc in docs.values():
            App.closeDocument(doc.Name)
    return 0


if __name__ in ('__main__', 'build'):
    rc = main()
    if __name__ == '__main__' and not HAS_FREECAD:
        sys.exit(rc)

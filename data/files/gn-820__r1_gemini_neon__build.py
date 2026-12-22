#!/usr/bin/env python3
"""
GN 820 Horizontal Acting Toggle Clamps with Horizontal Mounting Base - FreeCAD 1.1 library entry generator.

Usage:
  python3 build.py --check-invariants   # Plain Python (no FreeCAD required): verify table, 4-bar kinematics & invariants
  freecadcmd build.py                   # Build model.FCStd, export variants/*.step, variants/index.json, dimension_map.json
  GN_MODE=build freecadcmd build.py     # Build model.FCStd only
  GN_MODE=export freecadcmd build.py    # Export from existing model.FCStd only

Coordinate system (clamped / closed 0-deg pose):
  Z = 0          Bottom flat mounting face of horizontal mounting base flanges
  +Z             Upward toward clamping bar, linkage pivots, and operating lever
  Y = 0          Vertical longitudinal symmetry plane of the clamp
  Y              Transverse direction (base width b2, centered at Y = 0; all 4 pivot axes parallel to +Y)
  X = 0          Longitudinal center of horizontal mounting base (base spans X in [-b1/2, +b1/2])
  -X             Clamping bar front tip (x_bar_tip = b1/2 - l2; where holding force F_H acts)
  +X             Operating lever and red plastic handle grip (rear tip at x_handle_end = b1/2 - l2 + l1)

4-Bar Toggle Linkage (all revolute axes parallel to +Y):
  Pivot A        Stationary front-upper base pivot (MountingBase <-> ClampingBar_U)
  Pivot B        Stationary rear-upper base pivot  (MountingBase <-> CouplingLink)
  Pivot C        Moving upper clamping-bar ear     (ClampingBar_U <-> OperatingLever)
  Pivot D        Moving lower lever tab            (OperatingLever <-> CouplingLink)
  Clamped (0 deg): Clamping bar & lever horizontal; Pivot D slightly below C-B line (over-center lock)
  Open (+90 deg):  Clamping bar rotates +90 deg about +Y (clockwise/upward to vertical);
                   Operating lever rotates ~-62.5 deg about +Y (counter-clockwise/upward)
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

# ---------------- catalog table (family.json / manufacturer.pdf Universal metric table, mm) ----------------
FAMILY = 'GN 820'
TYPES = ['M', 'MC', 'O']
MATERIALS = ['Steel', 'NI']
NI_SIZES = [25, 75, 130, 230]
TYPE_O_SIZES = [75, 130, 230, 355, 455]

# Note: For Size 25, Type O is not offered in the catalog (l4 and s2 are '-' in the table).
# Safe positive numeric placeholders (l4=24.5, s2=3.0) are stored in the spreadsheet row for Size 25
# so inactive Type-O bodies remain geometrically valid when Size=25; Type O is never exported for Size 25.
TABLE = [
    {
        'Size': 25, 'F_H': 400.0, 'a': 10.0, 'b1': 24.0, 'b2': 24.5, 'b3': 4.3,
        'd1_str': 'M4', 'd1': 4.0, 'd2': 4.3, 'h1': 23.0, 'h2': 12.0, 'h3': 7.0,
        'h4': 13.5, 'h5': 3.0, 'l1': 69.0, 'l2': 43.0, 'l3': 20.0,
        'l4': None, 'l4_sheet': 24.5, 'l5': 23.0, 'm1': 15.0, 'm2': 16.0, 'm3': 16.0,
        'r': 24.5, 's1': 1.2, 's2': None, 's2_sheet': 3.0, 'w': 4.0,
    },
    {
        'Size': 75, 'F_H': 900.0, 'a': 20.0, 'b1': 28.0, 'b2': 26.0, 'b3': 5.5,
        'd1_str': 'M5', 'd1': 5.0, 'd2': 4.5, 'h1': 37.0, 'h2': 20.0, 'h3': 11.0,
        'h4': 19.0, 'h5': 5.0, 'l1': 118.0, 'l2': 67.0, 'l3': 40.0,
        'l4': 49.5, 'l4_sheet': 49.5, 'l5': 45.0, 'm1': 13.5, 'm2': 16.0, 'm3': 19.0,
        'r': 43.0, 's1': 2.0, 's2': 4.0, 's2_sheet': 4.0, 'w': 15.0,
    },
    {
        'Size': 130, 'F_H': 1000.0, 'a': 32.0, 'b1': 36.0, 'b2': 40.0, 'b3': 6.5,
        'd1_str': 'M6', 'd1': 6.0, 'd2': 5.5, 'h1': 51.0, 'h2': 30.5, 'h3': 16.0,
        'h4': 25.5, 'h5': 14.0, 'l1': 168.0, 'l2': 92.0, 'l3': 53.0,
        'l4': 64.0, 'l4_sheet': 64.0, 'l5': 55.0, 'm1': 26.0, 'm2': 22.4, 'm3': 28.4,
        'r': 62.0, 's1': 2.5, 's2': 5.0, 's2_sheet': 5.0, 'w': 17.5,
    },
    {
        'Size': 230, 'F_H': 1700.0, 'a': 37.0, 'b1': 44.0, 'b2': 42.0, 'b3': 8.5,
        'd1_str': 'M8', 'd1': 8.0, 'd2': 6.5, 'h1': 61.5, 'h2': 36.5, 'h3': 18.0,
        'h4': 30.0, 'h5': 12.5, 'l1': 196.0, 'l2': 110.0, 'l3': 63.5,
        'l4': 78.0, 'l4_sheet': 78.0, 'l5': 68.0, 'm1': 26.0, 'm2': 26.0, 'm3': 31.5,
        'r': 72.0, 's1': 3.0, 's2': 6.0, 's2_sheet': 6.0, 'w': 20.0,
    },
    {
        'Size': 355, 'F_H': 1800.0, 'a': 58.0, 'b1': 60.0, 'b2': 56.0, 'b3': 10.4,
        'd1_str': 'M10', 'd1': 10.0, 'd2': 8.5, 'h1': 83.0, 'h2': 50.0, 'h3': 22.0,
        'h4': 37.0, 'h5': 23.5, 'l1': 270.0, 'l2': 161.0, 'l3': 96.0,
        'l4': 115.0, 'l4_sheet': 115.0, 'l5': 77.0, 'm1': 41.0, 'm2': 38.8, 'm3': 43.0,
        'r': 108.5, 's1': 3.5, 's2': 7.0, 's2_sheet': 7.0, 'w': 19.0,
    },
    {
        'Size': 455, 'F_H': 3200.0, 'a': 65.0, 'b1': 70.0, 'b2': 65.0, 'b3': 12.4,
        'd1_str': 'M12', 'd1': 12.0, 'd2': 8.5, 'h1': 98.5, 'h2': 60.0, 'h3': 26.0,
        'h4': 43.0, 'h5': 27.5, 'l1': 309.0, 'l2': 186.0, 'l3': 116.0,
        'l4': 135.0, 'l4_sheet': 135.0, 'l5': 100.0, 'm1': 41.5, 'm2': 40.0, 'm3': 43.0,
        'r': 126.0, 's1': 4.0, 's2': 10.0, 's2_sheet': 10.0, 'w': 33.0,
    },
]
SIZES = [r['Size'] for r in TABLE]
DEFAULT_SIZE = 130
DEFAULT_TYPE = 'MC'
DEFAULT_MATERIAL = 'Steel'

# Spreadsheet alias for each catalog symbol (avoids cell-address collisions like b1, d1, h1, l1, m1, s1)
DIM_ROWS = [
    ('F_H (holding capacity, N)', 'F_H', 'F_H'),
    ('a (usable U-bar slot adjustment travel, approx, mm)', 'a_travel', 'a'),
    ('b1 (horizontal mounting base longitudinal length, mm)', 'b_1', 'b1'),
    ('b2 (horizontal mounting base transverse width, mm)', 'b_2', 'b2'),
    ('b3 (U-bar clear internal slot width, mm)', 'b_3', 'b3'),
    ('d1 (spindle / screw nominal metric thread diameter, mm)', 'd_1', 'd1'),
    ('d2 (mounting slot minor width, mm)', 'd_2', 'd2'),
    ('h1 (overall height in clamped position, approx, mm)', 'h_1', 'h1'),
    ('h2 (clearance height under clamping bar, mm)', 'h_2', 'h2'),
    ('h3 (clamping bar vertical height, mm)', 'h_3', 'h3'),
    ('h4 (nut-to-nut stack height around U-bar, Type MC, mm)', 'h_4', 'h4'),
    ('h5 (max clamping height under rubber pad, Type MC, mm)', 'h_5', 'h5'),
    ('l1 (overall clamp length in clamped position, approx, mm)', 'l_1', 'l1'),
    ('l2 (clamping bar front tip to rear base edge, approx, mm)', 'l_2', 'l2'),
    ('l3 (front-most spindle centerline to front mount holes, approx, mm)', 'l_3', 'l3'),
    ('l4 (max weldable clasp reach to front mount holes, Type O, mm)', 'l_4', 'l4_sheet'),
    ('l5 (overall spindle assembly GN 708.1 length, Type MC, mm)', 'l_5', 'l5'),
    ('m1 (longitudinal mounting slot pitch, mm)', 'm_1', 'm1'),
    ('m2 (inner transverse mounting slot center spacing, mm)', 'm_2', 'm2'),
    ('m3 (outer transverse mounting slot center spacing, mm)', 'm_3', 'm3'),
    ('r (clamping bar lever arm: front tip to Pivot A, mm)', 'r_arm', 'r'),
    ('s1 (horizontal mounting base sheet-metal thickness, mm)', 's_1', 's1'),
    ('s2 (solid clamping bar thickness, Type O, mm)', 's_2', 's2_sheet'),
    ('w (vertical spindle adjustment range above upper nut, Type MC, mm)', 'w_adj', 'w'),
]

TABLE_COLS = [
    ('Size', 'A', 'Size'),
    ('F_H', 'B', 'F_H'),
    ('a', 'C', 'a'),
    ('b1', 'D', 'b1'),
    ('b2', 'E', 'b2'),
    ('b3', 'F', 'b3'),
    ('d1', 'G', 'd1'),
    ('d2', 'H', 'd2'),
    ('h1', 'I', 'h1'),
    ('h2', 'J', 'h2'),
    ('h3', 'K', 'h3'),
    ('h4', 'L', 'h4'),
    ('h5', 'M', 'h5'),
    ('l1', 'N', 'l1'),
    ('l2', 'O', 'l2'),
    ('l3', 'P', 'l3'),
    ('l4', 'Q', 'l4_sheet'),
    ('l5', 'R', 'l5'),
    ('m1', 'S', 'm1'),
    ('m2', 'T', 'm2'),
    ('m3', 'U', 'm3'),
    ('r', 'V', 'r'),
    ('s1', 'W', 's1'),
    ('s2', 'X', 's2_sheet'),
    ('w', 'Y', 'w'),
]
TCOL = {row_key: col_ch for _, col_ch, row_key in TABLE_COLS}

# ---------------- derived & assumed dimensions (Python expressions on sheet aliases) ----------------
# Note: `is_25` is a 1/0 flag (=Size == 25 ? 1 : 0) allowing clean arithmetic without ternary translation.
DERIVED = [
    ('x_base_front', '-b_1 / 2', 'front (left) edge of horizontal mounting base'),
    ('x_base_rear', 'b_1 / 2', 'rear (right) edge of horizontal mounting base'),
    ('x_hole_front', '-m_1 / 2', 'front mounting hole centerline X'),
    ('x_hole_rear', 'm_1 / 2', 'rear mounting hole centerline X'),
    ('y_slot_c', '(m_2 + m_3) / 4', 'transverse center Y of mounting slots'),
    ('r_slot', 'd_2 / 2 - 0.01', 'mounting slot corner arc radius (exact total width d2)'),
    ('hx_slot', 'is_25 * 0.81 + (1 - is_25) * 0.01', 'half straight X-segment of mounting slot (1.6 mm elong on Size 25)'),
    ('hy_slot', 'is_25 * 0.01 + (1 - is_25) * ((m_3 - m_2) / 4 + 0.01)', 'half straight Y-segment of mounting slot'),
    ('x_bar_tip', 'b_1 / 2 - l_2', 'front tip X of clamping bar (from l2 and rear base edge)'),
    ('x_handle_end', 'x_bar_tip + l_1', 'rear tip X of red plastic handle grip (from l1)'),
    ('x_A', 'x_bar_tip + r_arm', 'Pivot A (Base - Clamping bar) X coordinate (from r)'),
    ('z_A', 'h_2 + 0.50 * h_3', 'Pivot A Z coordinate (clamping bar vertical mid-height)'),
    ('x_spindle_front', 'x_hole_front - l_3', 'front-most spindle centerline X in U-bar slot (from l3)'),
    ('x_spindle_rear', 'x_spindle_front + a_travel', 'rear-most spindle centerline X in U-bar slot (from a)'),
    ('x_clasp', 'x_hole_front - l_4', 'Type O weldable clasp centerline X at max reach (from l4)'),
    ('L_link', 'x_base_rear - x_A', 'characteristic 4-bar linkage scale (Pivot A to rear base edge)'),
    ('x_B', 'x_A + 0.70 * L_link', 'Pivot B (Base - Coupling link) X coordinate'),
    ('z_B', 'z_A - 0.08 * L_link', 'Pivot B Z coordinate'),
    ('x_C', 'x_A', 'Pivot C (Clamping bar - Operating lever) X coordinate'),
    ('z_C', 'z_A + 0.25 * L_link', 'Pivot C Z coordinate (above Pivot A in clamped pose)'),
    ('x_D', 'x_A + 0.385 * L_link', 'Pivot D (Operating lever - Coupling link) X coordinate'),
    ('z_D', 'z_A + 0.043 * L_link', 'Pivot D Z coordinate (slightly below C-B line for over-center lock)'),
    ('L_AC', 'sqrt((x_C - x_A)**2 + (z_C - z_A)**2)', '4-bar rocker length A-C'),
    ('L_CD', 'sqrt((x_D - x_C)**2 + (z_D - z_C)**2)', '4-bar coupler length C-D'),
    ('L_BD', 'sqrt((x_D - x_B)**2 + (z_D - z_B)**2)', '4-bar rear rocker length B-D'),
    ('z_bar_top', 'h_2 + h_3', 'top edge Z of clamping bar in clamped pose'),
    ('z_nut_top', 'h_2 + (h_3 + h_4) / 2', 'top face Z of upper hex nut on Type MC spindle'),
    ('z_nut_bot', 'h_2 - (h_4 - h_3) / 2', 'bottom face Z of lower hex nut on Type MC spindle'),
    ('z_stud_top', 'h_5 + l_5', 'top end Z of threaded spindle at highest position (h5 max)'),
    ('h_pad', '(z_nut_bot - h_5) * 0.72', 'chloroprene rubber thrust pad height'),
    ('z_pad_top', 'h_5 + h_pad', 'top face Z of rubber thrust pad'),
]

ASSUME = [
    ('gap_y', '0.10', 'transverse running clearance between adjacent stamped links (mm)'),
    ('y_clevis_out', 'b_3 / 2 - gap_y', 'outer Y of vertical mounting base clevis wall (inside U-bar)'),
    ('y_clevis_in', 'y_clevis_out - s_1', 'inner Y of vertical mounting base clevis wall (thickness s1)'),
    ('t_link', '2 * (y_clevis_in - gap_y) * 0.78', 'thickness of central coupling link (clears clevis walls)'),
    ('t_ubar', '0.85 * s_1', 'side wall thickness of U-bar clamping arm'),
    ('y_ubar_in', 'b_3 / 2', 'inner Y of U-bar side wall (exact catalog b3/2)'),
    ('y_ubar_out', 'y_ubar_in + t_ubar', 'outer Y of U-bar side wall'),
    ('y_lever_in', 'y_ubar_out + gap_y', 'inner Y of operating lever channel side walls'),
    ('t_lever', '0.80 * s_1', 'sheet-metal thickness of operating lever walls'),
    ('y_lever_out', 'y_lever_in + t_lever', 'outer Y of operating lever channel side walls'),
    ('r_pin', '0.075 * L_link', 'pivot bearing pin / rivet radius'),
    ('r_ear', 'h_1 - z_C', 'ear crest margin above Pivot C (reaches exact Z = h1)'),
    ('r_boss_B', '0.16 * L_link', 'rear base clevis ear radius around Pivot B'),
    ('r_link_end', '0.13 * L_link', 'coupling link end half-width around Pivots B and D'),
    ('t_nose', 's_1', 'folded front nose bridge thickness of U-bar (clears front spindle)'),
    ('z_lever_top', 'z_C + 0.55 * r_ear', 'top Z of horizontal operating lever shank'),
    ('h_lever_shank', '0.52 * h_3', 'vertical height of horizontal operating lever shank'),
    ('z_lever_bot', 'z_lever_top - h_lever_shank', 'bottom Z of horizontal operating lever shank'),
    ('x_grip_start', 'x_base_rear + 0.25 * (x_handle_end - x_base_rear)', 'front X of red plastic handle grip'),
    ('x_lever_end', 'x_handle_end - 0.12 * (x_handle_end - x_grip_start)', 'rear X of steel lever tang inside grip'),
    ('w_grip', '2 * (y_lever_out + 0.70 * s_1)', 'transverse width of red plastic handle grip'),
    ('h_grip_up', '0.35 * h_lever_shank', 'grip wall thickness above lever shank'),
    ('h_grip_dn', '0.45 * h_lever_shank', 'grip wall thickness below lever shank'),
    ('t_washer', '0.35 * (h_4 - h_3) / 2', 'flanged washer GN 898 plate thickness'),
    ('w_washer', '2 * y_ubar_out + 1.2 * s_1', 'flanged washer transverse width'),
    ('l_washer', '1.8 * d_1', 'flanged washer longitudinal length'),
    ('r_nut', '0.92 * d_1', 'hex nut circumradius (~1.6 * d1 across flats / sqrt(3))'),
    ('r_pad', '0.95 * d_1', 'rubber thrust pad radius'),
    ('r_clasp_out', 'd_1 / 2 + 0.55 * s_2', 'Type O weldable clasp outer radius'),
]

# Compute catalog table start row T0 dynamically so it NEVER overlaps selectors/dims/derived/assumptions!
ROW_DIM_START = 7
ROW_IS25 = ROW_DIM_START + len(DIM_ROWS) + 1
ROW_DERIVED_HDR = ROW_IS25 + 2
ROW_DERIVED_START = ROW_DERIVED_HDR + 1
ROW_ASSUME_HDR = ROW_DERIVED_START + len(DERIVED) + 1
ROW_ASSUME_START = ROW_ASSUME_HDR + 1
T0 = ROW_ASSUME_START + len(ASSUME) + 4  # table data starts cleanly below all assumptions

EXPR_FUNCS = {
    'sqrt': math.sqrt,
    'sin': lambda a: math.sin(math.radians(a)),
    'cos': lambda a: math.cos(math.radians(a)),
    'tan': lambda a: math.tan(math.radians(a)),
}


def row_of(size):
    matches = [r for r in TABLE if r['Size'] == size]
    if not matches:
        raise KeyError('Unknown Size: %s' % size)
    return matches[0]


def valid_types_for(size):
    return ['M', 'MC'] if size == 25 else ['M', 'MC', 'O']


def values(size=DEFAULT_SIZE):
    r = row_of(size)
    v = {'Size': float(r['Size']), 'is_25': 1.0 if r['Size'] == 25 else 0.0}
    for _, al, key in DIM_ROWS:
        v[al] = float(r[key])
    for name, expr, _ in DERIVED + ASSUME:
        v[name] = float(eval(expr, dict(EXPR_FUNCS), dict(v)))
    return v


def ev(expr, v):
    return float(eval(expr, dict(EXPR_FUNCS), dict(v)))


def fc_expr(expr):
    """Convert Python expression on sheet aliases to a FreeCAD expression referencing Sheet."""
    e = expr.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE).keys())
    return re.sub(
        r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
        lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1),
        e,
    )


def designation(size, typ, material=DEFAULT_MATERIAL):
    if material == 'NI':
        return '%s-%d-%s-NI' % (FAMILY, size, typ)
    return '%s-%d-%s' % (FAMILY, size, typ)


def file_stem(desig):
    return desig.replace(' ', '').replace('/', '_')


# ---------------- 4-bar linkage analytical kinematics ----------------
def solve_4bar(v, theta_bar_deg):
    """
    Solve planar 4-bar linkage (A, B, C, D) in XZ plane for a given clamping bar rotation
    theta_bar_deg about +Y around Pivot A (0 deg = clamped horizontal, +90 deg = open vertical).

    Returns dict with:
      C: (cx, cz), D: (dx, dz),
      theta_bar_deg, theta_lever_deg, theta_link_deg (all rotations about +Y),
      lever_origin_shift: (tx, tz) for rigid transform about origin,
      trans_angle_deg: transmission angle at Pivot D,
      over_center_dist: signed perp distance of D from C->B (< 0 = over-center locked).
    """
    xA, zA = v['x_A'], v['z_A']
    xB, zB = v['x_B'], v['z_B']
    xC0, zC0 = v['x_C'], v['z_C']
    xD0, zD0 = v['x_D'], v['z_D']
    L_CD = v['L_CD']
    L_BD = v['L_BD']

    th = math.radians(theta_bar_deg)
    ct, st = math.cos(th), math.sin(th)
    # Right-hand rotation about +Y: x' = x*cos + z*sin, z' = -x*sin + z*cos
    dx_AC, dz_AC = xC0 - xA, zC0 - zA
    xC = xA + dx_AC * ct + dz_AC * st
    zC = zA - dx_AC * st + dz_AC * ct

    dist_CB = math.hypot(xB - xC, zB - zC)
    if dist_CB >= L_CD + L_BD - 1e-9 or dist_CB <= abs(L_CD - L_BD) + 1e-9:
        raise ValueError('4-bar linkage cannot assemble at theta=%.2f deg (dist_CB=%.4f)' % (theta_bar_deg, dist_CB))

    if abs(theta_bar_deg) < 1e-9:
        xD, zD = xD0, zD0
    else:
        a = (L_CD ** 2 - L_BD ** 2 + dist_CB ** 2) / (2.0 * dist_CB)
        h = math.sqrt(max(0.0, L_CD ** 2 - a ** 2))
        mx = xC + a * (xB - xC) / dist_CB
        mz = zC + a * (zB - zC) / dist_CB
        rx = -(zB - zC) / dist_CB * h
        rz = (xB - xC) / dist_CB * h
        c1 = (mx + rx, mz + rz)
        c2 = (mx - rx, mz - rz)
        # In the open branch (after crossing over-center), Pivot D is above the C->B line (larger Z)
        xD, zD = c1 if c1[1] > c2[1] else c2

    # Compute rotation angles about +Y (in XZ, +Y rotation decreases atan2(z, x))
    ang_CD0 = math.atan2(zD0 - zC0, xD0 - xC0)
    ang_CD = math.atan2(zD - zC, xD - xC)
    theta_lever_deg = math.degrees(ang_CD0 - ang_CD)
    # Normalize to (-180, 180]
    while theta_lever_deg <= -180.0:
        theta_lever_deg += 360.0
    while theta_lever_deg > 180.0:
        theta_lever_deg -= 360.0

    ang_BD0 = math.atan2(zD0 - zB, xD0 - xB)
    ang_BD = math.atan2(zD - zB, xD - xB)
    theta_link_deg = math.degrees(ang_BD0 - ang_BD)
    while theta_link_deg <= -180.0:
        theta_link_deg += 360.0
    while theta_link_deg > 180.0:
        theta_link_deg -= 360.0

    # Transmission angle at D (between C-D and B-D)
    cos_mu = (L_CD ** 2 + L_BD ** 2 - dist_CB ** 2) / (2.0 * L_CD * L_BD)
    mu = math.degrees(math.acos(max(-1.0, min(1.0, cos_mu))))
    trans_angle = min(mu, 180.0 - mu)

    # Signed perpendicular distance of D from line C->B (negative = below C->B = over-center lock)
    oc = ((xB - xC) * (zD - zC) - (zB - zC) * (xD - xC)) / dist_CB

    # Rigid-body translation for OperatingLever if rotated about origin by theta_lever_deg:
    # p_new = RotY(theta_lever) * p_old + T  =>  T = C - RotY(theta_lever) * C0
    tl = math.radians(theta_lever_deg)
    cl, sl = math.cos(tl), math.sin(tl)
    rot_C0_x = xC0 * cl + zC0 * sl
    rot_C0_z = -xC0 * sl + zC0 * cl
    lever_t = (xC - rot_C0_x, zC - rot_C0_z)

    return {
        'C': (xC, zC),
        'D': (xD, zD),
        'theta_bar_deg': theta_bar_deg,
        'theta_lever_deg': theta_lever_deg,
        'theta_link_deg': theta_link_deg,
        'lever_t': lever_t,
        'trans_angle_deg': trans_angle,
        'over_center_dist': oc,
    }


def dim_entries(size, typ, v):
    """Exact 3D measurement endpoints (p1, p2) in the clamped 0-deg pose for dimension_map.json."""
    entries = []

    def add(sym, view, p1, p2, val, kind='length'):
        entries.append({
            'symbol': sym,
            'view': view,
            'kind': kind,
            'state': 'main (clamped_0deg)',
            'p1': [round(c, 6) for c in p1],
            'p2': [round(c, 6) for c in p2],
            'table_value': val,
        })

    # Common base & envelope dimensions
    add('b1', 'plan', [v['x_base_front'], 0.0, 0.0], [v['x_base_rear'], 0.0, 0.0], v['b_1'])
    add('b2', 'plan', [0.0, -v['b_2'] / 2.0, 0.0], [0.0, v['b_2'] / 2.0, 0.0], v['b_2'])
    add('s1', 'side', [v['x_base_rear'], v['b_2'] / 2.0, 0.0], [v['x_base_rear'], v['b_2'] / 2.0, v['s_1']], v['s_1'])
    add('m1', 'plan', [v['x_hole_front'], v['y_slot_c'], 0.0], [v['x_hole_rear'], v['y_slot_c'], 0.0], v['m_1'])
    add('m2', 'plan', [v['x_hole_front'], -v['m_2'] / 2.0, 0.0], [v['x_hole_front'], v['m_2'] / 2.0, 0.0], v['m_2'])
    add('m3', 'plan', [v['x_hole_front'], -v['m_3'] / 2.0, 0.0], [v['x_hole_front'], v['m_3'] / 2.0, 0.0], v['m_3'])
    if size == 25:
        add('d2', 'plan_size25',
            [v['x_hole_front'], v['y_slot_c'] - v['d_2'] / 2.0, 0.0],
            [v['x_hole_front'], v['y_slot_c'] + v['d_2'] / 2.0, 0.0], v['d_2'], 'width')
    else:
        add('d2', 'plan',
            [v['x_hole_front'] - v['d_2'] / 2.0, v['y_slot_c'], 0.0],
            [v['x_hole_front'] + v['d_2'] / 2.0, v['y_slot_c'], 0.0], v['d_2'], 'width')

    add('h1', 'side', [v['x_C'], 0.0, 0.0], [v['x_C'], 0.0, v['h_1']], v['h_1'])
    add('h2', 'side', [v['x_bar_tip'], 0.0, 0.0], [v['x_bar_tip'], 0.0, v['h_2']], v['h_2'])
    add('h3', 'side', [v['x_bar_tip'], 0.0, v['h_2']], [v['x_bar_tip'], 0.0, v['z_bar_top']], v['h_3'])
    add('l1', 'side', [v['x_bar_tip'], 0.0, v['z_A']], [v['x_handle_end'], 0.0, v['z_A']], v['l_1'])
    add('l2', 'side', [v['x_bar_tip'], 0.0, 0.0], [v['x_base_rear'], 0.0, 0.0], v['l_2'])
    add('r', 'side', [v['x_bar_tip'], 0.0, v['z_A']], [v['x_A'], 0.0, v['z_A']], v['r_arm'])

    if typ in ('M', 'MC'):
        add('b3', 'plan', [v['x_spindle_front'], -v['b_3'] / 2.0, v['z_bar_top']],
            [v['x_spindle_front'], v['b_3'] / 2.0, v['z_bar_top']], v['b_3'])
        add('a', 'plan', [v['x_spindle_front'], 0.0, v['z_bar_top']],
            [v['x_spindle_rear'], 0.0, v['z_bar_top']], v['a_travel'])
        add('l3', 'plan', [v['x_spindle_front'], 0.0, 0.0], [v['x_hole_front'], 0.0, 0.0], v['l_3'])

    if typ == 'MC':
        add('d1', 'side_MC',
            [v['x_spindle_front'] - v['d_1'] / 2.0, 0.0, v['z_stud_top']],
            [v['x_spindle_front'] + v['d_1'] / 2.0, 0.0, v['z_stud_top']], v['d_1'], 'diameter')
        add('h4', 'side_MC', [v['x_spindle_front'], 0.0, v['z_nut_bot']],
            [v['x_spindle_front'], 0.0, v['z_nut_top']], v['h_4'])
        add('h5', 'side_MC', [v['x_spindle_front'], 0.0, 0.0],
            [v['x_spindle_front'], 0.0, v['h_5']], v['h_5'])
        add('l5', 'side_MC', [v['x_spindle_front'], 0.0, v['h_5']],
            [v['x_spindle_front'], 0.0, v['z_stud_top']], v['l_5'])
        add('w', 'side_MC', [v['x_spindle_front'], 0.0, v['z_nut_top']],
            [v['x_spindle_front'], 0.0, v['z_nut_top'] + v['w_adj']], v['w_adj'])

    if typ == 'O':
        add('s2', 'plan_O', [v['x_bar_tip'], -v['s_2'] / 2.0, v['z_bar_top']],
            [v['x_bar_tip'], v['s_2'] / 2.0, v['z_bar_top']], v['s_2'])
        add('l4', 'plan_O', [v['x_clasp'], 0.0, 0.0], [v['x_hole_front'], 0.0, 0.0], v['l_4'])
        add('d1', 'side_O',
            [v['x_clasp'] - v['d_1'] / 2.0, 0.0, v['z_bar_top']],
            [v['x_clasp'] + v['d_1'] / 2.0, 0.0, v['z_bar_top']], v['d_1'], 'diameter')

    entries.append({
        'symbol': 'F_H',
        'view': 'side',
        'kind': 'force_N',
        'state': 'main (clamped_0deg)',
        'p1': None,
        'p2': None,
        'table_value': v['F_H'],
        'reason': 'holding capacity rating in N at clamping bar front tip, not a linear dimension',
    })
    return entries


# ---------------- invariant checks (plain Python, no FreeCAD needed) ----------------
def check_invariants():
    assert len(TABLE) == 6, len(TABLE)
    assert SIZES == [25, 75, 130, 230, 355, 455], SIZES

    # Check spreadsheet layout has zero row overlap
    last_assume_row = ROW_ASSUME_START + len(ASSUME) - 1
    assert T0 - 2 > last_assume_row, ('Spreadsheet row overlap!', last_assume_row, T0)

    # Check no cell-address alias collisions (e.g. a1..z99)
    cell_addr_re = re.compile(r'^[A-Za-z]{1,2}[0-9]+$')
    all_aliases = ['Size', 'Type', 'Material', 'is_25']
    all_aliases += [al for _, al, _ in DIM_ROWS]
    all_aliases += [name for name, _, _ in DERIVED + ASSUME]
    assert len(all_aliases) == len(set(all_aliases)), 'Duplicate spreadsheet alias!'
    for al in all_aliases:
        assert not cell_addr_re.match(al), ('Cell address collision in alias:', al)

    total_variants = 0
    for r in TABLE:
        s = r['Size']
        v = values(s)

        # 1. Mounting base & slot bounds
        assert v['x_base_front'] < v['x_hole_front'] < v['x_hole_rear'] < v['x_base_rear'], s
        slot_hx = v['hx_slot'] + v['r_slot']
        slot_hy = v['hy_slot'] + v['r_slot']
        assert v['r_slot'] > 1.5 and v['hx_slot'] >= 0.01 and v['hy_slot'] >= 0.01, s
        assert v['x_hole_rear'] + slot_hx < v['x_base_rear'] - 0.5, (s, 'slot exceeds base X')
        assert v['y_slot_c'] + slot_hy < v['b_2'] / 2.0 - 0.5, (s, 'slot exceeds base Y')
        assert v['y_slot_c'] - slot_hy > v['y_clevis_out'] + 0.5, (s, 'slot clips clevis wall')
        if s == 25:
            assert abs(2.0 * slot_hx - (v['d_2'] + 1.6)) < 1e-9, s
            assert abs(2.0 * slot_hy - v['d_2']) < 1e-9, s
        else:
            assert abs(2.0 * slot_hx - v['d_2']) < 1e-9, s
            assert abs(2.0 * slot_hy - (v['d_2'] + (v['m_3'] - v['m_2']) / 2.0)) < 1e-9, s

        # 2. Y-axis nesting: CouplingLink < MountingBase clevis < ClampingBar_U < OperatingLever < HandleGrip
        assert 0.35 < v['t_link'] / 2.0 < v['y_clevis_in'] < v['y_clevis_out'] < v['y_ubar_in'] < v['y_ubar_out'] < v['y_lever_in'] < v['y_lever_out'] < v['w_grip'] / 2.0, s

        # 3. Longitudinal layout & spindle/U-bar clearances
        assert v['x_bar_tip'] < v['x_spindle_front'] < v['x_spindle_rear'] < v['x_A'] < v['x_D'] < v['x_B'] < v['x_base_rear'] < v['x_grip_start'] < v['x_lever_end'] < v['x_handle_end'], s
        assert v['x_bar_tip'] + v['t_nose'] < v['x_spindle_front'] - v['d_1'] / 2.0, (s, 'U-bar nose clips front spindle')

        # 4. Vertical layout & spindle stack
        assert 0.0 < v['s_1'] < v['h_5'] < v['z_pad_top'] < v['z_nut_bot'] < v['h_2'] < v['z_A'] < v['z_bar_top'] < v['h_1'], s
        assert v['z_A'] < v['z_C'] < v['h_1'], s
        assert v['z_C'] + 0.75 * v['r_ear'] > v['z_bar_top'], s
        assert v['z_bar_top'] < v['z_nut_top'] < v['z_stud_top'], s
        assert abs((v['z_nut_top'] - v['z_nut_bot']) - v['h_4']) < 1e-9, s
        assert abs((v['z_stud_top'] - v['h_5']) - v['l_5']) < 1e-9, s
        assert v['r_ear'] > v['r_pin'] + 0.5, (s, 'ear crest too thin around Pivot C')
        assert v['z_B'] > v['s_1'] + v['r_boss_B'] * 0.5, s

        # 5. 4-bar toggle linkage kinematics: closed (0 deg) over-center lock & smooth opening to +90 deg
        k0 = solve_4bar(v, 0.0)
        assert k0['over_center_dist'] < -0.01 * v['L_link'], (s, 'not over-center locked', k0['over_center_dist'])
        assert abs(k0['theta_lever_deg']) < 1e-9 and abs(k0['theta_link_deg']) < 1e-9, s

        min_trans = 180.0
        for deg in range(5, 91, 5):
            k = solve_4bar(v, float(deg))
            # Verify rigid link lengths preserved
            assert abs(math.hypot(k['C'][0] - v['x_A'], k['C'][1] - v['z_A']) - v['L_AC']) < 1e-9, s
            assert abs(math.hypot(k['D'][0] - k['C'][0], k['D'][1] - k['C'][1]) - v['L_CD']) < 1e-9, s
            assert abs(math.hypot(k['D'][0] - v['x_B'], k['D'][1] - v['z_B']) - v['L_BD']) < 1e-9, s
            if deg >= 10:
                min_trans = min(min_trans, k['trans_angle_deg'])
        k90 = solve_4bar(v, 90.0)
        assert -70.0 <= k90['theta_lever_deg'] <= -55.0, (s, 'open lever angle out of 60-65 deg band', k90['theta_lever_deg'])
        assert min_trans > 30.0, (s, 'poor transmission angle', min_trans)

        # 6. Type O solid bar & clasp checks
        if s in TYPE_O_SIZES:
            assert r['l4'] is not None and r['s2'] is not None, s
            assert v['s_2'] < v['b_3'], (s, 'Type O solid bar wider than U-bar cavity')
            assert v['x_clasp'] < v['x_bar_tip'], (s, 'Type O clasp reach')

        # 7. Dimension map Euclidean distance verification for all valid types
        for typ in valid_types_for(s):
            total_variants += 1
            for e in dim_entries(s, typ, v):
                if e['p1'] is not None and e['p2'] is not None:
                    dist = math.sqrt(sum((b - a) ** 2 for a, b in zip(e['p1'], e['p2'])))
                    assert abs(dist - e['table_value']) < 1e-6, (s, typ, e['symbol'], dist, e['table_value'])

    assert total_variants == 17, total_variants
    print('INVARIANTS OK: %d sizes, %d geometric variants (34 STEP poses), 4-bar kinematics & dimension_map verified.' % (
        len(SIZES), total_variants))


# ---------------- FreeCAD 1.1 spreadsheet ----------------
def make_sheet(doc):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sh.set('A1', 'SELECTORS (change these, then Recompute; assembly re-solves on recompute)')
    sh.set('A2', 'Size (25, 75, 130, 230, 355, 455)')
    sh.set('B2', str(DEFAULT_SIZE))
    sh.setAlias('B2', 'Size')
    sh.set('A3', 'Type (M = U-bar + washers, MC = U-bar + washers + spindle, O = Solid bar + clasp [sizes 75-455])')
    sh.set('B3', DEFAULT_TYPE)
    sh.setAlias('B3', 'Type')
    sh.set('A4', 'Material (Steel = C10 zinc plated [all sizes], NI = AISI 304 stainless [sizes 25-230]; non-geometric)')
    sh.set('B4', DEFAULT_MATERIAL)
    sh.setAlias('B4', 'Material')

    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, F_H in N)')

    def sel(col):
        parts = ['Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])]
        return '(' + ' : '.join(parts) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)

    r = ROW_DIM_START
    for lab, al, key in DIM_ROWS:
        sh.set('A%d' % r, lab)
        sh.set('B%d' % r, '=' + sel(TCOL[key]))
        sh.setAlias('B%d' % r, al)
        r += 1

    sh.set('A%d' % ROW_IS25, 'Size 25 longitudinal slot flag (1 if Size == 25 else 0)')
    sh.set('B%d' % ROW_IS25, '=Size == 25 ? 1 : 0')
    sh.setAlias('B%d' % ROW_IS25, 'is_25')

    sh.set('A%d' % ROW_DERIVED_HDR, 'DERIVED (implied by catalog dimensions & 4-bar toggle linkage)')
    r = ROW_DERIVED_START
    for name, expr, desc in DERIVED:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    sh.set('A%d' % ROW_ASSUME_HDR, 'ASSUMPTIONS (proportionally estimated from drawings/photo)')
    r = ROW_ASSUME_START
    for name, expr, desc in ASSUME:
        sh.set('A%d' % r, desc)
        sh.set('B%d' % r, '=' + fc_expr(expr).replace('Sheet.', ''))
        sh.setAlias('B%d' % r, name)
        r += 1

    # Catalog table placed dynamically at T0 (strictly below all assumptions)
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 820 (mm, N; Size 25 is Type M/MC only; -NI available sizes 25-230)')
    for hdr, col_ch, _ in TABLE_COLS:
        sh.set('%s%d' % (col_ch, T0 - 1), hdr)
    for i, row in enumerate(TABLE):
        for _, col_ch, key in TABLE_COLS:
            val = row[key]
            sh.set('%s%d' % (col_ch, T0 + i), '%g' % val)

    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'SPECIFICATION & AVAILABILITY NOTES')
    r += 1
    notes = [
        ('Steel (default)', 'Case hardening steel C10, zinc plated, blue passivated; Sizes 25, 75, 130, 230, 355, 455'),
        ('Stainless Steel (-NI)', 'AISI 304; Sizes 25, 75, 130, 230'),
        ('Type O availability', 'Sizes 75, 130, 230, 355, 455 only (Size 25 is M and MC only)'),
        ('Handle grip', 'Plastic, red, oil resistant'),
        ('Spindle assembly GN 708.1', 'Type MC only; black chloroprene rubber (CR) ~85 Shore A Type A thrust pad'),
        ('Opening angle', 'min. 90 deg clamping bar opening around Pivot A; lever rotates oppositely (~62.5 deg)'),
    ]
    for k, val in notes:
        sh.set('A%d' % r, k)
        sh.set('B%d' % r, val)
        r += 1
    return sh


# ---------------- FreeCAD 1.1 sketch & PartDesign helpers ----------------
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


def circles_sketch(body, name, role, circles, v, zoff=None):
    """Create a fully expression-constrained sketch with one or more circles [(cx, cy, r), ...]."""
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


def add_rounded_rect_loop(sk, cx_e, cy_e, hx_e, hy_e, r_e, v):
    """
    Add a single rounded-rectangle closed loop (4 lines + 4 quarter-circle arcs) to sketch `sk`.
    Sketcher hygiene: both endpoints of every ArcOfCircle are constrained via Coincident + (DistanceX, DistanceY),
    so ONLY `Radius` is constrained on each arc (never center cx/cy) -> exact 0 DOF, zero over-constraint!
    """
    cx, cy = ev(cx_e, v), ev(cy_e, v)
    hx, hy, rad = ev(hx_e, v), ev(hy_e, v), ev(r_e, v)

    # 8 corner tangent points CCW starting from bottom-right horizontal end
    pt_exprs = [
        ('(%s) + (%s)' % (cx_e, hx_e), '(%s) - (%s) - (%s)' % (cy_e, hy_e, r_e)),          # 0: bot-right line end
        ('(%s) + (%s) + (%s)' % (cx_e, hx_e, r_e), '(%s) - (%s)' % (cy_e, hy_e)),          # 1: right-bot arc end
        ('(%s) + (%s) + (%s)' % (cx_e, hx_e, r_e), '(%s) + (%s)' % (cy_e, hy_e)),          # 2: right-top line end
        ('(%s) + (%s)' % (cx_e, hx_e), '(%s) + (%s) + (%s)' % (cy_e, hy_e, r_e)),          # 3: top-right arc end
        ('(%s) - (%s)' % (cx_e, hx_e), '(%s) + (%s) + (%s)' % (cy_e, hy_e, r_e)),          # 4: top-left line end
        ('(%s) - (%s) - (%s)' % (cx_e, hx_e, r_e), '(%s) + (%s)' % (cy_e, hy_e)),          # 5: left-top arc end
        ('(%s) - (%s) - (%s)' % (cx_e, hx_e, r_e), '(%s) - (%s)' % (cy_e, hy_e)),          # 6: left-bot line end
        ('(%s) - (%s)' % (cx_e, hx_e), '(%s) - (%s) - (%s)' % (cy_e, hy_e, r_e)),          # 7: bot-left arc end
    ]
    pts = [V(ev(xe, v), ev(ye, v), 0) for xe, ye in pt_exprs]
    centers = [
        V(cx + hx, cy - hy, 0),  # arc 0->1 (-pi/2 to 0)
        V(cx + hx, cy + hy, 0),  # arc 2->3 (0 to pi/2)
        V(cx - hx, cy + hy, 0),  # arc 4->5 (pi/2 to pi)
        V(cx - hx, cy - hy, 0),  # arc 6->7 (pi to 3*pi/2)
    ]
    arc_angles = [
        (-math.pi / 2.0, 0.0),
        (0.0, math.pi / 2.0),
        (math.pi / 2.0, math.pi),
        (math.pi, 1.5 * math.pi),
    ]

    # Build alternating Arc (0->1), Line (1->2), Arc (2->3), Line (3->4), ...
    geoms = []
    arc_ids = []
    for k in range(4):
        c = Part.Circle(centers[k], V(0, 0, 1), rad)
        a0, a1 = arc_angles[k]
        ga = sk.addGeometry(Part.ArcOfCircle(c, a0, a1))
        geoms.append(ga)
        arc_ids.append(ga)
        gl = sk.addGeometry(Part.LineSegment(pts[2 * k + 1], pts[(2 * k + 2) % 8]))
        geoms.append(gl)

    # Chain endpoints with Coincident and constrain each start vertex (xe, ye)
    for i in range(8):
        sk.addConstraint(Sketcher.Constraint('Coincident', geoms[i - 1], 2, geoms[i], 1))
        cons_point(sk, geoms[i], 1, pt_exprs[i][0], pt_exprs[i][1], v)

    # Constrain ONLY Radius on each arc (endpoints already lock 4 DOF -> +1 Radius = 5 DOF exact)
    for ga in arc_ids:
        ci = sk.addConstraint(Sketcher.Constraint('Radius', ga, rad))
        sk.setExpression('Constraints[%d]' % ci, fc_expr(r_e))


def hex_sketch(body, name, role, cx_e, cy_e, r_e, v, zoff=None):
    """Create a regular 6-sided polygon sketch (hex nut) centered at (cx, cy) with circumradius r."""
    verts = []
    for k in range(6):
        ang = math.radians(60.0 * k)
        ca = '%.9f' % math.cos(ang)
        sa = '%.9f' % math.sin(ang)
        verts.append(('(%s) + (%s) * (%s)' % (cx_e, r_e, ca), '(%s) + (%s) * (%s)' % (cy_e, r_e, sa)))
    return poly_sketch(body, name, role, verts, v, zoff=zoff)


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
    """Horizontal mounting base: flat flange plate + 4 through-slots + twin vertical clevis walls + Pivot A/B bores."""
    # 1. Flat horizontal mounting flange: X in [-b1/2, +b1/2], Y in [-b2/2, +b2/2], Z in [0, s1]
    sk_flange = poly_sketch(
        body, 'SkBaseFlange', 'XY_Plane',
        [('x_base_front', '-b_2 / 2'), ('x_base_rear', '-b_2 / 2'),
         ('x_base_rear', 'b_2 / 2'), ('x_base_front', 'b_2 / 2')],
        v,
    )
    pad_len(body, 'BaseFlange', sk_flange, 's_1', v)

    # 2. Four plain through-slots (transverse on Sizes 75-455; longitudinal 1.6 mm on Size 25)
    sk_slots = body.newObject('Sketcher::SketchObject', 'SkMountSlots')
    sk_slots.AttachmentSupport = [(plane(body, 'XY_Plane'), '')]
    sk_slots.MapMode = 'FlatFace'
    for xe in ('x_hole_front', 'x_hole_rear'):
        for ye in ('y_slot_c', '-y_slot_c'):
            add_rounded_rect_loop(sk_slots, xe, ye, 'hx_slot', 'hy_slot', 'r_slot', v)
    pocket_through(body, 'MountSlots', sk_slots)

    # 3. Twin vertical clevis side walls rising from Z = s1 up to Pivot A and Pivot B bosses
    # Note: FreeCAD XZ_Plane normal is -Y, so AttachmentOffset.Base.z = -y places sketch at +y.
    clevis_verts = [
        ('x_base_front + 0.05 * b_1', 's_1'),
        ('x_base_rear - 0.04 * b_1', 's_1'),
        ('x_B + r_boss_B', 'z_B'),
        ('x_B + 0.55 * r_boss_B', 'z_B + r_boss_B'),
        ('x_B - 0.55 * r_boss_B', 'z_B + r_boss_B'),
        ('x_A + 0.65 * r_boss_B', 'z_A + r_boss_B'),
        ('x_A - 0.65 * r_boss_B', 'z_A + r_boss_B'),
        ('x_A - r_boss_B', 'z_A'),
    ]
    # +Y wall: starts at Y = y_clevis_out (zoff = -y_clevis_out), pads in -Y (normal) by s_1 -> [y_clevis_in, y_clevis_out]
    sk_cw_p = poly_sketch(body, 'SkClevisWall_Pos', 'XZ_Plane', clevis_verts, v, zoff='-y_clevis_out')
    pad_len(body, 'ClevisWall_Pos', sk_cw_p, 's_1', v, reversed_dir=False)
    # -Y wall: starts at Y = -y_clevis_out (zoff = +y_clevis_out), pads in +Y (reversed) by s_1 -> [-y_clevis_out, -y_clevis_in]
    sk_cw_n = poly_sketch(body, 'SkClevisWall_Neg', 'XZ_Plane', clevis_verts, v, zoff='y_clevis_out')
    pad_len(body, 'ClevisWall_Neg', sk_cw_n, 's_1', v, reversed_dir=True)

    # 4. Pivot A and Pivot B through-bores
    sk_piv = circles_sketch(
        body, 'SkBasePivots', 'XZ_Plane',
        [('x_A', 'z_A', 'r_pin'), ('x_B', 'z_B', 'r_pin')],
        v,
    )
    pocket_through(body, 'BasePivotBores', sk_piv)


def _clamping_bar_profile():
    """Shared XZ side profile for both U-bar (M/MC) and Solid bar (O); top crest at Z = h_1."""
    return [
        ('x_bar_tip', 'h_2'),
        ('x_A + 0.90 * r_ear', 'h_2'),
        ('x_A + 1.05 * r_ear', 'z_A'),
        ('x_C + 0.70 * r_ear', 'z_C + 0.75 * r_ear'),
        ('x_C + 0.35 * r_ear', 'h_1'),
        ('x_C - 0.35 * r_ear', 'h_1'),
        ('x_C - 0.85 * r_ear', 'z_bar_top'),
        ('x_bar_tip', 'z_bar_top'),
    ]


def build_clamping_bar_u(body, v):
    """Types M & MC U-bar clamping arm: twin parallel walls (clear slot width b3) + folded front nose + Pivot A/C bores."""
    prof = _clamping_bar_profile()
    # +Y wall: Y in [y_ubar_in, y_ubar_out]
    sk_p = poly_sketch(body, 'SkUBarWall_Pos', 'XZ_Plane', prof, v, zoff='-y_ubar_out')
    pad_len(body, 'UBarWall_Pos', sk_p, 't_ubar', v, reversed_dir=False)
    # -Y wall: Y in [-y_ubar_out, -y_ubar_in]
    sk_n = poly_sketch(body, 'SkUBarWall_Neg', 'XZ_Plane', prof, v, zoff='y_ubar_out')
    pad_len(body, 'UBarWall_Neg', sk_n, 't_ubar', v, reversed_dir=True)
    # Folded front nose bridge connecting both walls at front tip (clears front-most spindle at x_spindle_front)
    nose_verts = [
        ('x_bar_tip', 'h_2'),
        ('x_bar_tip + t_nose', 'h_2'),
        ('x_bar_tip + t_nose', 'z_bar_top'),
        ('x_bar_tip', 'z_bar_top'),
    ]
    sk_nose = poly_sketch(body, 'SkUBarNose', 'XZ_Plane', nose_verts, v)
    pad_len(body, 'UBarNose', sk_nose, '2 * y_ubar_out', v, symmetric=True)
    # Pivot A and Pivot C through-bores
    sk_piv = circles_sketch(
        body, 'SkUBarPivots', 'XZ_Plane',
        [('x_A', 'z_A', 'r_pin'), ('x_C', 'z_C', 'r_pin')],
        v,
    )
    pocket_through(body, 'UBarPivotBores', sk_piv)


def build_clamping_bar_solid(body, v):
    """Type O solid flat clamping bar (thickness s2) + Pivot A/C bores."""
    sk = poly_sketch(body, 'SkSolidBar', 'XZ_Plane', _clamping_bar_profile(), v)
    pad_len(body, 'SolidBar', sk, 's_2', v, symmetric=True)
    sk_piv = circles_sketch(
        body, 'SkSolidBarPivots', 'XZ_Plane',
        [('x_A', 'z_A', 'r_pin'), ('x_C', 'z_C', 'r_pin')],
        v,
    )
    pocket_through(body, 'SolidBarPivotBores', sk_piv)


def build_operating_lever(body, v):
    """Operating lever (inverted U-channel sheet-metal arm) connecting Pivot C, Pivot D, and handle tang."""
    lever_verts = [
        ('x_C - 0.50 * r_ear', 'z_C + 0.55 * r_ear'),
        ('x_C + 0.45 * r_ear', 'h_1'),
        ('x_D + 0.90 * r_link_end', 'z_lever_top'),
        ('x_lever_end', 'z_lever_top'),
        ('x_lever_end', 'z_lever_bot'),
        ('x_D + 1.15 * r_link_end', 'z_lever_bot'),
        ('x_D + 0.55 * r_link_end', 'z_D - r_link_end'),
        ('x_D - 0.65 * r_link_end', 'z_D - r_link_end'),
        ('x_C - 0.70 * r_ear', 'z_C - 0.45 * r_ear'),
    ]
    sk_p = poly_sketch(body, 'SkLeverWall_Pos', 'XZ_Plane', lever_verts, v, zoff='-y_lever_out')
    pad_len(body, 'LeverWall_Pos', sk_p, 't_lever', v, reversed_dir=False)
    sk_n = poly_sketch(body, 'SkLeverWall_Neg', 'XZ_Plane', lever_verts, v, zoff='y_lever_out')
    pad_len(body, 'LeverWall_Neg', sk_n, 't_lever', v, reversed_dir=True)

    # Top channel web connecting the two lever walls along the horizontal shank
    web_verts = [
        ('x_D + 0.95 * r_link_end', 'z_lever_top - t_lever'),
        ('x_lever_end', 'z_lever_top - t_lever'),
        ('x_lever_end', 'z_lever_top'),
        ('x_D + 0.95 * r_link_end', 'z_lever_top'),
    ]
    sk_web = poly_sketch(body, 'SkLeverWeb', 'XZ_Plane', web_verts, v)
    pad_len(body, 'LeverWeb', sk_web, '2 * y_lever_out', v, symmetric=True)

    # Pivot C and Pivot D through-bores
    sk_piv = circles_sketch(
        body, 'SkLeverPivots', 'XZ_Plane',
        [('x_C', 'z_C', 'r_pin'), ('x_D', 'z_D', 'r_pin')],
        v,
    )
    pocket_through(body, 'LeverPivotBores', sk_piv)


def build_handle_grip(body, v):
    """Red oil-resistant ergonomic plastic handle grip over the rear end of the operating lever (defines l1)."""
    grip_verts = [
        ('x_grip_start', 'z_lever_bot - 0.50 * h_grip_dn'),
        ('x_grip_start + 0.15 * (x_handle_end - x_grip_start)', 'z_lever_bot - h_grip_dn'),
        ('x_handle_end - 0.10 * (x_handle_end - x_grip_start)', 'z_lever_bot - 0.85 * h_grip_dn'),
        ('x_handle_end', 'z_lever_bot + 0.25 * h_lever_shank'),
        ('x_handle_end', 'z_lever_top - 0.15 * h_lever_shank'),
        ('x_handle_end - 0.10 * (x_handle_end - x_grip_start)', 'z_lever_top + h_grip_up'),
        ('x_grip_start + 0.15 * (x_handle_end - x_grip_start)', 'z_lever_top + h_grip_up'),
        ('x_grip_start', 'z_lever_top + 0.40 * h_grip_up'),
    ]
    sk = poly_sketch(body, 'SkHandleGrip', 'XZ_Plane', grip_verts, v)
    pad_len(body, 'HandleGrip', sk, 'w_grip', v, symmetric=True)


def build_coupling_link(body, v):
    """Internal central coupling link connecting Pivot B (base) to Pivot D (operating lever)."""
    link_verts = [
        ('x_D - 0.65 * r_link_end', 'z_D + r_link_end'),
        ('x_D + 0.65 * r_link_end', 'z_D + r_link_end'),
        ('x_B + 0.70 * r_link_end', 'z_B + r_link_end'),
        ('x_B + r_link_end', 'z_B'),
        ('x_B + 0.65 * r_link_end', 'z_B - r_link_end'),
        ('x_B - 0.65 * r_link_end', 'z_B - r_link_end'),
        ('x_D - 0.65 * r_link_end', 'z_D - r_link_end'),
        ('x_D - r_link_end', 'z_D'),
    ]
    sk = poly_sketch(body, 'SkCouplingLink', 'XZ_Plane', link_verts, v)
    pad_len(body, 'CouplingLink', sk, 't_link', v, symmetric=True)

    sk_piv = circles_sketch(
        body, 'SkLinkPivots', 'XZ_Plane',
        [('x_B', 'z_B', 'r_pin'), ('x_D', 'z_D', 'r_pin')],
        v,
    )
    pocket_through(body, 'LinkPivotBores', sk_piv)


def build_pivot_pins_base(body, v):
    """Stationary Pivot A and Pivot B bearing pins/rivets mounted in MountingBase."""
    sk_a = circles_sketch(body, 'SkPinA', 'XZ_Plane', [('x_A', 'z_A', 'r_pin')], v)
    pad_len(body, 'PinA', sk_a, '2 * (y_ubar_out + 0.35 * s_1)', v, symmetric=True)
    sk_b = circles_sketch(body, 'SkPinB', 'XZ_Plane', [('x_B', 'z_B', 'r_pin')], v)
    pad_len(body, 'PinB', sk_b, '2 * (y_clevis_out + 0.35 * s_1)', v, symmetric=True)


def build_pivot_pin_single(body, name_tag, x_e, z_e, span_e, v):
    """Single moving pivot bearing pin/rivet."""
    sk = circles_sketch(body, 'SkPin' + name_tag, 'XZ_Plane', [(x_e, z_e, 'r_pin')], v)
    pad_len(body, 'Pin' + name_tag, sk, span_e, v, symmetric=True)


def build_flanged_washers(body, v):
    """Two movable flanged washers GN 898 riding above and below the U-bar at front-most spindle position."""
    w_verts = [
        ('x_spindle_front - l_washer / 2', '-w_washer / 2'),
        ('x_spindle_front + l_washer / 2', '-w_washer / 2'),
        ('x_spindle_front + l_washer / 2', 'w_washer / 2'),
        ('x_spindle_front - l_washer / 2', 'w_washer / 2'),
    ]
    sk_up = poly_sketch(body, 'SkWasherUpper', 'XY_Plane', w_verts, v, zoff='z_bar_top')
    pad_len(body, 'WasherUpper', sk_up, 't_washer', v)

    sk_lo = poly_sketch(body, 'SkWasherLower', 'XY_Plane', w_verts, v, zoff='h_2 - t_washer')
    pad_len(body, 'WasherLower', sk_lo, 't_washer', v)

    sk_bore = circles_sketch(body, 'SkWasherBore', 'XY_Plane', [('x_spindle_front', '0', 'd_1 / 2 + 0.15')], v)
    pocket_through(body, 'WasherBore', sk_bore)


def build_spindle_assembly(body, v):
    """Spindle assembly GN 708.1 (Type MC): threaded stud (d1, l5), 2 hex nuts (span h4), rubber thrust pad (bottom at h5)."""
    # 1. Threaded stud from z_pad_top to z_stud_top (= h5 + l5)
    sk_stud = circles_sketch(body, 'SkSpindleStud', 'XY_Plane', [('x_spindle_front', '0', 'd_1 / 2')], v, zoff='z_pad_top')
    pad_len(body, 'SpindleStud', sk_stud, 'z_stud_top - z_pad_top', v)

    # 2. Upper hex nut (Z in [z_bar_top + t_washer, z_nut_top])
    sk_nu = hex_sketch(body, 'SkHexNutUpper', 'XY_Plane', 'x_spindle_front', '0', 'r_nut', v, zoff='z_bar_top + t_washer')
    pad_len(body, 'HexNutUpper', sk_nu, 'z_nut_top - (z_bar_top + t_washer)', v)

    # 3. Lower hex nut (Z in [z_nut_bot, h_2 - t_washer])
    sk_nl = hex_sketch(body, 'SkHexNutLower', 'XY_Plane', 'x_spindle_front', '0', 'r_nut', v, zoff='z_nut_bot')
    pad_len(body, 'HexNutLower', sk_nl, '(h_2 - t_washer) - z_nut_bot', v)

    # 4. Black chloroprene rubber Type A flat thrust pad (Z in [h_5, z_pad_top])
    sk_pad = circles_sketch(body, 'SkRubberPad', 'XY_Plane', [('x_spindle_front', '0', 'r_pad')], v, zoff='h_5')
    pad_len(body, 'RubberPad', sk_pad, 'h_pad', v)


def build_weldable_clasp(body, v):
    """Type O weldable clasp positioned at maximum reach l4 (x_clasp) on the solid bar."""
    # Cylindrical outer collar (Z in [h_2, z_bar_top])
    sk_out = circles_sketch(body, 'SkClaspOuter', 'XY_Plane', [('x_clasp', '0', 'r_clasp_out')], v, zoff='h_2')
    pad_len(body, 'ClaspOuter', sk_out, 'h_3', v)

    # Weld bridge joining clasp to front tip of solid bar
    br_verts = [
        ('x_clasp', '-s_2 / 2'),
        ('x_bar_tip + 0.5', '-s_2 / 2'),
        ('x_bar_tip + 0.5', 's_2 / 2'),
        ('x_clasp', 's_2 / 2'),
    ]
    sk_br = poly_sketch(body, 'SkClaspBridge', 'XY_Plane', br_verts, v, zoff='h_2')
    pad_len(body, 'ClaspBridge', sk_br, 'h_3', v)

    # Central bore for thread d1
    sk_in = circles_sketch(body, 'SkClaspBore', 'XY_Plane', [('x_clasp', '0', 'd_1 / 2')], v)
    pocket_through(body, 'ClaspBore', sk_in)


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
        ('MountingBase', build_mounting_base),
        ('ClampingBar_U', build_clamping_bar_u),
        ('ClampingBar_Solid', build_clamping_bar_solid),
        ('OperatingLever', build_operating_lever),
        ('HandleGrip', build_handle_grip),
        ('CouplingLink', build_coupling_link),
        ('PivotPins_Base', build_pivot_pins_base),
        ('PivotPin_C', lambda b, vv: build_pivot_pin_single(b, 'C', 'x_C', 'z_C', '2 * (y_lever_out + 0.35 * s_1)', vv)),
        ('PivotPin_D', lambda b, vv: build_pivot_pin_single(b, 'D', 'x_D', 'z_D', '2 * (y_lever_out + 0.35 * s_1)', vv)),
        ('FlangedWashers', build_flanged_washers),
        ('SpindleAssembly', build_spindle_assembly),
        ('WeldableClasp', build_weldable_clasp),
    ]
    for bname, fn in specs:
        b = asm.newObject('PartDesign::Body', bname)
        b.Label = bname
        fn(b, v)
        bodies[bname] = b
        doc.recompute()

    # Set default Type = MC visibility (hide Type-O-only bodies)
    bodies['ClampingBar_Solid'].Visibility = False
    bodies['WeldableClasp'].Visibility = False

    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['MountingBase'])
    gj.Label = 'Grounded_MountingBase'

    def add_joint(label, jtype, body1, body2, pivot_xy=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(jtype))
        j.Label = label
        if pivot_xy is not None:
            xe, ze = pivot_xy
            # Rotate local Z by -90 deg about X so local Z aligns with model +Y pivot axis
            off = App.Placement(V(ev(xe, v), 0.0, ev(ze, v)), App.Rotation(V(1, 0, 0), -90))
            j.Offset1 = off
            j.Offset2 = off
            j.setExpression('.Offset1.Base.x', fc_expr(xe))
            j.setExpression('.Offset1.Base.z', fc_expr(ze))
            j.setExpression('.Offset2.Base.x', fc_expr(xe))
            j.setExpression('.Offset2.Base.z', fc_expr(ze))
        j.Proxy.setJointConnectors(j, [[body1, ['', '']], [body2, ['', '']]])
        return j

    # 4-bar linkage revolute joints (1-DOF planar loop)
    rev_a = add_joint('Revolute_PivotA', 'Revolute', bodies['MountingBase'], bodies['ClampingBar_U'], ('x_A', 'z_A'))
    rev_a.EnableAngleMin = True
    rev_a.EnableAngleMax = True
    rev_a.AngleMin = 0.0
    rev_a.AngleMax = 95.0

    add_joint('Revolute_PivotB', 'Revolute', bodies['MountingBase'], bodies['CouplingLink'], ('x_B', 'z_B'))
    add_joint('Revolute_PivotC', 'Revolute', bodies['ClampingBar_U'], bodies['OperatingLever'], ('x_C', 'z_C'))
    add_joint('Revolute_PivotD', 'Revolute', bodies['OperatingLever'], bodies['CouplingLink'], ('x_D', 'z_D'))

    # Rigidly attached subcomponents
    add_joint('Fixed_PivotPins_Base', 'Fixed', bodies['MountingBase'], bodies['PivotPins_Base'])
    add_joint('Fixed_ClampingBar_Solid', 'Fixed', bodies['ClampingBar_U'], bodies['ClampingBar_Solid'])
    add_joint('Fixed_PivotPin_C', 'Fixed', bodies['ClampingBar_U'], bodies['PivotPin_C'])
    add_joint('Fixed_FlangedWashers', 'Fixed', bodies['ClampingBar_U'], bodies['FlangedWashers'])
    add_joint('Fixed_SpindleAssembly', 'Fixed', bodies['ClampingBar_U'], bodies['SpindleAssembly'])
    add_joint('Fixed_WeldableClasp', 'Fixed', bodies['ClampingBar_Solid'], bodies['WeldableClasp'])
    add_joint('Fixed_HandleGrip', 'Fixed', bodies['OperatingLever'], bodies['HandleGrip'])
    add_joint('Fixed_PivotPin_D', 'Fixed', bodies['OperatingLever'], bodies['PivotPin_D'])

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
TYPE_BODIES = {
    'M': [
        'MountingBase', 'ClampingBar_U', 'OperatingLever', 'HandleGrip', 'CouplingLink',
        'PivotPins_Base', 'PivotPin_C', 'PivotPin_D', 'FlangedWashers',
    ],
    'MC': [
        'MountingBase', 'ClampingBar_U', 'OperatingLever', 'HandleGrip', 'CouplingLink',
        'PivotPins_Base', 'PivotPin_C', 'PivotPin_D', 'FlangedWashers', 'SpindleAssembly',
    ],
    'O': [
        'MountingBase', 'ClampingBar_Solid', 'OperatingLever', 'HandleGrip', 'CouplingLink',
        'PivotPins_Base', 'PivotPin_C', 'PivotPin_D', 'WeldableClasp',
    ],
}


def active_bodies(doc, typ):
    names = TYPE_BODIES[typ]
    return [doc.getObject(n) for n in names]


def set_selectors(doc, size, typ, material=DEFAULT_MATERIAL):
    sh = doc.getObject('Sheet')
    sh.set('B2', str(size))
    sh.set('B3', typ)
    sh.set('B4', material)
    # Reset all body placements to closed 0-deg pose before recomputing
    for o in doc.Objects:
        if o.TypeId == 'PartDesign::Body':
            o.Placement = App.Placement()
            o.Visibility = (o.Name in TYPE_BODIES[typ])
    doc.recompute()
    doc.getObject('Assembly').solve()
    doc.recompute()
    bad = [o.Name for o in doc.Objects if 'Invalid' in o.State or 'Error' in o.State]
    assert not bad, (size, typ, material, bad)


def pose_clamp(doc, theta_bar_deg, v):
    """Pose the 4-bar toggle linkage to clamping bar angle `theta_bar_deg` about +Y and re-solve assembly."""
    asm = doc.getObject('Assembly')
    if abs(theta_bar_deg) < 1e-9:
        for o in doc.Objects:
            if o.TypeId == 'PartDesign::Body':
                o.Placement = App.Placement()
        rc = asm.solve()
        doc.recompute()
        return rc

    k = solve_4bar(v, theta_bar_deg)
    pl_bar = App.Placement(V(), App.Rotation(V(0, 1, 0), k['theta_bar_deg']), V(v['x_A'], 0.0, v['z_A']))
    pl_link = App.Placement(V(), App.Rotation(V(0, 1, 0), k['theta_link_deg']), V(v['x_B'], 0.0, v['z_B']))
    pl_lever = App.Placement(V(k['lever_t'][0], 0.0, k['lever_t'][1]), App.Rotation(V(0, 1, 0), k['theta_lever_deg']))

    doc.getObject('MountingBase').Placement = App.Placement()
    doc.getObject('PivotPins_Base').Placement = App.Placement()

    for bname in ('ClampingBar_U', 'ClampingBar_Solid', 'PivotPin_C', 'FlangedWashers', 'SpindleAssembly', 'WeldableClasp'):
        doc.getObject(bname).Placement = pl_bar
    for bname in ('OperatingLever', 'HandleGrip', 'PivotPin_D'):
        doc.getObject(bname).Placement = pl_lever
    doc.getObject('CouplingLink').Placement = pl_link

    rc = asm.solve()
    doc.recompute()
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

    for size in SIZES:
        v = values(size)
        k90 = solve_4bar(v, 90.0)
        for typ in valid_types_for(size):
            set_selectors(doc, size, typ, DEFAULT_MATERIAL)
            desig = designation(size, typ)
            stem = file_stem(desig)
            sel = {
                'Size': size,
                'Type': typ,
                'Material': DEFAULT_MATERIAL,
                'NI_available': size in NI_SIZES,
            }

            # 1. Main clamped (closed, 0 deg) pose
            step_main = stem + '.step'
            Import.export(active_bodies(doc, typ), os.path.join(variants_dir, step_main))
            index[step_main] = {
                'designation': desig,
                'document': 'model.FCStd',
                'selectors': sel,
                'state': 'main (clamped_0deg, over-center locked)',
            }
            dmap['sizes'][stem] = dim_entries(size, typ, v)

            # 2. Open (+90 deg clamping bar) pose
            pose_clamp(doc, 90.0, v)
            step_open = '%s__open_90deg.step' % stem
            Import.export(active_bodies(doc, typ), os.path.join(variants_dir, step_open))
            index[step_open] = {
                'designation': desig,
                'document': 'model.FCStd',
                'selectors': sel,
                'state': {
                    'joint': 'Revolute_PivotA',
                    'clamping_bar_deg': 90.0,
                    'operating_lever_deg': round(k90['theta_lever_deg'], 2),
                },
                'note': 'open (released) pose: clamping bar rotated +90 deg to vertical, lever rotated oppositely',
            }

            # Reset to clamped 0-deg pose
            pose_clamp(doc, 0.0, v)

    # Restore default selectors before closing
    set_selectors(doc, DEFAULT_SIZE, DEFAULT_TYPE, DEFAULT_MATERIAL)

    dmap['motions'] = [
        {
            'name': 'toggle_4bar_clamping_linkage',
            'joint': 'Revolute_PivotA',
            'kind': 'angle',
            'min': 0.0,
            'max': 90.0,
            'clamping_bar_open_deg': 90.0,
            'operating_lever_open_deg': round(solve_4bar(values(DEFAULT_SIZE), 90.0)['theta_lever_deg'], 2),
            'over_center_lock': True,
            'source': 'drawing.png (min. 90 deg, Operating principle), pdf_pages/page-1.png',
        }
    ]
    index['_notes'] = (
        'File names = catalog designation with spaces removed (GN820-{Size}-{Type}). '
        'Covers all 6 catalog sizes (25, 75, 130, 230, 355, 455) and all valid Types '
        '(M and MC for all 6 sizes; O for sizes 75-455 only) in both clamped (0 deg) and open (+90 deg) poses. '
        'Stainless steel (-NI, AISI 304) is a non-geometric material option available for sizes 25, 75, 130, 230.'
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
    parser = argparse.ArgumentParser(description='GN 820 FreeCAD 1.1 parametric builder')
    parser.add_argument('--check-invariants', action='store_true',
                        help='Verify table numbers, 4-bar kinematics, and geometric invariants without FreeCAD')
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

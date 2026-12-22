#!/usr/bin/env python3
"""build.py — Parametric Native FreeCAD 1.1 Builder for JW Winco / Ganter GN 237 Hinges.

Generates:
  - model.FCStd   : GN 237 Type A (2x2 countersunk bores for DIN 7991 screws; sizes 30-30..60-60; ZD, NI, A4, AL)
  - model_C.FCStd : GN 237 Type C (2x2 rear-projecting threaded studs; sizes 40-40..60-60; ZD, NI)
  - variants/*.step + variants/index.json

Coordinate convention (assembled 0 deg flat coplanar open pose):
  - Origin (0, 0, 0) : Centerpoint of HingePin axis at mid-length of l2.
  - Y-axis           : Hinge rotation axis (spanning [-l2/2, +l2/2]).
  - X-axis           : Hinge width axis (LeftLeaf in [-l1/2, 0], RightLeaf in [0, +l1/2] at 0 deg).
  - Z-axis           : Perpendicular to leaves:
                       +Z = Rear flat mounting face at Z = +h3 (Type C studs protrude +Z to Z = +h3 + l4).
                       -Z = Front knuckle-protruding side (leaf front at Z = +(h3 - h2), knuckle front at Z = -(h1 - h3)).
  - Swiveling angle  : Rotation of RightLeaf about +Y axis (0, 1, 0) through (0, 0, 0):
                       0 deg     = coplanar open reference pose
                       +180 deg  = positive opening limit (folded across knuckle side; rear faces at +-h3 -> h4 = 2*h3)
                       -90 deg   = negative opening limit (folded backward toward rear mounting side)
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
from typing import Any

import FreeCAD as App
import Part
import Sketcher

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import vibe_fc_lib as vlib


# Exact Metric catalog rows from manufacturer.pdf (page 1330)
BASE_SIZES = [
    {
        "Size": "30-30",
        "l1": 30.0,
        "l2": 30.0,
        "d1_nom": 0.0,   # Type C not offered in size 30-30
        "d2": 4.3,       # M4 DIN 7991 clearance bore
        "d_cs": 8.4,     # DIN 74-Km4 90-deg countersink diameter (flush for DIN 7991 M4 d_k=8.0)
        "d3": 3.0,
        "h1": 7.5,
        "h2": 4.0,
        "h3": 4.3,
        "h4": 8.6,
        "l3_ZD": 10.7,
        "l3_NI_A4_AL": 10.7,
        "l4_ZD": 0.0,
        "l4_NI": 0.0,
        "m1": 18.0,
        "m2": 18.0,
    },
    {
        "Size": "40-40",
        "l1": 40.0,
        "l2": 40.0,
        "d1_nom": 5.0,   # M5
        "d2": 5.3,       # M5 DIN 7991 clearance bore
        "d_cs": 10.4,    # DIN 74-Km5 90-deg countersink diameter (flush for DIN 7991 M5 d_k=10.0)
        "d3": 4.0,
        "h1": 9.0,
        "h2": 5.0,
        "h3": 5.5,
        "h4": 11.0,
        "l3_ZD": 14.0,
        "l3_NI_A4_AL": 16.0,
        "l4_ZD": 12.0,
        "l4_NI": 11.0,
        "m1": 25.0,
        "m2": 25.0,
    },
    {
        "Size": "50-50",
        "l1": 50.0,
        "l2": 50.0,
        "d1_nom": 6.0,   # M6
        "d2": 6.4,       # M6 DIN 7991 clearance bore
        "d_cs": 12.6,    # DIN 74-Km6 90-deg countersink diameter (flush for DIN 7991 M6 d_k=12.0)
        "d3": 6.0,
        "h1": 11.5,
        "h2": 6.0,
        "h3": 6.5,
        "h4": 13.0,
        "l3_ZD": 18.5,
        "l3_NI_A4_AL": 21.0,
        "l4_ZD": 12.0,
        "l4_NI": 13.0,
        "m1": 30.0,
        "m2": 30.0,
    },
    {
        "Size": "60-60",
        "l1": 60.0,
        "l2": 60.0,
        "d1_nom": 8.0,   # M8
        "d2": 8.3,       # M8 DIN 7991 clearance bore
        "d_cs": 16.6,    # DIN 74-Km8 90-deg countersink diameter (flush for DIN 7991 M8 d_k=16.0)
        "d3": 8.0,
        "h1": 15.0,
        "h2": 8.0,
        "h3": 8.5,
        "h4": 17.0,
        "l3_ZD": 21.5,
        "l3_NI_A4_AL": 26.0,
        "l4_ZD": 14.0,
        "l4_NI": 17.0,
        "m1": 36.0,
        "m2": 36.0,
    },
]

ASSUMPTIONS = {
    "c_ax": (0.05, "Half axial running clearance between interleaved knuckle segments (0.10 mm gap)"),
    "c_pin": (0.02, "Radial running clearance between captive pin d3 and knuckle bore"),
    "pin_recess": (0.30, "Axial recess of captive pin end inside outer knuckle face per photo.jpg"),
    "k_bevel_ratio": (0.42, "Polygonal front knuckle flat half-width ratio relative to (h1 - h3)"),
    "edge_chamfer_ratio": (0.35, "Outer leaf front lateral edge 45-deg bevel ratio relative to h2"),
    "pocket_depth_ratio": (0.20, "Rear cored vertical relief pocket depth ratio relative to h2"),
}


def get_type_a_rows() -> list[dict[str, Any]]:
    rows = []
    for s in BASE_SIZES:
        for mat in ("ZD", "NI", "A4", "AL"):
            l3 = s["l3_ZD"] if mat == "ZD" else s["l3_NI_A4_AL"]
            x_cut = round(max(s["l1"] / 2.0 - l3, s["h3"]) + 0.15, 4)
            rows.append(
                {
                    "SKU": f"{mat}-{s['Size']}",
                    "Size": s["Size"],
                    "Material": mat,
                    "l1": s["l1"],
                    "l2": s["l2"],
                    "d2": s["d2"],
                    "d3": s["d3"],
                    "h1": s["h1"],
                    "h2": s["h2"],
                    "h3": s["h3"],
                    "h4": s["h4"],
                    "l3": l3,
                    "m1": s["m1"],
                    "m2": s["m2"],
                    "d_cs": s["d_cs"],
                    "x_cut": x_cut,
                }
            )
    return rows


def get_type_c_rows() -> list[dict[str, Any]]:
    rows = []
    for s in BASE_SIZES:
        if s["d1_nom"] <= 0:
            continue
        for mat in ("ZD", "NI"):
            l3 = s["l3_ZD"] if mat == "ZD" else s["l3_NI_A4_AL"]
            l4 = s["l4_ZD"] if mat == "ZD" else s["l4_NI"]
            x_cut = round(max(s["l1"] / 2.0 - l3, s["h3"]) + 0.15, 4)
            rows.append(
                {
                    "SKU": f"{mat}-{s['Size']}",
                    "Size": s["Size"],
                    "Material": mat,
                    "l1": s["l1"],
                    "l2": s["l2"],
                    "d1_nom": s["d1_nom"],
                    "d3": s["d3"],
                    "h1": s["h1"],
                    "h2": s["h2"],
                    "h3": s["h3"],
                    "h4": s["h4"],
                    "l3": l3,
                    "l4": l4,
                    "m1": s["m1"],
                    "m2": s["m2"],
                    "d_cs": s["d_cs"],
                    "x_cut": x_cut,
                }
            )
    return rows


def _origin_plane(body: Any, tag: str) -> Any:
    for feat in body.Origin.OriginFeatures:
        if tag in feat.Name:
            return feat
    raise RuntimeError(f"Origin plane {tag} not found on {body.Name}")


def _new_sketch(body: Any, name: str, plane: Any) -> Any:
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(plane, "")]
    sk.MapMode = "FlatFace"
    return sk


def _add_closed_poly(sk: Any, pts: list[tuple[float, float]]) -> list[int]:
    """Add a closed polygon of line segments to `sk` with Coincident vertex constraints."""
    n = len(pts)
    gids = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        gid = sk.addGeometry(Part.LineSegment(App.Vector(x1, y1, 0), App.Vector(x2, y2, 0)), False)
        gids.append(gid)
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", gids[i], 2, gids[(i + 1) % n], 1))
    return gids


def _build_leaf_body(
    doc: App.Document,
    body_name: str,
    side: int,
    hinge_type: str,
    seed: dict[str, float],
) -> Any:
    """Build LeftLeaf (side=-1, owns segments 2 & 4) or RightLeaf (side=+1, owns segments 1 & 3).

    On XZ_Plane:
      sketch X = global X
      sketch Y = global Z
      sketch normal (+Z) = global -Y
    On XY_Plane:
      sketch X = global X
      sketch Y = global Y
      sketch normal (+Z) = global +Z
    """
    assert side in (-1, 1)
    body = doc.addObject("PartDesign::Body", body_name)
    xz = _origin_plane(body, "XZ")
    xy = _origin_plane(body, "XY")

    l1 = seed["l1"]
    l2 = seed["l2"]
    l3 = seed["l3"]
    h1 = seed["h1"]
    h2 = seed["h2"]
    h3 = seed["h3"]
    d3 = seed["d3"]
    m1 = seed["m1"]
    m2 = seed["m2"]
    d_cs = seed["d_cs"]
    x_cut = seed["x_cut"]
    c_ax = ASSUMPTIONS["c_ax"][0]
    c_pin = ASSUMPTIONS["c_pin"][0]
    k_rat = ASSUMPTIONS["k_bevel_ratio"][0]
    e_rat = ASSUMPTIONS["edge_chamfer_ratio"][0]
    p_rat = ASSUMPTIONS["pocket_depth_ratio"][0]

    s_str = "-" if side < 0 else ""
    opp_str = "" if side < 0 else "-"

    # -------------------------------------------------------------------------
    # 1. LeafBase: Full-length leaf plate from |X| = x_cut to |X| = l1/2
    # -------------------------------------------------------------------------
    sk_leaf = _new_sketch(body, f"{body_name}_LeafSk", xz)
    c_edge = e_rat * h2
    z_front = h3 - h2
    # 5-point outer-chamfered leaf cross-section:
    # P0: outer rear (side * l1/2, h3)
    # P1: inner rear (side * x_cut, h3)
    # P2: inner front (side * x_cut, h3 - h2)
    # P3: outer front chamfer foot (side * (l1/2 - c_edge), h3 - h2)
    # P4: outer lateral chamfer top (side * l1/2, h3 - h2 + c_edge)
    pts_leaf = [
        (side * (l1 / 2.0), h3),
        (side * x_cut, h3),
        (side * x_cut, z_front),
        (side * (l1 / 2.0 - c_edge), z_front),
        (side * (l1 / 2.0), z_front + c_edge),
    ]
    g = _add_closed_poly(sk_leaf, pts_leaf)
    sk_leaf.addConstraint(Sketcher.Constraint("Horizontal", g[0]))  # P0-P1 rear face
    sk_leaf.addConstraint(Sketcher.Constraint("Vertical", g[1]))    # P1-P2 inner cut wall
    sk_leaf.addConstraint(Sketcher.Constraint("Horizontal", g[2]))  # P2-P3 front face
    sk_leaf.addConstraint(Sketcher.Constraint("Vertical", g[4]))    # P4-P0 outer edge

    # Anchor P0 (g[0], vertex 1) and P1 (g[0], vertex 2) & heights
    vlib.add_expr_constraint(
        sk_leaf,
        Sketcher.Constraint("DistanceX", -1, 1, g[0], 1, side * (l1 / 2.0)),
        f"{s_str}Spreadsheet.l_1 / 2",
    )
    vlib.add_expr_constraint(
        sk_leaf,
        Sketcher.Constraint("DistanceY", -1, 1, g[0], 1, h3),
        "Spreadsheet.h_3",
    )
    vlib.add_expr_constraint(
        sk_leaf,
        Sketcher.Constraint("DistanceX", -1, 1, g[0], 2, side * x_cut),
        f"{s_str}Spreadsheet.x_cut",
    )
    vlib.add_expr_constraint(
        sk_leaf,
        Sketcher.Constraint("DistanceY", g[2], 1, g[0], 2, h2),
        "Spreadsheet.h_2",
    )
    # 45-deg outer edge chamfer (dx = dz = edge_chamfer_ratio * h2)
    if side < 0:
        vlib.add_expr_constraint(
            sk_leaf,
            Sketcher.Constraint("DistanceX", g[3], 2, g[3], 1, c_edge),
            "Spreadsheet.edge_chamfer_ratio * Spreadsheet.h_2",
        )
    else:
        vlib.add_expr_constraint(
            sk_leaf,
            Sketcher.Constraint("DistanceX", g[3], 1, g[3], 2, c_edge),
            "Spreadsheet.edge_chamfer_ratio * Spreadsheet.h_2",
        )
    vlib.add_expr_constraint(
        sk_leaf,
        Sketcher.Constraint("DistanceY", g[3], 1, g[3], 2, c_edge),
        "Spreadsheet.edge_chamfer_ratio * Spreadsheet.h_2",
    )

    pad_leaf = body.newObject("PartDesign::Pad", f"{body_name}_LeafPad")
    pad_leaf.Profile = sk_leaf
    pad_leaf.Midplane = True
    pad_leaf.Length = l2
    pad_leaf.setExpression("Length", "Spreadsheet.l_2")

    # -------------------------------------------------------------------------
    # 2. KnuckleWeb + KnuckleCutout: Interleaved 2-of-4 knuckle segments
    # -------------------------------------------------------------------------
    sk_kn = _new_sketch(body, f"{body_name}_KnuckleSk", xz)
    r_k = h1 - h3
    c_k = k_rat * r_k
    x_overlap = x_cut + 1.0
    x_rear_step = l1 / 2.0 - l3

    # Build closed knuckle profile bridging from inside LeafPad (side * (x_cut + 1.0)) around origin (0,0).
    # For LeftLeaf (side = -1):
    #   Q0 = (-x_overlap, +h3)
    #   Q1 = (-x_rear_step, +h3)
    #   Q2 = (0, +r_k)
    #   Arc from Q2=(0, +r_k) clockwise to Q3=(+r_k, 0) [CCW arc from (+r_k, 0) to (0, +r_k)]
    #   Q3 = (+r_k, 0)
    #   Q4 = (+r_k, -c_k)
    #   Q5 = (+c_k, -r_k)
    #   Q6 = (-c_k, -r_k)
    #   Q7 = (-r_k, -c_k)
    #   Q8 = (-r_k, z_front)
    #   Q9 = (-x_overlap, z_front)
    # For RightLeaf (side = +1), exact mirror across X = 0!
    q0 = (side * x_overlap, h3)
    q1 = (side * x_rear_step, h3)
    q2 = (0.0, r_k)
    q3 = (-side * r_k, 0.0)
    q4 = (-side * r_k, -c_k)
    q5 = (-side * c_k, -r_k)
    q6 = (side * c_k, -r_k)
    q7 = (side * r_k, -c_k)
    q8 = (side * r_k, z_front)
    q9 = (side * x_overlap, z_front)

    l0 = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q0, 0), App.Vector(*q1, 0)), False)
    l1_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q1, 0), App.Vector(*q2, 0)), False)
    if side < 0:
        # CCW arc from Q3=(+r_k, 0) [angle 0] to Q2=(0, +r_k) [angle pi/2]
        arc = sk_kn.addGeometry(
            Part.ArcOfCircle(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), r_k), 0.0, math.pi / 2.0),
            False,
        )
        # On CCW arc: vertex 1 is start (+r_k, 0) = Q3, vertex 2 is end (0, +r_k) = Q2, vertex 3 is center
        q2_arc_v, q3_arc_v = 2, 1
    else:
        # CCW arc from Q2=(0, +r_k) [angle pi/2] to Q3=(-r_k, 0) [angle pi]
        arc = sk_kn.addGeometry(
            Part.ArcOfCircle(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), r_k), math.pi / 2.0, math.pi),
            False,
        )
        q2_arc_v, q3_arc_v = 1, 2

    l3_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q3, 0), App.Vector(*q4, 0)), False)
    l4_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q4, 0), App.Vector(*q5, 0)), False)
    l5_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q5, 0), App.Vector(*q6, 0)), False)
    l6_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q6, 0), App.Vector(*q7, 0)), False)
    l7_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q7, 0), App.Vector(*q8, 0)), False)
    l8_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q8, 0), App.Vector(*q9, 0)), False)
    l9_seg = sk_kn.addGeometry(Part.LineSegment(App.Vector(*q9, 0), App.Vector(*q0, 0)), False)

    # Coincidences
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l0, 2, l1_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l1_seg, 2, arc, q2_arc_v))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", arc, q3_arc_v, l3_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l3_seg, 2, l4_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l4_seg, 2, l5_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l5_seg, 2, l6_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l6_seg, 2, l7_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l7_seg, 2, l8_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l8_seg, 2, l9_seg, 1))
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", l9_seg, 2, l0, 1))

    # Geometric alignments
    sk_kn.addConstraint(Sketcher.Constraint("Coincident", arc, 3, -1, 1))     # Arc center at (0,0)
    sk_kn.addConstraint(Sketcher.Constraint("PointOnObject", arc, q2_arc_v, -2))  # Q2 on Z-axis (X=0)
    sk_kn.addConstraint(Sketcher.Constraint("PointOnObject", arc, q3_arc_v, -1))  # Q3 on X-axis (Z=0)
    sk_kn.addConstraint(Sketcher.Constraint("Horizontal", l0))
    sk_kn.addConstraint(Sketcher.Constraint("Vertical", l3_seg))
    sk_kn.addConstraint(Sketcher.Constraint("Horizontal", l5_seg))
    sk_kn.addConstraint(Sketcher.Constraint("Vertical", l7_seg))
    sk_kn.addConstraint(Sketcher.Constraint("Horizontal", l8_seg))
    sk_kn.addConstraint(Sketcher.Constraint("Vertical", l9_seg))

    # Dimensional expressions
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("Radius", arc, r_k),
        "Spreadsheet.h_1 - Spreadsheet.h_3",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceX", -1, 1, l0, 1, side * x_overlap),
        f"{s_str}(Spreadsheet.x_cut + 1.0)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceY", -1, 1, l0, 1, h3),
        "Spreadsheet.h_3",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceX", -1, 1, l0, 2, side * x_rear_step),
        f"{s_str}(Spreadsheet.l_1 / 2 - Spreadsheet.l_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceY", -1, 1, l5_seg, 1, -r_k),
        "-(Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceX", -1, 1, l5_seg, 1, -side * c_k),
        f"{opp_str}Spreadsheet.k_bevel_ratio * (Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceX", -1, 1, l5_seg, 2, side * c_k),
        f"{s_str}Spreadsheet.k_bevel_ratio * (Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceY", -1, 1, l3_seg, 2, -c_k),
        "-Spreadsheet.k_bevel_ratio * (Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceY", -1, 1, l7_seg, 1, -c_k),
        "-Spreadsheet.k_bevel_ratio * (Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceX", -1, 1, l7_seg, 1, side * r_k),
        f"{s_str}(Spreadsheet.h_1 - Spreadsheet.h_3)",
    )
    vlib.add_expr_constraint(
        sk_kn,
        Sketcher.Constraint("DistanceY", l9_seg, 1, l9_seg, 2, h2),
        "Spreadsheet.h_2",
    )

    pad_kn = body.newObject("PartDesign::Pad", f"{body_name}_KnucklePad")
    pad_kn.Profile = sk_kn
    pad_kn.Midplane = True
    pad_kn.Length = l2
    pad_kn.setExpression("Length", "Spreadsheet.l_2")

    # Pocket away the 2 alternating knuckle segments owned by the opposing leaf:
    # Segments from top (+Y = +l2/2) to bottom (-Y = -l2/2):
    #   Seg 1: [+l2/4, +l2/2] -> owned by RightLeaf (cut from LeftLeaf)
    #   Seg 2: [0,     +l2/4] -> owned by LeftLeaf  (cut from RightLeaf)
    #   Seg 3: [-l2/4, 0]     -> owned by RightLeaf (cut from LeftLeaf)
    #   Seg 4: [-l2/2, -l2/4] -> owned by LeftLeaf  (cut from RightLeaf)
    sk_cut = _new_sketch(body, f"{body_name}_KnuckleCutSk", xy)
    if side < 0:
        # LeftLeaf: cut Seg 1 [l2/4 - c_ax, l2/2 + 2] and Seg 3 [-l2/4 - c_ax, +c_ax]
        # across X in [-x_cut, +(r_k + 2)]
        x_lo, x_hi = -x_cut, r_k + 2.0
        x_lo_expr = "-Spreadsheet.x_cut"
        x_hi_expr = "(Spreadsheet.h_1 - Spreadsheet.h_3) + 2.0"
        y_intervals = [
            (l2 / 4.0 - c_ax, l2 / 2.0 + 2.0, "Spreadsheet.l_2 / 4 - Spreadsheet.c_ax", "Spreadsheet.l_2 / 2 + 2.0"),
            (-l2 / 4.0 - c_ax, c_ax, "-Spreadsheet.l_2 / 4 - Spreadsheet.c_ax", "Spreadsheet.c_ax"),
        ]
    else:
        # RightLeaf: cut Seg 2 [-c_ax, l2/4 + c_ax] and Seg 4 [-l2/2 - 2, -l2/4 + c_ax]
        # across X in [-(r_k + 2), +x_cut]
        x_lo, x_hi = -(r_k + 2.0), x_cut
        x_lo_expr = "-((Spreadsheet.h_1 - Spreadsheet.h_3) + 2.0)"
        x_hi_expr = "Spreadsheet.x_cut"
        y_intervals = [
            (-c_ax, l2 / 4.0 + c_ax, "-Spreadsheet.c_ax", "Spreadsheet.l_2 / 4 + Spreadsheet.c_ax"),
            (-l2 / 2.0 - 2.0, -l2 / 4.0 + c_ax, "-Spreadsheet.l_2 / 2 - 2.0", "-Spreadsheet.l_2 / 4 + Spreadsheet.c_ax"),
        ]

    for y_a, y_b, ya_expr, yb_expr in y_intervals:
        rg = _add_closed_poly(sk_cut, [(x_lo, y_a), (x_hi, y_a), (x_hi, y_b), (x_lo, y_b)])
        sk_cut.addConstraint(Sketcher.Constraint("Horizontal", rg[0]))
        sk_cut.addConstraint(Sketcher.Constraint("Vertical", rg[1]))
        sk_cut.addConstraint(Sketcher.Constraint("Horizontal", rg[2]))
        sk_cut.addConstraint(Sketcher.Constraint("Vertical", rg[3]))
        vlib.add_expr_constraint(sk_cut, Sketcher.Constraint("DistanceX", -1, 1, rg[0], 1, x_lo), x_lo_expr)
        vlib.add_expr_constraint(sk_cut, Sketcher.Constraint("DistanceX", -1, 1, rg[0], 2, x_hi), x_hi_expr)
        vlib.add_expr_constraint(sk_cut, Sketcher.Constraint("DistanceY", -1, 1, rg[0], 1, y_a), ya_expr)
        vlib.add_expr_constraint(sk_cut, Sketcher.Constraint("DistanceY", -1, 1, rg[2], 1, y_b), yb_expr)

    pkt_kn = body.newObject("PartDesign::Pocket", f"{body_name}_KnuckleCut")
    pkt_kn.Profile = sk_cut
    pkt_kn.Type = 1  # ThroughAll
    pkt_kn.Midplane = True

    # -------------------------------------------------------------------------
    # 3. PinBore: Coaxial plain-bearing bore (d3 + 2*c_pin) along Y-axis
    # -------------------------------------------------------------------------
    sk_bore = _new_sketch(body, f"{body_name}_PinBoreSk", xz)
    c_id = sk_bore.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), d3 / 2.0 + c_pin), False)
    sk_bore.addConstraint(Sketcher.Constraint("Coincident", c_id, 3, -1, 1))
    vlib.add_expr_constraint(
        sk_bore,
        Sketcher.Constraint("Diameter", c_id, d3 + 2.0 * c_pin),
        "Spreadsheet.d_3 + 2 * Spreadsheet.c_pin",
    )
    pkt_bore = body.newObject("PartDesign::Pocket", f"{body_name}_PinBore")
    pkt_bore.Profile = sk_bore
    pkt_bore.Type = 1  # ThroughAll
    pkt_bore.Midplane = True

    # -------------------------------------------------------------------------
    # 4. Rear Cored Vertical Relief Pocket (between upper & lower mounting bosses)
    # -------------------------------------------------------------------------
    sk_rel = _new_sketch(body, f"{body_name}_RearReliefSk", xy)
    sk_rel.AttachmentOffset = App.Placement(App.Vector(0, 0, h3), App.Rotation())
    sk_rel.setExpression(".AttachmentOffset.Base.z", "Spreadsheet.h_3")

    x_center = side * (m1 / 2.0)
    half_w = 0.28 * d_cs
    half_len = m2 / 2.0 - 0.72 * d_cs
    rx1, rx2 = x_center - half_w, x_center + half_w
    ry1, ry2 = -half_len, half_len
    rg_rel = _add_closed_poly(sk_rel, [(rx1, ry1), (rx2, ry1), (rx2, ry2), (rx1, ry2)])
    sk_rel.addConstraint(Sketcher.Constraint("Horizontal", rg_rel[0]))
    sk_rel.addConstraint(Sketcher.Constraint("Vertical", rg_rel[1]))
    sk_rel.addConstraint(Sketcher.Constraint("Horizontal", rg_rel[2]))
    sk_rel.addConstraint(Sketcher.Constraint("Vertical", rg_rel[3]))
    vlib.add_expr_constraint(
        sk_rel,
        Sketcher.Constraint("DistanceX", -1, 1, rg_rel[0], 1, rx1),
        f"{s_str}Spreadsheet.m_1 / 2 - 0.28 * Spreadsheet.d_cs",
    )
    vlib.add_expr_constraint(
        sk_rel,
        Sketcher.Constraint("DistanceX", -1, 1, rg_rel[0], 2, rx2),
        f"{s_str}Spreadsheet.m_1 / 2 + 0.28 * Spreadsheet.d_cs",
    )
    vlib.add_expr_constraint(
        sk_rel,
        Sketcher.Constraint("DistanceY", -1, 1, rg_rel[0], 1, ry1),
        "-(Spreadsheet.m_2 / 2 - 0.72 * Spreadsheet.d_cs)",
    )
    vlib.add_expr_constraint(
        sk_rel,
        Sketcher.Constraint("DistanceY", -1, 1, rg_rel[2], 1, ry2),
        "Spreadsheet.m_2 / 2 - 0.72 * Spreadsheet.d_cs",
    )

    pkt_rel = body.newObject("PartDesign::Pocket", f"{body_name}_RearRelief")
    pkt_rel.Profile = sk_rel
    pkt_rel.Length = p_rat * h2
    pkt_rel.setExpression("Length", "Spreadsheet.pocket_depth_ratio * Spreadsheet.h_2")

    # -------------------------------------------------------------------------
    # 5. Mounting Features: Type A (2x DIN 7991 Countersunk Bores) vs Type C (2x Rear Studs)
    # -------------------------------------------------------------------------
    # Remember: On XZ_Plane, sketch normal (+Z) points along global -Y,
    # so AttachmentOffset.Base.z = -m2/2 places sketch at global Y = +m2/2,
    # and AttachmentOffset.Base.z = +m2/2 places sketch at global Y = -m2/2.
    for idx_pos, (z_off_sign, tag_pos) in enumerate([("-", "Upper"), ("", "Lower")]):
        z_off_num = (-1.0 if z_off_sign == "-" else 1.0) * (m2 / 2.0)

        if hinge_type == "A":
            d2 = seed["d2"]
            r_bore = d2 / 2.0
            r_cs = d_cs / 2.0
            cs_depth = r_cs - r_bore  # Exact 90-deg included cone angle -> 45-deg half-angle!
            x_axis = side * (m1 / 2.0)

            sk_h = _new_sketch(body, f"{body_name}_CSHole{tag_pos}Sk", xz)
            sk_h.AttachmentOffset = App.Placement(App.Vector(0, 0, z_off_num), App.Rotation())
            sk_h.setExpression(".AttachmentOffset.Base.z", f"{z_off_sign}Spreadsheet.m_2 / 2")

            # Construction revolution axis along hole centerline X = side * m1/2
            ax_id = sk_h.addGeometry(
                Part.LineSegment(App.Vector(x_axis, z_front - 1.0, 0), App.Vector(x_axis, h3 + 1.0, 0)),
                True,
            )
            sk_h.addConstraint(Sketcher.Constraint("Vertical", ax_id))
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceX", -1, 1, ax_id, 1, x_axis),
                f"{s_str}Spreadsheet.m_1 / 2",
            )

            # Half-section profile on +X side of construction axis:
            # Opens WIDE (r_cs) on FRONT face (Z = h3 - h2) and NARROW (r_bore) on REAR face (Z = +h3)!
            # Slight axial overshoot (+-0.05 mm) ensures crisp boolean cut on top/bottom faces:
            # Wait: at Z = z_front, cone mouth radius is r_cs; extend straight cylinder of r_cs down 0.2 mm into air (z_front - 0.2)
            # and extend straight bore of r_bore up 0.2 mm into air (h3 + 0.2)!
            hp = [
                (x_axis, z_front - 0.2),
                (x_axis + r_cs, z_front - 0.2),
                (x_axis + r_cs, z_front),
                (x_axis + r_bore, z_front + cs_depth),
                (x_axis + r_bore, h3 + 0.2),
                (x_axis, h3 + 0.2),
            ]
            hg = _add_closed_poly(sk_h, hp)
            sk_h.addConstraint(Sketcher.Constraint("PointOnObject", hg[0], 1, ax_id))
            sk_h.addConstraint(Sketcher.Constraint("PointOnObject", hg[5], 1, ax_id))
            sk_h.addConstraint(Sketcher.Constraint("Horizontal", hg[0]))
            sk_h.addConstraint(Sketcher.Constraint("Vertical", hg[1]))
            sk_h.addConstraint(Sketcher.Constraint("Vertical", hg[3]))
            sk_h.addConstraint(Sketcher.Constraint("Horizontal", hg[4]))

            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceY", -1, 1, hg[0], 1, z_front - 0.2),
                "Spreadsheet.h_3 - Spreadsheet.h_2 - 0.2",
            )
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceY", -1, 1, hg[1], 2, z_front),
                "Spreadsheet.h_3 - Spreadsheet.h_2",
            )
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceY", hg[1], 2, hg[2], 2, cs_depth),
                "(Spreadsheet.d_cs - Spreadsheet.d_2) / 2",
            )
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceY", -1, 1, hg[4], 1, h3 + 0.2),
                "Spreadsheet.h_3 + 0.2",
            )
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceX", hg[0], 1, hg[0], 2, r_cs),
                "Spreadsheet.d_cs / 2",
            )
            vlib.add_expr_constraint(
                sk_h,
                Sketcher.Constraint("DistanceX", hg[5], 1, hg[3], 2, r_bore),
                "Spreadsheet.d_2 / 2",
            )

            grv = body.newObject("PartDesign::Groove", f"{body_name}_CSHole{tag_pos}")
            grv.Profile = sk_h
            grv.ReferenceAxis = (sk_h, ["Axis0"])
            grv.Angle = 360.0

        elif hinge_type == "C":
            d1_nom = seed["d1_nom"]
            l4 = seed["l4"]
            r_stud = d1_nom / 2.0
            c_tip = 0.5  # Standard metric thread end chamfer
            x_axis = side * (m1 / 2.0)

            sk_s = _new_sketch(body, f"{body_name}_Stud{tag_pos}Sk", xz)
            sk_s.AttachmentOffset = App.Placement(App.Vector(0, 0, z_off_num), App.Rotation())
            sk_s.setExpression(".AttachmentOffset.Base.z", f"{z_off_sign}Spreadsheet.m_2 / 2")

            ax_id = sk_s.addGeometry(
                Part.LineSegment(App.Vector(x_axis, h3 - 1.5, 0), App.Vector(x_axis, h3 + l4 + 1.0, 0)),
                True,
            )
            sk_s.addConstraint(Sketcher.Constraint("Vertical", ax_id))
            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceX", -1, 1, ax_id, 1, x_axis),
                f"{s_str}Spreadsheet.m_1 / 2",
            )

            # Stud embeds 1.0 mm inside leaf rear pad (Z = h3 - 1.0) and protrudes +l4 from rear face (to Z = h3 + l4)
            sp = [
                (x_axis, h3 - 1.0),
                (x_axis + r_stud, h3 - 1.0),
                (x_axis + r_stud, h3 + l4 - c_tip),
                (x_axis + r_stud - c_tip, h3 + l4),
                (x_axis, h3 + l4),
            ]
            sg = _add_closed_poly(sk_s, sp)
            sk_s.addConstraint(Sketcher.Constraint("PointOnObject", sg[0], 1, ax_id))
            sk_s.addConstraint(Sketcher.Constraint("PointOnObject", sg[4], 1, ax_id))
            sk_s.addConstraint(Sketcher.Constraint("Horizontal", sg[0]))
            sk_s.addConstraint(Sketcher.Constraint("Vertical", sg[1]))
            sk_s.addConstraint(Sketcher.Constraint("Horizontal", sg[3]))

            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceY", -1, 1, sg[0], 1, h3 - 1.0),
                "Spreadsheet.h_3 - 1.0",
            )
            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceY", -1, 1, sg[3], 2, h3 + l4),
                "Spreadsheet.h_3 + Spreadsheet.l_4",
            )
            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceY", sg[1], 2, sg[3], 2, c_tip),
                "0.5",
            )
            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceX", sg[0], 1, sg[0], 2, r_stud),
                "Spreadsheet.d_1_nom / 2" if "d_1_nom" in ("d1_nom",) else "Spreadsheet.d1_nom / 2",
            )
            vlib.add_expr_constraint(
                sk_s,
                Sketcher.Constraint("DistanceX", sg[4], 1, sg[2], 2, r_stud - c_tip),
                "Spreadsheet.d1_nom / 2 - 0.5",
            )

            rev = body.newObject("PartDesign::Revolution", f"{body_name}_Stud{tag_pos}")
            rev.Profile = sk_s
            rev.ReferenceAxis = (sk_s, ["Axis0"])
            rev.Angle = 360.0

    return body


def _build_pin_body(doc: App.Document, seed: dict[str, float]) -> Any:
    """Build captive stainless HingePin along Y-axis, centered at (0,0,0), recessed inside l2."""
    body = doc.addObject("PartDesign::Body", "HingePin")
    xz = _origin_plane(body, "XZ")
    l2 = seed["l2"]
    d3 = seed["d3"]
    rec = ASSUMPTIONS["pin_recess"][0]
    r_pin = d3 / 2.0
    half_len = l2 / 2.0 - rec
    c_end = 0.25

    # Revolve on XY_Plane around Y-axis so both chamfered ends are built in a single feature!
    xy = _origin_plane(body, "XY")
    sk = _new_sketch(body, "HingePin_Sk", xy)

    # On XY_Plane: sketch X = global X (radial), sketch Y = global Y (axial along pin!)
    # Axis1 (-2) is sketch Y-axis (global Y-axis)!
    pts = [
        (0.0, -half_len),
        (r_pin - c_end, -half_len),
        (r_pin, -half_len + c_end),
        (r_pin, half_len - c_end),
        (r_pin - c_end, half_len),
        (0.0, half_len),
    ]
    g = _add_closed_poly(sk, pts)
    sk.addConstraint(Sketcher.Constraint("PointOnObject", g[0], 1, -2))
    sk.addConstraint(Sketcher.Constraint("PointOnObject", g[5], 1, -2))
    sk.addConstraint(Sketcher.Constraint("Horizontal", g[0]))
    sk.addConstraint(Sketcher.Constraint("Vertical", g[2]))
    sk.addConstraint(Sketcher.Constraint("Horizontal", g[4]))

    vlib.add_expr_constraint(
        sk,
        Sketcher.Constraint("DistanceY", -1, 1, g[0], 1, -half_len),
        "-(Spreadsheet.l_2 / 2 - Spreadsheet.pin_recess)",
    )
    vlib.add_expr_constraint(
        sk,
        Sketcher.Constraint("DistanceY", -1, 1, g[4], 2, half_len),
        "Spreadsheet.l_2 / 2 - Spreadsheet.pin_recess",
    )
    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", g[0], 2, g[1], 2, c_end), "0.25")
    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", g[2], 2, g[4], 1, c_end), "0.25")
    vlib.add_expr_constraint(
        sk,
        Sketcher.Constraint("DistanceX", g[0], 1, g[2], 1, r_pin),
        "Spreadsheet.d_3 / 2",
    )
    vlib.add_expr_constraint(
        sk,
        Sketcher.Constraint("DistanceX", g[0], 1, g[0], 2, r_pin - c_end),
        "Spreadsheet.d_3 / 2 - 0.25",
    )
    vlib.add_expr_constraint(
        sk,
        Sketcher.Constraint("DistanceX", g[5], 1, g[4], 1, r_pin - c_end),
        "Spreadsheet.d_3 / 2 - 0.25",
    )

    rev = body.newObject("PartDesign::Revolution", "HingePin_Rev")
    rev.Profile = sk
    rev.ReferenceAxis = (sk, ["V_Axis"])
    rev.Angle = 360.0
    return body


def _find_coaxial_pin_cyl_face(body: Any, target_r: float) -> str:
    """Find the cylindrical FaceN coaxial with the Y-axis (X=0, Z=0) matching `target_r`."""
    best_name = None
    best_err = 1e9
    for idx, f in enumerate(body.Shape.Faces, start=1):
        surf = f.Surface
        if isinstance(surf, Part.Cylinder):
            ax = surf.Axis
            # Coaxial with Y-axis: |ax.y| ~ 1, center X ~ 0, Z ~ 0
            if abs(abs(ax.y) - 1.0) < 1e-3 and math.hypot(surf.Center.x, surf.Center.z) < 1e-2:
                err = abs(surf.Radius - target_r)
                if err < best_err:
                    best_err = err
                    best_name = f"Face{idx}"
    if not best_name:
        raise RuntimeError(f"Could not find coaxial Y-cylinder (r~{target_r}) on {body.Name}")
    return best_name


def build_hinge_document(hinge_type: str, out_path: pathlib.Path) -> tuple[App.Document, Any, dict[str, str]]:
    """Build and save complete native FreeCAD 1.1 document for Type A or Type C."""
    doc_name = "GN237_TypeA" if hinge_type == "A" else "GN237_TypeC"
    if doc_name in App.listDocuments():
        App.closeDocument(doc_name)
    doc = App.newDocument(doc_name)

    if hinge_type == "A":
        rows = get_type_a_rows()
        cols = [
            "SKU", "Size", "Material", "l1", "l2", "d2", "d3",
            "h1", "h2", "h3", "h4", "l3", "m1", "m2", "d_cs", "x_cut",
        ]
    else:
        rows = get_type_c_rows()
        cols = [
            "SKU", "Size", "Material", "l1", "l2", "d1_nom", "d3",
            "h1", "h2", "h3", "h4", "l3", "l4", "m1", "m2", "d_cs", "x_cut",
        ]

    default_selectors = {"SKU": "'ZD-40-40"}
    sheet, alias_map = vlib.build_catalog_sheet(
        doc=doc,
        selectors=default_selectors,
        columns=cols,
        rows=rows,
        assumptions=ASSUMPTIONS,
    )

    seed = next(r for r in rows if r["SKU"] == "ZD-40-40")

    left_leaf = _build_leaf_body(doc, "LeftLeaf", side=-1, hinge_type=hinge_type, seed=seed)
    right_leaf = _build_leaf_body(doc, "RightLeaf", side=+1, hinge_type=hinge_type, seed=seed)
    hinge_pin = _build_pin_body(doc, seed=seed)
    doc.recompute()

    # Check for any invalid states before creating assembly
    bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
    if bad:
        for name in bad:
            obj = doc.getObject(name)
            print(f"ERROR in {name}: {obj.State} -> {getattr(obj, 'StatusString', '')}")
        raise RuntimeError(f"Recompute errors in {doc_name}: {bad}")

    r_bore = seed["d3"] / 2.0 + ASSUMPTIONS["c_pin"][0]
    r_pin = seed["d3"] / 2.0
    left_cyl = _find_coaxial_pin_cyl_face(left_leaf, r_bore)
    right_cyl = _find_coaxial_pin_cyl_face(right_leaf, r_bore)
    pin_cyl = _find_coaxial_pin_cyl_face(hinge_pin, r_pin)

    # Type A achieves the full [-90 deg, +180 deg] leaf-stop range;
    # Type C achieves +180 deg positively, while rear-projecting studs (d1 x l4 at +-m1/2)
    # physically abut at -2*atan((m1/2 - d1/2)/(h3 + l4)) = -57.5 deg (NI-60-60) to -65.9 deg (ZD-50-50).
    neg_limit_deg = -90.0 if hinge_type == "A" else -57.0

    vlib.create_native_assembly(
        doc=doc,
        bodies=[left_leaf, right_leaf, hinge_pin],
        grounded_body=left_leaf,
        joints=[
            {
                "name": "CaptivePinFixed",
                "type": "Fixed",
                "body1": left_leaf,
                "ref1": left_cyl,
                "body2": hinge_pin,
                "ref2": pin_cyl,
            },
            {
                "name": "HingeRevolute",
                "type": "Revolute",
                "body1": hinge_pin,
                "ref1": pin_cyl,
                "body2": right_leaf,
                "ref2": right_cyl,
                "angle_min": neg_limit_deg,
                "angle_max": 180.0,
            },
        ],
        assembly_name="Assembly",
    )

    doc.recompute()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveAs(str(out_path))
    return doc, sheet, alias_map


def export_step_variants(
    doc_a: App.Document,
    sheet_a: Any,
    doc_c: App.Document,
    sheet_c: Any,
    variants_dir: pathlib.Path,
) -> dict[str, Any]:
    """Export rest-pose and +180 deg moved-pose STEP files across small, middle, and large SKUs."""
    variants_dir.mkdir(parents=True, exist_ok=True)
    index: dict[str, Any] = {}

    export_specs = [
        # Type A (smallest, lower-mid, upper-mid stainless, largest)
        ("GN_237-ZD-30-30-A-SW", "GN 237-ZD-30-30-A-SW", "model.FCStd", doc_a, sheet_a, {"SKU": "ZD-30-30"}),
        ("GN_237-ZD-40-40-A-SW", "GN 237-ZD-40-40-A-SW", "model.FCStd", doc_a, sheet_a, {"SKU": "ZD-40-40"}),
        ("GN_237-NI-50-50-A-GS", "GN 237-NI-50-50-A-GS", "model.FCStd", doc_a, sheet_a, {"SKU": "NI-50-50"}),
        ("GN_237-ZD-60-60-A-SR", "GN 237-ZD-60-60-A-SR", "model.FCStd", doc_a, sheet_a, {"SKU": "ZD-60-60"}),
        # Type C (smallest Type C, middle Type C, largest Type C)
        ("GN_237-ZD-40-40-C-SW", "GN 237-ZD-40-40-C-SW", "model_C.FCStd", doc_c, sheet_c, {"SKU": "ZD-40-40"}),
        ("GN_237-NI-50-50-C-GS", "GN 237-NI-50-50-C-GS", "model_C.FCStd", doc_c, sheet_c, {"SKU": "NI-50-50"}),
        ("GN_237-NI-60-60-C-GS", "GN 237-NI-60-60-C-GS", "model_C.FCStd", doc_c, sheet_c, {"SKU": "NI-60-60"}),
    ]

    for stem, designation, doc_file, doc, sh, sels in export_specs:
        sku_cell = sh.getCellFromAlias("SKU")
        sh.set(sku_cell, f"'{sels['SKU']}")
        doc.recompute()

        left = doc.getObject("LeftLeaf")
        right = doc.getObject("RightLeaf")
        pin = doc.getObject("HingePin")

        # 1) Rest pose (0 deg coplanar open state)
        right.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()
        rest_file = f"{stem}.step"
        comp_rest = Part.makeCompound([left.Shape.copy(), right.Shape.copy(), pin.Shape.copy()])
        comp_rest.exportStep(str(variants_dir / rest_file))
        index[rest_file] = {
            "designation": designation,
            "document": doc_file,
            "selectors": dict(sels),
            "state": "0_deg_rest",
        }

        # 2) Far documented motion limit (+180 deg positive knuckle-side fold)
        moved_shape = right.Shape.copy()
        moved_shape.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), 180.0))
        moved_file = f"{stem}__moved.step"
        comp_moved = Part.makeCompound([left.Shape.copy(), moved_shape, pin.Shape.copy()])
        comp_moved.exportStep(str(variants_dir / moved_file))
        index[moved_file] = {
            "designation": designation,
            "document": doc_file,
            "selectors": dict(sels),
            "state": "180_deg_positive_limit",
        }

    # Restore default ZD-40-40 state and re-save cleanly
    for doc, sh, out_name in [(doc_a, sheet_a, "model.FCStd"), (doc_c, sheet_c, "model_C.FCStd")]:
        sh.set(sh.getCellFromAlias("SKU"), "'ZD-40-40")
        doc.getObject("RightLeaf").Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()
        doc.saveAs(str(ROOT / out_name))

    index_path = variants_dir / "index.json"
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return index


def main() -> None:
    model_a_path = ROOT / "model.FCStd"
    model_c_path = ROOT / "model_C.FCStd"
    variants_dir = ROOT / "variants"

    print("Building model.FCStd (GN 237 Type A)...")
    doc_a, sh_a, _ = build_hinge_document("A", model_a_path)
    print("Building model_C.FCStd (GN 237 Type C)...")
    doc_c, sh_c, _ = build_hinge_document("C", model_c_path)

    print("Exporting STEP variants & variants/index.json...")
    idx = export_step_variants(doc_a, sh_a, doc_c, sh_c, variants_dir)
    print(f"Done! Built model.FCStd, model_C.FCStd, and {len(idx)} STEP variants.")


if __name__ == "__main__":
    main()

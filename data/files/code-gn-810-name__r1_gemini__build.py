#!/usr/bin/env python3
"""build.py — Parametric Native FreeCAD 1.1 Builder for JW Winco / Ganter GN 810
Vertical Acting Toggle Clamps (Types A, C, E; Steel Sizes 75..530 & Stainless Steel NI Sizes 75..230).

Generates:
  - model.FCStd   (Primary flagship Type C: U-bar + 2x GN 898 flanged washers + GN 708.1 spindle)
  - model_C.FCStd (Type C explicit copy)
  - model_A.FCStd (Type A: U-bar + 2x GN 898 flanged washers, no spindle)
  - model_E.FCStd (Type E: Solid clamping bar s2 + weldable clasp at l3 max.)
  - variants/*.step (rest clamped state + __moved.step at 90 deg open limit) + variants/index.json
"""
from __future__ import annotations

import json
import math
import pathlib
import re
from typing import Any

import FreeCAD as App
import Import
import Part
import Sketcher

import vibe_fc_lib as vlib

ROOT = pathlib.Path(__file__).resolve().parent
FAMILY_JSON = ROOT / "family.json"
VARIANTS_DIR = ROOT / "variants"


def _parse_thread_mm(d1_str: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", str(d1_str))
    return float(m.group(1)) if m else 6.0


def load_catalog_rows() -> tuple[list[str], list[dict[str, Any]]]:
    with open(FAMILY_JSON, encoding="utf-8") as f:
        fam = json.load(f)
    columns = [
        "Size",
        "F_H_N",
        "a",
        "b1",
        "b2",
        "b3",
        "d1_mm",
        "d2",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "l1_AC",
        "l1_E",
        "l2",
        "l3_max",
        "l4",
        "m1",
        "m2",
        "m3",
        "m4",
        "r",
        "s1",
        "s2",
        "w",
    ]
    rows: list[dict[str, Any]] = []
    for r in fam["table"]["rows"]:
        rows.append(
            {
                "Size": int(r["size_steel"]),
                "F_H_N": float(r["F_H_N"]),
                "a": float(r["a"]),
                "b1": float(r["b1"]),
                "b2": float(r["b2"]),
                "b3": float(r["b3"]),
                "d1_mm": _parse_thread_mm(r["d1"]),
                "d2": float(r["d2"]),
                "h1": float(r["h1"]),
                "h2": float(r["h2"]),
                "h3": float(r["h3"]),
                "h4": float(r["h4"]),
                "h5": float(r["h5"]),
                "l1_AC": float(r["l1_type_A_C"]),
                "l1_E": float(r["l1_type_E"]),
                "l2": float(r["l2"]),
                "l3_max": float(r["l3_max"]),
                "l4": float(r["l4"]),
                "m1": float(r["m1"]),
                "m2": float(r["m2"]),
                "m3": float(r["m3"]),
                "m4": float(r["m4"]),
                "r": float(r["r"]),
                "s1": float(r["s1"]),
                "s2": float(r["s2"]),
                "w": float(r["w"]),
            }
        )
    return columns, rows


def add_derived_expressions(sh: Any, clamp_type: str) -> None:
    """Add exact kinematic & transverse-stacking formulas to Spreadsheet so Sketcher expressions stay concise."""
    is_e = clamp_type == "E"
    # Find an empty row well below the catalog lookup table (which occupies ~rows 35..45)
    r = 52
    sh.set(f"A{r}", "=== DERIVED KINEMATIC & STACKING FORMULAS ===")
    r += 1

    meta_rows = [
        ("Type_code", f"'{clamp_type}"),
        ("Material", "'Steel"),
    ]
    for alias, val in meta_rows:
        sh.set(f"A{r}", alias)
        sh.set(f"B{r}", val)
        sh.setAlias(f"B{r}", alias)
        r += 1

    formulas: list[tuple[str, str]] = [
        # Longitudinal & vertical 4-bar linkage datums (origin: X=0 at base flange front edge, Y=0 center, Z=0 base underside)
        ("x_rear", "=-l_2 + l1_AC"),
        ("x_tip_E_pos", "=l1_E - x_rear"),  # positive magnitude of Type E front overhang (-x_tip_E)
        ("x_p4", "=-l_2 + r"),
        ("z_p4", "=h_2 + 0.5 * h_3"),
        ("x_p1", "=0.25 * b_1"),
        ("z_p1", "=s_1 + 0.45 * h_2"),
        ("x_p3", "=x_p1 - 0.03 * (x_p4 - x_p1)"),
        ("z_p3", "=h_2 + 0.22 * h_3"),
        ("x_p2", "=x_p1"),
        ("z_p2", "=z_p3 + 1.22 * (x_p4 - x_p1)"),
        ("r_ear", "=l1_AC - r"),
        ("d_pin", "=0.32 * h_3"),
        ("r_pin", "=0.5 * d_pin"),
        ("d_bore", "=d_pin + 0.2"),
        ("r_bore", "=0.5 * d_bore"),
        # Transverse Y stacking (strictly positive clearances >= 0.30 mm between all sliding links)
        ("t_arm", "=0.4 * s_2"),
        (
            "y_coup_in",
            "=0.5 * s_2 + 0.3" if is_e else "=0.0",
        ),
        (
            "y_coup_out",
            "=y_coup_in + 0.4 * s_2" if is_e else "=0.5 * b_3 - 0.35",
        ),
        ("y_arm_in", "=0.0" if is_e else "=0.5 * b_3"),
        ("y_arm_out", "=0.5 * s_2" if is_e else "=0.5 * b_3 + t_arm"),
        (
            "y_base_in",
            "=y_coup_out + 0.3" if is_e else "=y_arm_out + 0.3",
        ),
        ("y_base_out", "=y_base_in + s_1"),
        ("t_lev", "=0.75 * s_1"),
        ("y_lev_in", "=y_base_out + 0.3"),
        ("y_lev_out", "=y_lev_in + t_lev"),
        # Dual-pattern slot centers in Quadrant I (always strictly positive and x_in - x_out >= 0.5 mm even on Size 430)
        ("slot_pad", "=abs(m_2 - m_1) < 0.1 ? 0.5 : 0.0"),
        ("x_slot_f_out", "=0.5 * b_1 - 0.5 * m_2 - slot_pad"),
        ("x_slot_f_in", "=0.5 * b_1 - 0.5 * m_1 + slot_pad"),
        ("x_slot_r_in", "=0.5 * b_1 + 0.5 * m_1 - slot_pad"),
        ("x_slot_r_out", "=0.5 * b_1 + 0.5 * m_2 + slot_pad"),
        # Operating lever & handle datums
        ("z_grip_bot", "=z_p2 + 0.55 * h_3"),
        ("r_grip", "=0.48 * h_3"),
        # U-bar slot & GN 898 / GN 708.1 spindle datums
        ("x_slot_root_neg", "=l_2 - a"),  # positive magnitude since x_slot_root = -l_2 + a < 0
        ("x_spindle_neg", "=l_2 - 0.5 * a"),  # positive magnitude since x_spindle = -l_2 + 0.5*a < 0
        ("t_wash", "=0.20 * (h_4 - h_3)"),
        ("h_pad", "=l_4 - w - h_4"),
        ("z_pad_top", "=h_5 + h_pad"),
        ("z_upper_nut_top", "=h_5 + l_4 - w"),
        ("h_upper_nut", "=z_upper_nut_top - (h_2 + h_3 + t_wash)"),
    ]
    for alias, expr in formulas:
        sh.set(f"A{r}", alias)
        sh.set(f"B{r}", expr)
        sh.setAlias(f"B{r}", alias)
        r += 1


def _origin_plane(body: Any, role: str) -> Any:
    return [o for o in body.Origin.OriginFeatures if o.Role == role][0]


def _val(sh: Any, alias: str) -> float:
    return float(sh.get(sh.getCellFromAlias(alias)))


def _add_rect_sketch(
    sk: Any,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    expr_x0: str | None,
    expr_y0: str | None,
    expr_w: str,
    expr_h: str,
    x0_sign: int = 1,
    y0_sign: int = 1,
) -> None:
    """Add an axis-aligned rectangle [x0, x1] x [y0, y1] with strictly positive Sketcher distances."""
    l0 = sk.addGeometry(Part.LineSegment(App.Vector(x0, y0, 0), App.Vector(x1, y0, 0)), False)
    l1 = sk.addGeometry(Part.LineSegment(App.Vector(x1, y0, 0), App.Vector(x1, y1, 0)), False)
    l2 = sk.addGeometry(Part.LineSegment(App.Vector(x1, y1, 0), App.Vector(x0, y1, 0)), False)
    l3 = sk.addGeometry(Part.LineSegment(App.Vector(x0, y1, 0), App.Vector(x0, y0, 0)), False)
    for ga, gb in [(l0, l1), (l1, l2), (l2, l3), (l3, l0)]:
        sk.addConstraint(Sketcher.Constraint("Coincident", ga, 2, gb, 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", l0))
    sk.addConstraint(Sketcher.Constraint("Horizontal", l2))
    sk.addConstraint(Sketcher.Constraint("Vertical", l1))
    sk.addConstraint(Sketcher.Constraint("Vertical", l3))

    if expr_x0 is None:
        sk.addConstraint(Sketcher.Constraint("PointOnObject", l0, 1, -2))
    elif x0_sign >= 0:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, l0, 1, abs(x0)), expr_x0)
    else:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", l0, 1, -1, 1, abs(x0)), expr_x0)

    if expr_y0 is None:
        sk.addConstraint(Sketcher.Constraint("PointOnObject", l0, 1, -1))
    elif y0_sign >= 0:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, l0, 1, abs(y0)), expr_y0)
    else:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", l0, 1, -1, 1, abs(y0)), expr_y0)

    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", l0, 1, l0, 2, x1 - x0), expr_w)
    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", l1, 1, l1, 2, y1 - y0), expr_h)


def _add_stadium(
    sk: Any,
    xa: float,
    ya: float,
    xb: float,
    yb: float,
    r: float,
    expr_xa: str,
    expr_ya: str,
    expr_xb: str,
    expr_yb: str,
    expr_r: str,
    y_sign: int = 1,
) -> None:
    """Add a 4-element tangent stadium with xa < xb in either +Y (y_sign=1) or -Y (y_sign=-1)."""
    a1 = sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(App.Vector(xa, ya, 0), App.Vector(0, 0, 1), r), math.pi / 2, 3 * math.pi / 2),
        False,
    )
    a2 = sk.addGeometry(
        Part.ArcOfCircle(Part.Circle(App.Vector(xb, yb, 0), App.Vector(0, 0, 1), r), -math.pi / 2, math.pi / 2),
        False,
    )
    lb = sk.addGeometry(Part.LineSegment(App.Vector(xa, ya - r, 0), App.Vector(xb, yb - r, 0)), False)
    lt = sk.addGeometry(Part.LineSegment(App.Vector(xb, yb + r, 0), App.Vector(xa, ya + r, 0)), False)
    sk.addConstraint(Sketcher.Constraint("Tangent", a1, 2, lb, 1))
    sk.addConstraint(Sketcher.Constraint("Tangent", lb, 2, a2, 1))
    sk.addConstraint(Sketcher.Constraint("Tangent", a2, 2, lt, 1))
    sk.addConstraint(Sketcher.Constraint("Tangent", lt, 2, a1, 1))
    sk.addConstraint(Sketcher.Constraint("Equal", a1, a2))
    vlib.add_expr_constraint(sk, Sketcher.Constraint("Radius", a1, r), expr_r)
    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, a1, 3, xa), expr_xa)
    vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, a2, 3, xb), expr_xb)
    if y_sign >= 0:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, a1, 3, abs(ya)), expr_ya)
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, a2, 3, abs(yb)), expr_yb)
    else:
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", a1, 3, -1, 1, abs(ya)), expr_ya)
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", a2, 3, -1, 1, abs(yb)), expr_yb)


def find_cyl_face(body: Any, target_x: float, target_z: float, target_r: float, tol: float = 0.8) -> str:
    """Locate the exact Y=0 centered cylindrical FaceN on `body` coaxial with horizontal Y-axis pin/bore at (target_x, target_z)."""
    best_name = ""
    best_err = 1e9
    best_pos_err = 1e9
    for idx, face in enumerate(body.Shape.Faces):
        surf = face.Surface
        if isinstance(surf, Part.Cylinder):
            ax = surf.Axis
            if abs(abs(ax.y) - 1.0) < 0.05:
                c = surf.Center
                pos_err = math.hypot(c.x - target_x, c.z - target_z) + 2.0 * abs(surf.Radius - target_r)
                if pos_err <= tol:
                    score = pos_err + 0.25 * abs(face.CenterOfGravity.y)
                    if score < best_err:
                        best_err = score
                        best_pos_err = pos_err
                        best_name = f"Face{idx + 1}"
    if not best_name or best_pos_err > tol:
        raise RuntimeError(
            f"Could not find Y-cylindrical face on {body.Name} at ({target_x:.2f}, {target_z:.2f}) r={target_r:.2f}; best_err={best_pos_err}"
        )
    return best_name


def find_planar_face_normal_y(body: Any, target_y: float, tol: float = 0.6) -> str:
    """Locate a planar face on `body` normal to +/-Y at Y = target_y."""
    best_name = ""
    best_err = 1e9
    for idx, face in enumerate(body.Shape.Faces):
        surf = face.Surface
        if isinstance(surf, Part.Plane):
            n = face.normalAt(0, 0)
            if abs(abs(n.y) - 1.0) < 0.05:
                err = abs(face.CenterOfGravity.y - target_y)
                if err < best_err:
                    best_err = err
                    best_name = f"Face{idx + 1}"
    if not best_name or best_err > tol:
        raise RuntimeError(f"Could not find Y-planar face on {body.Name} near y={target_y}")
    return best_name


def build_base_body(doc: App.Document, sh: Any) -> Any:
    """Build Link 1 (Grounded Mounting Base): mirror-image L-brackets + 4 dual-pattern slots + fixed pins P1 & P4."""
    body = doc.addObject("PartDesign::Body", "Base")
    xy = _origin_plane(body, "XY_Plane")
    xz = _origin_plane(body, "XZ_Plane")

    b1 = _val(sh, "b_1")
    b2 = _val(sh, "b_2")
    s1 = _val(sh, "s_1")
    x_rear = _val(sh, "x_rear")
    x_p1, z_p1 = _val(sh, "x_p1"), _val(sh, "z_p1")
    x_p4, z_p4 = _val(sh, "x_p4"), _val(sh, "z_p4")
    r_ear = _val(sh, "r_ear")
    r_pin = _val(sh, "r_pin")
    y_base_in = _val(sh, "y_base_in")
    y_base_out = _val(sh, "y_base_out")
    y_lev_out = _val(sh, "y_lev_out")

    # 1. Full horizontal flange plate [0, b1] x [-b2/2, +b2/2] x [0, s1]
    sk_flange = body.newObject("Sketcher::SketchObject", "BaseFlangeSketch")
    sk_flange.AttachmentSupport = [(xy, "")]
    sk_flange.MapMode = "FlatFace"
    _add_rect_sketch(
        sk_flange,
        0.0,
        -0.5 * b2,
        b1,
        0.5 * b2,
        None,
        "0.5 * Spreadsheet.b_2",
        "Spreadsheet.b_1",
        "Spreadsheet.b_2",
        x0_sign=1,
        y0_sign=-1,
    )
    pad_flange = body.newObject("PartDesign::Pad", "BaseFlangePad")
    pad_flange.Profile = sk_flange
    pad_flange.Length = s1
    pad_flange.setExpression("Length", "Spreadsheet.s_1")

    # 2. Vertical side walls on +Y [y_base_in, y_base_out] AND -Y [-y_base_out, -y_base_in]
    def _populate_base_wall(sk: Any) -> None:
        pts = [
            (0.0, 0.0),
            (b1, 0.0),
            (b1, s1),
            (x_rear, z_p4 - r_ear),
            (x_rear, z_p4 + r_ear),
            (x_p4 - r_ear, z_p4 + r_ear),
            (0.0, z_p1 + r_ear),
        ]
        lines = []
        for i in range(len(pts)):
            p_a = pts[i]
            p_b = pts[(i + 1) % len(pts)]
            lines.append(sk.addGeometry(Part.LineSegment(App.Vector(p_a[0], p_a[1], 0), App.Vector(p_b[0], p_b[1], 0)), False))
        for i in range(len(lines)):
            sk.addConstraint(Sketcher.Constraint("Coincident", lines[i], 2, lines[(i + 1) % len(lines)], 1))
        sk.addConstraint(Sketcher.Constraint("Coincident", lines[0], 1, -1, 1))
        sk.addConstraint(Sketcher.Constraint("Horizontal", lines[0]))
        sk.addConstraint(Sketcher.Constraint("Vertical", lines[1]))
        sk.addConstraint(Sketcher.Constraint("Vertical", lines[3]))
        sk.addConstraint(Sketcher.Constraint("Horizontal", lines[4]))
        sk.addConstraint(Sketcher.Constraint("Vertical", lines[6]))

        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", lines[0], 1, lines[0], 2, b1), "Spreadsheet.b_1")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", lines[1], 1, lines[1], 2, s1), "Spreadsheet.s_1")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, lines[3], 1, x_rear), "Spreadsheet.x_rear")
        vlib.add_expr_constraint(
            sk,
            Sketcher.Constraint("DistanceY", -1, 1, lines[3], 1, z_p4 - r_ear),
            "Spreadsheet.z_p4 - Spreadsheet.r_ear",
        )
        vlib.add_expr_constraint(
            sk,
            Sketcher.Constraint("DistanceY", lines[3], 1, lines[3], 2, 2.0 * r_ear),
            "2.0 * Spreadsheet.r_ear",
        )
        vlib.add_expr_constraint(
            sk,
            Sketcher.Constraint("DistanceX", lines[4], 2, lines[4], 1, 2.0 * r_ear),
            "2.0 * Spreadsheet.r_ear",
        )
        vlib.add_expr_constraint(
            sk,
            Sketcher.Constraint("DistanceY", -1, 1, lines[6], 1, z_p1 + r_ear),
            "Spreadsheet.z_p1 + Spreadsheet.r_ear",
        )

    for side_tag, z_off_val, z_off_expr in [
        ("PosY", -y_base_in, "-Spreadsheet.y_base_in"),
        ("NegY", y_base_out, "Spreadsheet.y_base_out"),
    ]:
        sk_wall = body.newObject("Sketcher::SketchObject", f"BaseWall{side_tag}Sketch")
        sk_wall.AttachmentSupport = [(xz, "")]
        sk_wall.MapMode = "FlatFace"
        sk_wall.AttachmentOffset = App.Placement(App.Vector(0, 0, z_off_val), App.Rotation())
        sk_wall.setExpression("AttachmentOffset.Base.z", z_off_expr)
        _populate_base_wall(sk_wall)
        pad_wall = body.newObject("PartDesign::Pad", f"BaseWall{side_tag}Pad")
        pad_wall.Profile = sk_wall
        pad_wall.Reversed = True
        pad_wall.Length = s1
        pad_wall.setExpression("Length", "Spreadsheet.s_1")

    # 3. Fixed Pivot Pin P1 (lower-front Base-to-OperatingLever pin, spanning [-y_lev_out, +y_lev_out])
    sk_p1 = body.newObject("Sketcher::SketchObject", "PinP1Sketch")
    sk_p1.AttachmentSupport = [(xz, "")]
    sk_p1.MapMode = "FlatFace"
    c_p1 = sk_p1.addGeometry(Part.Circle(App.Vector(x_p1, z_p1, 0), App.Vector(0, 0, 1), r_pin), False)
    vlib.add_expr_constraint(sk_p1, Sketcher.Constraint("DistanceX", -1, 1, c_p1, 3, x_p1), "Spreadsheet.x_p1")
    vlib.add_expr_constraint(sk_p1, Sketcher.Constraint("DistanceY", -1, 1, c_p1, 3, z_p1), "Spreadsheet.z_p1")
    vlib.add_expr_constraint(sk_p1, Sketcher.Constraint("Radius", c_p1, r_pin), "Spreadsheet.r_pin")
    pad_p1 = body.newObject("PartDesign::Pad", "PinP1Pad")
    pad_p1.Profile = sk_p1
    pad_p1.Midplane = True
    pad_p1.Length = 2.0 * y_lev_out
    pad_p1.setExpression("Length", "2.0 * Spreadsheet.y_lev_out")

    # 4. Fixed Pivot Pin P4 (upper-rear Base-to-ClampingBar pin, flush with [-y_base_out, +y_base_out])
    sk_p4 = body.newObject("Sketcher::SketchObject", "PinP4Sketch")
    sk_p4.AttachmentSupport = [(xz, "")]
    sk_p4.MapMode = "FlatFace"
    c_p4 = sk_p4.addGeometry(Part.Circle(App.Vector(x_p4, z_p4, 0), App.Vector(0, 0, 1), r_pin), False)
    vlib.add_expr_constraint(sk_p4, Sketcher.Constraint("DistanceX", -1, 1, c_p4, 3, x_p4), "Spreadsheet.x_p4")
    vlib.add_expr_constraint(sk_p4, Sketcher.Constraint("DistanceY", -1, 1, c_p4, 3, z_p4), "Spreadsheet.z_p4")
    vlib.add_expr_constraint(sk_p4, Sketcher.Constraint("Radius", c_p4, r_pin), "Spreadsheet.r_pin")
    pad_p4 = body.newObject("PartDesign::Pad", "PinP4Pad")
    pad_p4.Profile = sk_p4
    pad_p4.Midplane = True
    pad_p4.Length = 2.0 * y_base_out
    pad_p4.setExpression("Length", "2.0 * Spreadsheet.y_base_out")

    # 5. Cut open center channel [-y_base_in, +y_base_in] through bottom flange so left/right L-brackets are distinct
    sk_chan = body.newObject("Sketcher::SketchObject", "CenterChannelSketch")
    sk_chan.AttachmentSupport = [(xy, "")]
    sk_chan.MapMode = "FlatFace"
    _add_rect_sketch(
        sk_chan,
        -1.0,
        -y_base_in,
        b1 + 1.0,
        y_base_in,
        "1.0",
        "Spreadsheet.y_base_in",
        "Spreadsheet.b_1 + 2.0",
        "2.0 * Spreadsheet.y_base_in",
        x0_sign=-1,
        y0_sign=-1,
    )
    pock_chan = body.newObject("PartDesign::Pocket", "CenterChannelPocket")
    pock_chan.Profile = sk_chan
    pock_chan.Reversed = True
    pock_chan.Length = s1 + 0.5
    pock_chan.setExpression("Length", "Spreadsheet.s_1 + 0.5")

    # 6. Plain straight-walled dual-pattern oblong mounting slots (all 4 slots directly in 1 sketch, zero countersink/counterbore)
    sk_slots = body.newObject("Sketcher::SketchObject", "MountingSlotsSketch")
    sk_slots.AttachmentSupport = [(xy, "")]
    sk_slots.MapMode = "FlatFace"
    r_slot = 0.5 * _val(sh, "d_2")
    for y_sgn in (1, -1):
        _add_stadium(
            sk_slots,
            _val(sh, "x_slot_f_out"),
            y_sgn * 0.5 * _val(sh, "m_4"),
            _val(sh, "x_slot_f_in"),
            y_sgn * 0.5 * _val(sh, "m_3"),
            r_slot,
            "Spreadsheet.x_slot_f_out",
            "0.5 * Spreadsheet.m_4",
            "Spreadsheet.x_slot_f_in",
            "0.5 * Spreadsheet.m_3",
            "0.5 * Spreadsheet.d_2",
            y_sign=y_sgn,
        )
        _add_stadium(
            sk_slots,
            _val(sh, "x_slot_r_in"),
            y_sgn * 0.5 * _val(sh, "m_3"),
            _val(sh, "x_slot_r_out"),
            y_sgn * 0.5 * _val(sh, "m_4"),
            r_slot,
            "Spreadsheet.x_slot_r_in",
            "0.5 * Spreadsheet.m_3",
            "Spreadsheet.x_slot_r_out",
            "0.5 * Spreadsheet.m_4",
            "0.5 * Spreadsheet.d_2",
            y_sign=y_sgn,
        )
    pock_slots = body.newObject("PartDesign::Pocket", "MountingSlotsPocket")
    pock_slots.Profile = sk_slots
    pock_slots.Reversed = True
    pock_slots.Length = s1 + 1.0
    pock_slots.setExpression("Length", "Spreadsheet.s_1 + 1.0")

    return body


def build_lever_body(doc: App.Document, sh: Any) -> Any:
    """Build Link 2 (Operating Lever + Red Plastic Handle Grip): twin outer cheeks + Pin P2 + Bore P1 + top grip to Z=h1."""
    body = doc.addObject("PartDesign::Body", "OperatingLever")
    xz = _origin_plane(body, "XZ_Plane")

    x_p1, z_p1 = _val(sh, "x_p1"), _val(sh, "z_p1")
    x_p2, z_p2 = _val(sh, "x_p2"), _val(sh, "z_p2")
    h1 = _val(sh, "h_1")
    z_grip_bot = _val(sh, "z_grip_bot")
    r_grip = _val(sh, "r_grip")
    r_ear = _val(sh, "r_ear")
    r_pin = _val(sh, "r_pin")
    r_bore = _val(sh, "r_bore")
    y_lev_in = _val(sh, "y_lev_in")
    y_lev_out = _val(sh, "y_lev_out")
    t_lev = _val(sh, "t_lev")

    # 1. Molded Plastic Handle Grip reaching exact Z = h1 at top dome apex
    sk_grip = body.newObject("Sketcher::SketchObject", "PlasticGripSketch")
    sk_grip.AttachmentSupport = [(xz, "")]
    sk_grip.MapMode = "FlatFace"
    z_dome_c = h1 - r_grip
    a_top = sk_grip.addGeometry(
        Part.ArcOfCircle(Part.Circle(App.Vector(x_p1, z_dome_c, 0), App.Vector(0, 0, 1), r_grip), 0.0, math.pi),
        False,
    )
    l_left = sk_grip.addGeometry(
        Part.LineSegment(App.Vector(x_p1 - r_grip, z_dome_c, 0), App.Vector(x_p1 - r_grip, z_grip_bot, 0)), False
    )
    l_bot = sk_grip.addGeometry(
        Part.LineSegment(App.Vector(x_p1 - r_grip, z_grip_bot, 0), App.Vector(x_p1 + r_grip, z_grip_bot, 0)), False
    )
    l_right = sk_grip.addGeometry(
        Part.LineSegment(App.Vector(x_p1 + r_grip, z_grip_bot, 0), App.Vector(x_p1 + r_grip, z_dome_c, 0)), False
    )
    sk_grip.addConstraint(Sketcher.Constraint("Tangent", a_top, 2, l_left, 1))
    sk_grip.addConstraint(Sketcher.Constraint("Coincident", l_left, 2, l_bot, 1))
    sk_grip.addConstraint(Sketcher.Constraint("Coincident", l_bot, 2, l_right, 1))
    sk_grip.addConstraint(Sketcher.Constraint("Tangent", l_right, 2, a_top, 1))
    sk_grip.addConstraint(Sketcher.Constraint("Horizontal", l_bot))
    sk_grip.addConstraint(Sketcher.Constraint("Vertical", l_left))
    sk_grip.addConstraint(Sketcher.Constraint("Vertical", l_right))
    vlib.add_expr_constraint(sk_grip, Sketcher.Constraint("Radius", a_top, r_grip), "Spreadsheet.r_grip")
    vlib.add_expr_constraint(sk_grip, Sketcher.Constraint("DistanceX", -1, 1, a_top, 3, x_p1), "Spreadsheet.x_p1")
    vlib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceY", -1, 1, a_top, 3, z_dome_c),
        "Spreadsheet.h_1 - Spreadsheet.r_grip",
    )
    vlib.add_expr_constraint(
        sk_grip, Sketcher.Constraint("DistanceY", -1, 1, l_bot, 1, z_grip_bot), "Spreadsheet.z_grip_bot"
    )

    pad_grip = body.newObject("PartDesign::Pad", "PlasticGripPad")
    pad_grip.Profile = sk_grip
    pad_grip.Midplane = True
    pad_grip.Length = 2.0 * y_lev_out
    pad_grip.setExpression("Length", "2.0 * Spreadsheet.y_lev_out")

    # 2. Forked side cheeks on +Y [y_lev_in, y_lev_out] AND -Y [-y_lev_out, -y_lev_in]
    r_cheek = 0.85 * r_ear
    for side_tag, z_off_val, z_off_expr in [
        ("PosY", -y_lev_in, "-Spreadsheet.y_lev_in"),
        ("NegY", y_lev_out, "Spreadsheet.y_lev_out"),
    ]:
        sk_cheek = body.newObject("Sketcher::SketchObject", f"LeverCheek{side_tag}Sketch")
        sk_cheek.AttachmentSupport = [(xz, "")]
        sk_cheek.MapMode = "FlatFace"
        sk_cheek.AttachmentOffset = App.Placement(App.Vector(0, 0, z_off_val), App.Rotation())
        sk_cheek.setExpression("AttachmentOffset.Base.z", z_off_expr)
        _add_rect_sketch(
            sk_cheek,
            x_p1 - r_cheek,
            z_p1 - r_cheek,
            x_p1 + r_cheek,
            z_grip_bot + 2.0,
            "Spreadsheet.x_p1 - 0.85 * Spreadsheet.r_ear",
            "Spreadsheet.z_p1 - 0.85 * Spreadsheet.r_ear",
            "1.70 * Spreadsheet.r_ear",
            "Spreadsheet.z_grip_bot + 2.0 - (Spreadsheet.z_p1 - 0.85 * Spreadsheet.r_ear)",
            x0_sign=1,
            y0_sign=1,
        )
        pad_cheek = body.newObject("PartDesign::Pad", f"LeverCheek{side_tag}Pad")
        pad_cheek.Profile = sk_cheek
        pad_cheek.Reversed = True
        pad_cheek.Length = t_lev
        pad_cheek.setExpression("Length", "Spreadsheet.t_lev")

    # 3. Integral Upper Lever Pin P2 spanning [-y_lev_out, +y_lev_out]
    sk_p2 = body.newObject("Sketcher::SketchObject", "PinP2Sketch")
    sk_p2.AttachmentSupport = [(xz, "")]
    sk_p2.MapMode = "FlatFace"
    c_p2 = sk_p2.addGeometry(Part.Circle(App.Vector(x_p2, z_p2, 0), App.Vector(0, 0, 1), r_pin), False)
    vlib.add_expr_constraint(sk_p2, Sketcher.Constraint("DistanceX", -1, 1, c_p2, 3, x_p2), "Spreadsheet.x_p2")
    vlib.add_expr_constraint(sk_p2, Sketcher.Constraint("DistanceY", -1, 1, c_p2, 3, z_p2), "Spreadsheet.z_p2")
    vlib.add_expr_constraint(sk_p2, Sketcher.Constraint("Radius", c_p2, r_pin), "Spreadsheet.r_pin")
    pad_p2 = body.newObject("PartDesign::Pad", "PinP2Pad")
    pad_p2.Profile = sk_p2
    pad_p2.Midplane = True
    pad_p2.Length = 2.0 * y_lev_out
    pad_p2.setExpression("Length", "2.0 * Spreadsheet.y_lev_out")

    # 3b. Central Y=0 bearing sleeve at P1 (nested inside Base channel [-y_base_in+0.3, +y_base_in-0.3]) so BoreP1 has exact Y=0 center!
    y_base_in = _val(sh, "y_base_in")
    sk_hub1 = body.newObject("Sketcher::SketchObject", "HubP1Sketch")
    sk_hub1.AttachmentSupport = [(xz, "")]
    sk_hub1.MapMode = "FlatFace"
    c_h1 = sk_hub1.addGeometry(Part.Circle(App.Vector(x_p1, z_p1, 0), App.Vector(0, 0, 1), 0.85 * r_ear), False)
    vlib.add_expr_constraint(sk_hub1, Sketcher.Constraint("DistanceX", -1, 1, c_h1, 3, x_p1), "Spreadsheet.x_p1")
    vlib.add_expr_constraint(sk_hub1, Sketcher.Constraint("DistanceY", -1, 1, c_h1, 3, z_p1), "Spreadsheet.z_p1")
    vlib.add_expr_constraint(sk_hub1, Sketcher.Constraint("Radius", c_h1, 0.85 * r_ear), "0.85 * Spreadsheet.r_ear")
    pad_hub1 = body.newObject("PartDesign::Pad", "HubP1Pad")
    pad_hub1.Profile = sk_hub1
    pad_hub1.Midplane = True
    pad_hub1.Length = 2.0 * (y_base_in - 0.3)
    pad_hub1.setExpression("Length", "2.0 * (Spreadsheet.y_base_in - 0.3)")

    # 4. Coaxial Lower Pivot Bore at P1
    sk_b1 = body.newObject("Sketcher::SketchObject", "BoreP1Sketch")
    sk_b1.AttachmentSupport = [(xz, "")]
    sk_b1.MapMode = "FlatFace"
    c_b1 = sk_b1.addGeometry(Part.Circle(App.Vector(x_p1, z_p1, 0), App.Vector(0, 0, 1), r_bore), False)
    vlib.add_expr_constraint(sk_b1, Sketcher.Constraint("DistanceX", -1, 1, c_b1, 3, x_p1), "Spreadsheet.x_p1")
    vlib.add_expr_constraint(sk_b1, Sketcher.Constraint("DistanceY", -1, 1, c_b1, 3, z_p1), "Spreadsheet.z_p1")
    vlib.add_expr_constraint(sk_b1, Sketcher.Constraint("Radius", c_b1, r_bore), "Spreadsheet.r_bore")
    pock_b1 = body.newObject("PartDesign::Pocket", "BoreP1Pocket")
    pock_b1.Profile = sk_b1
    pock_b1.Midplane = True
    pock_b1.Type = 1  # ThroughAll

    return body


def build_coupler_body(doc: App.Document, sh: Any, clamp_type: str) -> Any:
    """Build Link 3 (Floating Toggle Coupler Link) connecting P3 and P2."""
    body = doc.addObject("PartDesign::Body", "CouplerLink")
    xz = _origin_plane(body, "XZ_Plane")

    x_p3, z_p3 = _val(sh, "x_p3"), _val(sh, "z_p3")
    x_p2, z_p2 = _val(sh, "x_p2"), _val(sh, "z_p2")
    h3 = _val(sh, "h_3")
    r_coup = 0.36 * h3
    r_bore = _val(sh, "r_bore")
    y_coup_in = _val(sh, "y_coup_in")
    y_coup_out = _val(sh, "y_coup_out")

    def _populate_coupler_profile(sk: Any) -> None:
        # Vertical-ish stadium from (x_p3, z_p3) up to (x_p2, z_p2)
        a_bot = sk.addGeometry(
            Part.ArcOfCircle(Part.Circle(App.Vector(x_p3, z_p3, 0), App.Vector(0, 0, 1), r_coup), math.pi, 2 * math.pi),
            False,
        )
        a_top = sk.addGeometry(
            Part.ArcOfCircle(Part.Circle(App.Vector(x_p2, z_p2, 0), App.Vector(0, 0, 1), r_coup), 0.0, math.pi),
            False,
        )
        l_r = sk.addGeometry(
            Part.LineSegment(App.Vector(x_p3 + r_coup, z_p3, 0), App.Vector(x_p2 + r_coup, z_p2, 0)), False
        )
        l_l = sk.addGeometry(
            Part.LineSegment(App.Vector(x_p2 - r_coup, z_p2, 0), App.Vector(x_p3 - r_coup, z_p3, 0)), False
        )
        sk.addConstraint(Sketcher.Constraint("Tangent", a_bot, 2, l_r, 1))
        sk.addConstraint(Sketcher.Constraint("Tangent", l_r, 2, a_top, 1))
        sk.addConstraint(Sketcher.Constraint("Tangent", a_top, 2, l_l, 1))
        sk.addConstraint(Sketcher.Constraint("Tangent", l_l, 2, a_bot, 1))
        sk.addConstraint(Sketcher.Constraint("Equal", a_bot, a_top))
        vlib.add_expr_constraint(sk, Sketcher.Constraint("Radius", a_bot, r_coup), "0.36 * Spreadsheet.h_3")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, a_bot, 3, x_p3), "Spreadsheet.x_p3")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, a_bot, 3, z_p3), "Spreadsheet.z_p3")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, a_top, 3, x_p2), "Spreadsheet.x_p2")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, a_top, 3, z_p2), "Spreadsheet.z_p2")

    sk_c = body.newObject("Sketcher::SketchObject", "CouplerSketch")
    sk_c.AttachmentSupport = [(xz, "")]
    sk_c.MapMode = "FlatFace"
    _populate_coupler_profile(sk_c)

    pad_c = body.newObject("PartDesign::Pad", "CouplerPad")
    pad_c.Profile = sk_c
    pad_c.Midplane = True
    pad_c.Length = 2.0 * y_coup_out
    pad_c.setExpression("Length", "2.0 * Spreadsheet.y_coup_out")

    if clamp_type == "E":
        # Fork out [-y_coup_in, +y_coup_in] all the way up to z_p2 - r_bore - 0.5 so ClampingBar clears CouplerLink at all angles 0..90 deg!
        sk_fork = body.newObject("Sketcher::SketchObject", "CouplerForkSketch")
        sk_fork.AttachmentSupport = [(xz, "")]
        sk_fork.MapMode = "FlatFace"
        z_fork_top = z_p2 - r_bore - 0.5
        _add_rect_sketch(
            sk_fork,
            x_p3 - h3,
            z_p3 - h3,
            x_p2 + h3,
            z_fork_top,
            "Spreadsheet.x_p3 - Spreadsheet.h_3",
            "Spreadsheet.z_p3 - Spreadsheet.h_3",
            "Spreadsheet.x_p2 - Spreadsheet.x_p3 + 2.0 * Spreadsheet.h_3",
            "Spreadsheet.z_p2 - Spreadsheet.r_bore - 0.5 - (Spreadsheet.z_p3 - Spreadsheet.h_3)",
            x0_sign=1,
            y0_sign=1,
        )
        pock_fork = body.newObject("PartDesign::Pocket", "CouplerForkPocket")
        pock_fork.Profile = sk_fork
        pock_fork.Midplane = True
        pock_fork.Length = 2.0 * y_coup_in
        pock_fork.setExpression("Length", "2.0 * Spreadsheet.y_coup_in")

    # Coaxial bearing bores at P3 and P2
    sk_bores = body.newObject("Sketcher::SketchObject", "CouplerBoresSketch")
    sk_bores.AttachmentSupport = [(xz, "")]
    sk_bores.MapMode = "FlatFace"
    cb3 = sk_bores.addGeometry(Part.Circle(App.Vector(x_p3, z_p3, 0), App.Vector(0, 0, 1), r_bore), False)
    cb2 = sk_bores.addGeometry(Part.Circle(App.Vector(x_p2, z_p2, 0), App.Vector(0, 0, 1), r_bore), False)
    sk_bores.addConstraint(Sketcher.Constraint("Equal", cb3, cb2))
    vlib.add_expr_constraint(sk_bores, Sketcher.Constraint("Radius", cb3, r_bore), "Spreadsheet.r_bore")
    vlib.add_expr_constraint(sk_bores, Sketcher.Constraint("DistanceX", -1, 1, cb3, 3, x_p3), "Spreadsheet.x_p3")
    vlib.add_expr_constraint(sk_bores, Sketcher.Constraint("DistanceY", -1, 1, cb3, 3, z_p3), "Spreadsheet.z_p3")
    vlib.add_expr_constraint(sk_bores, Sketcher.Constraint("DistanceX", -1, 1, cb2, 3, x_p2), "Spreadsheet.x_p2")
    vlib.add_expr_constraint(sk_bores, Sketcher.Constraint("DistanceY", -1, 1, cb2, 3, z_p2), "Spreadsheet.z_p2")

    pock_bores = body.newObject("PartDesign::Pocket", "CouplerBoresPocket")
    pock_bores.Profile = sk_bores
    pock_bores.Midplane = True
    pock_bores.Type = 1  # ThroughAll

    return body


def build_clamping_bar_body(doc: App.Document, sh: Any, clamp_type: str) -> Any:
    """Build Link 4 (Clamping Bar):
    - Type A: U-bar (slot a, gap b3, underside h2, web h3) + 2x GN 898 captive flanged washers
    - Type C: Type A + GN 708.1 spindle assembly (d1 stud length l4, 2x hex nuts, vulcanized CR rubber pad at h5)
    - Type E: Solid central clamping bar of thickness s2 and bare length l1_E
    """
    body = doc.addObject("PartDesign::Body", "ClampingBar")
    xy = _origin_plane(body, "XY_Plane")
    xz = _origin_plane(body, "XZ_Plane")

    l2 = _val(sh, "l_2")
    h2 = _val(sh, "h_2")
    h3 = _val(sh, "h_3")
    s1 = _val(sh, "s_1")
    s2 = _val(sh, "s_2")
    x_rear = _val(sh, "x_rear")
    x_p3, z_p3 = _val(sh, "x_p3"), _val(sh, "z_p3")
    x_p4, z_p4 = _val(sh, "x_p4"), _val(sh, "z_p4")
    r_pin = _val(sh, "r_pin")
    r_bore = _val(sh, "r_bore")
    y_arm_in = _val(sh, "y_arm_in")
    y_arm_out = _val(sh, "y_arm_out")
    t_arm = _val(sh, "t_arm")

    def _populate_arm_profile(sk: Any, x_front_mag: float, expr_front_mag: str) -> None:
        # Side profile with exact front bottom height h2, exact web height h3, and lower boss lobe around P3
        pts = [
            (-x_front_mag, h2),
            (0.0, h2),
            (x_p3 - 0.35 * h3, h2 - 0.20 * h3),
            (x_p3 + 0.35 * h3, h2 - 0.20 * h3),
            (x_rear, h2),
            (x_rear, h2 + h3),
            (-x_front_mag, h2 + h3),
        ]
        lines = []
        for i in range(len(pts)):
            pa, pb = pts[i], pts[(i + 1) % len(pts)]
            lines.append(sk.addGeometry(Part.LineSegment(App.Vector(pa[0], pa[1], 0), App.Vector(pb[0], pb[1], 0)), False))
        for i in range(len(lines)):
            sk.addConstraint(Sketcher.Constraint("Coincident", lines[i], 2, lines[(i + 1) % len(lines)], 1))
        sk.addConstraint(Sketcher.Constraint("Horizontal", lines[0]))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", lines[0], 2, -2))  # X = 0
        sk.addConstraint(Sketcher.Constraint("Horizontal", lines[2]))
        sk.addConstraint(Sketcher.Constraint("Vertical", lines[4]))
        sk.addConstraint(Sketcher.Constraint("Horizontal", lines[5]))
        sk.addConstraint(Sketcher.Constraint("Vertical", lines[6]))

        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", lines[0], 1, -1, 1, x_front_mag), expr_front_mag)
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, lines[0], 1, h2), "Spreadsheet.h_2")
        vlib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceX", -1, 1, lines[2], 1, x_p3 - 0.35 * h3), "Spreadsheet.x_p3 - 0.35 * Spreadsheet.h_3"
        )
        vlib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceY", -1, 1, lines[2], 1, h2 - 0.20 * h3), "Spreadsheet.h_2 - 0.20 * Spreadsheet.h_3"
        )
        vlib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceX", lines[2], 1, lines[2], 2, 0.70 * h3), "0.70 * Spreadsheet.h_3"
        )
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, lines[4], 1, x_rear), "Spreadsheet.x_rear")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, lines[4], 1, h2), "Spreadsheet.h_2")
        vlib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", lines[4], 1, lines[4], 2, h3), "Spreadsheet.h_3")

    if clamp_type == "E":
        # Solid bar centered on Y in [-s2/2, +s2/2]
        x_tip_e_pos = _val(sh, "x_tip_E_pos")
        sk_bar = body.newObject("Sketcher::SketchObject", "SolidBarSketch")
        sk_bar.AttachmentSupport = [(xz, "")]
        sk_bar.MapMode = "FlatFace"
        _populate_arm_profile(sk_bar, x_tip_e_pos, "Spreadsheet.x_tip_E_pos")
        pad_bar = body.newObject("PartDesign::Pad", "SolidBarPad")
        pad_bar.Profile = sk_bar
        pad_bar.Midplane = True
        pad_bar.Length = s2
        pad_bar.setExpression("Length", "Spreadsheet.s_2")

        # Integral Pin P3 protruding through forked CouplerLink cheeks
        y_coup_out = _val(sh, "y_coup_out")
        sk_p3 = body.newObject("Sketcher::SketchObject", "PinP3Sketch")
        sk_p3.AttachmentSupport = [(xz, "")]
        sk_p3.MapMode = "FlatFace"
        c_p3 = sk_p3.addGeometry(Part.Circle(App.Vector(x_p3, z_p3, 0), App.Vector(0, 0, 1), r_pin), False)
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("DistanceX", -1, 1, c_p3, 3, x_p3), "Spreadsheet.x_p3")
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("DistanceY", -1, 1, c_p3, 3, z_p3), "Spreadsheet.z_p3")
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("Radius", c_p3, r_pin), "Spreadsheet.r_pin")
        pad_p3 = body.newObject("PartDesign::Pad", "PinP3Pad")
        pad_p3.Profile = sk_p3
        pad_p3.Midplane = True
        pad_p3.Length = 2.0 * y_coup_out
        pad_p3.setExpression("Length", "2.0 * Spreadsheet.y_coup_out")

        # Weldable Clasp (welded onto distal end of solid bar s2 at reach X = -l3_max, moving as 1 rigid link per Rule 2!)
        l3_max = _val(sh, "l3_max")
        d1_mm = _val(sh, "d1_mm")
        r_barrel = 0.5 * s2 + 0.35 * d1_mm
        t_tang = 0.35 * d1_mm
        tang_len = 2.0 * (l3_max - x_tip_e_pos)

        sk_cbar = body.newObject("Sketcher::SketchObject", "ClaspBarrelSketch")
        sk_cbar.AttachmentSupport = [(xy, "")]
        sk_cbar.MapMode = "FlatFace"
        sk_cbar.AttachmentOffset = App.Placement(App.Vector(0, 0, h2), App.Rotation())
        sk_cbar.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2")
        cb = sk_cbar.addGeometry(Part.Circle(App.Vector(-l3_max, 0, 0), App.Vector(0, 0, 1), r_barrel), False)
        sk_cbar.addConstraint(Sketcher.Constraint("PointOnObject", cb, 3, -1))
        vlib.add_expr_constraint(sk_cbar, Sketcher.Constraint("DistanceX", cb, 3, -1, 1, l3_max), "Spreadsheet.l3_max")
        vlib.add_expr_constraint(sk_cbar, Sketcher.Constraint("Radius", cb, r_barrel), "0.5 * Spreadsheet.s_2 + 0.35 * Spreadsheet.d1_mm")
        pad_cbar = body.newObject("PartDesign::Pad", "ClaspBarrelPad")
        pad_cbar.Profile = sk_cbar
        pad_cbar.Length = h3
        pad_cbar.setExpression("Length", "Spreadsheet.h_3")

        # Rear weld tangs straddling solid bar [-s2/2 - t_tang .. +s2/2 + t_tang]
        sk_ctang = body.newObject("Sketcher::SketchObject", "ClaspTangsSketch")
        sk_ctang.AttachmentSupport = [(xy, "")]
        sk_ctang.MapMode = "FlatFace"
        sk_ctang.AttachmentOffset = App.Placement(App.Vector(0, 0, h2), App.Rotation())
        sk_ctang.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2")
        _add_rect_sketch(
            sk_ctang,
            -l3_max,
            -(0.5 * s2 + t_tang),
            -l3_max + tang_len,
            0.5 * s2 + t_tang,
            "Spreadsheet.l3_max",
            "0.5 * Spreadsheet.s_2 + 0.35 * Spreadsheet.d1_mm",
            "2.0 * (Spreadsheet.l3_max - Spreadsheet.x_tip_E_pos)",
            "Spreadsheet.s_2 + 0.70 * Spreadsheet.d1_mm",
            x0_sign=-1,
            y0_sign=-1,
        )
        pad_ctang = body.newObject("PartDesign::Pad", "ClaspTangsPad")
        pad_ctang.Profile = sk_ctang
        pad_ctang.Length = h3
        pad_ctang.setExpression("Length", "Spreadsheet.h_3")

        # Cut out empty space [-x_tip_e_pos - 2*r_barrel, -x_tip_e_pos] x [-0.5*s2, +0.5*s2] ahead of solid bar tip inside tangs,
        # PLUS vertical d1 clearance bore centered at X = -l3_max!
        sk_cgap = body.newObject("Sketcher::SketchObject", "ClaspFrontSlotSketch")
        sk_cgap.AttachmentSupport = [(xy, "")]
        sk_cgap.MapMode = "FlatFace"
        sk_cgap.AttachmentOffset = App.Placement(App.Vector(0, 0, h2 - 1.0), App.Rotation())
        sk_cgap.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2 - 1.0")
        _add_rect_sketch(
            sk_cgap,
            -l3_max + 0.5 * d1_mm + 0.8,
            -0.5 * s2,
            -x_tip_e_pos,
            0.5 * s2,
            "Spreadsheet.l3_max - 0.5 * Spreadsheet.d1_mm - 0.8",
            "0.5 * Spreadsheet.s_2",
            "Spreadsheet.l3_max - 0.5 * Spreadsheet.d1_mm - 0.8 - Spreadsheet.x_tip_E_pos",
            "Spreadsheet.s_2",
            x0_sign=-1,
            y0_sign=-1,
        )
        pock_cgap = body.newObject("PartDesign::Pocket", "ClaspFrontSlotPocket")
        pock_cgap.Profile = sk_cgap
        pock_cgap.Reversed = True
        pock_cgap.Length = h3 + 2.0
        pock_cgap.setExpression("Length", "Spreadsheet.h_3 + 2.0")

        sk_cbore = body.newObject("Sketcher::SketchObject", "ClaspBoreSketch")
        sk_cbore.AttachmentSupport = [(xy, "")]
        sk_cbore.MapMode = "FlatFace"
        sk_cbore.AttachmentOffset = App.Placement(App.Vector(0, 0, h2 - 1.0), App.Rotation())
        sk_cbore.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2 - 1.0")
        c_in = sk_cbore.addGeometry(Part.Circle(App.Vector(-l3_max, 0, 0), App.Vector(0, 0, 1), 0.5 * d1_mm + 0.2), False)
        sk_cbore.addConstraint(Sketcher.Constraint("PointOnObject", c_in, 3, -1))
        vlib.add_expr_constraint(sk_cbore, Sketcher.Constraint("DistanceX", c_in, 3, -1, 1, l3_max), "Spreadsheet.l3_max")
        vlib.add_expr_constraint(sk_cbore, Sketcher.Constraint("Radius", c_in, 0.5 * d1_mm + 0.2), "0.5 * Spreadsheet.d1_mm + 0.2")
        pock_cbore = body.newObject("PartDesign::Pocket", "ClaspBorePocket")
        pock_cbore.Profile = sk_cbore
        pock_cbore.Reversed = True
        pock_cbore.Length = h3 + 2.0
        pock_cbore.setExpression("Length", "Spreadsheet.h_3 + 2.0")
    else:
        # Types A & C: U-bar with slot root bridge + inward nose lips + GN 898 washers (+ GN 708.1 spindle for Type C)
        # 1. Bridge behind slot root [-l2 + a, -l2 + a + 2*s1] across [-y_arm_out, +y_arm_out] created first so left/right walls unite into 1 solid!
        x_root_neg = _val(sh, "x_slot_root_neg")
        sk_bridge = body.newObject("Sketcher::SketchObject", "SlotRootBridgeSketch")
        sk_bridge.AttachmentSupport = [(xz, "")]
        sk_bridge.MapMode = "FlatFace"
        _add_rect_sketch(
            sk_bridge,
            -x_root_neg,
            h2,
            -x_root_neg + 2.0 * s1,
            h2 + h3,
            "Spreadsheet.x_slot_root_neg",
            "Spreadsheet.h_2",
            "2.0 * Spreadsheet.s_1",
            "Spreadsheet.h_3",
            x0_sign=-1,
            y0_sign=1,
        )
        pad_bridge = body.newObject("PartDesign::Pad", "SlotRootBridgePad")
        pad_bridge.Profile = sk_bridge
        pad_bridge.Midplane = True
        pad_bridge.Length = 2.0 * y_arm_out
        pad_bridge.setExpression("Length", "2.0 * Spreadsheet.y_arm_out")

        # 2. +Y and -Y U-bar side plates [y_arm_in, y_arm_out] and [-y_arm_out, -y_arm_in]
        for side_tag, z_off_val, z_off_expr in [
            ("PosY", -y_arm_in, "-Spreadsheet.y_arm_in"),
            ("NegY", y_arm_out, "Spreadsheet.y_arm_out"),
        ]:
            sk_side = body.newObject("Sketcher::SketchObject", f"UBarSide{side_tag}Sketch")
            sk_side.AttachmentSupport = [(xz, "")]
            sk_side.MapMode = "FlatFace"
            sk_side.AttachmentOffset = App.Placement(App.Vector(0, 0, z_off_val), App.Rotation())
            sk_side.setExpression("AttachmentOffset.Base.z", z_off_expr)
            _populate_arm_profile(sk_side, l2, "Spreadsheet.l_2")

            pad_side = body.newObject("PartDesign::Pad", f"UBarSide{side_tag}Pad")
            pad_side.Profile = sk_side
            pad_side.Reversed = True
            pad_side.Length = t_arm
            pad_side.setExpression("Length", "Spreadsheet.t_arm")

        # 3. Distal nose inward-bent retaining lips at X in [-l2, -l2 + 0.6*s1] on both +Y and -Y
        y_lip_in = 0.25 * _val(sh, "b_3")
        for lip_tag, y0_v, y1_v, expr_y0, sgn_y in [
            ("PosY", y_lip_in, y_arm_out, "0.25 * Spreadsheet.b_3", 1),
            ("NegY", -y_arm_out, -y_lip_in, "Spreadsheet.y_arm_out", -1),
        ]:
            sk_lip = body.newObject("Sketcher::SketchObject", f"NoseLip{lip_tag}Sketch")
            sk_lip.AttachmentSupport = [(xy, "")]
            sk_lip.MapMode = "FlatFace"
            sk_lip.AttachmentOffset = App.Placement(App.Vector(0, 0, h2), App.Rotation())
            sk_lip.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2")
            _add_rect_sketch(
                sk_lip,
                -l2,
                y0_v,
                -l2 + 0.6 * s1,
                y1_v,
                "Spreadsheet.l_2",
                expr_y0,
                "0.6 * Spreadsheet.s_1",
                "Spreadsheet.y_arm_out - 0.25 * Spreadsheet.b_3",
                x0_sign=-1,
                y0_sign=sgn_y,
            )
            pad_lip = body.newObject("PartDesign::Pad", f"NoseLip{lip_tag}Pad")
            pad_lip.Profile = sk_lip
            pad_lip.Length = h3
            pad_lip.setExpression("Length", "Spreadsheet.h_3")

        # 4. Integral Pin P3 spanning [-y_arm_out, +y_arm_out]
        sk_p3 = body.newObject("Sketcher::SketchObject", "PinP3Sketch")
        sk_p3.AttachmentSupport = [(xz, "")]
        sk_p3.MapMode = "FlatFace"
        c_p3 = sk_p3.addGeometry(Part.Circle(App.Vector(x_p3, z_p3, 0), App.Vector(0, 0, 1), r_pin), False)
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("DistanceX", -1, 1, c_p3, 3, x_p3), "Spreadsheet.x_p3")
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("DistanceY", -1, 1, c_p3, 3, z_p3), "Spreadsheet.z_p3")
        vlib.add_expr_constraint(sk_p3, Sketcher.Constraint("Radius", c_p3, r_pin), "Spreadsheet.r_pin")
        pad_p3 = body.newObject("PartDesign::Pad", "PinP3Pad")
        pad_p3.Profile = sk_p3
        pad_p3.Midplane = True
        pad_p3.Length = 2.0 * y_arm_out
        pad_p3.setExpression("Length", "2.0 * Spreadsheet.y_arm_out")

        # 5. Captive Flanged Washers GN 898 (Upper at h2+h3..h2+h3+t_wash, Lower at h2-t_wash..h2) centered at x_spindle = -l2 + 0.5*a
        x_sp_neg = _val(sh, "x_spindle_neg")
        d1_mm = _val(sh, "d1_mm")
        t_wash = _val(sh, "t_wash")
        w_wash_x = 1.9 * d1_mm
        y_wash_out = y_arm_out + 0.4 * s1

        for tag, z0_val, z0_expr, dir_rev in [
            ("Upper", h2 + h3, "Spreadsheet.h_2 + Spreadsheet.h_3", False),
            ("Lower", h2 - t_wash, "Spreadsheet.h_2 - Spreadsheet.t_wash", False),
        ]:
            sk_w = body.newObject("Sketcher::SketchObject", f"{tag}WasherSketch")
            sk_w.AttachmentSupport = [(xy, "")]
            sk_w.MapMode = "FlatFace"
            sk_w.AttachmentOffset = App.Placement(App.Vector(0, 0, z0_val), App.Rotation())
            sk_w.setExpression("AttachmentOffset.Base.z", z0_expr)
            _add_rect_sketch(
                sk_w,
                -x_sp_neg - 0.5 * w_wash_x,
                -y_wash_out,
                -x_sp_neg + 0.5 * w_wash_x,
                y_wash_out,
                "Spreadsheet.x_spindle_neg + 0.95 * Spreadsheet.d1_mm",
                "Spreadsheet.y_arm_out + 0.4 * Spreadsheet.s_1",
                "1.90 * Spreadsheet.d1_mm",
                "2.0 * (Spreadsheet.y_arm_out + 0.4 * Spreadsheet.s_1)",
                x0_sign=-1,
                y0_sign=-1,
            )
            pad_w = body.newObject("PartDesign::Pad", f"{tag}WasherPad")
            pad_w.Profile = sk_w
            pad_w.Reversed = dir_rev
            pad_w.Length = t_wash
            pad_w.setExpression("Length", "Spreadsheet.t_wash")

        if clamp_type == "A":
            # Cut clean d1 clearance bore through both GN 898 washers
            sk_wb = body.newObject("Sketcher::SketchObject", "WasherBoreSketch")
            sk_wb.AttachmentSupport = [(xy, "")]
            sk_wb.MapMode = "FlatFace"
            sk_wb.AttachmentOffset = App.Placement(App.Vector(0, 0, h2 - t_wash - 1.0), App.Rotation())
            sk_wb.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2 - Spreadsheet.t_wash - 1.0")
            cw = sk_wb.addGeometry(Part.Circle(App.Vector(-x_sp_neg, 0, 0), App.Vector(0, 0, 1), 0.5 * d1_mm + 0.15), False)
            sk_wb.addConstraint(Sketcher.Constraint("PointOnObject", cw, 3, -1))
            vlib.add_expr_constraint(sk_wb, Sketcher.Constraint("DistanceX", cw, 3, -1, 1, x_sp_neg), "Spreadsheet.x_spindle_neg")
            vlib.add_expr_constraint(sk_wb, Sketcher.Constraint("Radius", cw, 0.5 * d1_mm + 0.15), "0.5 * Spreadsheet.d1_mm + 0.15")
            pock_wb = body.newObject("PartDesign::Pocket", "WasherBorePocket")
            pock_wb.Profile = sk_wb
            pock_wb.Reversed = True
            pock_wb.Length = h3 + 2.0 * t_wash + 2.0
            pock_wb.setExpression("Length", "Spreadsheet.h_3 + 2.0 * Spreadsheet.t_wash + 2.0")

        elif clamp_type == "C":
            # 6. Spindle Assembly GN 708.1 (d1 stud + 2x hex locknuts + vulcanized CR rubber thrust pad)
            h5 = _val(sh, "h_5")
            l4 = _val(sh, "l_4")
            h_pad = _val(sh, "h_pad")
            z_pad_top = _val(sh, "z_pad_top")
            h_upper_nut = _val(sh, "h_upper_nut")

            # 6a. Nominal d1 threaded stud cylinder from z_pad_top - 2.0 up to h5 + l4
            sk_stud = body.newObject("Sketcher::SketchObject", "SpindleStudSketch")
            sk_stud.AttachmentSupport = [(xy, "")]
            sk_stud.MapMode = "FlatFace"
            sk_stud.AttachmentOffset = App.Placement(App.Vector(0, 0, z_pad_top - 1.0), App.Rotation())
            sk_stud.setExpression("AttachmentOffset.Base.z", "Spreadsheet.z_pad_top - 1.0")
            c_st = sk_stud.addGeometry(Part.Circle(App.Vector(-x_sp_neg, 0, 0), App.Vector(0, 0, 1), 0.5 * d1_mm), False)
            sk_stud.addConstraint(Sketcher.Constraint("PointOnObject", c_st, 3, -1))
            vlib.add_expr_constraint(sk_stud, Sketcher.Constraint("DistanceX", c_st, 3, -1, 1, x_sp_neg), "Spreadsheet.x_spindle_neg")
            vlib.add_expr_constraint(sk_stud, Sketcher.Constraint("Radius", c_st, 0.5 * d1_mm), "0.5 * Spreadsheet.d1_mm")
            pad_stud = body.newObject("PartDesign::Pad", "SpindleStudPad")
            pad_stud.Profile = sk_stud
            pad_stud.Length = l4 - h_pad + 1.0
            pad_stud.setExpression("Length", "Spreadsheet.l_4 - Spreadsheet.h_pad + 1.0")

            # 6b. Upper & Lower Hex Jam Nuts (exact non-flipping linear hexagon centered at (-x_sp_neg, 0))
            for ntag, nz_val, nz_expr in [
                ("UpperNut", h2 + h3 + t_wash, "Spreadsheet.h_2 + Spreadsheet.h_3 + Spreadsheet.t_wash"),
                ("LowerNut", h2 - t_wash - h_upper_nut, "Spreadsheet.h_2 - Spreadsheet.t_wash - Spreadsheet.h_upper_nut"),
            ]:
                sk_n = body.newObject("Sketcher::SketchObject", f"{ntag}Sketch")
                sk_n.AttachmentSupport = [(xy, "")]
                sk_n.MapMode = "FlatFace"
                sk_n.AttachmentOffset = App.Placement(App.Vector(0, 0, nz_val), App.Rotation())
                sk_n.setExpression("AttachmentOffset.Base.z", nz_expr)
                r_hex = 0.92 * d1_mm
                r_flat = 0.80 * d1_mm
                hpts = [
                    (-x_sp_neg - r_hex, 0.0),
                    (-x_sp_neg - 0.5 * r_hex, -r_flat),
                    (-x_sp_neg + 0.5 * r_hex, -r_flat),
                    (-x_sp_neg + r_hex, 0.0),
                    (-x_sp_neg + 0.5 * r_hex, r_flat),
                    (-x_sp_neg - 0.5 * r_hex, r_flat),
                ]
                hlines = []
                for k in range(6):
                    pa, pb = hpts[k], hpts[(k + 1) % 6]
                    hlines.append(
                        sk_n.addGeometry(Part.LineSegment(App.Vector(pa[0], pa[1], 0), App.Vector(pb[0], pb[1], 0)), False)
                    )
                for k in range(6):
                    sk_n.addConstraint(Sketcher.Constraint("Coincident", hlines[k], 2, hlines[(k + 1) % 6], 1))
                sk_n.addConstraint(Sketcher.Constraint("PointOnObject", hlines[0], 1, -1))
                sk_n.addConstraint(Sketcher.Constraint("PointOnObject", hlines[3], 1, -1))
                sk_n.addConstraint(Sketcher.Constraint("Horizontal", hlines[1]))
                sk_n.addConstraint(Sketcher.Constraint("Horizontal", hlines[4]))
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[0], 1, -1, 1, x_sp_neg + r_hex),
                    "Spreadsheet.x_spindle_neg + 0.92 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[0], 1, hlines[3], 1, 2.0 * r_hex),
                    "1.84 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[0], 1, hlines[1], 1, 0.5 * r_hex),
                    "0.46 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[1], 1, hlines[1], 2, r_hex),
                    "0.92 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[0], 1, hlines[5], 1, 0.5 * r_hex),
                    "0.46 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceX", hlines[4], 2, hlines[4], 1, r_hex),
                    "0.92 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceY", hlines[1], 1, -1, 1, r_flat),
                    "0.80 * Spreadsheet.d1_mm",
                )
                vlib.add_expr_constraint(
                    sk_n,
                    Sketcher.Constraint("DistanceY", -1, 1, hlines[4], 1, r_flat),
                    "0.80 * Spreadsheet.d1_mm",
                )
                pad_n = body.newObject("PartDesign::Pad", f"{ntag}Pad")
                pad_n.Profile = sk_n
                pad_n.Length = h_upper_nut
                pad_n.setExpression("Length", "Spreadsheet.h_upper_nut")

            # 6c. Vulcanized Chloroprene Rubber (CR) Thrust Pad (revolved trapezoidal profile from Z = h5 to Z = z_pad_top)
            sk_pad = body.newObject("Sketcher::SketchObject", "RubberPadSketch")
            sk_pad.AttachmentSupport = [(xz, "")]
            sk_pad.MapMode = "FlatFace"
            sk_pad.AttachmentOffset = App.Placement(App.Vector(-x_sp_neg, 0, 0), App.Rotation())
            sk_pad.setExpression("AttachmentOffset.Base.x", "-Spreadsheet.x_spindle_neg")
            r_bot = 0.95 * d1_mm
            r_mid = 1.15 * d1_mm
            r_top = 0.72 * d1_mm
            z_mid = h5 + 0.65 * h_pad
            rpts = [
                (0.0, h5),
                (r_bot, h5),
                (r_mid, z_mid),
                (r_top, z_pad_top),
                (0.0, z_pad_top),
            ]
            rlines = []
            for k in range(len(rpts)):
                pa, pb = rpts[k], rpts[(k + 1) % len(rpts)]
                rlines.append(sk_pad.addGeometry(Part.LineSegment(App.Vector(pa[0], pa[1], 0), App.Vector(pb[0], pb[1], 0)), False))
            for k in range(len(rlines)):
                sk_pad.addConstraint(Sketcher.Constraint("Coincident", rlines[k], 2, rlines[(k + 1) % len(rlines)], 1))
            sk_pad.addConstraint(Sketcher.Constraint("PointOnObject", rlines[0], 1, -2))
            sk_pad.addConstraint(Sketcher.Constraint("Horizontal", rlines[0]))
            sk_pad.addConstraint(Sketcher.Constraint("Horizontal", rlines[3]))
            sk_pad.addConstraint(Sketcher.Constraint("Vertical", rlines[4]))
            vlib.add_expr_constraint(sk_pad, Sketcher.Constraint("DistanceY", -1, 1, rlines[0], 1, h5), "Spreadsheet.h_5")
            vlib.add_expr_constraint(sk_pad, Sketcher.Constraint("DistanceX", rlines[0], 1, rlines[0], 2, r_bot), "0.95 * Spreadsheet.d1_mm")
            vlib.add_expr_constraint(sk_pad, Sketcher.Constraint("DistanceX", -1, 1, rlines[1], 2, r_mid), "1.15 * Spreadsheet.d1_mm")
            vlib.add_expr_constraint(
                sk_pad, Sketcher.Constraint("DistanceY", -1, 1, rlines[1], 2, z_mid), "Spreadsheet.h_5 + 0.65 * Spreadsheet.h_pad"
            )
            vlib.add_expr_constraint(sk_pad, Sketcher.Constraint("DistanceX", rlines[3], 2, rlines[3], 1, r_top), "0.72 * Spreadsheet.d1_mm")
            vlib.add_expr_constraint(sk_pad, Sketcher.Constraint("DistanceY", rlines[4], 2, rlines[4], 1, h_pad), "Spreadsheet.h_pad")

            rev_pad = body.newObject("PartDesign::Revolution", "RubberPadRevolution")
            rev_pad.Profile = sk_pad
            rev_pad.ReferenceAxis = (sk_pad, ["V_Axis"])
            rev_pad.Angle = 360.0

        # Central Y=0 bearing sleeve at P4 (between U-bar rear arms) so BoreP4 has exact Y=0 center!
        r_ear = _val(sh, "r_ear")
        b3 = _val(sh, "b_3")
        sk_hub4 = body.newObject("Sketcher::SketchObject", "HubP4Sketch")
        sk_hub4.AttachmentSupport = [(xz, "")]
        sk_hub4.MapMode = "FlatFace"
        c_h4 = sk_hub4.addGeometry(Part.Circle(App.Vector(x_p4, z_p4, 0), App.Vector(0, 0, 1), min(r_ear, 0.5 * h3)), False)
        vlib.add_expr_constraint(sk_hub4, Sketcher.Constraint("DistanceX", -1, 1, c_h4, 3, x_p4), "Spreadsheet.x_p4")
        vlib.add_expr_constraint(sk_hub4, Sketcher.Constraint("DistanceY", -1, 1, c_h4, 3, z_p4), "Spreadsheet.z_p4")
        vlib.add_expr_constraint(
            sk_hub4,
            Sketcher.Constraint("Radius", c_h4, min(r_ear, 0.5 * h3)),
            "Spreadsheet.r_ear < 0.5 * Spreadsheet.h_3 ? Spreadsheet.r_ear : 0.5 * Spreadsheet.h_3",
        )
        pad_hub4 = body.newObject("PartDesign::Pad", "HubP4Pad")
        pad_hub4.Profile = sk_hub4
        pad_hub4.Midplane = True
        pad_hub4.Length = 2.0 * y_arm_out
        pad_hub4.setExpression("Length", "2.0 * Spreadsheet.y_arm_out")

    # Coaxial Bearing Bore at P4 ('Pivot point Clamping bar')
    sk_b4 = body.newObject("Sketcher::SketchObject", "BoreP4Sketch")
    sk_b4.AttachmentSupport = [(xz, "")]
    sk_b4.MapMode = "FlatFace"
    c_b4 = sk_b4.addGeometry(Part.Circle(App.Vector(x_p4, z_p4, 0), App.Vector(0, 0, 1), r_bore), False)
    vlib.add_expr_constraint(sk_b4, Sketcher.Constraint("DistanceX", -1, 1, c_b4, 3, x_p4), "Spreadsheet.x_p4")
    vlib.add_expr_constraint(sk_b4, Sketcher.Constraint("DistanceY", -1, 1, c_b4, 3, z_p4), "Spreadsheet.z_p4")
    vlib.add_expr_constraint(sk_b4, Sketcher.Constraint("Radius", c_b4, r_bore), "Spreadsheet.r_bore")
    pock_b4 = body.newObject("PartDesign::Pocket", "BoreP4Pocket")
    pock_b4.Profile = sk_b4
    pock_b4.Midplane = True
    pock_b4.Type = 1  # ThroughAll

    return body


def build_weldable_clasp_body(doc: App.Document, sh: Any) -> Any:
    """Build Type E Weldable Clasp positioned at X = -l3_max with rear tangs straddling solid bar s2."""
    body = doc.addObject("PartDesign::Body", "WeldableClasp")
    xy = _origin_plane(body, "XY_Plane")
    xz = _origin_plane(body, "XZ_Plane")

    l3_max = _val(sh, "l3_max")
    x_tip_e_pos = _val(sh, "x_tip_E_pos")
    d1_mm = _val(sh, "d1_mm")
    s2 = _val(sh, "s_2")
    h2 = _val(sh, "h_2")
    h3 = _val(sh, "h_3")

    r_barrel = 0.5 * s2 + 0.35 * d1_mm
    y_tang_in = 0.5 * s2 + 0.1
    t_tang = 0.35 * d1_mm
    tang_len = 2.0 * (l3_max - x_tip_e_pos)

    # 1. Cylindrical front barrel at X = -l3_max, Z in [h2, h2 + h3]
    sk_bar = body.newObject("Sketcher::SketchObject", "ClaspBarrelSketch")
    sk_bar.AttachmentSupport = [(xy, "")]
    sk_bar.MapMode = "FlatFace"
    sk_bar.AttachmentOffset = App.Placement(App.Vector(0, 0, h2), App.Rotation())
    sk_bar.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2")
    cb = sk_bar.addGeometry(Part.Circle(App.Vector(-l3_max, 0, 0), App.Vector(0, 0, 1), r_barrel), False)
    sk_bar.addConstraint(Sketcher.Constraint("PointOnObject", cb, 3, -1))
    vlib.add_expr_constraint(sk_bar, Sketcher.Constraint("DistanceX", cb, 3, -1, 1, l3_max), "Spreadsheet.l3_max")
    vlib.add_expr_constraint(sk_bar, Sketcher.Constraint("Radius", cb, r_barrel), "0.5 * Spreadsheet.s_2 + 0.35 * Spreadsheet.d1_mm")
    pad_bar = body.newObject("PartDesign::Pad", "ClaspBarrelPad")
    pad_bar.Profile = sk_bar
    pad_bar.Length = h3
    pad_bar.setExpression("Length", "Spreadsheet.h_3")

    # 2. Rear weld tang on +Y straddling solid bar s2, mirrored to -Y
    sk_tang = body.newObject("Sketcher::SketchObject", "ClaspTangSketch")
    sk_tang.AttachmentSupport = [(xy, "")]
    sk_tang.MapMode = "FlatFace"
    sk_tang.AttachmentOffset = App.Placement(App.Vector(0, 0, h2), App.Rotation())
    sk_tang.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2")
    _add_rect_sketch(
        sk_tang,
        -l3_max,
        y_tang_in,
        -l3_max + tang_len,
        y_tang_in + t_tang,
        "Spreadsheet.l3_max",
        "0.5 * Spreadsheet.s_2 + 0.1",
        "2.0 * (Spreadsheet.l3_max - Spreadsheet.x_tip_E_pos)",
        "0.35 * Spreadsheet.d1_mm",
        x0_sign=-1,
        y0_sign=1,
    )
    pad_tang = body.newObject("PartDesign::Pad", "ClaspTangPad")
    pad_tang.Profile = sk_tang
    pad_tang.Length = h3
    pad_tang.setExpression("Length", "Spreadsheet.h_3")

    mir_tang = body.newObject("PartDesign::Mirrored", "ClaspTangMirror")
    mir_tang.Originals = [pad_tang]
    mir_tang.MirrorPlane = (xz, [""])

    # 3. Vertical clearance bore accommodating d1 bolt
    sk_bore = body.newObject("Sketcher::SketchObject", "ClaspBoreSketch")
    sk_bore.AttachmentSupport = [(xy, "")]
    sk_bore.MapMode = "FlatFace"
    sk_bore.AttachmentOffset = App.Placement(App.Vector(0, 0, h2 - 1.0), App.Rotation())
    sk_bore.setExpression("AttachmentOffset.Base.z", "Spreadsheet.h_2 - 1.0")
    c_in = sk_bore.addGeometry(Part.Circle(App.Vector(-l3_max, 0, 0), App.Vector(0, 0, 1), 0.5 * d1_mm + 0.2), False)
    sk_bore.addConstraint(Sketcher.Constraint("PointOnObject", c_in, 3, -1))
    vlib.add_expr_constraint(sk_bore, Sketcher.Constraint("DistanceX", c_in, 3, -1, 1, l3_max), "Spreadsheet.l3_max")
    vlib.add_expr_constraint(sk_bore, Sketcher.Constraint("Radius", c_in, 0.5 * d1_mm + 0.2), "0.5 * Spreadsheet.d1_mm + 0.2")
    pock_bore = body.newObject("PartDesign::Pocket", "ClaspBorePocket")
    pock_bore.Profile = sk_bore
    pock_bore.Reversed = True
    pock_bore.Length = h3 + 2.0
    pock_bore.setExpression("Length", "Spreadsheet.h_3 + 2.0")

    return body


def compute_four_bar_placements(sh: Any, theta_bar_deg: float) -> dict[str, App.Placement]:
    """Exact closed-form 4-bar linkage kinematics for clamping bar opening angle theta_bar_deg in [0, 90].

    In drawing.png side view (+X right, +Z up, viewing from -Y so +Y points into page):
    Clockwise rotation in (X, Z) is a +theta rotation around +Y axis:
      x' - xc =  dx * cos(th) + dz * sin(th)
      z' - zc = -dx * sin(th) + dz * cos(th)
    """
    if abs(theta_bar_deg) < 1e-9:
        ident = App.Placement()
        return {
            "Base": ident,
            "ClampingBar": ident,
            "OperatingLever": ident,
            "CouplerLink": ident,
            "WeldableClasp": ident,
        }

    x1, z1 = _val(sh, "x_p1"), _val(sh, "z_p1")
    x2_0, z2_0 = _val(sh, "x_p2"), _val(sh, "z_p2")
    x3_0, z3_0 = _val(sh, "x_p3"), _val(sh, "z_p3")
    x4, z4 = _val(sh, "x_p4"), _val(sh, "z_p4")

    l_lever = math.hypot(x2_0 - x1, z2_0 - z1)
    l_coupler = math.hypot(x2_0 - x3_0, z2_0 - z3_0)

    th_bar = math.radians(theta_bar_deg)
    dx34, dz34 = x3_0 - x4, z3_0 - z4
    x3 = x4 + dx34 * math.cos(th_bar) + dz34 * math.sin(th_bar)
    z3 = z4 - dx34 * math.sin(th_bar) + dz34 * math.cos(th_bar)

    d13 = math.hypot(x3 - x1, z3 - z1)
    cos_a = max(-1.0, min(1.0, (l_lever**2 + d13**2 - l_coupler**2) / (2.0 * l_lever * d13)))
    phi13 = math.atan2(x3 - x1, z3 - z1)
    th_lev = phi13 + math.acos(cos_a)  # clockwise angle of lever from +Z

    x2 = x1 + l_lever * math.sin(th_lev)
    z2 = z1 + l_lever * math.cos(th_lev)

    # Initial coupler angle from +Z vs new coupler angle from +Z
    ang_c0 = math.atan2(x2_0 - x3_0, z2_0 - z3_0)
    ang_c1 = math.atan2(x2 - x3, z2 - z3)
    d_ang_coup = ang_c1 - ang_c0

    def _rot_about_y(piv_x: float, piv_z: float, src_x: float, src_z: float, dst_x: float, dst_z: float, ang_rad: float) -> App.Placement:
        rot = App.Rotation(App.Vector(0, 1, 0), math.degrees(ang_rad))
        moved = rot.multVec(App.Vector(src_x, 0.0, src_z))
        base = App.Vector(dst_x - moved.x, 0.0, dst_z - moved.z)
        return App.Placement(base, rot)

    plc_bar = _rot_about_y(x4, z4, x4, z4, x4, z4, th_bar)
    plc_lev = _rot_about_y(x1, z1, x1, z1, x1, z1, th_lev)
    plc_coup = _rot_about_y(x3_0, z3_0, x3_0, z3_0, x3, z3, d_ang_coup)

    return {
        "Base": App.Placement(),
        "ClampingBar": plc_bar,
        "OperatingLever": plc_lev,
        "CouplerLink": plc_coup,
        "WeldableClasp": plc_bar,
    }


def set_clamp_opening_angle(doc: App.Document, sh: Any, theta_bar_deg: float) -> dict[str, App.Placement]:
    plcs = compute_four_bar_placements(sh, theta_bar_deg)
    for bname, plc in plcs.items():
        obj = doc.getObject(bname)
        if obj is not None:
            obj.Placement = plc
    return plcs


def build_type_document(clamp_type: str, default_size: int = 230, doc_name: str | None = None) -> App.Document:
    columns, rows = load_catalog_rows()
    doc = App.newDocument(doc_name or f"GN810_{clamp_type}")
    sh, _ = vlib.build_catalog_sheet(
        doc=doc,
        selectors={"Size": default_size},
        columns=columns,
        rows=rows,
        assumptions={
            "opening_angle_deg": (90.0, "Documented clamping bar opening angle from catalog drawing.png"),
            "pin_diam_ratio": (0.32, "Pivot pin diameter ratio d_pin / h3 scaled from drawing.png"),
            "bore_clearance_mm": (0.20, "Diametral bearing clearance (0.10 mm radial) for zero-interference joints"),
        },
    )
    add_derived_expressions(sh, clamp_type)
    doc.recompute()

    base = build_base_body(doc, sh)
    lever = build_lever_body(doc, sh)
    coupler = build_coupler_body(doc, sh, clamp_type)
    bar = build_clamping_bar_body(doc, sh, clamp_type)
    bodies = [base, lever, coupler, bar]

    doc.recompute()

    # Locate exact cylindrical faces for native FreeCAD 1.1 Assembly joints
    x1, z1 = _val(sh, "x_p1"), _val(sh, "z_p1")
    x2, z2 = _val(sh, "x_p2"), _val(sh, "z_p2")
    x3, z3 = _val(sh, "x_p3"), _val(sh, "z_p3")
    x4, z4 = _val(sh, "x_p4"), _val(sh, "z_p4")
    r_pin = _val(sh, "r_pin")
    r_bore = _val(sh, "r_bore")

    joints: list[dict[str, Any]] = [
        {
            "name": "BaseToBarRevolute",
            "type": "Revolute",
            "body1": base,
            "ref1": find_cyl_face(base, x4, z4, r_pin),
            "body2": bar,
            "ref2": find_cyl_face(bar, x4, z4, r_bore),
            "angle_min": 0.0,
            "angle_max": 90.0,
        },
        {
            "name": "BaseToLeverRevolute",
            "type": "Revolute",
            "body1": base,
            "ref1": find_cyl_face(base, x1, z1, r_pin),
            "body2": lever,
            "ref2": find_cyl_face(lever, x1, z1, r_bore),
            "angle_min": 0.0,
            "angle_max": 68.5,
        },
        {
            "name": "LeverToCouplerCylindrical",
            "type": "Cylindrical",
            "body1": lever,
            "ref1": find_cyl_face(lever, x2, z2, r_pin),
            "body2": coupler,
            "ref2": find_cyl_face(coupler, x2, z2, r_bore),
        },
        {
            "name": "BarToCouplerCylindrical",
            "type": "Cylindrical",
            "body1": bar,
            "ref1": find_cyl_face(bar, x3, z3, r_pin),
            "body2": coupler,
            "ref2": find_cyl_face(coupler, x3, z3, r_bore),
        },
    ]

    vlib.create_native_assembly(doc, bodies=bodies, grounded_body=base, joints=joints, assembly_name="Assembly")
    doc.recompute()
    return doc


def export_step(doc: App.Document, out_path: pathlib.Path) -> None:
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    Import.export(bodies, str(out_path))


def main() -> None:
    VARIANTS_DIR.mkdir(parents=True, exist_ok=True)
    for old_step in VARIANTS_DIR.glob("*.step"):
        old_step.unlink()

    # Build and save native FreeCAD 1.1 documents
    docs: dict[str, tuple[App.Document, str]] = {}

    doc_c = build_type_document("C", default_size=230, doc_name="GN810_C")
    doc_c.saveAs(str(ROOT / "model.FCStd"))
    doc_c.saveAs(str(ROOT / "model_C.FCStd"))
    docs["C"] = (doc_c, "model.FCStd")

    doc_a = build_type_document("A", default_size=230, doc_name="GN810_A")
    doc_a.saveAs(str(ROOT / "model_A.FCStd"))
    docs["A"] = (doc_a, "model_A.FCStd")

    doc_e = build_type_document("E", default_size=230, doc_name="GN810_E")
    doc_e.saveAs(str(ROOT / "model_E.FCStd"))
    docs["E"] = (doc_e, "model_E.FCStd")

    # Export representative STEP variants across smallest (75), middle (230, 330), and largest (530) SKUs + moved (90 deg open)
    export_specs = [
        ("C", 75, "Steel", True),
        ("C", 230, "Steel", True),
        ("C", 530, "Steel", True),
        ("C", 230, "NI", False),
        ("A", 75, "Steel", True),
        ("A", 230, "Steel", True),
        ("A", 530, "Steel", True),
        ("A", 75, "NI", False),
        ("E", 75, "Steel", True),
        ("E", 330, "Steel", True),
        ("E", 530, "Steel", True),
    ]

    index_map: dict[str, dict[str, Any]] = {}
    for ctype, sz, mat, include_moved in export_specs:
        doc, doc_file = docs[ctype]
        sh = doc.getObject("Spreadsheet")
        sz_cell = sh.getCellFromAlias("Size")
        mat_cell = sh.getCellFromAlias("Material")
        sh.set(sz_cell, str(float(sz)))
        sh.set(mat_cell, f"'{mat}")
        set_clamp_opening_angle(doc, sh, 0.0)
        doc.recompute()

        bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
        if bad:
            raise RuntimeError(f"Recompute error during export of {ctype}-{sz}-{mat}: {bad}")

        suffix = "-NI" if mat == "NI" else ""
        desig = f"GN 810-{sz}-{ctype}{suffix}"
        fname = f"GN_810-{sz}-{ctype}{suffix}.step"
        export_step(doc, VARIANTS_DIR / fname)
        index_map[fname] = {
            "designation": desig,
            "document": doc_file,
            "selectors": {"Size": sz, "Type": ctype, "Material": mat},
            "state": "clamped_rest_0deg",
        }

        if include_moved:
            set_clamp_opening_angle(doc, sh, 90.0)
            moved_fname = f"GN_810-{sz}-{ctype}{suffix}__moved.step"
            export_step(doc, VARIANTS_DIR / moved_fname)
            index_map[moved_fname] = {
                "designation": desig,
                "document": doc_file,
                "selectors": {"Size": sz, "Type": ctype, "Material": mat},
                "state": "open_retracted_90deg",
            }
            set_clamp_opening_angle(doc, sh, 0.0)

    # Restore default Size=230, Material=Steel in all saved FCStd files
    for ctype, (doc, doc_file) in docs.items():
        sh = doc.getObject("Spreadsheet")
        sh.set(sh.getCellFromAlias("Size"), "230.0")
        sh.set(sh.getCellFromAlias("Material"), "'Steel")
        set_clamp_opening_angle(doc, sh, 0.0)
        doc.recompute()
        doc.saveAs(str(ROOT / doc_file))
        if ctype == "C":
            doc.saveAs(str(ROOT / "model_C.FCStd"))

    with open(VARIANTS_DIR / "index.json", "w", encoding="utf-8") as f:
        json.dump(index_map, f, indent=2)

    for bak in ROOT.glob("*.FCBak"):
        bak.unlink(missing_ok=True)

    print(f"Successfully built model.FCStd, model_A.FCStd, model_C.FCStd, model_E.FCStd and {len(index_map)} STEP variants.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""build.py — Stage-2 Parametric FreeCAD 1.1 Build for GN 851.2
Horizontal Latch Type Toggle Clamps, Steel, with Vertical Mounting Base.

Generates:
  - model.FCStd     (Type T4: With Square U-bolt latch + 4 nuts, with Catch)
  - model_T.FCStd   (Type T:  Without U-bolt latch, with bored Trunnion & Catch)
  - variants/*.step (Rest & moved limit STEP exports across all sizes & types)
  - variants/index.json
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))

import FreeCAD as App
import Part
import Sketcher
import vibe_fc_lib

CATALOG_COLUMNS = [
    "Size",
    "FH",
    "a",
    "b1",
    "b2",
    "b3",
    "b4",
    "b5",
    "d1",
    "d1_mm",
    "d2",
    "h1",
    "h2",
    "l1",
    "l2",
    "m1",
    "m2",
    "m3",
    "m4",
    "m5",
    "r",
    "s",
    "w1",
    "w2",
    "nut_s",
    "nut_m",
    "locknut_h",
]

CATALOG_ROWS = [
    {
        "Size": 160,
        "FH": 1600,
        "a": 5.0,
        "b1": 26.0,
        "b2": 35.0,
        "b3": 21.0,
        "b4": 25.5,
        "b5": 14.0,
        "d1": "M 4",
        "d1_mm": 4.0,
        "d2": 4.3,
        "h1": 40.0,
        "h2": 10.0,
        "l1": 104.0,
        "l2": 4.5,
        "m1": 22.0,
        "m2": 6.5,
        "m3": 13.0,
        "m4": 6.5,
        "m5": 14.3,
        "r": 52.0,
        "s": 2.0,
        "w1": 32.0,
        "w2": 10.0,
        "nut_s": 7.0,
        "nut_m": 3.2,
        "locknut_h": 5.0,
    },
    {
        "Size": 320,
        "FH": 3200,
        "a": 8.0,
        "b1": 36.0,
        "b2": 44.0,
        "b3": 32.0,
        "b4": 37.0,
        "b5": 22.0,
        "d1": "M 6",
        "d1_mm": 6.0,
        "d2": 6.5,
        "h1": 57.5,
        "h2": 15.0,
        "l1": 159.0,
        "l2": 6.0,
        "m1": 25.5,
        "m2": 8.5,
        "m3": 19.0,
        "m4": 10.5,
        "m5": 20.5,
        "r": 78.0,
        "s": 3.0,
        "w1": 53.0,
        "w2": 21.0,
        "nut_s": 10.0,
        "nut_m": 5.0,
        "locknut_h": 6.0,
    },
    {
        "Size": 700,
        "FH": 7500,
        "a": 13.0,
        "b1": 52.0,
        "b2": 54.0,
        "b3": 38.0,
        "b4": 48.5,
        "b5": 26.0,
        "d1": "M 8",
        "d1_mm": 8.0,
        "d2": 8.5,
        "h1": 82.0,
        "h2": 23.0,
        "l1": 225.0,
        "l2": 8.0,
        "m1": 36.5,
        "m2": 10.0,
        "m3": 32.0,
        "m4": 13.5,
        "m5": 27.0,
        "r": 102.0,
        "s": 3.5,
        "w1": 64.0,
        "w2": 25.0,
        "nut_s": 13.0,
        "nut_m": 6.5,
        "locknut_h": 8.0,
    },
]

ASSUMPTIONS = {
    "w2_adj": (0.0, "Static U-bolt length adjustment offset in [0, w2] mm (0 = catalog datum)"),
    "clr": (0.2, "Radial/lateral running clearance between moving links and C-notch (mm)"),
    "oc_ratio": (0.28, "Over-center vertical elevation of front base pivot above U-bolt axis / d1_mm"),
    "piv_d_ratio": (0.75, "Front base pivot pin diameter / d1_mm"),
    "trun_d_ratio": (1.50, "U-bolt pivot trunnion outer cylinder diameter / d1_mm"),
    "bend_r_ratio": (0.65, "U-bolt front corner centerline bend radius / d1_mm"),
}


def _add_derived_formulas(sh, default_row: dict) -> None:
    """Append derived kinematic & landmark expressions to Spreadsheet below raw table."""
    # Find safe unused row below raw table (row 80+)
    r = 75
    sh.set(f"A{r}", "=== DERIVED KINEMATIC LANDMARKS ===")
    r += 1
    derived = [
        ("catch_front_dist", "=l_2 + b_4 + w2_adj", "Distance from Base front face X=0 to Catch front edge (-X)"),
        ("catch_rear_dist", "=l_2 + w2_adj", "Distance from Base front face X=0 to Catch rear edge (-X)"),
        ("x_trun", "=r - (l_2 + b_4 + 0.5 * d1_mm)", "Clamped U-bolt trunnion center X (>0 behind X=0)"),
        ("x_piv", "=x_trun - 0.5 * w_1", "Front base-to-lever pivot center X (>0 behind X=0)"),
        ("z_piv", "=a + oc_ratio * d1_mm", "Front base-to-lever pivot center Z (above U-bolt axis a for over-center lock)"),
        ("d_piv", "=piv_d_ratio * d1_mm", "Front base pivot rivet shaft diameter"),
        ("d_trun", "=trun_d_ratio * d1_mm", "U-bolt pivot trunnion cylinder diameter"),
        ("x_gusset_rear", "=x_trun + 1.5 * s_val", "Rear vertical edge X of Base central double-web"),
        ("z_shelf", "=a - 0.5 * d_trun - 0.8", "Upper-rear stop shelf Z of Base central double-web"),
        ("x_handle_end", "=l_1 - (l_2 + b_4)", "Rearmost tip X of Plastic Handle Grip in clamped state"),
        ("z_handle_top", "=h_1 - b_1", "Highest point Z of Plastic Handle Grip in clamped state"),
        ("x_slot_end", "=x_gusset_rear + 4.0", "Rear end X of bifurcated fork slot on OperatingLever"),
        ("x_leg_end", "=x_trun + 0.5 * d_trun + locknut_h + w_2 - w2_adj", "Rear tip X of U-bolt threaded legs"),
        ("x_grip_start", "=x_trun + 0.5 * d_trun + locknut_h + w_2 + 2.5", "Front collar X of Plastic Handle Grip"),
        ("r_bend", "=bend_r_ratio * d1_mm", "Centerline corner bend radius of Square U-bolt"),
        ("trun_len", "=b_3 + 1.8 * d1_mm", "Overall transverse length of U-bolt pivot trunnion (< b2)"),
    ]
    for alias, formula, note in derived:
        sh.set(f"A{r}", alias)
        sh.set(f"B{r}", formula)
        sh.set(f"C{r}", f"'{note}")
        sh.setAlias(f"B{r}", alias)
        r += 1


def _find_plane(body: App.DocumentObject, role_substr: str) -> App.DocumentObject:
    for feat in body.Origin.OriginFeatures:
        if role_substr in feat.Role or role_substr in feat.Name:
            return feat
    raise RuntimeError(f"Origin plane {role_substr} not found in {body.Name}")


def _new_sketch(body: App.DocumentObject, name: str, plane_role: str) -> App.DocumentObject:
    sk = body.newObject("Sketcher::SketchObject", name)
    pl = _find_plane(body, plane_role)
    sk.AttachmentSupport = [(pl, "")]
    sk.MapMode = "FlatFace"
    return sk


def _constrain_closed_poly(sk: App.DocumentObject, pts: list[tuple[float, float]]) -> list[int]:
    """Create closed polygon of line segments in sketch and apply Coincident vertex constraints."""
    n = len(pts)
    gids = []
    for i in range(n):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        gid = sk.addGeometry(
            Part.LineSegment(App.Vector(p1[0], p1[1], 0), App.Vector(p2[0], p2[1], 0)),
            False,
        )
        gids.append(gid)
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", gids[i], 2, gids[(i + 1) % n], 1))
    return gids


def build_base_bracket(doc: App.Document) -> App.DocumentObject:
    """Body 1: Vertical Mounting Base + Central Double-Web Gusset + Captive Front Pivot Pin."""
    body = doc.addObject("PartDesign::Body", "BaseBracket")

    # Seed defaults for Size 160
    s0, b1_0, b2_0 = 2.0, 26.0, 35.0
    m1_0, m2_0, m3_0, d2_0 = 22.0, 6.5, 13.0, 4.3
    xp0, zp0, dp0 = 4.0, 6.12, 3.0
    xg_rear0, z_shelf0 = 23.0, 1.2

    # 1. Vertical Mounting Flanges: X in [0, s], Y in [-b2/2, +b2/2], Z in [-b1, 0]
    sk_flange = _new_sketch(body, "SkBaseFlange", "XY_Plane")
    fg = _constrain_closed_poly(
        sk_flange,
        [(0.0, -b2_0 / 2), (s0, -b2_0 / 2), (s0, b2_0 / 2), (0.0, b2_0 / 2)],
    )
    sk_flange.addConstraint(Sketcher.Constraint("Horizontal", fg[0]))
    sk_flange.addConstraint(Sketcher.Constraint("Vertical", fg[1]))
    sk_flange.addConstraint(Sketcher.Constraint("Horizontal", fg[2]))
    sk_flange.addConstraint(Sketcher.Constraint("PointOnObject", fg[0], 1, -2))  # X = 0 on local Y axis
    sk_flange.addConstraint(Sketcher.Constraint("Symmetric", fg[0], 1, fg[2], 2, -1))  # symmetric wrt X axis (also makes fg[3] vertical)
    vibe_fc_lib.add_expr_constraint(
        sk_flange, Sketcher.Constraint("DistanceX", fg[0], 1, fg[0], 2, s0), "Spreadsheet.s_val"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_flange, Sketcher.Constraint("DistanceY", fg[0], 1, fg[2], 2, b2_0), "Spreadsheet.b_2"
    )

    pad_flange = body.newObject("PartDesign::Pad", "PadBaseFlange")
    pad_flange.Profile = sk_flange
    pad_flange.Reversed = True  # extrude downward from Z=0 to Z=-b1
    pad_flange.Length = b1_0
    pad_flange.setExpression("Length", "Spreadsheet.b_1")

    # 2. 4x Plain Cylindrical Clearance Mounting Holes Ød2 on YZ_Plane (pitches m1 x m3, edge dist m2)
    # Note on PartDesign YZ_Plane: local +X = global +Y, local +Y = global +Z
    sk_holes = _new_sketch(body, "SkBaseHoles", "YZ_Plane")
    centers_yz = [
        (-m1_0 / 2, -m2_0),
        (m1_0 / 2, -m2_0),
        (-m1_0 / 2, -(m2_0 + m3_0)),
        (m1_0 / 2, -(m2_0 + m3_0)),
    ]
    hc = []
    for cy, cz in centers_yz:
        cid = sk_holes.addGeometry(Part.Circle(App.Vector(cy, cz, 0), App.Vector(0, 0, 1), d2_0 / 2), False)
        hc.append(cid)
    # Symmetric left/right wrt local Y axis (-2), aligned vertically & horizontally
    sk_holes.addConstraint(Sketcher.Constraint("Symmetric", hc[0], 3, hc[1], 3, -2))
    sk_holes.addConstraint(Sketcher.Constraint("Symmetric", hc[2], 3, hc[3], 3, -2))
    sk_holes.addConstraint(Sketcher.Constraint("Vertical", hc[0], 3, hc[2], 3))
    sk_holes.addConstraint(Sketcher.Constraint("Equal", hc[0], hc[1]))
    sk_holes.addConstraint(Sketcher.Constraint("Equal", hc[0], hc[2]))
    sk_holes.addConstraint(Sketcher.Constraint("Equal", hc[0], hc[3]))
    vibe_fc_lib.add_expr_constraint(
        sk_holes, Sketcher.Constraint("DistanceX", hc[0], 3, hc[1], 3, m1_0), "Spreadsheet.m_1"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_holes, Sketcher.Constraint("DistanceY", hc[0], 3, -1, 1, m2_0), "Spreadsheet.m_2"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_holes, Sketcher.Constraint("DistanceY", hc[2], 3, hc[0], 3, m3_0), "Spreadsheet.m_3"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_holes, Sketcher.Constraint("Diameter", hc[0], d2_0), "Spreadsheet.d_2"
    )

    pkt_holes = body.newObject("PartDesign::Pocket", "PocketBaseHoles")
    pkt_holes.Profile = sk_holes
    pkt_holes.Type = 1  # ThroughAll
    pkt_holes.Midplane = True

    # 3. Central Double-Web Triangular Gusset + Stop Shelf + Pivot Boss (thickness 2*s about Y=0)
    # Note on PartDesign XZ_Plane: local +X = global +X, local +Y = global +Z (Wait: let's verify XZ_Plane orientation!)
    # In FreeCAD PartDesign XZ_Plane: Normal is -Y, so local +X = global +X, local +Y = global +Z!
    sk_gusset = _new_sketch(body, "SkBaseGusset", "XZ_Plane")
    # 7-vertex clean closed profile overlapping flange inside X >= 0.4*s:
    # P0=(0.4*s, -b1) -> P1=(3.5*s, -b1) -> P2=(x_gusset_rear, -0.35*b1) -> P3=(x_gusset_rear, z_shelf)
    # -> P4=(x_piv + 0.8*d1_mm, z_shelf) -> P5=(x_piv + 0.8*d1_mm, z_piv + 0.75*d1_mm)
    # -> P6=(0.4*s, z_piv + 0.75*d1_mm)
    pts_g = [
        (0.8, -b1_0),
        (7.0, -b1_0),
        (xg_rear0, -0.35 * b1_0),
        (xg_rear0, z_shelf0),
        (xp0 + 3.2, z_shelf0),
        (xp0 + 3.2, zp0 + 3.0),
        (0.8, zp0 + 3.0),
    ]
    gg = _constrain_closed_poly(sk_gusset, pts_g)
    sk_gusset.addConstraint(Sketcher.Constraint("Horizontal", gg[0]))
    sk_gusset.addConstraint(Sketcher.Constraint("Vertical", gg[2]))
    sk_gusset.addConstraint(Sketcher.Constraint("Horizontal", gg[3]))
    sk_gusset.addConstraint(Sketcher.Constraint("Vertical", gg[4]))
    sk_gusset.addConstraint(Sketcher.Constraint("Horizontal", gg[5]))
    sk_gusset.addConstraint(Sketcher.Constraint("Vertical", gg[6]))

    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceX", -1, 1, gg[0], 1, 0.8), "0.4 * Spreadsheet.s_val"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceY", gg[0], 1, -1, 1, b1_0), "Spreadsheet.b_1"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceX", -1, 1, gg[0], 2, 7.0), "3.5 * Spreadsheet.s_val"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceX", -1, 1, gg[2], 1, xg_rear0), "Spreadsheet.x_gusset_rear"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceY", gg[2], 1, -1, 1, 0.35 * b1_0), "0.35 * Spreadsheet.b_1"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset, Sketcher.Constraint("DistanceY", -1, 1, gg[3], 1, z_shelf0), "Spreadsheet.z_shelf"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset,
        Sketcher.Constraint("DistanceX", -1, 1, gg[4], 1, xp0 + 3.2),
        "Spreadsheet.x_piv + 0.8 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_gusset,
        Sketcher.Constraint("DistanceY", -1, 1, gg[5], 1, zp0 + 3.0),
        "Spreadsheet.z_piv + 0.75 * Spreadsheet.d1_mm",
    )

    pad_gusset = body.newObject("PartDesign::Pad", "PadBaseGusset")
    pad_gusset.Profile = sk_gusset
    pad_gusset.Midplane = True
    pad_gusset.Length = 2 * s0
    pad_gusset.setExpression("Length", "2 * Spreadsheet.s_val")

    # 4. Captive Front Base-to-Lever Pivot Pin (Rivet) coaxial with (x_piv, 0, z_piv)
    sk_pin = _new_sketch(body, "SkBasePivotPin", "XZ_Plane")
    cpin = sk_pin.addGeometry(Part.Circle(App.Vector(xp0, zp0, 0), App.Vector(0, 0, 1), dp0 / 2), False)
    vibe_fc_lib.add_expr_constraint(
        sk_pin, Sketcher.Constraint("DistanceX", -1, 1, cpin, 3, xp0), "Spreadsheet.x_piv"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_pin, Sketcher.Constraint("DistanceY", -1, 1, cpin, 3, zp0), "Spreadsheet.z_piv"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_pin, Sketcher.Constraint("Diameter", cpin, dp0), "Spreadsheet.d_piv"
    )

    pad_pin = body.newObject("PartDesign::Pad", "PadBasePivotPin")
    pad_pin.Profile = sk_pin
    pad_pin.Midplane = True
    pad_pin.Length = 2 * (2 * s0 + 0.2 + 0.8)
    pad_pin.setExpression("Length", "2 * (2 * Spreadsheet.s_val + Spreadsheet.clr + 0.8)")

    return body


def build_operating_lever(doc: App.Document) -> App.DocumentObject:
    """Body 2: Bifurcated Stamped Steel Clamping Arm / Lever + Molded Red Plastic Handle Grip."""
    body = doc.addObject("PartDesign::Body", "OperatingLever")

    s0, clr0 = 2.0, 0.2
    xp0, zp0, dp0 = 4.0, 6.12, 3.0
    xt0, a0, dt0 = 20.0, 5.0, 6.0
    x_slot0 = 27.0
    x_grip0, x_hend0, z_htop0 = 40.5, 74.0, 14.0

    # 1. Steel Lever Profile on XZ_Plane (extruded Midplane width 2*(2*s + clr))
    sk_lev = _new_sketch(body, "SkLeverSide", "XZ_Plane")
    # Clean 6-vertex side silhouette enclosing front pivot (xp, zp), trunnion (xt, a), and steel core shank
    # P0=(xp - 0.85*d1_mm, zp - 0.8*d1_mm)
    # P1=(xt, a - 1.35*d1_mm)
    # P2=(x_handle_end - 2.0*d1_mm, a - 0.45*d1_mm)
    # P3=(x_handle_end - 2.0*d1_mm, a + 0.85*d1_mm)
    # P4=(xt, a + 1.45*d1_mm)
    # P5=(xp - 0.85*d1_mm, zp + 0.85*d1_mm)
    pts_l = [
        (xp0 - 3.4, zp0 - 3.2),
        (xt0, a0 - 5.4),
        (x_hend0 - 8.0, a0 - 1.8),
        (x_hend0 - 8.0, a0 + 3.4),
        (xt0, a0 + 5.8),
        (xp0 - 3.4, zp0 + 3.4),
    ]
    lg = _constrain_closed_poly(sk_lev, pts_l)
    sk_lev.addConstraint(Sketcher.Constraint("Vertical", lg[2]))
    sk_lev.addConstraint(Sketcher.Constraint("Vertical", lg[5]))
    sk_lev.addConstraint(Sketcher.Constraint("Vertical", lg[1], 1, lg[3], 2))  # P1 and P4 aligned at x_trun

    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceX", -1, 1, lg[0], 1, xp0 - 3.4),
        "Spreadsheet.x_piv - 0.85 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", -1, 1, lg[0], 1, zp0 - 3.2),
        "Spreadsheet.z_piv - 0.80 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", -1, 1, lg[5], 1, zp0 + 3.4),
        "Spreadsheet.z_piv + 0.85 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev, Sketcher.Constraint("DistanceX", -1, 1, lg[1], 1, xt0), "Spreadsheet.x_trun"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", -1, 1, lg[3], 2, a0 + 5.8),
        "Spreadsheet.a + 1.45 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", lg[1], 1, lg[3], 2, 11.2),
        "2.80 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceX", -1, 1, lg[2], 1, x_hend0 - 8.0),
        "Spreadsheet.x_handle_end - 2.0 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", -1, 1, lg[2], 2, a0 + 3.4),
        "Spreadsheet.a + 0.85 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("DistanceY", lg[2], 1, lg[2], 2, 5.2),
        "1.30 * Spreadsheet.d1_mm",
    )

    # Front Pivot Bore & Trunnion Pivot Bore inside SkLeverSide
    c_piv_bore = sk_lev.addGeometry(
        Part.Circle(App.Vector(xp0, zp0, 0), App.Vector(0, 0, 1), (dp0 + 2 * clr0) / 2), False
    )
    c_trun_bore = sk_lev.addGeometry(
        Part.Circle(App.Vector(xt0, a0, 0), App.Vector(0, 0, 1), (dt0 + 2 * clr0) / 2), False
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev, Sketcher.Constraint("DistanceX", -1, 1, c_piv_bore, 3, xp0), "Spreadsheet.x_piv"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev, Sketcher.Constraint("DistanceY", -1, 1, c_piv_bore, 3, zp0), "Spreadsheet.z_piv"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("Diameter", c_piv_bore, dp0 + 2 * clr0),
        "Spreadsheet.d_piv + 2 * Spreadsheet.clr",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev, Sketcher.Constraint("DistanceX", -1, 1, c_trun_bore, 3, xt0), "Spreadsheet.x_trun"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev, Sketcher.Constraint("DistanceY", -1, 1, c_trun_bore, 3, a0), "Spreadsheet.a"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_lev,
        Sketcher.Constraint("Diameter", c_trun_bore, dt0 + 2 * clr0),
        "Spreadsheet.d_trun + 2 * Spreadsheet.clr",
    )

    pad_lev = body.newObject("PartDesign::Pad", "PadLeverCheeks")
    pad_lev.Profile = sk_lev
    pad_lev.Midplane = True
    pad_lev.Length = 2 * (2 * s0 + clr0)
    pad_lev.setExpression("Length", "2 * (2 * Spreadsheet.s_val + Spreadsheet.clr)")

    # 2. Bifurcated Front Fork Slot on XY_Plane: Y in [-(s+clr), +(s+clr)], X in [-10, x_slot_end]
    sk_slot = _new_sketch(body, "SkLeverForkSlot", "XY_Plane")
    w_slot0 = 2 * (s0 + clr0)
    sg = _constrain_closed_poly(
        sk_slot,
        [(-10.0, -w_slot0 / 2), (x_slot0, -w_slot0 / 2), (x_slot0, w_slot0 / 2), (-10.0, w_slot0 / 2)],
    )
    sk_slot.addConstraint(Sketcher.Constraint("Horizontal", sg[0]))
    sk_slot.addConstraint(Sketcher.Constraint("Vertical", sg[1]))
    sk_slot.addConstraint(Sketcher.Constraint("Horizontal", sg[2]))
    sk_slot.addConstraint(Sketcher.Constraint("Symmetric", sg[0], 1, sg[2], 2, -1))
    vibe_fc_lib.add_expr_constraint(
        sk_slot, Sketcher.Constraint("DistanceX", sg[0], 1, -1, 1, 10.0), "10.0"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_slot, Sketcher.Constraint("DistanceX", -1, 1, sg[1], 1, x_slot0), "Spreadsheet.x_slot_end"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_slot,
        Sketcher.Constraint("DistanceY", sg[0], 1, sg[2], 2, w_slot0),
        "2 * (Spreadsheet.s_val + Spreadsheet.clr)",
    )

    pkt_slot = body.newObject("PartDesign::Pocket", "PocketLeverForkSlot")
    pkt_slot.Profile = sk_slot
    pkt_slot.Type = 1  # ThroughAll
    pkt_slot.Midplane = True

    # 3. Molded Red Plastic Handle Grip on XZ_Plane: exact rear tip x_handle_end and top height z_handle_top
    sk_grip = _new_sketch(body, "SkHandleGrip", "XZ_Plane")
    # Ergonomic contoured sleeve matching catalog drawing:
    # G0=(x_grip_start, a - 1.3*d1_mm) -> G1=(x_handle_end - 1.5*d1_mm, a - 0.9*d1_mm)
    # -> G2=(x_handle_end, a + 0.5*d1_mm) -> G3=(x_handle_end, z_handle_top)
    # -> G4=(x_handle_end - 2.0*d1_mm, z_handle_top) -> G5=(x_grip_start, z_handle_top - 0.4*d1_mm)
    pts_h = [
        (x_grip0, a0 - 5.2),
        (x_hend0 - 6.0, a0 - 3.6),
        (x_hend0, a0 + 2.0),
        (x_hend0, z_htop0),
        (x_hend0 - 8.0, z_htop0),
        (x_grip0, z_htop0 - 1.6),
    ]
    hg = _constrain_closed_poly(sk_grip, pts_h)
    sk_grip.addConstraint(Sketcher.Constraint("Vertical", hg[2]))
    sk_grip.addConstraint(Sketcher.Constraint("Horizontal", hg[3]))
    sk_grip.addConstraint(Sketcher.Constraint("Vertical", hg[5]))

    vibe_fc_lib.add_expr_constraint(
        sk_grip, Sketcher.Constraint("DistanceX", -1, 1, hg[0], 1, x_grip0), "Spreadsheet.x_grip_start"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceY", hg[0], 1, -1, 1, 5.2 - a0),
        "1.3 * Spreadsheet.d1_mm - Spreadsheet.a",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceX", -1, 1, hg[1], 1, x_hend0 - 6.0),
        "Spreadsheet.x_handle_end - 1.5 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceY", -1, 1, hg[1], 1, a0 - 3.6),
        "Spreadsheet.a - 0.9 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip, Sketcher.Constraint("DistanceX", -1, 1, hg[2], 1, x_hend0), "Spreadsheet.x_handle_end"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceY", -1, 1, hg[2], 1, a0 + 2.0),
        "Spreadsheet.a + 0.5 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip, Sketcher.Constraint("DistanceY", -1, 1, hg[3], 1, z_htop0), "Spreadsheet.z_handle_top"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceX", hg[3], 2, hg[3], 1, 8.0),
        "2.0 * Spreadsheet.d1_mm",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_grip,
        Sketcher.Constraint("DistanceY", -1, 1, hg[5], 1, z_htop0 - 1.6),
        "Spreadsheet.z_handle_top - 0.4 * Spreadsheet.d1_mm",
    )

    pad_grip = body.newObject("PartDesign::Pad", "PadHandleGrip")
    pad_grip.Profile = sk_grip
    pad_grip.Midplane = True
    pad_grip.Length = 14.0
    pad_grip.setExpression("Length", "3.5 * Spreadsheet.d1_mm")

    return body


def _add_hexagon_in_yz(
    sk: App.DocumentObject, cy: float, cz: float, af: float, y_expr: str | None, z_expr: str, af_expr: str, is_pos_y: bool
) -> None:
    """Add regular hexagon in YZ_Plane (local X=Y, local Y=Z) with vertical left/right flats (Y-span = af)."""
    r_circ = af / math.cos(math.radians(30.0)) / 2.0
    # Vertices starting at top (0, +r_circ) CCW: 90, 150, 210, 270, 330, 30 deg -> vertical flats at dx = +-af/2
    angs = [math.radians(deg) for deg in (90, 150, 210, 270, 330, 30)]
    pts = [(cy + r_circ * math.cos(th), cz + r_circ * math.sin(th)) for th in angs]
    gids = _constrain_closed_poly(sk, pts)
    # Circumscribed construction circle through all 6 vertices + equal sides locks a rigid regular hexagon!
    cc = sk.addGeometry(Part.Circle(App.Vector(cy, cz, 0), App.Vector(0, 0, 1), r_circ), True)
    for i, gid in enumerate(gids):
        sk.addConstraint(Sketcher.Constraint("PointOnObject", gid, 1, cc))
        if i > 0:
            sk.addConstraint(Sketcher.Constraint("Equal", gids[0], gid))
    sk.addConstraint(Sketcher.Constraint("Vertical", gids[1]))  # left vertical flat
    if y_expr is not None:
        if is_pos_y:
            vibe_fc_lib.add_expr_constraint(
                sk, Sketcher.Constraint("DistanceX", -1, 1, cc, 3, abs(cy)), y_expr
            )
        else:
            vibe_fc_lib.add_expr_constraint(
                sk, Sketcher.Constraint("DistanceX", cc, 3, -1, 1, abs(cy)), y_expr
            )
    vibe_fc_lib.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, cc, 3, cz), z_expr)
    vibe_fc_lib.add_expr_constraint(
        sk, Sketcher.Constraint("DistanceX", gids[1], 1, gids[4], 1, af), af_expr
    )


def build_trunnion_or_ubolt(doc: App.Document, include_ubolt: bool) -> App.DocumentObject:
    """Body 3: U-Bolt Pivot Trunnion (+ Square U-Bolt Latch + 2 Front Hex Nuts + 2 Rear DIN 985 Locknuts for T4)."""
    bname = "UBoltAssembly" if include_ubolt else "Trunnion"
    body = doc.addObject("PartDesign::Body", bname)

    xt0, a0, dt0 = 20.0, 5.0, 6.0
    b3_0, d1_0 = 21.0, 4.0
    trun_len0 = b3_0 + 1.8 * d1_0
    rbend0 = 0.65 * d1_0
    cfront0 = 30.0
    xleg0 = 38.0
    nuts0, nutm0, lockh0 = 7.0, 3.2, 5.0

    # 1. Cylindrical U-Bolt Pivot Trunnion coaxial with (x_trun, 0, a)
    sk_trun = _new_sketch(body, "SkTrunnion", "XZ_Plane")
    ct = sk_trun.addGeometry(Part.Circle(App.Vector(xt0, a0, 0), App.Vector(0, 0, 1), dt0 / 2.0), False)
    vibe_fc_lib.add_expr_constraint(
        sk_trun, Sketcher.Constraint("DistanceX", -1, 1, ct, 3, xt0), "Spreadsheet.x_trun"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_trun, Sketcher.Constraint("DistanceY", -1, 1, ct, 3, a0), "Spreadsheet.a"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_trun, Sketcher.Constraint("Diameter", ct, dt0), "Spreadsheet.d_trun"
    )

    pad_trun = body.newObject("PartDesign::Pad", "PadTrunnion")
    pad_trun.Profile = sk_trun
    pad_trun.Midplane = True
    pad_trun.Length = trun_len0
    pad_trun.setExpression("Length", "Spreadsheet.trun_len")

    if not include_ubolt:
        # Type T: bore the 2 parallel Ød1_mm transverse holes at Y = +-b3/2, Z = a
        sk_tb = _new_sketch(body, "SkTrunnionBores", "YZ_Plane")
        cb1 = sk_tb.addGeometry(Part.Circle(App.Vector(-b3_0 / 2, a0, 0), App.Vector(0, 0, 1), d1_0 / 2), False)
        cb2 = sk_tb.addGeometry(Part.Circle(App.Vector(b3_0 / 2, a0, 0), App.Vector(0, 0, 1), d1_0 / 2), False)
        sk_tb.addConstraint(Sketcher.Constraint("Symmetric", cb1, 3, cb2, 3, -2))
        sk_tb.addConstraint(Sketcher.Constraint("Equal", cb1, cb2))
        vibe_fc_lib.add_expr_constraint(
            sk_tb, Sketcher.Constraint("DistanceX", cb1, 3, cb2, 3, b3_0), "Spreadsheet.b_3"
        )
        vibe_fc_lib.add_expr_constraint(
            sk_tb, Sketcher.Constraint("DistanceY", -1, 1, cb1, 3, a0), "Spreadsheet.a"
        )
        vibe_fc_lib.add_expr_constraint(
            sk_tb, Sketcher.Constraint("Diameter", cb1, d1_0), "Spreadsheet.d1_mm"
        )
        pkt_tb = body.newObject("PartDesign::Pocket", "PocketTrunnionBores")
        pkt_tb.Profile = sk_tb
        pkt_tb.Type = 1  # ThroughAll
        pkt_tb.Midplane = True
        return body

    # Type T4: Square U-Bolt Latch (AdditivePipe) + 2 Front Hex Nuts + 2 Rear DIN 985 Locknuts
    # 2. U-Bolt Spine Path on XY_Plane offset at Z = a
    sk_path = _new_sketch(body, "SkUBoltPath", "XY_Plane")
    sk_path.AttachmentOffset.Base.z = a0
    sk_path.setExpression("AttachmentOffset.Base.z", "Spreadsheet.a")

    x_arc_c = -cfront0 + rbend0
    y_arc_c = b3_0 / 2.0 - rbend0
    g0 = sk_path.addGeometry(
        Part.LineSegment(App.Vector(xleg0, -b3_0 / 2, 0), App.Vector(x_arc_c, -b3_0 / 2, 0)), False
    )
    g1 = sk_path.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x_arc_c, -y_arc_c, 0), App.Vector(0, 0, 1), rbend0),
            -math.pi,
            -math.pi / 2.0,
        ),
        False,
    )
    g2 = sk_path.addGeometry(
        Part.LineSegment(App.Vector(-cfront0, -y_arc_c, 0), App.Vector(-cfront0, y_arc_c, 0)), False
    )
    g3 = sk_path.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x_arc_c, y_arc_c, 0), App.Vector(0, 0, 1), rbend0),
            math.pi / 2.0,
            math.pi,
        ),
        False,
    )
    g4 = sk_path.addGeometry(
        Part.LineSegment(App.Vector(x_arc_c, b3_0 / 2, 0), App.Vector(xleg0, b3_0 / 2, 0)), False
    )
    sk_path.addConstraint(Sketcher.Constraint("Horizontal", g0))
    sk_path.addConstraint(Sketcher.Constraint("Vertical", g2))
    sk_path.addConstraint(Sketcher.Constraint("Horizontal", g4))
    sk_path.addConstraint(Sketcher.Constraint("Tangent", g0, 2, g1, 2))
    sk_path.addConstraint(Sketcher.Constraint("Tangent", g1, 1, g2, 1))
    sk_path.addConstraint(Sketcher.Constraint("Tangent", g2, 2, g3, 2))
    sk_path.addConstraint(Sketcher.Constraint("Tangent", g3, 1, g4, 1))
    sk_path.addConstraint(Sketcher.Constraint("Equal", g1, g3))
    sk_path.addConstraint(Sketcher.Constraint("Symmetric", g0, 1, g4, 2, -1))
    vibe_fc_lib.add_expr_constraint(
        sk_path, Sketcher.Constraint("Radius", g1, rbend0), "Spreadsheet.r_bend"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_path, Sketcher.Constraint("DistanceY", g0, 1, g4, 2, b3_0), "Spreadsheet.b_3"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_path, Sketcher.Constraint("DistanceX", g2, 1, -1, 1, cfront0), "Spreadsheet.catch_front_dist"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_path, Sketcher.Constraint("DistanceX", -1, 1, g0, 1, xleg0), "Spreadsheet.x_leg_end"
    )

    sk_prof = _new_sketch(body, "SkUBoltProfile", "YZ_Plane")
    sk_prof.AttachmentOffset.Base.z = xleg0
    sk_prof.setExpression("AttachmentOffset.Base.z", "Spreadsheet.x_leg_end")
    cp = sk_prof.addGeometry(Part.Circle(App.Vector(-b3_0 / 2, a0, 0), App.Vector(0, 0, 1), d1_0 / 2), False)
    vibe_fc_lib.add_expr_constraint(
        sk_prof, Sketcher.Constraint("DistanceX", cp, 3, -1, 1, b3_0 / 2), "0.5 * Spreadsheet.b_3"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_prof, Sketcher.Constraint("DistanceY", -1, 1, cp, 3, a0), "Spreadsheet.a"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_prof, Sketcher.Constraint("Diameter", cp, d1_0), "Spreadsheet.d1_mm"
    )

    pipe = body.newObject("PartDesign::AdditivePipe", "PipeUBolt")
    pipe.Profile = sk_prof
    pipe.Spine = (sk_path, ["Edge1", "Edge2", "Edge3", "Edge4", "Edge5"])
    pipe.Transition = "Round corner"

    # 3. 2x Front Plain Hex Nuts (ahead of Trunnion, overlapping slightly into Trunnion at x_trun - 0.35*d_trun)
    sk_fnut = _new_sketch(body, "SkFrontHexNuts", "YZ_Plane")
    sk_fnut.AttachmentOffset.Base.z = xt0 - 0.5 * dt0 - nutm0
    sk_fnut.setExpression(
        "AttachmentOffset.Base.z", "Spreadsheet.x_trun - 0.5 * Spreadsheet.d_trun - Spreadsheet.nut_m"
    )
    _add_hexagon_in_yz(
        sk_fnut, -b3_0 / 2, a0, nuts0, "0.5 * Spreadsheet.b_3", "Spreadsheet.a", "Spreadsheet.nut_s", False
    )
    _add_hexagon_in_yz(
        sk_fnut, b3_0 / 2, a0, nuts0, "0.5 * Spreadsheet.b_3", "Spreadsheet.a", "Spreadsheet.nut_s", True
    )
    pad_fnut = body.newObject("PartDesign::Pad", "PadFrontHexNuts")
    pad_fnut.Profile = sk_fnut
    pad_fnut.Length = nutm0 + 0.15 * dt0
    pad_fnut.setExpression("Length", "Spreadsheet.nut_m + 0.15 * Spreadsheet.d_trun")

    # 4. 2x Rear DIN 985 Locknuts: Hex Base + Rearward-Facing Polyamide Collar
    sk_rnut = _new_sketch(body, "SkRearLocknutHex", "YZ_Plane")
    sk_rnut.AttachmentOffset.Base.z = xt0 + 0.35 * dt0
    sk_rnut.setExpression("AttachmentOffset.Base.z", "Spreadsheet.x_trun + 0.35 * Spreadsheet.d_trun")
    _add_hexagon_in_yz(
        sk_rnut, -b3_0 / 2, a0, nuts0, "0.5 * Spreadsheet.b_3", "Spreadsheet.a", "Spreadsheet.nut_s", False
    )
    _add_hexagon_in_yz(
        sk_rnut, b3_0 / 2, a0, nuts0, "0.5 * Spreadsheet.b_3", "Spreadsheet.a", "Spreadsheet.nut_s", True
    )
    pad_rnut = body.newObject("PartDesign::Pad", "PadRearLocknutHex")
    pad_rnut.Profile = sk_rnut
    pad_rnut.Length = 0.15 * dt0 + 0.68 * lockh0
    pad_rnut.setExpression("Length", "0.15 * Spreadsheet.d_trun + 0.68 * Spreadsheet.locknut_h")

    sk_col = _new_sketch(body, "SkRearLocknutCollar", "YZ_Plane")
    sk_col.AttachmentOffset.Base.z = xt0 + 0.5 * dt0 + 0.68 * lockh0
    sk_col.setExpression(
        "AttachmentOffset.Base.z", "Spreadsheet.x_trun + 0.5 * Spreadsheet.d_trun + 0.68 * Spreadsheet.locknut_h"
    )
    cc1 = sk_col.addGeometry(
        Part.Circle(App.Vector(-b3_0 / 2, a0, 0), App.Vector(0, 0, 1), 0.47 * nuts0), False
    )
    cc2 = sk_col.addGeometry(
        Part.Circle(App.Vector(b3_0 / 2, a0, 0), App.Vector(0, 0, 1), 0.47 * nuts0), False
    )
    sk_col.addConstraint(Sketcher.Constraint("Symmetric", cc1, 3, cc2, 3, -2))
    sk_col.addConstraint(Sketcher.Constraint("Equal", cc1, cc2))
    vibe_fc_lib.add_expr_constraint(
        sk_col, Sketcher.Constraint("DistanceX", cc1, 3, cc2, 3, b3_0), "Spreadsheet.b_3"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_col, Sketcher.Constraint("DistanceY", -1, 1, cc1, 3, a0), "Spreadsheet.a"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_col, Sketcher.Constraint("Diameter", cc1, 0.94 * nuts0), "0.94 * Spreadsheet.nut_s"
    )
    pad_col = body.newObject("PartDesign::Pad", "PadRearLocknutCollar")
    pad_col.Profile = sk_col
    pad_col.Length = 0.32 * lockh0
    pad_col.setExpression("Length", "0.32 * Spreadsheet.locknut_h")

    return body


def build_catch(doc: App.Document) -> App.DocumentObject:
    """Body 4: Separate Stamped C10 Steel U-Channel Counter-Catch Bracket."""
    body = doc.addObject("PartDesign::Body", "Catch")

    cfront0, crear0 = 30.0, 4.5
    b5_0, h2_0, a0, s0 = 14.0, 10.0, 5.0, 2.0
    d1_0, clr0 = 4.0, 0.2
    m4_0, m5_0, d2_0 = 6.5, 14.3, 4.3
    rnotch0 = 0.5 * d1_0 + clr0  # 2.2 mm

    # 1. Side silhouette with front C-notch at height a and rear top chamfer, padded Midplane = b5
    sk_side = _new_sketch(body, "SkCatchSide", "XZ_Plane")
    # Segments:
    # g0: bottom (-cfront, 0) -> (-crear, 0)
    # g1: rear vertical (-crear, 0) -> (-crear, 0.65*h2)
    # g2: rear chamfer (-crear, 0.65*h2) -> (-crear - 0.35*h2, h2)
    # g3: top (-crear - 0.35*h2, h2) -> (-cfront, h2)
    # g4: front upper lip (-cfront, h2) -> (-cfront, a + rnotch)
    # g5: C-notch arc centered at (-cfront, a) from -pi/2 to +pi/2 (start=(-cfront, a-rnotch), end=(-cfront, a+rnotch))
    # g6: front lower edge (-cfront, a - rnotch) -> (-cfront, 0)
    g0 = sk_side.addGeometry(Part.LineSegment(App.Vector(-cfront0, 0, 0), App.Vector(-crear0, 0, 0)), False)
    g1 = sk_side.addGeometry(
        Part.LineSegment(App.Vector(-crear0, 0, 0), App.Vector(-crear0, 0.65 * h2_0, 0)), False
    )
    g2 = sk_side.addGeometry(
        Part.LineSegment(
            App.Vector(-crear0, 0.65 * h2_0, 0), App.Vector(-crear0 - 0.35 * h2_0, h2_0, 0)
        ),
        False,
    )
    g3 = sk_side.addGeometry(
        Part.LineSegment(App.Vector(-crear0 - 0.35 * h2_0, h2_0, 0), App.Vector(-cfront0, h2_0, 0)), False
    )
    g4 = sk_side.addGeometry(
        Part.LineSegment(App.Vector(-cfront0, h2_0, 0), App.Vector(-cfront0, a0 + rnotch0, 0)), False
    )
    g5 = sk_side.addGeometry(
        Part.ArcOfCircle(
            Part.Circle(App.Vector(-cfront0, a0, 0), App.Vector(0, 0, 1), rnotch0),
            -math.pi / 2.0,
            math.pi / 2.0,
        ),
        False,
    )
    g6 = sk_side.addGeometry(
        Part.LineSegment(App.Vector(-cfront0, a0 - rnotch0, 0), App.Vector(-cfront0, 0, 0)), False
    )

    sk_side.addConstraint(Sketcher.Constraint("Coincident", g0, 2, g1, 1))
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g1, 2, g2, 1))
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g2, 2, g3, 1))
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g3, 2, g4, 1))
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g4, 2, g5, 2))  # arc end at +pi/2 = (-cfront, a+r)
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g5, 1, g6, 1))  # arc start at -pi/2 = (-cfront, a-r)
    sk_side.addConstraint(Sketcher.Constraint("Coincident", g6, 2, g0, 1))

    sk_side.addConstraint(Sketcher.Constraint("PointOnObject", g0, 1, -1))  # Z = 0
    sk_side.addConstraint(Sketcher.Constraint("Horizontal", g0))
    sk_side.addConstraint(Sketcher.Constraint("Vertical", g1))
    sk_side.addConstraint(Sketcher.Constraint("Horizontal", g3))
    sk_side.addConstraint(Sketcher.Constraint("Vertical", g4))
    sk_side.addConstraint(Sketcher.Constraint("Vertical", g6))
    sk_side.addConstraint(Sketcher.Constraint("PointOnObject", g5, 3, g4))  # arc center on front vertical line x=-cfront
    sk_side.addConstraint(Sketcher.Constraint("Vertical", g4, 1, g6, 2))

    vibe_fc_lib.add_expr_constraint(
        sk_side, Sketcher.Constraint("DistanceX", g0, 2, -1, 1, crear0), "Spreadsheet.catch_rear_dist"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side, Sketcher.Constraint("DistanceX", g0, 1, g0, 2, cfront0 - crear0), "Spreadsheet.b_4"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side, Sketcher.Constraint("DistanceY", g1, 1, g1, 2, 0.65 * h2_0), "0.65 * Spreadsheet.h_2"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side, Sketcher.Constraint("DistanceX", g2, 2, g1, 2, 0.35 * h2_0), "0.35 * Spreadsheet.h_2"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side,
        Sketcher.Constraint("DistanceY", g6, 2, g6, 1, a0 - rnotch0),
        "Spreadsheet.a - 0.5 * Spreadsheet.d1_mm - Spreadsheet.clr",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side,
        Sketcher.Constraint("Radius", g5, rnotch0),
        "0.5 * Spreadsheet.d1_mm + Spreadsheet.clr",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_side,
        Sketcher.Constraint("DistanceY", g4, 2, g4, 1, h2_0 - a0 - rnotch0),
        "Spreadsheet.h_2 - Spreadsheet.a - 0.5 * Spreadsheet.d1_mm - Spreadsheet.clr",
    )

    pad_catch = body.newObject("PartDesign::Pad", "PadCatchBlock")
    pad_catch.Profile = sk_side
    pad_catch.Midplane = True
    pad_catch.Length = b5_0
    pad_catch.setExpression("Length", "Spreadsheet.b_5")

    # 2. Hollow Open U-Channel Interior above Z = s: Y in [-(b5/2 - s), +(b5/2 - s)]
    sk_chan = _new_sketch(body, "SkCatchChannel", "XY_Plane")
    sk_chan.AttachmentOffset.Base.z = s0
    sk_chan.setExpression("AttachmentOffset.Base.z", "Spreadsheet.s_val")
    wc0 = b5_0 - 2 * s0
    cg = _constrain_closed_poly(
        sk_chan,
        [(-cfront0 - 5.0, -wc0 / 2), (0.0, -wc0 / 2), (0.0, wc0 / 2), (-cfront0 - 5.0, wc0 / 2)],
    )
    sk_chan.addConstraint(Sketcher.Constraint("Horizontal", cg[0]))
    sk_chan.addConstraint(Sketcher.Constraint("Vertical", cg[1]))
    sk_chan.addConstraint(Sketcher.Constraint("Horizontal", cg[2]))
    sk_chan.addConstraint(Sketcher.Constraint("PointOnObject", cg[1], 1, -2))
    sk_chan.addConstraint(Sketcher.Constraint("Symmetric", cg[0], 1, cg[2], 2, -1))
    vibe_fc_lib.add_expr_constraint(
        sk_chan,
        Sketcher.Constraint("DistanceX", cg[0], 1, -1, 1, cfront0 + 5.0),
        "Spreadsheet.catch_front_dist + 5.0",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_chan,
        Sketcher.Constraint("DistanceY", cg[0], 1, cg[2], 2, wc0),
        "Spreadsheet.b_5 - 2 * Spreadsheet.s_val",
    )

    pkt_chan = body.newObject("PartDesign::Pocket", "PocketCatchChannel")
    pkt_chan.Profile = sk_chan
    pkt_chan.Reversed = True  # Pocket in +Z upward (above Z=s), preserving bottom floor Z in [0, s]!
    pkt_chan.Length = h2_0 + 5.0
    pkt_chan.setExpression("Length", "Spreadsheet.h_2 + 5.0")

    # 3. 2x Inline Plain Cylindrical Mounting Through-Holes Ød2 on Y = 0 (offsets m4, m5)
    sk_ch = _new_sketch(body, "SkCatchHoles", "XY_Plane")
    xh1 = -cfront0 + m4_0
    xh2 = xh1 + m5_0
    ch1 = sk_ch.addGeometry(Part.Circle(App.Vector(xh1, 0, 0), App.Vector(0, 0, 1), d2_0 / 2), False)
    ch2 = sk_ch.addGeometry(Part.Circle(App.Vector(xh2, 0, 0), App.Vector(0, 0, 1), d2_0 / 2), False)
    sk_ch.addConstraint(Sketcher.Constraint("PointOnObject", ch1, 3, -1))
    sk_ch.addConstraint(Sketcher.Constraint("PointOnObject", ch2, 3, -1))
    sk_ch.addConstraint(Sketcher.Constraint("Equal", ch1, ch2))
    vibe_fc_lib.add_expr_constraint(
        sk_ch,
        Sketcher.Constraint("DistanceX", ch1, 3, -1, 1, cfront0 - m4_0),
        "Spreadsheet.catch_front_dist - Spreadsheet.m_4",
    )
    vibe_fc_lib.add_expr_constraint(
        sk_ch, Sketcher.Constraint("DistanceX", ch1, 3, ch2, 3, m5_0), "Spreadsheet.m_5"
    )
    vibe_fc_lib.add_expr_constraint(
        sk_ch, Sketcher.Constraint("Diameter", ch1, d2_0), "Spreadsheet.d_2"
    )

    pkt_ch = body.newObject("PartDesign::Pocket", "PocketCatchHoles")
    pkt_ch.Profile = sk_ch
    pkt_ch.Type = 1  # ThroughAll
    pkt_ch.Midplane = True

    return body


def _find_cyl_face(body: App.DocumentObject, target_r: float, target_x: float, target_z: float) -> str:
    best_name = "Face1"
    best_score = 1e9
    for idx, f in enumerate(body.Shape.Faces):
        if isinstance(f.Surface, Part.Cylinder):
            ax = f.Surface.Axis
            if abs(abs(ax.y) - 1.0) < 1e-2:
                dr = abs(f.Surface.Radius - target_r)
                c = f.Surface.Center
                dc = math.hypot(c.x - target_x, c.z - target_z)
                score = dr * 10.0 + dc
                if score < best_score:
                    best_score = score
                    best_name = f"Face{idx + 1}"
    return best_name


def _find_planar_face(body: App.DocumentObject, normal_vec: App.Vector, target_coord: float, axis_idx: int) -> str:
    best_name = "Face1"
    best_score = 1e9
    for idx, f in enumerate(body.Shape.Faces):
        if isinstance(f.Surface, Part.Plane):
            n = f.normalAt(0, 0)
            if abs(n.dot(normal_vec) - 1.0) < 1e-2:
                c = f.CenterOfMass
                val = (c.x, c.y, c.z)[axis_idx]
                score = abs(val - target_coord)
                if score < best_score:
                    best_score = score
                    best_name = f"Face{idx + 1}"
    return best_name


def compute_actuated_placements(
    x_piv: float, z_piv: float, x_trun: float, z_trun: float, theta_deg: float, phi_world_deg: float
) -> tuple[App.Placement, App.Placement]:
    """Compute exact world App.Placement for OperatingLever and UBoltAssembly/Trunnion.

    Opening rotation `theta_deg >= 0` rotates counter-clockwise in (X, Z), i.e., around axis (0, -1, 0),
    lifting the handle (+X -> +Z) and swinging the trunnion over the top of (x_piv, z_piv) toward -X.
    `phi_world_deg` is the world pitch of UBoltAssembly around (0, -1, 0) (0 = horizontal, <0 = nose tilted down toward Catch).
    """
    axis_open = App.Vector(0, -1, 0)
    piv_pt = App.Vector(x_piv, 0, z_piv)
    trun_pt0 = App.Vector(x_trun, 0, z_trun)

    rot_lev = App.Rotation(axis_open, theta_deg)
    base_lev = piv_pt - rot_lev.multVec(piv_pt)
    pl_lev = App.Placement(base_lev, rot_lev)

    # New world center of trunnion after lever rotates by theta_deg:
    trun_pt_now = pl_lev.multVec(trun_pt0)
    rot_ub = App.Rotation(axis_open, phi_world_deg)
    base_ub = trun_pt_now - rot_ub.multVec(trun_pt0)
    pl_ub = App.Placement(base_ub, rot_ub)
    return pl_lev, pl_ub


def build_document(type_code: str, out_path: pathlib.Path) -> App.Document:
    """Build and save native parametric FreeCAD 1.1 document for Type T4 ('model') or Type T ('model_T')."""
    include_ubolt = type_code == "T4"
    doc_name = "GN_851_2" if include_ubolt else "GN_851_2_T"
    doc = App.newDocument(doc_name)

    sh, amap = vibe_fc_lib.build_catalog_sheet(
        doc=doc,
        selectors={"Size": 160, "Type": type_code},
        columns=CATALOG_COLUMNS,
        rows=CATALOG_ROWS,
        selector_columns={"Size": "Size"},
        assumptions=ASSUMPTIONS,
        sheet_name="Spreadsheet",
    )
    _add_derived_formulas(sh, CATALOG_ROWS[0])
    doc.recompute()

    base_body = build_base_bracket(doc)
    lever_body = build_operating_lever(doc)
    ubolt_body = build_trunnion_or_ubolt(doc, include_ubolt=include_ubolt)
    catch_body = build_catch(doc)
    doc.recompute()

    # Check zero feature errors before assembly creation
    bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
    if bad:
        raise RuntimeError(f"Recompute error in {doc_name} bodies: {bad}")

    # Identify exact cylindrical & planar joint faces at Size=160
    ref_base_pin = _find_cyl_face(base_body, 1.5, 4.0, 6.12)
    ref_lev_piv = _find_cyl_face(lever_body, 1.7, 4.0, 6.12)
    ref_lev_trun = _find_cyl_face(lever_body, 3.2, 20.0, 5.0)
    ref_ub_trun = _find_cyl_face(ubolt_body, 3.0, 20.0, 5.0)
    ref_base_front = _find_planar_face(base_body, App.Vector(-1, 0, 0), 0.0, 0)
    ref_catch_bottom = _find_planar_face(catch_body, App.Vector(0, 0, -1), 0.0, 2)

    joints = [
        {
            "name": "LeverPivot",
            "type": "Revolute",
            "body1": base_body,
            "ref1": ref_base_pin,
            "body2": lever_body,
            "ref2": ref_lev_piv,
            "angle_min": 0.0,
            "angle_max": 145.0,
        },
        {
            "name": "TrunnionPivot",
            "type": "Revolute",
            "body1": lever_body,
            "ref1": ref_lev_trun,
            "body2": ubolt_body,
            "ref2": ref_ub_trun,
            "angle_min": -170.0,
            "angle_max": 30.0,
        },
        {
            "name": "CatchMountRef",
            "type": "Fixed",
            "body1": base_body,
            "ref1": ref_base_front,
            "body2": catch_body,
            "ref2": ref_catch_bottom,
        },
    ]

    asm = vibe_fc_lib.create_native_assembly(
        doc=doc,
        bodies=[base_body, lever_body, ubolt_body, catch_body],
        grounded_body=base_body,
        joints=joints,
        assembly_name="Assembly",
    )

    # Align JCS connector placements cleanly along (0, -1, 0) and bind to Spreadsheet so solver tracks all SKU rows
    rot_jcs = App.Rotation(App.Vector(1, 0, 0), 90.0)  # maps local +Z -> (0, -1, 0)
    j_lev = doc.getObject("LeverPivot")
    j_lev.Placement1 = App.Placement(App.Vector(4.0, 0.0, 6.12), rot_jcs)
    j_lev.Placement2 = App.Placement(App.Vector(4.0, 0.0, 6.12), rot_jcs)
    j_lev.setExpression("Placement1.Base.x", "Spreadsheet.x_piv")
    j_lev.setExpression("Placement1.Base.z", "Spreadsheet.z_piv")
    j_lev.setExpression("Placement2.Base.x", "Spreadsheet.x_piv")
    j_lev.setExpression("Placement2.Base.z", "Spreadsheet.z_piv")

    j_trun = doc.getObject("TrunnionPivot")
    j_trun.Placement1 = App.Placement(App.Vector(20.0, 0.0, 5.0), rot_jcs)
    j_trun.Placement2 = App.Placement(App.Vector(20.0, 0.0, 5.0), rot_jcs)
    j_trun.setExpression("Placement1.Base.x", "Spreadsheet.x_trun")
    j_trun.setExpression("Placement1.Base.z", "Spreadsheet.a")
    j_trun.setExpression("Placement2.Base.x", "Spreadsheet.x_trun")
    j_trun.setExpression("Placement2.Base.z", "Spreadsheet.a")

    j_catch = doc.getObject("CatchMountRef")
    j_catch.Placement1 = App.Placement()
    j_catch.Placement2 = App.Placement()

    doc.recompute()
    doc.saveAs(str(out_path))
    return doc


def export_variants(doc_t4: App.Document, doc_t: App.Document, variants_dir: pathlib.Path) -> None:
    """Export rest & moved limit STEP files across all 6 SKUs + variants/index.json."""
    variants_dir.mkdir(parents=True, exist_ok=True)
    index: dict[str, dict] = {}

    configs = [
        (doc_t4, "T4", "model.FCStd"),
        (doc_t, "T", "model_T.FCStd"),
    ]
    for doc, tcode, doc_filename in configs:
        sh = doc.getObject("Spreadsheet")
        sz_cell = sh.getCellFromAlias("Size")
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        lever_body = doc.getObject("OperatingLever")
        ubolt_body = doc.getObject("UBoltAssembly" if tcode == "T4" else "Trunnion")

        for row in CATALOG_ROWS:
            sz = int(row["Size"])
            sh.set(sz_cell, str(sz))
            lever_body.Placement = App.Placement()
            ubolt_body.Placement = App.Placement()
            doc.recompute()

            sku_stem = f"GN_851.2-{sz}-{tcode}"
            designation = f"GN 851.2-{sz}-{tcode}"

            # 1. Rest clamped pose STEP
            rest_file = f"{sku_stem}.step"
            comp_rest = Part.makeCompound([b.Shape.copy() for b in bodies])
            comp_rest.exportStep(str(variants_dir / rest_file))
            index[rest_file] = {
                "designation": designation,
                "document": doc_filename,
                "state": "clamped_rest",
                "selectors": {"Size": sz, "Type": tcode},
            }

            # 2. Moved open limit STEP (theta = 145 deg open, U-bolt tilted +18 deg around (0,-1,0) toward Catch as drawn)
            xp = float(sh.get("x_piv"))
            zp = float(sh.get("z_piv"))
            xt = float(sh.get("x_trun"))
            zt = float(sh.get("a"))
            pl_lev, pl_ub = compute_actuated_placements(
                xp, zp, xt, zt, theta_deg=145.0, phi_world_deg=18.0 if tcode == "T4" else 0.0
            )
            lever_body.Placement = pl_lev
            ubolt_body.Placement = pl_ub

            moved_file = f"{sku_stem}__moved.step"
            comp_moved = Part.makeCompound([b.Shape.copy() for b in bodies])
            comp_moved.exportStep(str(variants_dir / moved_file))
            index[moved_file] = {
                "designation": designation,
                "document": doc_filename,
                "state": "open_limit",
                "selectors": {"Size": sz, "Type": tcode},
                "motion": {"lever_angle_deg": 145.0, "ubolt_world_pitch_deg": 18.0 if tcode == "T4" else 0.0},
            }

            # Restore rest pose
            lever_body.Placement = App.Placement()
            ubolt_body.Placement = App.Placement()
            doc.recompute()

        # Restore default Size = 160 and re-save clean rest pose
        sh.set(sz_cell, "160")
        lever_body.Placement = App.Placement()
        ubolt_body.Placement = App.Placement()
        doc.recompute()
        doc.save()

    with open(variants_dir / "index.json", "w", encoding="utf-8") as fp:
        json.dump(index, fp, indent=2)


def main() -> None:
    model_t4_path = ROOT / "model.FCStd"
    model_t_path = ROOT / "model_T.FCStd"
    variants_dir = ROOT / "variants"

    print("Building model.FCStd (Type T4: With Square U-bolt latch, with catch)...")
    doc_t4 = build_document("T4", model_t4_path)
    print("Building model_T.FCStd (Type T: Without U-bolt latch, with catch)...")
    doc_t = build_document("T", model_t_path)

    print("Exporting variants/*.step and variants/index.json...")
    export_variants(doc_t4, doc_t, variants_dir)
    for bak in ROOT.glob("*.FCBak"):
        bak.unlink(missing_ok=True)
    print("Build completed cleanly!")


if __name__ == "__main__":
    main()

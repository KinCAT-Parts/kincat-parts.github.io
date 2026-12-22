#!/usr/bin/env python3
"""build.py — Parametric Native FreeCAD 1.1 Builder for JW Winco / Ganter GN 617 Indexing Plungers.

Generates:
  - model.FCStd        (Flagship Type A: PA ribbed mushroom knob, without lock nut; 2 rigid links)
  - model_AK.FCStd     (Type AK: PA ribbed mushroom knob + ISO 8675 lock nut; 3 rigid links)
  - model_AN.FCStd     (Type AN: AISI 303 smooth stainless knob, without lock nut; 2 rigid links)
  - model_AKN.FCStd    (Type AKN: AISI 303 smooth stainless knob + ISO 8675 lock nut; 3 rigid links)
  - model_G.FCStd      (Type G: Exposed metric threaded stem d4, without lock nut; 2 rigid links)
  - model_GK.FCStd     (Type GK: Exposed metric threaded stem d4 + ISO 8675 lock nut; 3 rigid links)
  - variants/*.step    (Rest and full-stroke retracted STEP assemblies across small/mid/large SKUs & Types)
  - variants/index.json
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Any

import FreeCAD as App
import Part
import ProfileLib.RegularPolygon as RegPoly
import Sketcher

import vibe_fc_lib

ROOT = pathlib.Path(__file__).resolve().parent
VARIANTS_DIR = ROOT / "variants"

# Authoritative Metric catalog table from GN 617 datasheet (pdf_pages/page-2.png)
COLUMNS = [
    "Size",
    "d1",
    "d2_str",
    "d2",
    "d2_pitch",
    "d3",
    "d4_str",
    "d4",
    "e",
    "l1",
    "l2",
    "l3",
    "l4",
    "l5",
    "l6",
    "l7",
    "af",
    "af_nut",
    "F_init_steel",
    "F_end_steel",
    "F_init_ni",
    "F_end_ni",
]

METRIC_ROWS: list[dict[str, Any]] = [
    {
        "Size": 5,
        "d1": 5.0,
        "d2_str": "M10x1",
        "d2": 10.0,
        "d2_pitch": 1.0,
        "d3": 21.0,
        "d4_str": "M5",
        "d4": 5.0,
        "e": 13.8,
        "l1": 45.0,
        "l2": 5.0,
        "l3": 17.0,
        "l4": 5.0,
        "l5": 15.0,
        "l6": 6.0,
        "l7": 4.5,
        "af": 12.0,
        "af_nut": 16.0,
        "F_init_steel": 7.0,
        "F_end_steel": 17.0,
        "F_init_ni": 6.0,
        "F_end_ni": 15.0,
    },
    {
        "Size": 6,
        "d1": 6.0,
        "d2_str": "M12x1.5",
        "d2": 12.0,
        "d2_pitch": 1.5,
        "d3": 25.0,
        "d4_str": "M6",
        "d4": 6.0,
        "e": 16.2,
        "l1": 54.5,
        "l2": 6.0,
        "l3": 20.0,
        "l4": 6.0,
        "l5": 17.0,
        "l6": 10.0,
        "l7": 8.0,
        "af": 14.0,
        "af_nut": 18.0,
        "F_init_steel": 9.0,
        "F_end_steel": 24.0,
        "F_init_ni": 8.0,
        "F_end_ni": 21.0,
    },
    {
        "Size": 8,
        "d1": 8.0,
        "d2_str": "M16x1.5",
        "d2": 16.0,
        "d2_pitch": 1.5,
        "d3": 31.0,
        "d4_str": "M8",
        "d4": 8.0,
        "e": 21.9,
        "l1": 69.0,
        "l2": 8.0,
        "l3": 26.0,
        "l4": 8.0,
        "l5": 23.0,
        "l6": 12.0,
        "l7": 10.0,
        "af": 19.0,
        "af_nut": 24.0,
        "F_init_steel": 11.0,
        "F_end_steel": 30.0,
        "F_init_ni": 9.0,
        "F_end_ni": 26.0,
    },
    {
        "Size": 10,
        "d1": 10.0,
        "d2_str": "M20x1.5",
        "d2": 20.0,
        "d2_pitch": 1.5,
        "d3": 31.0,
        "d4_str": "M8",
        "d4": 8.0,
        "e": 25.4,
        "l1": 80.0,
        "l2": 10.0,
        "l3": 33.0,
        "l4": 10.0,
        "l5": 30.0,
        "l6": 12.0,
        "l7": 12.0,
        "af": 22.0,
        "af_nut": 30.0,
        "F_init_steel": 19.0,
        "F_end_steel": 45.0,
        "F_init_ni": 17.0,
        "F_end_ni": 40.0,
    },
]

ASSUMPTIONS: dict[str, tuple[float, str]] = {
    "bore_clr": (0.05, "Radial sliding clearance (mm) between plunger shaft and guide bores"),
    "chamber_ratio": (0.72, "Internal spring chamber diameter as fraction of d2 nominal diameter"),
    "guide_land_ratio": (0.38, "Lower d1 pin guide land length as fraction of l3 sleeve length"),
    "knob_gap": (0.10, "Rest-state axial gap (mm) between knob skirt bottom and hex collar top"),
    "nut_pos_ratio": (0.40, "Default axial position of lock nut bottom face as fraction of l5"),
}


def _origin_plane(body: Any, role: str) -> Any:
    for feat in body.Origin.OriginFeatures:
        if feat.Role == role:
            return feat
    raise RuntimeError(f"Origin feature {role} not found on {body.Name}")


def _constrain_coord_x(sk: Any, geo_idx: int, pt_idx: int, u_val: float, expr: str | None) -> None:
    if abs(u_val) < 1e-9 and expr is None:
        sk.addConstraint(Sketcher.Constraint("PointOnObject", geo_idx, pt_idx, -2))
    elif u_val >= 0:
        vibe_fc_lib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceX", -1, 1, geo_idx, pt_idx, abs(u_val)), expr
        )
    else:
        vibe_fc_lib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceX", geo_idx, pt_idx, -1, 1, abs(u_val)), expr
        )


def _constrain_coord_y(sk: Any, geo_idx: int, pt_idx: int, v_val: float, expr: str | None) -> None:
    if abs(v_val) < 1e-9 and expr is None:
        sk.addConstraint(Sketcher.Constraint("PointOnObject", geo_idx, pt_idx, -1))
    elif v_val >= 0:
        vibe_fc_lib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceY", -1, 1, geo_idx, pt_idx, abs(v_val)), expr
        )
    else:
        vibe_fc_lib.add_expr_constraint(
            sk, Sketcher.Constraint("DistanceY", geo_idx, pt_idx, -1, 1, abs(v_val)), expr
        )


def _add_closed_polygon(
    sk: Any,
    pts: list[tuple[float, float, str | None, str | None]],
) -> list[int]:
    """Add a closed polygon to `sk` where each entry is (u_seed, v_seed, u_expr, v_expr).

    Automatically applies Horizontal/Vertical when adjacent vertices share identical expressions,
    and anchors remaining vertex coordinates directly to the sketch origin with strictly positive
    DistanceX / DistanceY constraints so segments never invert across large SKU jumps.
    """
    n = len(pts)
    geos: list[int] = []
    for i in range(n):
        u1, v1, _, _ = pts[i]
        u2, v2, _, _ = pts[(i + 1) % n]
        g = sk.addGeometry(Part.LineSegment(App.Vector(u1, v1, 0), App.Vector(u2, v2, 0)), False)
        geos.append(g)

    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", geos[i], 2, geos[(i + 1) % n], 1))

    for i in range(n):
        u_cur, v_cur, ux_cur, vx_cur = pts[i]
        u_prev, v_prev, ux_prev, vx_prev = pts[(i - 1) % n]
        prev_seg = geos[(i - 1) % n]
        cur_seg = geos[i]

        same_u = (ux_cur == ux_prev) and (abs(u_cur - u_prev) < 1e-7)
        same_v = (vx_cur == vx_prev) and (abs(v_cur - v_prev) < 1e-7)

        if same_u and i > 0:
            sk.addConstraint(Sketcher.Constraint("Vertical", prev_seg))
        else:
            _constrain_coord_x(sk, cur_seg, 1, u_cur, ux_cur)

        if same_v and i > 0:
            sk.addConstraint(Sketcher.Constraint("Horizontal", prev_seg))
        else:
            _constrain_coord_y(sk, cur_seg, 1, v_cur, vx_cur)

    return geos


def _add_hex_sketch(
    body: Any,
    name: str,
    z_seed: float,
    z_expr: str,
    af_seed: float,
    af_expr: str,
) -> Any:
    """Create a 100% inversion-proof regular hexagon sketch on XY_Plane with flats parallel to X.

    Uses explicit signed DistanceX / DistanceY coordinates from the sketch origin rather than
    unsigned Equal+circle constraints so large downward SKU jumps (e.g. Size 10 -> Size 5) can
    never fold or invert hexagon vertices.
    """
    xy = _origin_plane(body, "XY_Plane")
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.AttachmentSupport = [(xy, "")]
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(App.Vector(0, 0, z_seed), App.Rotation())
    sk.setExpression(".AttachmentOffset.Base.z", z_expr)

    k_corner = 1.0 / math.sqrt(3.0)       # 0.5773502691896258
    k_half = 0.5 / math.sqrt(3.0)         # 0.2886751345948129
    e_rc = f"0.5773502692 * {af_expr}"
    e_rh = f"0.2886751346 * {af_expr}"
    e_yf = f"0.5 * {af_expr}"

    _add_closed_polygon(
        sk,
        [
            (k_corner * af_seed, 0.0, e_rc, None),
            (k_half * af_seed, 0.5 * af_seed, e_rh, e_yf),
            (-k_half * af_seed, 0.5 * af_seed, e_rh, e_yf),
            (-k_corner * af_seed, 0.0, e_rc, None),
            (-k_half * af_seed, -0.5 * af_seed, e_rh, e_yf),
            (k_half * af_seed, -0.5 * af_seed, e_rh, e_yf),
        ],
    )
    return sk


def build_guide_body(doc: App.Document, row0: dict[str, Any]) -> Any:
    """Build stationary GuideBody: threaded sleeve d2 + undercut + integral hex collar + stepped bore."""
    body = doc.addObject("PartDesign::Body", "GuideBody")
    xz = _origin_plane(body, "XZ_Plane")

    d1 = row0["d1"]
    d2 = row0["d2"]
    pitch = row0["d2_pitch"]
    d4 = row0["d4"]
    l3 = row0["l3"]
    l4 = row0["l4"]
    l5 = row0["l5"]
    af = row0["af"]

    # 1. Turned sleeve + inner core through hex collar (Revolved 360 deg)
    sk_sleeve = body.newObject("Sketcher::SketchObject", "Sk_Sleeve")
    sk_sleeve.AttachmentSupport = [(xz, "")]
    sk_sleeve.MapMode = "FlatFace"

    c_nose = 0.5 * pitch
    r_core = 0.20 * d1
    r_rel = 0.5 * d2 - 0.5 * pitch
    _add_closed_polygon(
        sk_sleeve,
        [
            (r_core, 0.0, "0.20 * Spreadsheet.d_1", None),
            (0.5 * d2 - c_nose, 0.0, "0.5 * Spreadsheet.d_2 - 0.5 * Spreadsheet.d2_pitch", None),
            (0.5 * d2, c_nose, "0.5 * Spreadsheet.d_2", "0.5 * Spreadsheet.d2_pitch"),
            (0.5 * d2, l5, "0.5 * Spreadsheet.d_2", "Spreadsheet.l_5"),
            (r_rel, l5, "0.5 * Spreadsheet.d_2 - 0.5 * Spreadsheet.d2_pitch", "Spreadsheet.l_5"),
            (r_rel, l3 + l4, "0.5 * Spreadsheet.d_2 - 0.5 * Spreadsheet.d2_pitch", "Spreadsheet.l_3 + Spreadsheet.l_4"),
            (r_core, l3 + l4, "0.20 * Spreadsheet.d_1", "Spreadsheet.l_3 + Spreadsheet.l_4"),
        ],
    )
    rev_sleeve = body.newObject("PartDesign::Revolution", "SleeveRevolution")
    rev_sleeve.Profile = sk_sleeve
    rev_sleeve.ReferenceAxis = (sk_sleeve, ["V_Axis"])
    rev_sleeve.Angle = 360.0

    # 2. Integral Hexagonal Wrench Collar (Padded from z = l3 by length l4)
    sk_hex = _add_hex_sketch(body, "Sk_HexCollar", l3, "Spreadsheet.l_3", af, "Spreadsheet.af")
    pad_hex = body.newObject("PartDesign::Pad", "HexCollarPad")
    pad_hex.Profile = sk_hex
    pad_hex.Length = l4
    pad_hex.setExpression("Length", "Spreadsheet.l_4")

    # 3. Top and bottom 30-deg conical washer-corner chamfers on the hex collar
    sk_chamf = body.newObject("Sketcher::SketchObject", "Sk_HexChamfers")
    sk_chamf.AttachmentSupport = [(xz, "")]
    sk_chamf.MapMode = "FlatFace"
    # Bottom corner chamfer triangle: r from 0.48*af to 0.70*af, z from l3-0.2 up to chamfer cone
    # Extending 0.2 mm past z=l3 and z=l3+l4 avoids coplanar boolean tangency
    r_c0 = 0.48 * af
    r_c1 = 0.70 * af
    dz_c = (0.70 - 0.48) * math.tan(math.radians(30.0))  # 0.127017 * af
    _add_closed_polygon(
        sk_chamf,
        [
            (r_c0, l3, "0.48 * Spreadsheet.af", "Spreadsheet.l_3"),
            (r_c0, l3 - 0.2, "0.48 * Spreadsheet.af", "Spreadsheet.l_3 - 0.2"),
            (r_c1, l3 - 0.2, "0.70 * Spreadsheet.af", "Spreadsheet.l_3 - 0.2"),
            (r_c1, l3 + dz_c * af, "0.70 * Spreadsheet.af", "Spreadsheet.l_3 + 0.127 * Spreadsheet.af"),
        ],
    )
    _add_closed_polygon(
        sk_chamf,
        [
            (r_c0, l3 + l4, "0.48 * Spreadsheet.af", "Spreadsheet.l_3 + Spreadsheet.l_4"),
            (r_c1, l3 + l4 - dz_c * af, "0.70 * Spreadsheet.af", "Spreadsheet.l_3 + Spreadsheet.l_4 - 0.127 * Spreadsheet.af"),
            (r_c1, l3 + l4 + 0.2, "0.70 * Spreadsheet.af", "Spreadsheet.l_3 + Spreadsheet.l_4 + 0.2"),
            (r_c0, l3 + l4 + 0.2, "0.48 * Spreadsheet.af", "Spreadsheet.l_3 + Spreadsheet.l_4 + 0.2"),
        ],
    )
    grv_chamf = body.newObject("PartDesign::Groove", "HexWasherChamfers")
    grv_chamf.Profile = sk_chamf
    grv_chamf.ReferenceAxis = (sk_chamf, ["V_Axis"])
    grv_chamf.Angle = 360.0

    # 4. Coaxial Stepped Internal Bore: d1 nose guide bore -> wider spring chamber -> upper stem bore
    sk_bore = body.newObject("Sketcher::SketchObject", "Sk_SteppedBore")
    sk_bore.AttachmentSupport = [(xz, "")]
    sk_bore.MapMode = "FlatFace"
    clr = ASSUMPTIONS["bore_clr"][0]
    r_pin_bore = 0.5 * d1 + clr
    r_chamber = 0.5 * ASSUMPTIONS["chamber_ratio"][0] * d2
    r_stem_bore = 0.5 * d4 + clr
    z_step = ASSUMPTIONS["guide_land_ratio"][0] * l3

    _add_closed_polygon(
        sk_bore,
        [
            (0.0, -0.5, None, "-0.5" if False else None),  # handled carefully below
        ][:0]
        + [
            (0.0, -0.5, None, "0.5"),  # placeholder replaced cleanly below
        ][:0],
    )
    # Build bore polygon directly with positive DistanceY for z=-0.5 via _constrain_coord_y
    _add_closed_polygon(
        sk_bore,
        [
            (0.0, -0.5, None, "0.5"),
            (r_pin_bore, -0.5, "0.5 * Spreadsheet.d_1 + Spreadsheet.bore_clr", "0.5"),
            (r_pin_bore, z_step, "0.5 * Spreadsheet.d_1 + Spreadsheet.bore_clr", "Spreadsheet.guide_land_ratio * Spreadsheet.l_3"),
            (r_chamber, z_step, "0.5 * Spreadsheet.chamber_ratio * Spreadsheet.d_2", "Spreadsheet.guide_land_ratio * Spreadsheet.l_3"),
            (r_chamber, l3, "0.5 * Spreadsheet.chamber_ratio * Spreadsheet.d_2", "Spreadsheet.l_3"),
            (r_stem_bore, l3, "0.5 * Spreadsheet.d_4 + Spreadsheet.bore_clr", "Spreadsheet.l_3"),
            (r_stem_bore, l3 + l4 + 0.5, "0.5 * Spreadsheet.d_4 + Spreadsheet.bore_clr", "Spreadsheet.l_3 + Spreadsheet.l_4 + 0.5"),
            (0.0, l3 + l4 + 0.5, None, "Spreadsheet.l_3 + Spreadsheet.l_4 + 0.5"),
        ],
    )
    grv_bore = body.newObject("PartDesign::Groove", "SteppedInternalBore")
    grv_bore.Profile = sk_bore
    grv_bore.ReferenceAxis = (sk_bore, ["V_Axis"])
    grv_bore.Angle = 360.0

    return body


def build_plunger_assembly(doc: App.Document, row0: dict[str, Any], variant_type: str) -> Any:
    """Build single rigid moving PlungerAssembly (pin + internal shoulder + stem [+ knob on A/AK/AN/AKN])."""
    body = doc.addObject("PartDesign::Body", "PlungerAssembly")
    xz = _origin_plane(body, "XZ_Plane")

    d1 = row0["d1"]
    d2 = row0["d2"]
    d3 = row0["d3"]
    d4 = row0["d4"]
    l1 = row0["l1"]
    l2 = row0["l2"]
    l3 = row0["l3"]
    l4 = row0["l4"]
    l6 = row0["l6"]
    kgap = ASSUMPTIONS["knob_gap"][0]

    z_flange_bot = ASSUMPTIONS["guide_land_ratio"][0] * l3 + 0.10
    z_flange_top = z_flange_bot + 0.25 * d1
    r_flange = 0.5 * ASSUMPTIONS["chamber_ratio"][0] * d2 - 0.15

    e_z_flange_bot = "Spreadsheet.guide_land_ratio * Spreadsheet.l_3 + 0.10"
    e_z_flange_top = f"{e_z_flange_bot} + 0.25 * Spreadsheet.d_1"
    e_r_flange = "0.5 * Spreadsheet.chamber_ratio * Spreadsheet.d_2 - 0.15"

    sk = body.newObject("Sketcher::SketchObject", "Sk_Plunger")
    sk.AttachmentSupport = [(xz, "")]
    sk.MapMode = "FlatFace"

    # Common lower pin + internal spring-retaining flange points (note negative z uses positive expr with v_seed < 0!)
    pts: list[tuple[float, float, str | None, str | None]] = [
        (0.0, -l2, None, "Spreadsheet.l_2"),
        (0.24 * d1, -l2, "0.24 * Spreadsheet.d_1", "Spreadsheet.l_2"),
        (0.42 * d1, -(l2 - 0.07 * d1), "0.42 * Spreadsheet.d_1", "Spreadsheet.l_2 - 0.07 * Spreadsheet.d_1"),
        (0.50 * d1, -(l2 - 0.22 * d1), "0.50 * Spreadsheet.d_1", "Spreadsheet.l_2 - 0.22 * Spreadsheet.d_1"),
        (0.50 * d1, z_flange_bot, "0.50 * Spreadsheet.d_1", e_z_flange_bot),
        (r_flange, z_flange_bot, e_r_flange, e_z_flange_bot),
        (r_flange, z_flange_top, e_r_flange, e_z_flange_top),
        (0.50 * d4, z_flange_top, "0.50 * Spreadsheet.d_4", e_z_flange_top),
    ]

    has_knob = variant_type in ("A", "AK", "AN", "AKN")
    if not has_knob:
        # Types G and GK: exposed metric threaded stem d4 protruding l6 above hex collar
        z_stem_top = l3 + l4 + l6
        e_z_top = "Spreadsheet.l_3 + Spreadsheet.l_4 + Spreadsheet.l_6"
        c_stem = 0.4
        pts.extend(
            [
                (0.50 * d4, z_stem_top - c_stem, "0.50 * Spreadsheet.d_4", f"{e_z_top} - 0.4"),
                (0.50 * d4 - c_stem, z_stem_top, "0.50 * Spreadsheet.d_4 - 0.4", e_z_top),
                (0.0, z_stem_top, None, e_z_top),
            ]
        )
    else:
        # Types A, AK, AN, AKN: integral non-removable mushroom knob of head diameter d3, overall length l1
        z_skirt_bot = l3 + l4 + kgap
        z_knob_top = l1 - l2
        h_knob = z_knob_top - z_skirt_bot

        e_zb = "Spreadsheet.l_3 + Spreadsheet.l_4 + Spreadsheet.knob_gap"
        e_zt = "Spreadsheet.l_1 - Spreadsheet.l_2"
        e_hk = f"({e_zt} - ({e_zb}))"

        pts.extend(
            [
                (0.50 * d4, z_skirt_bot, "0.50 * Spreadsheet.d_4", e_zb),
                (0.28 * d3, z_skirt_bot, "0.28 * Spreadsheet.d_3", e_zb),
                (0.31 * d3, z_skirt_bot + 0.56 * h_knob, "0.31 * Spreadsheet.d_3", f"{e_zb} + 0.56 * {e_hk}"),
                (0.45 * d3, z_skirt_bot + 0.64 * h_knob, "0.45 * Spreadsheet.d_3", f"{e_zb} + 0.64 * {e_hk}"),
                (0.50 * d3, z_skirt_bot + 0.70 * h_knob, "0.50 * Spreadsheet.d_3", f"{e_zb} + 0.70 * {e_hk}"),
                (0.50 * d3, z_knob_top - 0.04 * d3, "0.50 * Spreadsheet.d_3", f"{e_zt} - 0.04 * Spreadsheet.d_3"),
                (0.46 * d3, z_knob_top, "0.46 * Spreadsheet.d_3", e_zt),
                (0.0, z_knob_top, None, e_zt),
            ]
        )

    _add_closed_polygon(sk, pts)
    rev = body.newObject("PartDesign::Revolution", "PlungerRevolution")
    rev.Profile = sk
    rev.ReferenceAxis = (sk, ["V_Axis"])
    rev.Angle = 360.0

    # Vertical grip flutes on PA plastic knob variants (Types A and AK only; AN and AKN are smooth AISI 303)
    if variant_type in ("A", "AK"):
        xy = _origin_plane(body, "XY_Plane")
        z_knob_top = l1 - l2
        h_knob = z_knob_top - (l3 + l4 + kgap)
        e_zb = "Spreadsheet.l_3 + Spreadsheet.l_4 + Spreadsheet.knob_gap"
        e_zt = "Spreadsheet.l_1 - Spreadsheet.l_2"
        e_hk = f"({e_zt} - ({e_zb}))"

        sk_flute = body.newObject("Sketcher::SketchObject", "Sk_KnobFlute")
        sk_flute.AttachmentSupport = [(xy, "")]
        sk_flute.MapMode = "FlatFace"
        # Offset by 7.5 deg so 24 flutes sit at 7.5 + 15*k deg, preserving exact d3 lands on +-X and +-Y
        sk_flute.AttachmentOffset = App.Placement(
            App.Vector(0, 0, z_knob_top + 0.5),
            App.Rotation(App.Vector(0, 0, 1), 7.5),
        )
        sk_flute.setExpression(".AttachmentOffset.Base.z", f"{e_zt} + 0.5")

        r_center = 0.512 * d3
        r_groove = 0.028 * d3
        c_geo = sk_flute.addGeometry(
            Part.Circle(App.Vector(r_center, 0, 0), App.Vector(0, 0, 1), r_groove), False
        )
        sk_flute.addConstraint(Sketcher.Constraint("PointOnObject", c_geo, 3, -1))
        vibe_fc_lib.add_expr_constraint(
            sk_flute,
            Sketcher.Constraint("DistanceX", -1, 1, c_geo, 3, r_center),
            "0.512 * Spreadsheet.d_3",
        )
        vibe_fc_lib.add_expr_constraint(
            sk_flute,
            Sketcher.Constraint("Radius", c_geo, r_groove),
            "0.028 * Spreadsheet.d_3",
        )

        pkt = body.newObject("PartDesign::Pocket", "KnobGripFlutePocket")
        pkt.Profile = sk_flute
        pkt.Length = 0.20 * h_knob + 0.5
        pkt.setExpression("Length", f"0.20 * {e_hk} + 0.5")

        z_axis = _origin_plane(body, "Z_Axis")
        pol = body.newObject("PartDesign::PolarPattern", "KnobGripFlutes")
        pol.Originals = [pkt]
        pol.Axis = (z_axis, [""])
        pol.Angle = 360.0
        pol.Occurrences = 24

    return body


def build_lock_nut(doc: App.Document, row0: dict[str, Any]) -> Any:
    """Build ISO 8675 thin hex LockNut (thickness 0.5*d2) seated on thread d2 for Types AK, AKN, GK."""
    body = doc.addObject("PartDesign::Body", "LockNut")
    xz = _origin_plane(body, "XZ_Plane")

    d2 = row0["d2"]
    l5 = row0["l5"]
    af_nut = row0["af_nut"]
    z_nut = ASSUMPTIONS["nut_pos_ratio"][0] * l5
    h_nut = 0.5 * d2

    e_znut = "Spreadsheet.nut_pos_ratio * Spreadsheet.l_5"
    e_hnut = "0.5 * Spreadsheet.d_2"

    sk_hex = _add_hex_sketch(body, "Sk_LockNutHex", z_nut, e_znut, af_nut, "Spreadsheet.af_nut")
    pad = body.newObject("PartDesign::Pad", "LockNutHexPad")
    pad.Profile = sk_hex
    pad.Length = h_nut
    pad.setExpression("Length", e_hnut)

    # Groove nominal thread bore (d2 + 0.02 mm cosmetic fit) + top/bottom 30-deg washer-corner chamfers
    sk_cut = body.newObject("Sketcher::SketchObject", "Sk_LockNutBoreAndChamfers")
    sk_cut.AttachmentSupport = [(xz, "")]
    sk_cut.MapMode = "FlatFace"

    r_bore = 0.5 * d2 + 0.01
    _add_closed_polygon(
        sk_cut,
        [
            (0.0, z_nut - 0.3, None, f"{e_znut} - 0.3"),
            (r_bore, z_nut - 0.3, "0.5 * Spreadsheet.d_2 + 0.01", f"{e_znut} - 0.3"),
            (r_bore, z_nut + h_nut + 0.3, "0.5 * Spreadsheet.d_2 + 0.01", f"{e_znut} + {e_hnut} + 0.3"),
            (0.0, z_nut + h_nut + 0.3, None, f"{e_znut} + {e_hnut} + 0.3"),
        ],
    )
    r_c0 = 0.48 * af_nut
    r_c1 = 0.70 * af_nut
    dz_c = 0.127 * af_nut
    _add_closed_polygon(
        sk_cut,
        [
            (r_c0, z_nut, "0.48 * Spreadsheet.af_nut", e_znut),
            (r_c0, z_nut - 0.2, "0.48 * Spreadsheet.af_nut", f"{e_znut} - 0.2"),
            (r_c1, z_nut - 0.2, "0.70 * Spreadsheet.af_nut", f"{e_znut} - 0.2"),
            (r_c1, z_nut + dz_c, "0.70 * Spreadsheet.af_nut", f"{e_znut} + 0.127 * Spreadsheet.af_nut"),
        ],
    )
    _add_closed_polygon(
        sk_cut,
        [
            (r_c0, z_nut + h_nut, "0.48 * Spreadsheet.af_nut", f"{e_znut} + {e_hnut}"),
            (r_c1, z_nut + h_nut - dz_c, "0.70 * Spreadsheet.af_nut", f"{e_znut} + {e_hnut} - 0.127 * Spreadsheet.af_nut"),
            (r_c1, z_nut + h_nut + 0.2, "0.70 * Spreadsheet.af_nut", f"{e_znut} + {e_hnut} + 0.2"),
            (r_c0, z_nut + h_nut + 0.2, "0.48 * Spreadsheet.af_nut", f"{e_znut} + {e_hnut} + 0.2"),
        ],
    )
    grv = body.newObject("PartDesign::Groove", "LockNutBoreAndChamfers")
    grv.Profile = sk_cut
    grv.ReferenceAxis = (sk_cut, ["V_Axis"])
    grv.Angle = 360.0

    return body


def _find_coaxial_cyl_face(body: Any) -> str:
    """Return FaceN name of the largest coaxial Z-axis cylindrical face on `body`."""
    best_name = "Face1"
    best_area = -1.0
    for idx, face in enumerate(body.Shape.Faces, 1):
        surf = face.Surface
        if isinstance(surf, Part.Cylinder):
            ax = surf.Axis
            if abs(ax.x) < 1e-4 and abs(ax.y) < 1e-4 and abs(abs(ax.z) - 1.0) < 1e-4:
                if face.Area > best_area:
                    best_area = face.Area
                    best_name = f"Face{idx}"
    return best_name


def build_type_document(variant_type: str, out_filename: str, default_size: int = 5) -> App.Document:
    """Build and save one topological GN 617 FreeCAD 1.1 assembly document."""
    doc_name = f"GN617_{variant_type}"
    if doc_name in App.listDocuments():
        App.closeDocument(doc_name)
    doc = App.newDocument(doc_name)

    row0 = next(r for r in METRIC_ROWS if r["Size"] == default_size)
    sheet, _ = vibe_fc_lib.build_catalog_sheet(
        doc=doc,
        selectors={"Size": default_size},
        columns=COLUMNS,
        rows=METRIC_ROWS,
        assumptions=ASSUMPTIONS,
        sheet_name="Spreadsheet",
    )

    guide = build_guide_body(doc, row0)
    plunger = build_plunger_assembly(doc, row0, variant_type)
    bodies = [guide, plunger]

    has_nut = variant_type in ("AK", "AKN", "GK")
    nut = None
    if has_nut:
        nut = build_lock_nut(doc, row0)
        bodies.append(nut)

    doc.recompute()

    guide_ref = _find_coaxial_cyl_face(guide)
    plunger_ref = _find_coaxial_cyl_face(plunger)

    # Anchor Joint connector frames at global origin (0,0,0) with +Z axis so rest pose (s=0) and
    # stroke limit (s=+l2) remain invariant across all Spreadsheet Size switches!
    ident = App.Placement(App.Vector(0, 0, 0), App.Rotation())
    joints: list[dict[str, Any]] = [
        {
            "name": "PlungerAxialSlider",
            "type": "Slider",
            "body1": guide,
            "ref1": guide_ref,
            "body2": plunger,
            "ref2": plunger_ref,
            "placement1": ident,
            "placement2": ident,
            "length_min": 0.0,
            "length_max": float(row0["l2"]),
            "length_max_expr": "Spreadsheet.l_2",
        }
    ]
    if has_nut and nut is not None:
        nut_ref = _find_coaxial_cyl_face(nut)
        joints.append(
            {
                "name": "LockNutFixed",
                "type": "Fixed",
                "body1": guide,
                "ref1": guide_ref,
                "body2": nut,
                "ref2": nut_ref,
                "placement1": ident,
                "placement2": ident,
            }
        )

    asm = vibe_fc_lib.create_native_assembly(
        doc=doc,
        bodies=bodies,
        grounded_body=guide,
        joints=joints,
        assembly_name="Assembly",
    )
    doc.recompute()
    if hasattr(asm, "solve"):
        asm.solve()

    bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
    if bad:
        raise RuntimeError(f"Recompute errors in {out_filename}: {bad}")

    out_path = ROOT / out_filename
    doc.saveAs(str(out_path))
    return doc


def _export_assembly_step(doc: App.Document, step_path: pathlib.Path) -> None:
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    comp = Part.makeCompound([b.Shape for b in bodies])
    comp.exportStep(str(step_path))


def export_variants(docs: dict[str, tuple[App.Document, str]]) -> dict[str, Any]:
    """Export rest & moved STEP files across small, middle, and large metric SKUs and Types."""
    VARIANTS_DIR.mkdir(parents=True, exist_ok=True)
    index: dict[str, Any] = {}

    # Export matrix: covers all 4 metric sizes on flagship model.FCStd (Type A) + moved states + all other Types
    export_specs = [
        # Flagship Type A (model.FCStd): all 4 metric SKUs + moved on smallest, middle, largest
        ("A", 5, "Steel", True),
        ("A", 6, "Steel", False),
        ("A", 8, "Steel", True),
        ("A", 10, "Steel", True),
        # Type AK (with lock nut)
        ("AK", 6, "Steel", True),
        ("AK", 10, "NI", False),
        # Type AN & AKN (smooth stainless steel knob, NI only)
        ("AN", 8, "NI", False),
        ("AKN", 8, "NI", True),
        # Type G & GK (exposed metric threaded stem d4)
        ("G", 5, "Steel", False),
        ("G", 8, "Steel", True),
        ("G", 10, "Steel", False),
        ("GK", 10, "Steel", True),
    ]

    for vtype, size_val, mat, include_moved in export_specs:
        doc, doc_file = docs[vtype]
        row = next(r for r in METRIC_ROWS if r["Size"] == size_val)
        sheet = doc.getObject("Spreadsheet")
        size_cell = sheet.getCellFromAlias("Size")
        sheet.set(size_cell, str(float(size_val)))

        plunger = doc.getObject("PlungerAssembly")
        plunger.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()

        mat_suffix = "-NI" if mat == "NI" else ""
        designation = f"GN 617-{size_val}-{row['d2_str']}-{vtype}{mat_suffix}"
        stem_safe = f"GN_617-{size_val}-{row['d2_str']}-{vtype}{mat_suffix}"

        rest_fname = f"{stem_safe}.step"
        _export_assembly_step(doc, VARIANTS_DIR / rest_fname)
        index[rest_fname] = {
            "designation": designation,
            "document": doc_file,
            "selectors": {"Size": size_val, "Type": vtype, "Material": mat},
            "state": "extended_rest",
            "stroke_mm": 0.0,
        }

        if include_moved:
            stroke = float(row["l2"])
            plunger.Placement = App.Placement(App.Vector(0, 0, stroke), App.Rotation())
            doc.recompute()
            moved_fname = f"{stem_safe}__moved.step"
            _export_assembly_step(doc, VARIANTS_DIR / moved_fname)
            index[moved_fname] = {
                "designation": designation,
                "document": doc_file,
                "selectors": {"Size": size_val, "Type": vtype, "Material": mat},
                "state": "retracted_limit",
                "stroke_mm": stroke,
            }
            # Restore rest pose
            plunger.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
            doc.recompute()

        # Reset default selector (Size = 5) and re-save clean rest state
        sheet.set(size_cell, "5.0")
        plunger.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()
        doc.save()

    for fcbak in ROOT.glob("*.FCBak"):
        fcbak.unlink(missing_ok=True)

    index_path = VARIANTS_DIR / "index.json"
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return index


def main() -> None:
    type_files = {
        "A": "model.FCStd",
        "AK": "model_AK.FCStd",
        "AN": "model_AN.FCStd",
        "AKN": "model_AKN.FCStd",
        "G": "model_G.FCStd",
        "GK": "model_GK.FCStd",
    }
    built_docs: dict[str, tuple[App.Document, str]] = {}
    for vtype, fname in type_files.items():
        print(f"Building {fname} (Type {vtype})...")
        doc = build_type_document(vtype, fname, default_size=5)
        built_docs[vtype] = (doc, fname)

    print("Exporting STEP variants...")
    idx = export_variants(built_docs)
    print(f"Successfully built {len(built_docs)} FCStd documents and {len(idx)} STEP variants.")


if __name__ == "__main__":
    main()

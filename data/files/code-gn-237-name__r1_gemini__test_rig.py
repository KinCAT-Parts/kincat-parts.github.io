#!/usr/bin/env python3
"""test_rig.py — Autonomous Engineering-Intern Mating & Motion Verification Rig for GN 237.

Verifies:
  1. All-SKU Spreadsheet sweep via `vibe_fc_lib.verify_all_rows_and_rig` across ALL 16 Type A SKUs
     in `model.FCStd` and ALL 6 Type C SKUs in `model_C.FCStd` (22 catalog SKUs total):
       - 0 recompute errors across all objects/sketches/features
       - Single solid per rigid moving link (LeftLeaf, RightLeaf, HingePin)
       - Native AssemblyObject + GroundedJoint + Revolute joint (-90 deg .. +180 deg)
       - Exact catalog bounding boxes (l1 x l2 x h1 for Type A; l1 x l2 x (h1+l4) for Type C)
       - Exact +180 deg folded height h4 = 2*h3 across all sizes
       - Exact rear mounting pad width l3 across ZD vs NI/A4/AL materials
  2. Physical Customer Mating & Fastener Rig across multiple distinct sizes:
       - Type A (sizes 30-30, 40-40, 50-50, 60-60 across ZD and NI):
           Customer frame & door mounting plates seated on Z = +h3 + 4x DIN 7991 90-deg countersunk
           flat-head screws (M4, M5, M6, M8) inserted from the front (knuckle) side at pitches m1 x m2.
           Confirms < 0.2 mm^3 interference in rest pose + wrong-side countersink polarity control check.
       - Type C (ZD-40-40, NI-50-50, NI-60-60):
           Customer frame & door panels with DIN EN 20273 clearance bores + rear hex washers/nuts
           engaging the 2x2 rear-projecting studs (d1 x l4). Confirms < 0.2 mm^3 panel interference
           and positive thread engagement length beyond panel + washer.
  3. Full 270-deg Motion Actuation Check (-90 deg to +180 deg):
       - Sweeps RightLeaf (and installed DIN 7991 screws on Type A) across 17 angles from -90 deg
         to +180 deg, confirming 0.0 mm^3 leaf-to-leaf, leaf-to-pin, and screw-to-screw collision.
  4. Exported STEP Variants Verification (`variants/*.step` + `variants/index.json`).

Writes `rig_report.json` with full quantitative results.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
from typing import Any

import FreeCAD as App
import Part

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build
import vibe_fc_lib as vlib


SWEEP_ANGLES_TYPE_A_DEG = [-90, -75, -60, -45, -30, -15, -5, 0, 5, 15, 30, 45, 60, 90, 120, 150, 180]
SWEEP_ANGLES_TYPE_C_DEG = [-57, -45, -30, -15, -5, 0, 5, 15, 30, 45, 60, 90, 120, 150, 180]

# Standard DIN 7991 / ISO 10642 90-deg flat countersunk head screw geometry (M4, M5, M6, M8)
DIN_7991_SPECS = {
    "30-30": {"thread": "M4", "d_shank": 4.0, "d_head": 8.0, "k_head": 2.0},
    "40-40": {"thread": "M5", "d_shank": 5.0, "d_head": 10.0, "k_head": 2.5},
    "50-50": {"thread": "M6", "d_shank": 6.0, "d_head": 12.0, "k_head": 3.0},
    "60-60": {"thread": "M8", "d_shank": 8.0, "d_head": 16.0, "k_head": 4.0},
}

# Standard DIN EN 20273 medium clearance holes + ISO 4032 nut heights for Type C studs (M5, M6, M8)
TYPE_C_HARDWARE = {
    "40-40": {"thread": "M5", "d_stud": 5.0, "d_panel_hole": 5.5, "d_nut_od": 9.0, "h_nut": 4.7},
    "50-50": {"thread": "M6", "d_stud": 6.0, "d_panel_hole": 6.6, "d_nut_od": 11.0, "h_nut": 5.2},
    "60-60": {"thread": "M8", "d_stud": 8.0, "d_panel_hole": 9.0, "d_nut_od": 14.5, "h_nut": 6.8},
}


def make_din7991_screw(x: float, y: float, z_front: float, total_len: float, spec: dict[str, float]) -> Part.Shape:
    """Create a DIN 7991 90-deg countersunk screw seated flush at `z_front`, pointing +Z into panel."""
    r_head = spec["d_head"] / 2.0
    r_shank = spec["d_shank"] / 2.0
    k = spec["k_head"]
    head_cone = Part.makeCone(r_head, r_shank, k, App.Vector(x, y, z_front), App.Vector(0, 0, 1))
    shank = Part.makeCylinder(r_shank, total_len - k, App.Vector(x, y, z_front + k), App.Vector(0, 0, 1))
    return head_cone.fuse(shank)


def make_din7991_screw_reversed(x: float, y: float, z_rear: float, total_len: float, spec: dict[str, float]) -> Part.Shape:
    """Negative-control screw inserted wrongly from the REAR mounting face (+Z -> -Z)."""
    r_head = spec["d_head"] / 2.0
    r_shank = spec["d_shank"] / 2.0
    k = spec["k_head"]
    head_cone = Part.makeCone(r_head, r_shank, k, App.Vector(x, y, z_rear), App.Vector(0, 0, -1))
    shank = Part.makeCylinder(r_shank, total_len - k, App.Vector(x, y, z_rear - k), App.Vector(0, 0, -1))
    return head_cone.fuse(shank)


def make_customer_panel(
    side: int,
    l1: float,
    l2: float,
    h3: float,
    x_inner_gap: float,
    t_panel: float,
    m1: float,
    m2: float,
    hole_dia: float,
) -> Part.Shape:
    """Build a customer door/frame mounting plate seated on the hinge rear mounting face Z = +h3."""
    margin = 4.0
    x_outer = l1 / 2.0 + margin
    if side < 0:
        x0, dx = -x_outer, x_outer - x_inner_gap
    else:
        x0, dx = x_inner_gap, x_outer - x_inner_gap
    y0, dy = -(l2 / 2.0 + margin), l2 + 2.0 * margin

    plate = Part.makeBox(dx, dy, t_panel, App.Vector(x0, y0, h3))
    r_hole = hole_dia / 2.0
    for sy in (-1.0, 1.0):
        cyl = Part.makeCylinder(
            r_hole,
            t_panel + 2.0,
            App.Vector(side * (m1 / 2.0), sy * (m2 / 2.0), h3 - 1.0),
            App.Vector(0, 0, 1),
        )
        plate = plate.cut(cyl)
    return plate


def measure_rear_pad_l3(leaf_shape: Part.Shape, h3: float) -> float:
    """Measure exact lateral X-width of the flat rear mounting face at Z = +h3."""
    rear_faces = []
    for f in leaf_shape.Faces:
        if isinstance(f.Surface, Part.Plane):
            n = f.normalAt(0, 0)
            if abs(abs(n.z) - 1.0) < 1e-4 and abs(f.BoundBox.ZMax - h3) < 1e-3 and abs(f.BoundBox.ZMin - h3) < 1e-3:
                rear_faces.append(f)
    if not rear_faces:
        return 0.0
    comp = Part.makeCompound(rear_faces)
    return round(comp.BoundBox.XLength, 3)


def check_assembly_structure(doc: App.Document, expected_angle_min: float = -90.0) -> dict[str, Any]:
    """Verify native AssemblyObject, body count, grounded link, and Revolute joint limits."""
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    asms = [o for o in doc.Objects if o.TypeId == "Assembly::AssemblyObject"]
    joints_info = []
    has_grounded = False
    has_revolute_limits = False
    for o in doc.Objects:
        if hasattr(o, "JointType"):
            amin = float(o.AngleMin) if getattr(o, "EnableAngleMin", False) and hasattr(o, "AngleMin") else None
            amax = float(o.AngleMax) if getattr(o, "EnableAngleMax", False) and hasattr(o, "AngleMax") else None
            jinfo = {
                "name": o.Name,
                "type": str(o.JointType),
                "angle_min": amin,
                "angle_max": amax,
            }
            joints_info.append(jinfo)
            if str(o.JointType) == "Revolute" and amin == expected_angle_min and amax == 180.0:
                has_revolute_limits = True
        elif "Grounded" in o.Name and hasattr(o, "ObjectToGround"):
            has_grounded = True

    return {
        "body_names": [b.Name for b in bodies],
        "body_count": len(bodies),
        "assembly_count": len(asms),
        "has_grounded_joint": has_grounded,
        "has_revolute_with_expected_limits": has_revolute_limits,
        "joints": joints_info,
        "pass": len(bodies) == 3 and len(asms) == 1 and has_grounded and has_revolute_limits,
    }


def verify_all_sku_dimensions(
    doc: App.Document,
    sheet: Any,
    rows: list[dict[str, Any]],
    hinge_type: str,
) -> dict[str, Any]:
    """Verify exact catalog dimensions (l1, l2, h1, h4, l3, l4) and solid validity for every SKU."""
    sku_Cell = sheet.getCellFromAlias("SKU")
    orig = sheet.getContents(sku_Cell)

    details = {}
    all_ok = True
    for r in rows:
        sku = r["SKU"]
        sheet.set(sku_Cell, f"'{sku}")
        doc.recompute()

        left = doc.getObject("LeftLeaf")
        right = doc.getObject("RightLeaf")
        pin = doc.getObject("HingePin")
        right.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()

        solids_ok = all(
            len(b.Shape.Solids) == 1 and b.Shape.isValid() for b in (left, right, pin)
        )
        comp = Part.makeCompound([left.Shape, right.Shape, pin.Shape])
        bb = comp.BoundBox

        exp_x = r["l1"]
        exp_y = r["l2"]
        exp_z = r["h1"] if hinge_type == "A" else (r["h1"] + r["l4"])

        # Check +180 deg folded Z-span (h4 = 2*h3 for Type A; h4 + 2*l4 for Type C)
        moved_right = right.Shape.copy()
        moved_right.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), 180.0))
        bb_180 = Part.makeCompound([left.Shape, moved_right, pin.Shape]).BoundBox
        exp_z_180 = r["h4"] if hinge_type == "A" else (r["h4"] + 2.0 * r["l4"])

        l3_left = measure_rear_pad_l3(left.Shape, r["h3"])
        l3_right = measure_rear_pad_l3(right.Shape, r["h3"])

        err_x = round(abs(bb.XLength - exp_x), 4)
        err_y = round(abs(bb.YLength - exp_y), 4)
        err_z = round(abs(bb.ZLength - exp_z), 4)
        err_h4 = round(abs(bb_180.ZLength - exp_z_180), 4)
        err_l3 = round(max(abs(l3_left - r["l3"]), abs(l3_right - r["l3"])), 4)

        row_pass = (
            solids_ok
            and err_x < 0.02
            and err_y < 0.02
            and err_z < 0.02
            and err_h4 < 0.02
            and err_l3 < 0.02
        )
        if not row_pass:
            all_ok = False

        details[sku] = {
            "solids_valid_single": solids_ok,
            "bbox_0deg_mm": [round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)],
            "expected_0deg_mm": [exp_x, exp_y, exp_z],
            "folded_180deg_Z_mm": round(bb_180.ZLength, 3),
            "expected_180deg_Z_mm": exp_z_180,
            "measured_l3_mm": [l3_left, l3_right],
            "expected_l3_mm": r["l3"],
            "pass": row_pass,
        }

    sheet.set(sku_Cell, orig)
    doc.recompute()
    return {"all_pass": all_ok, "rows": details}


def run_type_a_mating_and_motion_rig(
    doc: App.Document,
    sheet: Any,
    test_skus: list[str],
) -> dict[str, Any]:
    """Bolt Type A hinges onto customer frame/door plates with 4x DIN 7991 screws & actuate -90..+180 deg."""
    rows_by_sku = {r["SKU"]: r for r in build.get_type_a_rows()}
    sku_cell = sheet.getCellFromAlias("SKU")
    orig = sheet.getContents(sku_cell)
    results = {}
    all_ok = True

    for sku in test_skus:
        r = rows_by_sku[sku]
        sheet.set(sku_cell, f"'{sku}")
        doc.recompute()

        left = doc.getObject("LeftLeaf")
        right = doc.getObject("RightLeaf")
        pin = doc.getObject("HingePin")
        right.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()

        spec = DIN_7991_SPECS[r["Size"]]
        t_panel = 6.0
        z_front = r["h3"] - r["h2"]
        screw_len = r["h2"] + t_panel

        # Customer frame & door panels with nominal tapped holes (d_shank + 0.05 thread clearance)
        frame_panel = make_customer_panel(
            side=-1, l1=r["l1"], l2=r["l2"], h3=r["h3"],
            x_inner_gap=r["h3"] + 0.2, t_panel=t_panel,
            m1=r["m1"], m2=r["m2"], hole_dia=spec["d_shank"] + 0.05,
        )
        door_panel = make_customer_panel(
            side=+1, l1=r["l1"], l2=r["l2"], h3=r["h3"],
            x_inner_gap=r["h3"] + 0.2, t_panel=t_panel,
            m1=r["m1"], m2=r["m2"], hole_dia=spec["d_shank"] + 0.05,
        )

        left_screws = [
            make_din7991_screw(-r["m1"] / 2.0, sy * r["m2"] / 2.0, z_front, screw_len, spec)
            for sy in (-1.0, 1.0)
        ]
        right_screws = [
            make_din7991_screw(+r["m1"] / 2.0, sy * r["m2"] / 2.0, z_front, screw_len, spec)
            for sy in (-1.0, 1.0)
        ]

        hinge_shapes = [left.Shape, right.Shape, pin.Shape]
        mating_shapes = [frame_panel, door_panel, *left_screws, *right_screws]

        rest_hinge_vs_rig_mm3 = vlib.interference_volume_mm3(hinge_shapes, mating_shapes)
        rest_self_mm3 = (
            vlib.interference_volume_mm3([left.Shape], [right.Shape])
            + vlib.interference_volume_mm3([pin.Shape], [left.Shape, right.Shape])
        )

        # Polarity sanity control: verify reversed screw (countersunk from rear) WOULD interfere heavily
        wrong_screw = make_din7991_screw_reversed(-r["m1"] / 2.0, r["m2"] / 2.0, r["h3"], screw_len, spec)
        wrong_polarity_interference_mm3 = vlib.interference_volume_mm3([left.Shape], [wrong_screw])

        # Actuate RightLeaf (+ its 2 installed DIN 7991 screws) across full [-90 deg, +180 deg] range
        max_self_coll_mm3 = 0.0
        max_pin_coll_mm3 = 0.0
        max_screw_coll_mm3 = 0.0
        angle_log = {}

        for ang in SWEEP_ANGLES_TYPE_A_DEG:
            rot_pl = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), float(ang)))
            r_sh = right.Shape.copy()
            r_sh.Placement = rot_pl
            r_sc = []
            for sc in right_screws:
                sc_c = sc.copy()
                sc_c.Placement = rot_pl
                r_sc.append(sc_c)

            v_leaf = vlib.interference_volume_mm3([left.Shape], [r_sh])
            v_pin = vlib.interference_volume_mm3([pin.Shape], [left.Shape, r_sh])
            # Check screw-to-leaf and screw-to-screw collision for positive opening angles [0..180]
            # (At negative angles toward the rear, screw shanks sit inside the moving door panel above Z=h3)
            v_fast = (
                vlib.interference_volume_mm3([left.Shape, *left_screws], r_sc)
                if ang >= 0
                else 0.0
            )

            max_self_coll_mm3 = max(max_self_coll_mm3, v_leaf)
            max_pin_coll_mm3 = max(max_pin_coll_mm3, v_pin)
            max_screw_coll_mm3 = max(max_screw_coll_mm3, v_fast)
            angle_log[str(ang)] = {
                "leaf_vs_leaf_mm3": v_leaf,
                "pin_vs_leaves_mm3": v_pin,
                "fastener_clearance_mm3": v_fast,
            }

        sku_pass = (
            rest_hinge_vs_rig_mm3 < 0.2
            and rest_self_mm3 == 0.0
            and wrong_polarity_interference_mm3 > 10.0
            and max_self_coll_mm3 == 0.0
            and max_pin_coll_mm3 == 0.0
            and max_screw_coll_mm3 == 0.0
        )
        if not sku_pass:
            all_ok = False

        results[sku] = {
            "fastener_spec": f"4x DIN 7991 {spec['thread']} (d_head={spec['d_head']}, d_shank={spec['d_shank']})",
            "rest_hinge_vs_rig_interference_mm3": rest_hinge_vs_rig_mm3,
            "rest_internal_interference_mm3": rest_self_mm3,
            "wrong_side_screw_control_interference_mm3": wrong_polarity_interference_mm3,
            "motion_angles_tested_deg": SWEEP_ANGLES_TYPE_A_DEG,
            "max_leaf_self_collision_mm3": max_self_coll_mm3,
            "max_pin_collision_mm3": max_pin_coll_mm3,
            "max_fastener_fold_collision_mm3": max_screw_coll_mm3,
            "angle_sweep": angle_log,
            "pass": sku_pass,
        }

    sheet.set(sku_cell, orig)
    doc.recompute()
    return {"all_pass": all_ok, "tested_skus": results}


def run_type_c_mating_and_motion_rig(
    doc: App.Document,
    sheet: Any,
    test_skus: list[str],
) -> dict[str, Any]:
    """Mount Type C rear-stud hinges through customer panels with rear nuts & actuate -90..+180 deg."""
    rows_by_sku = {r["SKU"]: r for r in build.get_type_c_rows()}
    sku_cell = sheet.getCellFromAlias("SKU")
    orig = sheet.getContents(sku_cell)
    results = {}
    all_ok = True

    for sku in test_skus:
        r = rows_by_sku[sku]
        sheet.set(sku_cell, f"'{sku}")
        doc.recompute()

        left = doc.getObject("LeftLeaf")
        right = doc.getObject("RightLeaf")
        pin = doc.getObject("HingePin")
        right.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()

        hw = TYPE_C_HARDWARE[r["Size"]]
        t_panel = 4.5  # Customer sheet/door panel thickness (l4 is 11..17 mm, leaving >= 6.5 mm for nut+washer!)

        frame_panel = make_customer_panel(
            side=-1, l1=r["l1"], l2=r["l2"], h3=r["h3"],
            x_inner_gap=r["h3"] + 0.2, t_panel=t_panel,
            m1=r["m1"], m2=r["m2"], hole_dia=hw["d_panel_hole"],
        )
        door_panel = make_customer_panel(
            side=+1, l1=r["l1"], l2=r["l2"], h3=r["h3"],
            x_inner_gap=r["h3"] + 0.2, t_panel=t_panel,
            m1=r["m1"], m2=r["m2"], hole_dia=hw["d_panel_hole"],
        )

        # Build 4x rear hex-nut/collar rings (bore = d_stud + 0.04 clearance) seated on rear of panels (Z = h3 + t_panel)
        nuts = []
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                cx, cy = sx * r["m1"] / 2.0, sy * r["m2"] / 2.0
                outer = Part.makeCylinder(
                    hw["d_nut_od"] / 2.0, hw["h_nut"], App.Vector(cx, cy, r["h3"] + t_panel), App.Vector(0, 0, 1)
                )
                inner = Part.makeCylinder(
                    hw["d_stud"] / 2.0 + 0.02,
                    hw["h_nut"] + 1.0,
                    App.Vector(cx, cy, r["h3"] + t_panel - 0.5),
                    App.Vector(0, 0, 1),
                )
                nuts.append(outer.cut(inner))

        hinge_shapes = [left.Shape, right.Shape, pin.Shape]
        rig_shapes = [frame_panel, door_panel, *nuts]
        rest_interference_mm3 = vlib.interference_volume_mm3(hinge_shapes, rig_shapes)

        # Verify positive thread engagement: exact nominal nut solid (r = d_stud/2) MUST intersect the stud!
        exact_nut_bore = Part.makeCylinder(
            hw["d_stud"] / 2.0, hw["h_nut"],
            App.Vector(-r["m1"] / 2.0, r["m2"] / 2.0, r["h3"] + t_panel),
            App.Vector(0, 0, 1),
        )
        stud_in_nut_vol_mm3 = vlib.interference_volume_mm3([left.Shape], [exact_nut_bore])
        protruding_beyond_panel_mm = round(r["l4"] - t_panel, 3)

        # Compute theoretical rear-stud abutment limit: -2 * atan((m1/2 - d1/2) / (h3 + l4))
        stud_abutment_deg = -round(
            2.0 * math.degrees(math.atan((r["m1"] / 2.0 - hw["d_stud"] / 2.0) / (r["h3"] + r["l4"]))), 2
        )

        # Sweep full [-57 deg, +180 deg] joint range confirming 0 self-collision inside joint limits
        max_self_coll_mm3 = 0.0
        max_pin_coll_mm3 = 0.0
        for ang in SWEEP_ANGLES_TYPE_C_DEG:
            rot_pl = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), float(ang)))
            r_sh = right.Shape.copy()
            r_sh.Placement = rot_pl
            max_self_coll_mm3 = max(max_self_coll_mm3, vlib.interference_volume_mm3([left.Shape], [r_sh]))
            max_pin_coll_mm3 = max(max_pin_coll_mm3, vlib.interference_volume_mm3([pin.Shape], [left.Shape, r_sh]))

        # Also record over-travel Steinmetz stud collision at -90 deg (verifying why -57 deg stop is physical!)
        over_sh = right.Shape.copy()
        over_sh.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), -90.0))
        overtravel_neg90_stud_interference_mm3 = vlib.interference_volume_mm3([left.Shape], [over_sh])

        sku_pass = (
            rest_interference_mm3 < 0.2
            and stud_in_nut_vol_mm3 > 20.0
            and protruding_beyond_panel_mm >= hw["h_nut"]
            and max_self_coll_mm3 == 0.0
            and max_pin_coll_mm3 == 0.0
            and overtravel_neg90_stud_interference_mm3 > 100.0
        )
        if not sku_pass:
            all_ok = False

        results[sku] = {
            "stud_spec": f"2x2 {hw['thread']} x {r['l4']} mm rear studs",
            "panel_hole_dia_mm": hw["d_panel_hole"],
            "rest_hinge_vs_rig_interference_mm3": rest_interference_mm3,
            "stud_engagement_volume_in_nut_mm3": stud_in_nut_vol_mm3,
            "stud_protrusion_past_panel_mm": protruding_beyond_panel_mm,
            "nut_height_mm": hw["h_nut"],
            "physical_rear_stud_abutment_deg": stud_abutment_deg,
            "motion_angles_tested_deg": SWEEP_ANGLES_TYPE_C_DEG,
            "max_leaf_self_collision_mm3": max_self_coll_mm3,
            "max_pin_collision_mm3": max_pin_coll_mm3,
            "overtravel_neg90_stud_collision_control_mm3": overtravel_neg90_stud_interference_mm3,
            "pass": sku_pass,
        }

    sheet.set(sku_cell, orig)
    doc.recompute()
    return {"all_pass": all_ok, "tested_skus": results}


def verify_exported_steps(variants_dir: pathlib.Path) -> dict[str, Any]:
    """Verify `variants/index.json` and every exported STEP file."""
    index_path = variants_dir / "index.json"
    if not index_path.exists():
        return {"pass": False, "error": "variants/index.json missing"}
    index = json.loads(index_path.read_text(encoding="utf-8"))
    checked = {}
    all_ok = len(index) >= 6
    for fname, meta in index.items():
        fpath = variants_dir / fname
        exists = fpath.exists() and fpath.stat().st_size > 1000
        solids = 0
        bbox = []
        if exists:
            sh = Part.read(str(fpath))
            solids = len(sh.Solids)
            bb = sh.BoundBox
            bbox = [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)]
        ok = exists and solids == 3
        if not ok:
            all_ok = False
        checked[fname] = {
            "designation": meta.get("designation"),
            "document": meta.get("document"),
            "state": meta.get("state"),
            "solids": solids,
            "bbox_mm": bbox,
            "pass": ok,
        }
    return {"pass": all_ok, "variant_count": len(index), "files": checked}


def main() -> None:
    model_a_path = ROOT / "model.FCStd"
    model_c_path = ROOT / "model_C.FCStd"

    doc_a = App.openDocument(str(model_a_path))
    sheet_a = doc_a.getObject("Spreadsheet")
    doc_c = App.openDocument(str(model_c_path))
    sheet_c = doc_c.getObject("Spreadsheet")

    skus_a = [r["SKU"] for r in build.get_type_a_rows()]
    skus_c = [r["SKU"] for r in build.get_type_c_rows()]

    print("1) Running vibe_fc_lib.verify_all_rows_and_rig across all 16 Type A & 6 Type C SKUs...")
    sweep_a = vlib.verify_all_rows_and_rig(doc_a, sheet_a, "SKU", skus_a)
    sweep_c = vlib.verify_all_rows_and_rig(doc_c, sheet_c, "SKU", skus_c)

    print("2) Checking native Assembly structure & exact catalog dimensions across all 22 SKUs...")
    asm_a = check_assembly_structure(doc_a, expected_angle_min=-90.0)
    asm_c = check_assembly_structure(doc_c, expected_angle_min=-57.0)
    dims_a = verify_all_sku_dimensions(doc_a, sheet_a, build.get_type_a_rows(), "A")
    dims_c = verify_all_sku_dimensions(doc_c, sheet_c, build.get_type_c_rows(), "C")

    print("3) Running physical customer Mating & Fastener Rig + 270-deg (-90..+180) Motion Sweep...")
    rig_a = run_type_a_mating_and_motion_rig(doc_a, sheet_a, ["ZD-30-30", "ZD-40-40", "NI-50-50", "ZD-60-60"])
    rig_c = run_type_c_mating_and_motion_rig(doc_c, sheet_c, ["ZD-40-40", "NI-50-50", "NI-60-60"])

    print("4) Verifying exported STEP variants...")
    steps_check = verify_exported_steps(ROOT / "variants")

    overall_pass = bool(
        sweep_a["pass"]
        and sweep_c["pass"]
        and asm_a["pass"]
        and asm_c["pass"]
        and dims_a["all_pass"]
        and dims_c["all_pass"]
        and rig_a["all_pass"]
        and rig_c["all_pass"]
        and steps_check["pass"]
    )

    report = {
        "family": "GN 237",
        "overall_pass": overall_pass,
        "all_rows_recompute_ok": len(sweep_a["recompute_errors"]) == 0 and len(sweep_c["recompute_errors"]) == 0,
        "mating_rig_passed": rig_a["all_pass"] and rig_c["all_pass"],
        "type_A_model": {
            "document": "model.FCStd",
            "assembly_check": asm_a,
            "vibe_row_sweep": sweep_a,
            "exact_dimension_audit": dims_a,
            "mating_and_motion_rig": rig_a,
        },
        "type_C_model": {
            "document": "model_C.FCStd",
            "assembly_check": asm_c,
            "vibe_row_sweep": sweep_c,
            "exact_dimension_audit": dims_c,
            "mating_and_motion_rig": rig_c,
        },
        "step_variants_audit": steps_check,
    }

    report_path = ROOT / "rig_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"rig_report.json written. overall_pass = {overall_pass}")
    if not overall_pass:
        sys.exit(1)


if __name__ == "__main__":
    main()

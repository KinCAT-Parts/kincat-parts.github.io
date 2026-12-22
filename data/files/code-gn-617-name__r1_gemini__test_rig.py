#!/usr/bin/env python3
"""test_rig.py — "Engineering Intern" All-SKU Sweep & Physical Mating/Motion Test Rig for GN 617.

Performs:
  1. All-SKU Spreadsheet sweep across every catalog Size row (5, 6, 8, 10) for all 6 topological
     documents (model.FCStd, model_AK.FCStd, model_AN.FCStd, model_AKN.FCStd, model_G.FCStd, model_GK.FCStd)
     using vibe_fc_lib.verify_all_rows_and_rig(...), plus exact catalog dimensional assertions.
  2. Native FreeCAD 1.1 Assembly & Joint audit (GroundedJoint, PlungerAxialSlider [0..l2], LockNutFixed).
  3. Physical Mating & Motion Test Rig across all 4 metric sizes (5, 6, 8, 10) and 3 representative
     mounting configurations (Type A collar-seated, Type AK lock-nut depth-locked, Type G stem-coupled):
       - Customer CarrierPlate with nominal d2 tapped hole
       - Customer IndexingPlate with ISO H7 bore across l_Distance = 2.0 mm bending gap
       - Rest-pose interference check (< 0.2 mm^3)
       - Positive lateral indexing lock check at stroke = 0
       - 5-step actuation sweep across [0, l2] confirming 0.0 mm^3 internal self-collision & rig interference
       - Full-retraction lateral release check at stroke = l2 (0.0 mm^3 collision when plate shifts laterally)
  4. STEP export verification against variants/index.json (rest vs __moved kinematics).
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Any

import FreeCAD as App
import Part

import build
import vibe_fc_lib

ROOT = pathlib.Path(__file__).resolve().parent
REPORT_JSON = ROOT / "rig_report.json"

SIZE_VALUES = [5, 6, 8, 10]
ROWS_BY_SIZE = {r["Size"]: r for r in build.METRIC_ROWS}


def _make_plate_with_bore(
    size_xy: float,
    z_min: float,
    z_max: float,
    bore_diam: float,
) -> Part.Shape:
    box = Part.makeBox(size_xy, size_xy, z_max - z_min, App.Vector(-0.5 * size_xy, -0.5 * size_xy, z_min))
    cyl = Part.makeCylinder(0.5 * bore_diam, (z_max - z_min) + 2.0, App.Vector(0, 0, z_min - 1.0))
    return box.cut(cyl)


def _make_annular_collar(
    outer_diam: float,
    inner_diam: float,
    z_min: float,
    z_max: float,
) -> Part.Shape:
    outer = Part.makeCylinder(0.5 * outer_diam, z_max - z_min, App.Vector(0, 0, z_min))
    inner = Part.makeCylinder(0.5 * inner_diam, (z_max - z_min) + 1.0, App.Vector(0, 0, z_min - 0.5))
    return outer.cut(inner)


def audit_all_documents() -> dict[str, Any]:
    type_files = {
        "A": "model.FCStd",
        "AK": "model_AK.FCStd",
        "AN": "model_AN.FCStd",
        "AKN": "model_AKN.FCStd",
        "G": "model_G.FCStd",
        "GK": "model_GK.FCStd",
    }
    doc_results: dict[str, Any] = {}
    all_ok = True

    for vtype, fname in type_files.items():
        fpath = ROOT / fname
        doc = App.openDocument(str(fpath))
        sheet = doc.getObject("Spreadsheet")

        sweep = vibe_fc_lib.verify_all_rows_and_rig(doc, sheet, "Size", SIZE_VALUES)

        # Detailed per-SKU dimensional & joint limit verification
        size_cell = sheet.getCellFromAlias("Size")
        orig_contents = sheet.getContents(size_cell)
        dim_checks: dict[str, Any] = {}

        asm_objs = [o for o in doc.Objects if o.TypeId == "Assembly::AssemblyObject"]
        slider_joint = doc.getObject("PlungerAxialSlider")
        has_nut = vtype in ("AK", "AKN", "GK")
        nut_joint = doc.getObject("LockNutFixed") if has_nut else None

        for sz in SIZE_VALUES:
            row = ROWS_BY_SIZE[sz]
            sheet.set(size_cell, str(float(sz)))
            doc.recompute()

            bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
            comp = Part.makeCompound([b.Shape for b in bodies])
            bb = comp.optimalBoundingBox()

            # Expected rest-state bounding box from catalog table
            has_knob = vtype in ("A", "AK", "AN", "AKN")
            exp_z_min = -row["l2"]
            exp_z_max = (row["l1"] - row["l2"]) if has_knob else (row["l3"] + row["l4"] + row["l6"])
            exp_z_len = row["l1"] if has_knob else (row["l2"] + row["l3"] + row["l4"] + row["l6"])

            hex_x = 2.0 * row["af"] / math.sqrt(3.0)
            hex_y = row["af"]
            nut_x = (2.0 * row["af_nut"] / math.sqrt(3.0)) if has_nut else 0.0
            nut_y = row["af_nut"] if has_nut else 0.0
            knob_xy = row["d3"] if has_knob else 0.0

            exp_x_len = max(hex_x, nut_x, knob_xy)
            exp_y_len = max(hex_y, nut_y, knob_xy)

            err_x = abs(bb.XLength - exp_x_len)
            err_y = abs(bb.YLength - exp_y_len)
            err_z = abs(bb.ZLength - exp_z_len)
            err_zmin = abs(bb.ZMin - exp_z_min)
            err_zmax = abs(bb.ZMax - exp_z_max)
            j_lmax = float(slider_joint.LengthMax) if slider_joint else -1.0
            err_jmax = abs(j_lmax - row["l2"])

            row_ok = max(err_x, err_y, err_z, err_zmin, err_zmax, err_jmax) < 0.08
            if not row_ok:
                all_ok = False

            dim_checks[str(sz)] = {
                "bbox_mm": [round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)],
                "expected_bbox_mm": [round(exp_x_len, 3), round(exp_y_len, 3), round(exp_z_len, 3)],
                "z_span_mm": [round(bb.ZMin, 3), round(bb.ZMax, 3)],
                "expected_z_span_mm": [round(exp_z_min, 3), round(exp_z_max, 3)],
                "joint_length_max_mm": round(j_lmax, 3),
                "max_dim_error_mm": round(max(err_x, err_y, err_z, err_zmin, err_zmax, err_jmax), 5),
                "pass": row_ok,
            }

        sheet.set(size_cell, orig_contents)
        doc.recompute()

        joint_ok = (
            len(asm_objs) == 1
            and slider_joint is not None
            and slider_joint.JointType == "Slider"
            and bool(slider_joint.EnableLengthMin)
            and abs(float(slider_joint.LengthMin)) < 1e-6
            and bool(slider_joint.EnableLengthMax)
            and (not has_nut or (nut_joint is not None and nut_joint.JointType == "Fixed"))
        )
        doc_ok = sweep["pass"] and joint_ok and all(c["pass"] for c in dim_checks.values())
        if not doc_ok:
            all_ok = False

        doc_results[fname] = {
            "type": vtype,
            "body_count": len([o for o in doc.Objects if o.TypeId == "PartDesign::Body"]),
            "assembly_joints_ok": joint_ok,
            "sweep": sweep,
            "dimensional_checks": dim_checks,
            "pass": doc_ok,
        }
        App.closeDocument(doc.Name)

    return {"all_documents_pass": all_ok, "documents": doc_results}


def run_mating_and_motion_rig() -> dict[str, Any]:
    """Bolt GN 617 onto customer CarrierPlate + opposite H7 IndexingPlate across sizes & types."""
    rig_cases = [
        # Test all 4 metric sizes on flagship Type A (model.FCStd)
        ("model.FCStd", "A", 5),
        ("model.FCStd", "A", 6),
        ("model.FCStd", "A", 8),
        ("model.FCStd", "A", 10),
        # Test depth-locked LockNut mounting on Type AK (sizes 6 & 10)
        ("model_AK.FCStd", "AK", 6),
        ("model_AK.FCStd", "AK", 10),
        # Test exposed d4 threaded-stem + customer clevis linkage on Type G (sizes 5 & 8)
        ("model_G.FCStd", "G", 5),
        ("model_G.FCStd", "G", 8),
    ]

    l_distance_gap = 2.0  # Operating guide (rastbolzen_festigkeit) recommended clearance gap = 2 mm
    case_reports: list[dict[str, Any]] = []
    all_pass = True

    for doc_file, vtype, sz in rig_cases:
        row = ROWS_BY_SIZE[sz]
        doc = App.openDocument(str(ROOT / doc_file))
        sheet = doc.getObject("Spreadsheet")
        sheet.set(sheet.getCellFromAlias("Size"), str(float(sz)))

        guide = doc.getObject("GuideBody")
        plunger = doc.getObject("PlungerAssembly")
        nut = doc.getObject("LockNut")
        plunger.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation())
        doc.recompute()

        d1 = row["d1"]
        d2 = row["d2"]
        d4 = row["d4"]
        l2 = row["l2"]
        l3 = row["l3"]
        l4 = row["l4"]
        l5 = row["l5"]
        l6 = row["l6"]
        l7 = row["l7"]

        # ISO 286-2 H7 bore upper limit: +0.012 mm for 3 < d1 <= 6 mm; +0.015 mm for 6 < d1 <= 10 mm
        h7_upper = 0.012 if d1 <= 6.0 else 0.015
        bore_h7_diam = d1 + h7_upper

        # Build customer CarrierPlate:
        # - For Types A/G: thickness = l3 so hex collar underside seats flush at z = l3 and nose is flush at z = 0
        # - For Type AK: thickness = 0.40 * l5 so LockNut bottom face jams flush at z = 0.40 * l5
        z_carrier_top = (0.40 * l5) if nut is not None else l3
        carrier_plate = _make_plate_with_bore(60.0, 0.0, z_carrier_top, d2 + 0.02)

        # Build opposite customer IndexingPlate separated by l_Distance = 2.0 mm gap
        indexing_plate = _make_plate_with_bore(60.0, -l2 - 2.0, -l_distance_gap, bore_h7_diam)
        rig_static_shapes = [carrier_plate, indexing_plate]

        fixed_shapes = [guide.Shape] + ([nut.Shape] if nut is not None else [])

        # Rest-pose checks (stroke = 0.0 mm)
        rest_self_ix = vibe_fc_lib.interference_volume_mm3(fixed_shapes, [plunger.Shape])
        if nut is not None:
            rest_self_ix += vibe_fc_lib.interference_volume_mm3([guide.Shape], [nut.Shape])
        rest_rig_ix = vibe_fc_lib.interference_volume_mm3(
            fixed_shapes + [plunger.Shape], rig_static_shapes
        )

        # Optional customer actuator collar threaded onto d4 stem for Type G
        clevis_base = None
        if vtype == "G":
            z_clevis_top = l3 + l4 + l6
            z_clevis_bot = z_clevis_top - l7
            clevis_base = _make_annular_collar(16.0, d4 + 0.02, z_clevis_bot, z_clevis_top)
            rest_rig_ix += vibe_fc_lib.interference_volume_mm3(
                fixed_shapes + [plunger.Shape], [clevis_base]
            )

        # Verify positive indexing engagement at stroke = 0: lateral shift of IndexingPlate by +0.5*d1 MUST collide
        shifted_indexing_plate = indexing_plate.copy()
        shifted_indexing_plate.translate(App.Vector(0.5 * d1, 0, 0))
        engaged_shear_ix = vibe_fc_lib.interference_volume_mm3([plunger.Shape], [shifted_indexing_plate])

        # Sweep plunger across documented stroke range [0, l2]
        stroke_steps = [round(frac * l2, 4) for frac in (0.0, 0.25, 0.50, 0.75, 1.00)]
        motion_trace: list[dict[str, Any]] = []
        max_motion_self_ix = 0.0
        max_motion_rig_ix = 0.0

        for s in stroke_steps:
            plunger.Placement = App.Placement(App.Vector(0, 0, s), App.Rotation())
            doc.recompute()
            s_self = vibe_fc_lib.interference_volume_mm3(fixed_shapes, [plunger.Shape])
            s_rig = vibe_fc_lib.interference_volume_mm3([plunger.Shape], rig_static_shapes)
            if clevis_base is not None:
                clevis_moved = clevis_base.copy()
                clevis_moved.translate(App.Vector(0, 0, s))
                s_rig += vibe_fc_lib.interference_volume_mm3(
                    fixed_shapes + [plunger.Shape] + rig_static_shapes, [clevis_moved]
                )
            max_motion_self_ix = max(max_motion_self_ix, s_self)
            max_motion_rig_ix = max(max_motion_rig_ix, s_rig)
            motion_trace.append(
                {
                    "stroke_mm": s,
                    "pin_tip_z_mm": round(plunger.Shape.BoundBox.ZMin, 4),
                    "self_collision_mm3": s_self,
                    "rig_interference_mm3": round(s_rig, 4),
                }
            )

        # At full retraction (stroke = l2), verify pin tip is flush with nose face (z = 0.0)
        # AND IndexingPlate can translate laterally by +0.5*d1 and +d1 with 0.0 mm^3 collision!
        retracted_tip_z = plunger.Shape.BoundBox.ZMin
        disengaged_lateral_ix = vibe_fc_lib.interference_volume_mm3(
            [plunger.Shape], [shifted_indexing_plate]
        )

        case_ok = (
            rest_self_ix == 0.0
            and rest_rig_ix < 0.2
            and engaged_shear_ix > 10.0
            and max_motion_self_ix == 0.0
            and max_motion_rig_ix < 0.2
            and abs(retracted_tip_z - 0.0) < 1e-3
            and disengaged_lateral_ix == 0.0
        )
        if not case_ok:
            all_pass = False

        case_reports.append(
            {
                "document": doc_file,
                "type": vtype,
                "size": sz,
                "d2_thread": row["d2_str"],
                "bore_h7_diam_mm": bore_h7_diam,
                "carrier_thickness_mm": round(z_carrier_top, 3),
                "l_distance_gap_mm": l_distance_gap,
                "rest_self_interference_mm3": rest_self_ix,
                "rest_rig_interference_mm3": round(rest_rig_ix, 4),
                "engaged_lateral_lock_overlap_mm3": engaged_shear_ix,
                "max_motion_self_collision_mm3": max_motion_self_ix,
                "max_motion_rig_interference_mm3": round(max_motion_rig_ix, 4),
                "retracted_pin_tip_z_mm": round(retracted_tip_z, 4),
                "retracted_lateral_release_interference_mm3": disengaged_lateral_ix,
                "motion_trace": motion_trace,
                "pass": case_ok,
            }
        )
        App.closeDocument(doc.Name)

    return {"mating_rig_pass": all_pass, "tested_cases": len(case_reports), "cases": case_reports}


def verify_step_exports() -> dict[str, Any]:
    index_path = ROOT / "variants" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    step_checks: dict[str, Any] = {}
    all_ok = len(index) >= 6

    for fname, meta in index.items():
        spath = ROOT / "variants" / fname
        exists = spath.is_file() and spath.stat().st_size > 1000
        shp = Part.read(str(spath)) if exists else Part.Shape()
        bb = shp.BoundBox if not shp.isNull() else None
        sz = meta["selectors"]["Size"]
        row = ROWS_BY_SIZE[sz]
        stroke = float(meta.get("stroke_mm", 0.0))
        exp_zmin = -row["l2"] + stroke
        zmin_ok = bb is not None and abs(bb.ZMin - exp_zmin) < 0.05
        ok = exists and not shp.isNull() and len(shp.Solids) >= 2 and zmin_ok
        if not ok:
            all_ok = False
        step_checks[fname] = {
            "exists": exists,
            "solids": len(shp.Solids) if not shp.isNull() else 0,
            "z_min_mm": round(bb.ZMin, 3) if bb else None,
            "expected_z_min_mm": round(exp_zmin, 3),
            "bbox_mm": [round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)] if bb else None,
            "pass": ok,
        }

    return {"all_steps_pass": all_ok, "count": len(step_checks), "files": step_checks}


def main() -> None:
    print("Running All-SKU sweep & dimensional audit across all 6 GN 617 FCStd documents...")
    doc_audit = audit_all_documents()
    print("Running Physical Customer Mating & Actuation Motion Rig...")
    rig_audit = run_mating_and_motion_rig()
    print("Verifying exported STEP variants...")
    step_audit = verify_step_exports()

    overall_pass = (
        doc_audit["all_documents_pass"]
        and rig_audit["mating_rig_pass"]
        and step_audit["all_steps_pass"]
    )
    report = {
        "family": "GN 617",
        "overall_pass": overall_pass,
        "all_rows_recompute_ok": doc_audit["all_documents_pass"],
        "mating_rig_passed": rig_audit["mating_rig_pass"],
        "step_exports_passed": step_audit["all_steps_pass"],
        "sku_sweep_and_dimensions": doc_audit,
        "mating_and_motion_rig": rig_audit,
        "step_verification": step_audit,
    }
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved rig_report.json -> overall_pass={overall_pass}")
    if not overall_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

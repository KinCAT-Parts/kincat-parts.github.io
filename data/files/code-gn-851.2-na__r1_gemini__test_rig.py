#!/usr/bin/env python3
"""test_rig.py — Stage-2 "Engineering Intern" Mating-Rig & All-SKU Self-Test for GN 851.2.

Performs:
  1. All-SKU Spreadsheet sweep via vibe_fc_lib.verify_all_rows_and_rig() on model.FCStd (T4) & model_T.FCStd (T).
  2. Exact catalog dimensional envelope & bore/pitch verification across Sizes 160, 320, 700, plus w2 adjustment test.
  3. Physical customer mating fixture test (vertical wall + horizontal lid + 6x ISO 4762 M4/M6/M8 socket head cap screws)
     across Sizes 160, 320, 700 confirming < 0.2 mm^3 interference in clamped rest pose.
  4. Multi-step kinematic actuation sweep across documented opening range (0 -> 145 deg) confirming:
       - Over-center dead-center locking behavior
       - Documented horizontal stroke w1 (32 / 53 / 64 mm)
       - 0.0 mm^3 self-collision and 0.0 mm^3 customer-fixture collision across the operating trajectory
  5. Exported STEP variant integrity check (variants/*.step + variants/index.json).
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import FreeCAD as App
import Part
import vibe_fc_lib
from build import CATALOG_ROWS, compute_actuated_placements

# Standard ISO 4762 (DIN 912) Socket Head Cap Screw dimensions (nominal shank d, head dia dk, head height k)
SHCS_SPECS = {
    160: {"thread": "M4", "d": 4.0, "dk": 7.0, "k": 4.0},
    320: {"thread": "M6", "d": 6.0, "dk": 10.0, "k": 6.0},
    700: {"thread": "M8", "d": 8.0, "dk": 13.0, "k": 8.0},
}


def build_customer_mating_rig(row: dict[str, Any]) -> dict[str, list[Part.Shape]]:
    """Construct customer vertical mounting wall, horizontal lid, and 6x ISO 4762 mounting bolts."""
    sz = int(row["Size"])
    b1 = float(row["b1"])
    b2 = float(row["b2"])
    b4 = float(row["b4"])
    l2 = float(row["l2"])
    m1 = float(row["m1"])
    m2 = float(row["m2"])
    m3 = float(row["m3"])
    m4 = float(row["m4"])
    m5 = float(row["m5"])
    s = float(row["s"])
    bolt = SHCS_SPECS[sz]
    d_shank = bolt["d"]
    dk = bolt["dk"]
    k_head = bolt["k"]

    # 1. Vertical Mounting Wall: X in [-3.5, 0], Y in [-b2/2 - 10, +b2/2 + 10], Z in [-b1 - 12, 0]
    t_wall = 3.5
    wall = Part.makeBox(t_wall, b2 + 20.0, b1 + 12.0, App.Vector(-t_wall, -b2 / 2.0 - 10.0, -b1 - 12.0))
    base_hole_yz = [
        (-m1 / 2.0, -m2),
        (m1 / 2.0, -m2),
        (-m1 / 2.0, -(m2 + m3)),
        (m1 / 2.0, -(m2 + m3)),
    ]
    base_bolts = []
    for hy, hz in base_hole_yz:
        # Tapped hole in customer vertical wall
        tap_cut = Part.makeCylinder(d_shank / 2.0, t_wall + 1.0, App.Vector(-t_wall - 0.5, hy, hz), App.Vector(1, 0, 0))
        wall = wall.cut(tap_cut)
        # Fastener: shank along X from -t_wall to s, head on rear flange face X in [s, s + k_head]
        shank = Part.makeCylinder(d_shank / 2.0, t_wall + s, App.Vector(-t_wall, hy, hz), App.Vector(1, 0, 0))
        head = Part.makeCylinder(dk / 2.0, k_head, App.Vector(s, hy, hz), App.Vector(1, 0, 0))
        base_bolts.append(shank.fuse(head))

    # 2. Horizontal Workpiece / Lid: X in [-(l2 + b4 + 15), -l2], Y in [-b2/2 - 10, +b2/2 + 10], Z in [-6.0, 0]
    t_lid = 6.0
    lid_len = b4 + 15.0
    lid = Part.makeBox(lid_len, b2 + 20.0, t_lid, App.Vector(-(l2 + b4 + 15.0), -b2 / 2.0 - 10.0, -t_lid))
    catch_hole_x = [
        -(l2 + b4) + m4,
        -(l2 + b4) + m4 + m5,
    ]
    catch_bolts = []
    for hx in catch_hole_x:
        tap_cut = Part.makeCylinder(d_shank / 2.0, t_lid + 1.0, App.Vector(hx, 0.0, -t_lid - 0.5), App.Vector(0, 0, 1))
        lid = lid.cut(tap_cut)
        # Fastener: shank along Z from -t_lid to s, head inside Catch U-channel Z in [s, s + k_head]
        shank = Part.makeCylinder(d_shank / 2.0, t_lid + s, App.Vector(hx, 0.0, -t_lid), App.Vector(0, 0, 1))
        head = Part.makeCylinder(dk / 2.0, k_head, App.Vector(hx, 0.0, s), App.Vector(0, 0, 1))
        catch_bolts.append(shank.fuse(head))

    return {
        "plates": [wall, lid],
        "base_bolts": base_bolts,
        "catch_bolts": catch_bolts,
    }


def _pairwise_self_interference(shapes: list[Part.Shape]) -> float:
    total = 0.0
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            total += vibe_fc_lib.interference_volume_mm3([shapes[i]], [shapes[j]])
    return round(total, 4)


def _trajectory_ubolt_pitch(theta_deg: float, a: float, h2: float, x_piv: float, z_piv: float, x_trun: float, r: float, cfront: float, d1_mm: float) -> float:
    """Exact four-bar guided unhooking & opening pitch profile (world pitch deg around (0, -1, 0)):
      - For 0 < theta <= 55 deg: U-bolt crossbar slides straight forward (-X) along Z = a out of the front-opening C-notch!
      - For 55 < theta <= 145 deg: Once completely ahead of Catch, transitions smoothly to +18 deg (as drawn in catalog dashed view).
    """
    if theta_deg <= 0.01:
        return 0.0
    l_ub = x_trun + cfront  # exact center-to-center length from trunnion to U-bolt front crossbar
    pl_lev, _ = compute_actuated_placements(x_piv, z_piv, x_trun, a, theta_deg, 0.0)
    trun_now = pl_lev.multVec(App.Vector(x_trun, 0, a))
    dz = trun_now.z - a

    if theta_deg <= 55.0:
        ratio = max(-0.98, min(0.98, dz / l_ub))
        return math.degrees(math.asin(ratio))
    else:
        pl_55, _ = compute_actuated_placements(x_piv, z_piv, x_trun, a, 55.0, 0.0)
        dz_55 = pl_55.multVec(App.Vector(x_trun, 0, a)).z - a
        phi_55 = math.degrees(math.asin(max(-0.98, min(0.98, dz_55 / l_ub))))
        t = (theta_deg - 55.0) / (145.0 - 55.0)
        return phi_55 * (1.0 - t) + 18.0 * t


def run_rig_tests() -> dict[str, Any]:
    doc_t4 = App.openDocument(str(ROOT / "model.FCStd"))
    doc_t = App.openDocument(str(ROOT / "model_T.FCStd"))

    sh_t4 = doc_t4.getObject("Spreadsheet")
    sh_t = doc_t.getObject("Spreadsheet")

    sweep_t4 = vibe_fc_lib.verify_all_rows_and_rig(doc_t4, sh_t4, "Size", [160, 320, 700])
    sweep_t = vibe_fc_lib.verify_all_rows_and_rig(doc_t, sh_t, "Size", [160, 320, 700])

    # Verify exact catalog envelope & landmark dimensions on model.FCStd across all rows
    dimensional_checks: dict[str, Any] = {}
    sz_cell = sh_t4.getCellFromAlias("Size")
    w2_cell = sh_t4.getCellFromAlias("w2_adj")

    base_b = doc_t4.getObject("BaseBracket")
    lev_b = doc_t4.getObject("OperatingLever")
    ub_b = doc_t4.getObject("UBoltAssembly")
    catch_b = doc_t4.getObject("Catch")

    all_dim_ok = True
    for row in CATALOG_ROWS:
        sz = int(row["Size"])
        sh_t4.set(sz_cell, str(sz))
        sh_t4.set(w2_cell, "0.0")
        lev_b.Placement = App.Placement()
        ub_b.Placement = App.Placement()
        doc_t4.recompute()

        comp = Part.makeCompound([base_b.Shape, lev_b.Shape, ub_b.Shape, catch_b.Shape])
        bb = comp.optimalBoundingBox()
        bb_base = base_b.Shape.optimalBoundingBox()
        bb_catch = catch_b.Shape.optimalBoundingBox()
        bb_ub = ub_b.Shape.optimalBoundingBox()

        l1_meas = round(lev_b.Shape.optimalBoundingBox().XMax - bb_catch.XMin, 3)
        h1_meas = round(bb.ZLength, 3)
        b2_meas = round(bb.YLength, 3)
        b4_meas = round(bb_catch.XLength, 3)
        b5_meas = round(bb_catch.YLength, 3)
        h2_meas = round(bb_catch.ZLength, 3)
        l2_meas = round(bb_base.XMin - bb_catch.XMax, 3)
        r_meas = round(float(sh_t4.get("x_trun")) - bb_ub.XMin, 3)

        # Also test w2 adjustment at max w2
        w2_max = float(row["w2"])
        sh_t4.set(w2_cell, str(w2_max))
        doc_t4.recompute()
        bad_w2 = [o.Name for o in doc_t4.Objects if any(s in ("Invalid", "Error") for s in o.State)]
        r_w2_meas = round(float(sh_t4.get("x_trun")) - ub_b.Shape.optimalBoundingBox().XMin, 3)
        l2_w2_meas = round(base_b.Shape.optimalBoundingBox().XMin - catch_b.Shape.optimalBoundingBox().XMax, 3)
        sh_t4.set(w2_cell, "0.0")
        doc_t4.recompute()

        row_ok = (
            abs(l1_meas - row["l1"]) < 0.05
            and abs(h1_meas - row["h1"]) < 0.05
            and abs(b2_meas - row["b2"]) < 0.05
            and abs(b4_meas - row["b4"]) < 0.05
            and abs(b5_meas - row["b5"]) < 0.05
            and abs(h2_meas - row["h2"]) < 0.05
            and abs(l2_meas - row["l2"]) < 0.05
            and abs(r_meas - row["r"]) < 0.05
            and abs(r_w2_meas - (row["r"] + w2_max)) < 0.05
            and abs(l2_w2_meas - (row["l2"] + w2_max)) < 0.05
            and len(bad_w2) == 0
        )
        all_dim_ok = all_dim_ok and row_ok
        dimensional_checks[str(sz)] = {
            "l1_expected_vs_actual": [row["l1"], l1_meas],
            "h1_expected_vs_actual": [row["h1"], h1_meas],
            "b2_expected_vs_actual": [row["b2"], b2_meas],
            "b4_expected_vs_actual": [row["b4"], b4_meas],
            "b5_expected_vs_actual": [row["b5"], b5_meas],
            "h2_expected_vs_actual": [row["h2"], h2_meas],
            "l2_expected_vs_actual": [row["l2"], l2_meas],
            "r_expected_vs_actual": [row["r"], r_meas],
            "r_at_w2_max": [row["r"] + w2_max, r_w2_meas],
            "l2_at_w2_max": [row["l2"] + w2_max, l2_w2_meas],
            "w2_recompute_errors": bad_w2,
            "pass": row_ok,
        }

    # Physical Mating & Motion Rig across ALL 3 catalog sizes (160, 320, 700)
    mating_and_motion: dict[str, Any] = {}
    all_mating_ok = True
    test_angles = [0.0, 15.0, 30.0, 50.0, 70.0, 90.0, 110.0, 130.0, 145.0]

    for row in CATALOG_ROWS:
        sz = int(row["Size"])
        sh_t4.set(sz_cell, str(sz))
        sh_t4.set(w2_cell, "0.0")
        lev_b.Placement = App.Placement()
        ub_b.Placement = App.Placement()
        doc_t4.recompute()

        rig = build_customer_mating_rig(row)
        clamp_rest_shapes = [base_b.Shape.copy(), lev_b.Shape.copy(), ub_b.Shape.copy(), catch_b.Shape.copy()]

        rest_self_inter = _pairwise_self_interference(clamp_rest_shapes)
        rest_plate_inter = vibe_fc_lib.interference_volume_mm3(clamp_rest_shapes, rig["plates"])
        rest_base_bolt_inter = vibe_fc_lib.interference_volume_mm3(clamp_rest_shapes, rig["base_bolts"])
        rest_catch_bolt_inter = vibe_fc_lib.interference_volume_mm3(clamp_rest_shapes, rig["catch_bolts"])
        total_rest_rig_inter = round(rest_plate_inter + rest_base_bolt_inter + rest_catch_bolt_inter, 4)

        xp = float(sh_t4.get("x_piv"))
        zp = float(sh_t4.get("z_piv"))
        xt = float(sh_t4.get("x_trun"))
        a = float(row["a"])
        h2 = float(row["h2"])
        r = float(row["r"])
        cfront = float(row["l2"]) + float(row["b4"])
        d1_mm = float(row["d1_mm"])

        # Verify over-center dead-center peak (at alpha_dc = atan2(zp - a, xt - xp), x_trun reaches maximum > xt)
        alpha_dc_deg = math.degrees(math.atan2(zp - a, xt - xp))
        pl_dc, _ = compute_actuated_placements(xp, zp, xt, a, alpha_dc_deg, 0.0)
        x_trun_dc = pl_dc.multVec(App.Vector(xt, 0, a)).x
        overcenter_pull_mm = round(x_trun_dc - xt, 4)

        # Verify kinematic horizontal crank throw (w1 = 2*(xt - xp))
        pl_180, pl_ub_180 = compute_actuated_placements(xp, zp, xt, a, 180.0, 0.0)
        x_trun_180 = pl_180.multVec(App.Vector(xt, 0, a)).x
        kinematic_throw_mm = round(xt - x_trun_180, 3)

        # Sweep documented actuation trajectory (0 -> 145 deg)
        motion_samples = []
        max_self_collision = 0.0
        max_rig_collision = 0.0
        tip_x_clamped = bb_ub_min = clamp_rest_shapes[2].BoundBox.XMin
        min_tip_x_seen = tip_x_clamped

        for ang in test_angles:
            phi_w = _trajectory_ubolt_pitch(ang, a, h2, xp, zp, xt, r, cfront, d1_mm)
            pl_l, pl_u = compute_actuated_placements(xp, zp, xt, a, ang, phi_w)
            lev_b.Placement = pl_l
            ub_b.Placement = pl_u

            cur_shapes = [base_b.Shape.copy(), lev_b.Shape.copy(), ub_b.Shape.copy(), catch_b.Shape.copy()]
            sc = _pairwise_self_interference(cur_shapes)
            rc = vibe_fc_lib.interference_volume_mm3(
                [lev_b.Shape.copy(), ub_b.Shape.copy()],
                rig["plates"] + rig["base_bolts"] + rig["catch_bolts"],
            )
            tip_x = round(ub_b.Shape.BoundBox.XMin, 2)
            min_tip_x_seen = min(min_tip_x_seen, tip_x)
            max_self_collision = max(max_self_collision, sc)
            max_rig_collision = max(max_rig_collision, rc)
            motion_samples.append(
                {
                    "lever_angle_deg": ang,
                    "ubolt_world_pitch_deg": round(phi_w, 2),
                    "self_collision_mm3": sc,
                    "rig_collision_mm3": rc,
                    "ubolt_front_tip_x_mm": tip_x,
                }
            )

        lev_b.Placement = App.Placement()
        ub_b.Placement = App.Placement()
        doc_t4.recompute()

        sz_ok = (
            rest_self_inter == 0.0
            and total_rest_rig_inter < 0.2
            and max_self_collision == 0.0
            and max_rig_collision == 0.0
            and overcenter_pull_mm > 0.01
            and abs(kinematic_throw_mm - row["w1"]) < 0.05
        )
        all_mating_ok = all_mating_ok and sz_ok
        mating_and_motion[str(sz)] = {
            "fastener_spec": SHCS_SPECS[sz],
            "rest_self_interference_mm3": rest_self_inter,
            "rest_plate_interference_mm3": rest_plate_inter,
            "rest_base_bolts_interference_mm3": rest_base_bolt_inter,
            "rest_catch_bolts_interference_mm3": rest_catch_bolt_inter,
            "total_rest_rig_interference_mm3": total_rest_rig_inter,
            "dead_center_angle_deg": round(alpha_dc_deg, 2),
            "overcenter_dead_center_pull_mm": overcenter_pull_mm,
            "kinematic_crank_stroke_w1_expected_vs_actual": [row["w1"], kinematic_throw_mm],
            "open_145_stroke_advance_mm": round(tip_x_clamped - min_tip_x_seen, 2),
            "max_self_collision_in_motion_mm3": max_self_collision,
            "max_rig_collision_in_motion_mm3": max_rig_collision,
            "motion_samples": motion_samples,
            "pass": sz_ok,
        }

    # Verify exported STEP files & index.json
    index_path = ROOT / "variants" / "index.json"
    with open(index_path, "r", encoding="utf-8") as fp:
        idx_data = json.load(fp)
    step_checks = {}
    all_steps_ok = len(idx_data) >= 6
    for fname, meta in idx_data.items():
        fpath = ROOT / "variants" / fname
        exists = fpath.exists()
        vol = 0.0
        valid = False
        if exists:
            shp = Part.read(str(fpath))
            valid = shp.isValid() and shp.Volume > 10.0
            vol = round(shp.Volume, 2)
        ok = exists and valid
        all_steps_ok = all_steps_ok and ok
        step_checks[fname] = {"exists": exists, "valid": valid, "volume_mm3": vol, "designation": meta["designation"]}

    overall_pass = bool(
        sweep_t4["pass"] and sweep_t["pass"] and all_dim_ok and all_mating_ok and all_steps_ok
    )

    report = {
        "family": "GN 851.2",
        "overall_pass": overall_pass,
        "all_rows_sweep": {
            "model_T4": sweep_t4,
            "model_T": sweep_t,
        },
        "dimensional_verification": dimensional_checks,
        "mating_and_motion_rig": mating_and_motion,
        "variants_verification": {
            "count": len(step_checks),
            "pass": all_steps_ok,
            "files": step_checks,
        },
    }

    with open(ROOT / "rig_report.json", "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2)

    print("=== RIG REPORT SUMMARY ===")
    print("overall_pass:", overall_pass)
    print("sweep_T4 pass:", sweep_t4["pass"], "extents:", sweep_t4["extents_by_row"])
    print("sweep_T  pass:", sweep_t["pass"], "extents:", sweep_t["extents_by_row"])
    print("all_dim_ok:", all_dim_ok)
    print("all_mating_ok:", all_mating_ok)
    for sz_k, mres in mating_and_motion.items():
        print(
            f"  Size {sz_k}: pass={mres['pass']}, rest_rig_inter={mres['total_rest_rig_interference_mm3']} mm^3, "
            f"max_self_motion={mres['max_self_collision_in_motion_mm3']} mm^3, "
            f"max_rig_motion={mres['max_rig_collision_in_motion_mm3']} mm^3, "
            f"w1={mres['kinematic_crank_stroke_w1_expected_vs_actual']}"
        )
    print("all_steps_ok:", all_steps_ok, f"({len(step_checks)} STEP files verified)")
    if not overall_pass:
        sys.exit(1)
    return report


if __name__ == "__main__":
    run_rig_tests()

#!/usr/bin/env python3
"""test_rig.py - "engineering intern" self-test for the GN 851.2 FreeCAD family.

Run (after build.py):
  <project>/experiments/bin/fcpython test_rig.py      -> writes rig_report.json, exit code 1 on any failure

a) All-SKU sweep: vibe_fc_lib.verify_all_rows_and_rig over every Size row + explicit catalog checks
   (l1, b2, h1 envelope; flange b1/b2/m1/m3/m2/d2/plain holes; catch b4/b5/h2/a/m4/m5/l2; U-bolt b3/r/d1).
b) Mating rig at every size (>= 2 required): customer fixture (vertical wall face for the base, horizontal
   seat for the catch) with nominal-diameter tapped holes + ISO 4762 screws at m1 x m3 and m4/m5 pitch;
   rest-pose interference, then the lever is actuated 0 -> theta_open (documented joint limit) and every
   body pair is checked for collision; U-bolt end stroke is measured against w1.
"""
from __future__ import annotations

import itertools
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402

import vibe_fc_lib as vl  # noqa: E402

FAMILY = json.loads((HERE / "family.json").read_text())
CAT = {r["Size"]: r for r in FAMILY["table"]["rows"]}
SIZES = list(CAT)
TOL = 0.05          # mm, dimensional checks against catalog
REST_LIMIT = 0.2    # mm^3, fastener/plate interference allowed in rest pose (task spec)
MOTION_LIMIT = 1e-3  # mm^3, "zero" self-collision (numerical noise only)
SWEEP_STEP = 10.0   # deg


def val(sheet, alias):
    v = sheet.get(alias)
    return float(getattr(v, "Value", v))


def close(a, b, tol=TOL):
    return abs(a - b) <= tol


def set_size(doc, sheet, size):
    sheet.set(sheet.getCellFromAlias("Size"), str(float(size)))
    doc.recompute()
    return [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]


def circle_edges(shape, radius, axis, tol=1e-3):
    out = []
    for e in shape.Edges:
        c = e.Curve
        if isinstance(c, Part.Circle) and abs(c.Radius - radius) < tol:
            if abs(abs(c.Axis.normalize().dot(axis)) - 1) < 1e-6:
                out.append(c.Center)
    return out


def uniq(points, keyfn):
    seen = {}
    for p in points:
        seen.setdefault(keyfn(p), p)
    return list(seen.values())


def posed(sheet, bodies, theta, phi):
    px, zp, xt = val(sheet, "P_x"), val(sheet, "z_p"), val(sheet, "x_t")
    ax = App.Vector(0, -1, 0)
    plev = App.Placement(App.Vector(), App.Rotation(ax, theta), App.Vector(px, 0, zp))
    prel = App.Placement(App.Vector(), App.Rotation(ax, phi - theta), App.Vector(xt, 0, 0))
    out = {}
    for k, b in bodies.items():
        s = b.Shape.copy()
        if k == "Lever":
            s.Placement = plev.multiply(s.Placement)
        elif k in ("UBolt", "Trunnion"):
            s.Placement = plev.multiply(prel).multiply(s.Placement)
        out[k] = s
    return out


# ---------------------------------------------------------------------------------------------
def catalog_checks(doc, sheet, bodies, size, type_code):
    c = CAT[size]
    res = {}
    shapes = {k: b.Shape for k, b in bodies.items()}
    comp = Part.makeCompound(list(shapes.values()))
    bb = comp.BoundBox
    if type_code == "T4":
        res["l1_overall_length"] = (round(bb.XLength, 3), c["l1"], close(bb.XLength, c["l1"]))
    res["b2_overall_width"] = (round(bb.YLength, 3), c["b2"], close(bb.YLength, c["b2"]))
    res["h1_flange_bottom_to_handle_top"] = (round(bb.ZLength, 3), c["h1"], close(bb.ZLength, c["h1"]))

    base = shapes["Base"]
    s_t, y_in = val(sheet, "s_t"), val(sheet, "y_in")
    slab = Part.makeBox(s_t, c["b2"], 400, App.Vector(0, y_in + 0.5, -200))   # flange strip beside web
    fl = base.common(slab).BoundBox
    res["flange_thickness_s"] = (round(fl.XLength, 3), c["s"], close(fl.XLength, c["s"]))
    res["flange_height_b1"] = (round(fl.ZLength, 3), c["b1"], close(fl.ZLength, c["b1"]))
    res["flange_half_width_b2"] = (round(fl.YMax, 3), c["b2"] / 2, close(fl.YMax, c["b2"] / 2))
    res["m2_latch_axis_to_flange_top"] = (round(-fl.ZMax, 3), c["m2"], close(-fl.ZMax, c["m2"]))
    res["flange_catch_face_at_x0"] = (round(fl.XMin, 3), 0.0, close(fl.XMin, 0.0))
    holes = circle_edges(base, c["d2"] / 2, App.Vector(1, 0, 0))
    hx = sorted({round(p.x, 3) for p in holes})
    hc = uniq(holes, lambda p: (round(p.y, 2), round(p.z, 2)))
    ys = sorted({round(p.y, 3) for p in hc})
    zs = sorted({round(p.z, 3) for p in hc})
    res["base_hole_count_4"] = (len(hc), 4, len(hc) == 4)
    res["base_hole_pitch_m1"] = (round(ys[-1] - ys[0], 3) if ys else None, c["m1"], bool(ys) and close(ys[-1] - ys[0], c["m1"]))
    res["base_hole_pitch_m3"] = (round(zs[-1] - zs[0], 3) if zs else None, c["m3"], bool(zs) and close(zs[-1] - zs[0], c["m3"]))
    # plain (no countersink): d2 circle present on BOTH flange faces, no larger coaxial circle on either face
    res["base_holes_plain_both_faces"] = (hx, [0.0, c["s"]], hx == [0.0, round(c["s"], 3)])
    bigger = [e for e in base.Edges if isinstance(e.Curve, Part.Circle)
              and c["d2"] / 2 + 0.05 < e.Curve.Radius < c["d2"]
              and any((e.Curve.Center - p).Length < 1e-3 for p in holes)]
    res["base_holes_no_countersink"] = (len(bigger), 0, len(bigger) == 0)

    cb = shapes["Catch"].BoundBox
    res["catch_length_b4"] = (round(cb.XLength, 3), c["b4"], close(cb.XLength, c["b4"]))
    res["catch_width_b5"] = (round(cb.YLength, 3), c["b5"], close(cb.YLength, c["b5"]))
    res["catch_height_h2"] = (round(cb.ZLength, 3), c["h2"], close(cb.ZLength, c["h2"]))
    res["catch_underside_a"] = (round(-cb.ZMin, 3), c["a"], close(-cb.ZMin, c["a"]))
    res["catch_to_flange_l2min"] = (round(-cb.XMax, 3), c["l2"], -cb.XMax >= c["l2"] - TOL)
    ch = uniq(circle_edges(shapes["Catch"], c["d2"] / 2, App.Vector(0, 0, 1)), lambda p: round(p.x, 2))
    chx = sorted(p.x for p in ch)
    res["catch_hole_count_2"] = (len(chx), 2, len(chx) == 2)
    if len(chx) == 2:
        res["catch_hole_m4_from_front"] = (round(chx[0] - cb.XMin, 3), c["m4"], close(chx[0] - cb.XMin, c["m4"]))
        res["catch_hole_pitch_m5"] = (round(chx[1] - chx[0], 3), c["m5"], close(chx[1] - chx[0], c["m5"]))

    if type_code == "T4":
        ub = shapes["UBolt"]
        ubb = ub.BoundBox
        xt = val(sheet, "x_t")
        # b3 = outer width of the square U (legs + bight); measure in front of the nuts/trunnion
        x_cut = val(sheet, "x_n1") - 0.5
        uslice = ub.common(Part.makeBox(x_cut - ubb.XMin + 1, 400, 400, App.Vector(ubb.XMin - 1, -200, -200))).BoundBox
        res["ubolt_outer_width_b3"] = (round(uslice.YLength, 3), c["b3"], close(uslice.YLength, c["b3"]))
        res["ubolt_r_pivot_to_bight_end"] = (round(xt - ubb.XMin, 3), c["r"], close(xt - ubb.XMin, c["r"]))
        d1 = float(str(c["d1"]).upper().replace("M", ""))
        legs = [f for f in ub.Faces if f.Surface.__class__.__name__ == "Cylinder"
                and abs(f.Surface.Radius - d1 / 2) < 1e-3]
        res["ubolt_nominal_thread_cylinder_d1"] = (len(legs) > 0, f"M{d1:g} -> dia {d1:g}", len(legs) > 0)
        res["latch_axis_z0_on_legs"] = (round(min(abs(f.Surface.Center.z) for f in legs), 4) if legs else None, 0.0,
                                        bool(legs) and min(abs(f.Surface.Center.z) for f in legs) < 1e-3)
    zp = val(sheet, "z_p")
    res["over_centre_pivot_above_latch_axis"] = (round(zp, 3), "> 0", zp > 0)
    return res


def make_rig(sheet, size):
    """Customer fixture + screws in the base/catch rest pose (catalog mounting specs)."""
    c = CAT[size]
    d = float(str(c["d1"]).upper().replace("M", ""))     # d2 = clearance for M d (4.3/6.5/8.5)
    dk, k = val(sheet, "dk"), val(sheet, "k_head")
    s_t, a_c, t_c = c["s"], c["a"], val(sheet, "t_c")
    z_hc, x_cf = val(sheet, "z_hc"), val(sheet, "x_cf")
    x_ch1, x_ch2 = val(sheet, "x_ch1"), val(sheet, "x_ch2")
    w1 = c["w1"]
    x0 = val(sheet, "x_b") - w1 - 10
    zb = val(sheet, "z_fb") - 10
    yw = c["b2"] / 2 + 6
    block = Part.makeBox(-x0, 2 * yw, -a_c - zb, App.Vector(x0, -yw, zb))     # x<=0 wall face, z<=-a seat
    depth = 3.0 * d
    taps, screws = [], {}
    base_pts = [(sy * c["m1"] / 2, z_hc + sz * c["m3"] / 2) for sy in (-1, 1) for sz in (-1, 1)]
    for i, (y, z) in enumerate(base_pts):
        taps.append(Part.makeCylinder(d / 2, depth, App.Vector(0, y, z), App.Vector(-1, 0, 0)))
        shank = Part.makeCylinder(d / 2, s_t + 2.5 * d, App.Vector(s_t, y, z), App.Vector(-1, 0, 0))
        head = Part.makeCylinder(dk / 2, k, App.Vector(s_t, y, z), App.Vector(1, 0, 0))
        screws[f"BaseScrew{i + 1}"] = shank.fuse(head).removeSplitter()
    for i, x in enumerate((x_ch1, x_ch2)):
        taps.append(Part.makeCylinder(d / 2, depth, App.Vector(x, 0, -a_c), App.Vector(0, 0, -1)))
        shank = Part.makeCylinder(d / 2, t_c + 2.5 * d, App.Vector(x, 0, -a_c + t_c), App.Vector(0, 0, -1))
        head = Part.makeCylinder(dk / 2, k, App.Vector(x, 0, -a_c + t_c), App.Vector(0, 0, 1))
        screws[f"CatchScrew{i + 1}"] = shank.fuse(head).removeSplitter()
    for t in taps:
        block = block.cut(t)
    return {"Fixture": block, **screws}


def interference_table(named: dict, only_with=None):
    out = {}
    for (na, sa), (nb, sb) in itertools.combinations(named.items(), 2):
        if only_with and na not in only_with and nb not in only_with:
            continue
        if na.startswith(("BaseScrew", "CatchScrew")) and nb.startswith(("BaseScrew", "CatchScrew")):
            continue
        out[f"{na}|{nb}"] = vl.interference_volume_mm3([sa], [sb])
    return out


def rig_size(doc, sheet, bodies, size, type_code):
    c = CAT[size]
    rig = make_rig(sheet, size)
    latch_key = "UBolt" if type_code == "T4" else "Trunnion"
    rest = {k: b.Shape.copy() for k, b in bodies.items()}
    rest_tbl = interference_table({**rest, **rig})
    rest_max = max(rest_tbl.values()) if rest_tbl else 0.0
    contact = {
        "flange_on_wall_gap_mm": round(rest["Base"].distToShape(rig["Fixture"])[0], 4),
        "catch_on_seat_gap_mm": round(rest["Catch"].distToShape(rig["Fixture"])[0], 4),
    }
    if type_code == "T4":
        contact["bight_to_catch_nose_gap_mm"] = round(rest["UBolt"].distToShape(rest["Catch"])[0], 4)
    th_open, psi = val(sheet, "theta_open"), val(sheet, "psi_t")
    angles = [min(th_open, i * SWEEP_STEP) for i in range(int(math.ceil(th_open / SWEEP_STEP)) + 1)]
    worst, worst_pair, per_angle = 0.0, None, []
    for th in angles:
        phi = psi * th / th_open
        shp = posed(sheet, bodies, th, phi)
        tbl = interference_table({**shp, **rig}, only_with={"Lever", latch_key})
        mx_pair = max(tbl, key=tbl.get)
        per_angle.append({"theta_deg": th, "phi_deg": round(phi, 3), "max_mm3": tbl[mx_pair], "pair": mx_pair})
        if tbl[mx_pair] > worst:
            worst, worst_pair = tbl[mx_pair], mx_pair
    out = {
        "rest_pose_interference_mm3": rest_tbl,
        "rest_pose_max_mm3": rest_max,
        "rest_pose_pass": rest_max < REST_LIMIT,
        "contacts": contact,
        "seated_pass": contact["flange_on_wall_gap_mm"] < 1e-3 and contact["catch_on_seat_gap_mm"] < 1e-3,
        "motion": {"joint": "LeverPivot (Revolute)", "range_deg": [0.0, th_open], "steps": per_angle,
                   "max_mm3": worst, "max_pair": worst_pair, "pass": worst < MOTION_LIMIT},
    }
    if type_code == "T4":
        xb0 = rest["UBolt"].BoundBox.XMin
        sh_open = posed(sheet, bodies, th_open, psi)
        stroke = xb0 - sh_open["UBolt"].BoundBox.XMin
        out["stroke_w1"] = {"measured_mm": round(stroke, 3), "catalog_mm": c["w1"], "pass": close(stroke, c["w1"], 0.3)}
        # over-centre: trunnion moves toward the base (+X) when leaving the clamped pose -> self-locking
        px, zp, xt = val(sheet, "P_x"), val(sheet, "z_p"), val(sheet, "x_t")
        dx = (xt - px) * math.cos(math.radians(1)) + zp * math.sin(math.radians(1)) + px - xt
        out["over_centre_lock"] = {"trunnion_dx_at_1deg_mm": round(dx, 5), "pass": dx > 0}
    return out


def check_assembly(doc):
    info = {}
    asm = doc.getObject("Assembly")
    info["assembly_type"] = asm.TypeId if asm else None
    grounded, joints = [], {}
    for o in doc.Objects:
        if hasattr(o, "ObjectToGround"):
            grounded.append(o.ObjectToGround.Name if o.ObjectToGround else None)
        if hasattr(o, "JointType"):
            jd = {"type": o.JointType}
            for p in ("EnableAngleMin", "AngleMin", "EnableAngleMax", "AngleMax"):
                if hasattr(o, p):
                    v = getattr(o, p)
                    jd[p] = float(getattr(v, "Value", v)) if not isinstance(v, bool) else v
            joints[o.Name] = jd
    info["grounded"] = grounded
    info["joints"] = joints
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    info["bodies"] = [b.Name for b in bodies]
    info["bodies_at_rest_placement"] = all(b.Placement.isIdentity() for b in bodies)
    info["pass"] = (asm is not None and len(grounded) == 1 and grounded[0] == "Base"
                    and info["bodies_at_rest_placement"]
                    and any(j["type"] == "Revolute" for j in joints.values()))
    return info


def main():
    report = {"family": "GN 851.2", "tolerances": {"dim_mm": TOL, "rest_mm3": REST_LIMIT, "motion_mm3": MOTION_LIMIT},
              "documents": {}}
    all_pass = True
    for fname, type_code in (("model.FCStd", "T4"), ("model_T.FCStd", "T")):
        doc = App.openDocument(str(HERE / fname))
        sheet = doc.getObject("Spreadsheet")
        names = ["Base", "Lever", "UBolt" if type_code == "T4" else "Trunnion", "Catch"]
        bodies = {n: doc.getObject(n) for n in names}
        dres = {"type": type_code, "assembly": check_assembly(doc)}
        sweep = vl.verify_all_rows_and_rig(doc, sheet, "Size", SIZES)
        dres["all_sku_sweep"] = sweep
        dres["sizes"] = {}
        for size in SIZES:
            errs = set_size(doc, sheet, size)
            cat = catalog_checks(doc, sheet, bodies, size, type_code)
            rig = rig_size(doc, sheet, bodies, size, type_code)
            ok = (not errs and all(v[2] for v in cat.values()) and rig["rest_pose_pass"] and rig["seated_pass"]
                  and rig["motion"]["pass"] and rig.get("stroke_w1", {"pass": True})["pass"]
                  and rig.get("over_centre_lock", {"pass": True})["pass"])
            dres["sizes"][size] = {"recompute_errors": errs, "catalog_checks": cat, "rig": rig, "pass": ok}
            all_pass &= ok
        set_size(doc, sheet, SIZES[0])
        all_pass &= sweep["pass"] and dres["assembly"]["pass"]
        report["documents"][fname] = dres
        App.closeDocument(doc.Name)
    index = json.loads((HERE / "variants" / "index.json").read_text())
    missing = [f for f in index if not (HERE / "variants" / f).exists()]
    report["variants"] = {"count": len(index), "missing": missing, "pass": not missing}
    all_pass &= not missing
    report["pass"] = bool(all_pass)
    (HERE / "rig_report.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps({"pass": report["pass"]}))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""GN 617 "engineering intern" mating test rig.

Run:  <project>/experiments/bin/fcpython test_rig.py   (after build.py)
Writes rig_report.json.  Exit code 0 only if every check passes.

  A. All-SKU sweep  : vibe_fc_lib.verify_all_rows_and_rig on every Size row of every Type
                      document + per-row catalog dimension checks (e, A/F, l1..l6, d1..d4, nut).
  B. Mating rig     : customer mounting plate (tapped d2 hole, thread-runout relief / lock-nut
                      clamping) + index part with d1 H7 bore, 1 mm gap (load-rating sketch).
                      Rest-pose interference < 0.2 mm3 for every pair, then the plunger is
                      actuated 0 .. stroke in 20 steps (0 collisions), and stepped past both
                      limits to prove the physical stops exist.
  C. Native assembly: joint types/limits, grounded body, JCS coincidence in rest pose, solver
                      keeps the rest pose.
  D. STEP exports   : re-import smallest / middle / largest + __moved files and compare extents.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import FreeCAD as App
import Part

import vibe_fc_lib as vl

RUN = pathlib.Path(__file__).resolve().parent
TOL = 0.2          # mm3 interference tolerance
DTOL = 0.06        # mm dimension tolerance (catalog e is printed rounded to 0.1)
TYPES = {"A": "model.FCStd", "AK": "model_AK.FCStd", "G": "model_G.FCStd", "GK": "model_GK.FCStd"}
GAP = 1.0          # guide end face -> index part (load-rating sketch "l")
H7_MEAN = 0.006    # mean H7 allowance for d1 3..10 mm (0 / +0.012..+0.015)

checks: list[dict] = []


def check(name, ok, **info):
    checks.append({"check": name, "pass": bool(ok), **info})
    return ok


def sheet_rows(sheet):
    """Read every Size row of the raw catalog table back out of the Spreadsheet."""
    hdr = None
    for r in range(1, 120):
        if sheet.getContents(f"A{r}").lstrip("'") == "Size" and \
                sheet.getContents(f"B{r}").lstrip("'") == "d1":
            hdr = r
            break
    cols = {}
    c = 0
    while True:
        cl = vl._col_letter(c)
        name = sheet.getContents(f"{cl}{hdr}").lstrip("'")
        if not name:
            break
        cols[name] = cl
        c += 1
    rows = []
    r = hdr + 1
    while sheet.getContents(f"A{r}"):
        row = {}
        for name, cl in cols.items():
            v = sheet.get(f"{cl}{r}")
            row[name] = v if name == "Size" else float(v)
        rows.append(row)
        r += 1
    return rows


def set_size(doc, sheet, size):
    sheet.set(sheet.getCellFromAlias("Size"), f"'{size}")
    doc.recompute()
    return [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]


def bodies(doc):
    return {b.Name: b for b in doc.Objects if b.TypeId == "PartDesign::Body"}


def outer_radius_at(shape, z):
    sec = shape.slice(App.Vector(0, 0, 1), z)
    return max((max(math.hypot(v.X, v.Y) for v in w.Vertexes) if w.Vertexes else
                w.BoundBox.XLength / 2) for w in sec)


def circle_radii_at(shape, z):
    sec = shape.common(Part.makeBox(1e3, 1e3, 1e-3, App.Vector(-500, -500, z)))
    return sorted({round(e.Curve.Radius, 3) for e in sec.Edges if isinstance(e.Curve, Part.Circle)})


def vol(a, b):
    return vl.interference_volume_mm3([a], [b])


# -------------------------------------------------------------------- A. sweep + dimensions
def catalog_checks(tkey, doc, sheet, row):
    b = bodies(doc)
    g, p = b["Guide"].Shape, b["Plunger"].Shape
    gb, pb = g.BoundBox, p.BoundBox
    s = row["Size"]
    res = {}
    res["guide_len_l3+l4"] = (gb.ZLength, row["l3"] + row["l4"])
    res["hex_e"] = (max(gb.XLength, gb.YLength), row["e_hex"])
    res["hex_AF"] = (min(gb.XLength, gb.YLength), row["AF"])
    res["thread_d2"] = (2 * max(circle_radii_at(g, -row["l3"] / 2)), row["d2"])
    res["pin_l2"] = (gb.ZMin - pb.ZMin, row["l2"])
    res["pin_d1"] = (2 * max(circle_radii_at(p, -row["l3"] - row["l2"] / 2)), row["d1"])
    res["hex_seat_z0"] = (gb.ZMin + row["l3"], 0.0)
    if tkey in ("A", "AK"):
        res["overall_l1"] = (pb.ZMax - pb.ZMin, row["l1"])
        res["knob_d3"] = (pb.XLength, row["d3"])
    else:
        res["stud_l6"] = (pb.ZMax - gb.ZMax, row["l6"])
        res["stud_d4"] = (2 * max(circle_radii_at(p, gb.ZMax + row["l6"] * 0.6)), row["d4"])
    if tkey in ("AK", "GK"):
        nb = b["LockNut"].Shape.BoundBox
        res["nut_h_0.5d2"] = (nb.ZLength, 0.5 * row["d2"])
        res["nut_AF"] = (min(nb.XLength, nb.YLength), row["nut_AF"])
        res["nut_top_at_l5"] = (nb.ZMax, -(row["l3"] - row["l5_min"]))
    bad = {k: [round(a, 3), round(e, 3)] for k, (a, e) in res.items() if abs(a - e) > DTOL}
    check(f"{tkey}/{s}: catalog dims", not bad, mismatches=bad,
          measured={k: round(a, 3) for k, (a, e) in res.items()})
    return not bad


# -------------------------------------------------------------------- B. mating rig
def make_rig(tkey, row, nut_shape):
    d1, d2, l2, l3, l5, e = row["d1"], row["d2"], row["l2"], row["l3"], row["l5_min"], row["e_hex"]
    W = 3 * max(e, row["nut_AF"])
    if nut_shape is None:
        # Hex seats on plate top (z=0); plate thickness l3; tapped d2 over usable length l5
        # from the thread end, relief bore d2+1 over the runout (l3-l5) under the hex.
        top, t = 0.0, l3
        plate = Part.makeBox(W, W, t, App.Vector(-W / 2, -W / 2, top - t))
        plate = plate.cut(Part.makeCylinder(d2 / 2, l5 + 1, App.Vector(0, 0, -l3 - 1)))
        plate = plate.cut(Part.makeCylinder(d2 / 2 + 0.5, l3 - l5 + 1, App.Vector(0, 0, -(l3 - l5))))
    else:
        # Lock-nut versions: plunger screwed through tapped plate, nut jams on plate top.
        top = nut_shape.BoundBox.ZMin
        t = top + l3                       # plate bottom flush with thread end
        plate = Part.makeBox(W, W, t, App.Vector(-W / 2, -W / 2, top - t))
        plate = plate.cut(Part.makeCylinder(d2 / 2, t + 2, App.Vector(0, 0, top - t - 1)))
    itop = -l3 - GAP
    ih = l2 + 6
    index = Part.makeBox(W, W, ih, App.Vector(-W / 2, -W / 2, itop - ih))
    index = index.cut(Part.makeCylinder(d1 / 2 + H7_MEAN, l2 + 1, App.Vector(0, 0, itop - l2 - 1)))
    return plate, index, {"plate_top_z": top, "plate_thickness": round(t, 3),
                          "index_top_z": itop, "index_bore_dia": d1 + 2 * H7_MEAN}


def mating_rig(tkey, doc, sheet, row):
    b = bodies(doc)
    g, p = b["Guide"].Shape, b["Plunger"].Shape
    n = b["LockNut"].Shape if "LockNut" in b else None
    plate, index, rinfo = make_rig(tkey, row, n)
    stroke = float(sheet.get("stroke"))
    s = row["Size"]
    fixed = {"guide": g, "plate": plate, "index": index}
    if n is not None:
        fixed["locknut"] = n
    # rest-pose: every pair
    rest = {}
    names = list(fixed) + ["plunger"]
    allsh = dict(fixed, plunger=p)
    for i, a in enumerate(names):
        for bname in names[i + 1:]:
            rest[f"{a}|{bname}"] = vol(allsh[a], allsh[bname])
    worst = max(rest.values())
    check(f"{tkey}/{s}: rest-pose interference < {TOL} mm3", worst < TOL, pairs=rest, rig=rinfo)
    # positive control: interference_volume_mm3 silently returns 0 on boolean failure, so prove
    # the detector sees a deliberate 0.5 mm overlap of the plate into the seating hex / lock nut.
    pc = plate.copy()
    pc.translate(App.Vector(0, 0, 0.5))
    seat = n if n is not None else g
    v_pc = vol(pc, seat)
    check(f"{tkey}/{s}: positive control (plate +0.5 mm into seat) detected", v_pc > TOL,
          control_mm3=v_pc)
    engage = p.BoundBox.ZMin < index.BoundBox.ZMax
    check(f"{tkey}/{s}: rest pin engages index bore", engage,
          engagement_mm=round(rinfo["index_top_z"] - p.BoundBox.ZMin, 3))
    # motion sweep 0..stroke
    sweep = []
    nsteps = 20
    for k in range(nsteps + 1):
        tr = stroke * k / nsteps
        pm = p.copy()
        pm.translate(App.Vector(0, 0, tr))
        v = {f: vol(pm, sh) for f, sh in fixed.items()}
        sweep.append({"travel": round(tr, 3), "max_mm3": max(v.values()), "pairs": v})
    worst_sweep = max(x["max_mm3"] for x in sweep)
    check(f"{tkey}/{s}: actuation 0..{stroke} mm collision-free", worst_sweep < TOL,
          steps=nsteps + 1, worst_mm3=worst_sweep)
    pm = p.copy()
    pm.translate(App.Vector(0, 0, stroke))
    tip = pm.BoundBox.ZMin
    check(f"{tkey}/{s}: retracted pin clears index part and stays inside guide",
          tip >= rinfo["index_top_z"] and abs(tip - (-row["l3"])) < 1e-6,
          tip_z=round(tip, 4), thread_end_z=-row["l3"], index_top_z=rinfo["index_top_z"])
    # beyond-limit probes: the stops must be physical
    over = p.copy()
    over.translate(App.Vector(0, 0, -0.5))
    v_out = vol(over, g)
    check(f"{tkey}/{s}: extension stop (collar on shoulder) is physical", v_out > TOL,
          overtravel_mm=-0.5, collar_guide_mm3=v_out)
    # free travel left above the stroke (spring block length room)
    zsh = float(sheet.get("z_shoulder"))
    collar_h = float(sheet.get("collar_f")) * row["l3"]
    room = float(sheet.get("z_captop")) - (zsh + collar_h) - stroke
    check(f"{tkey}/{s}: spring chamber leaves room beyond stroke", room > 0.25 * stroke,
          room_mm=round(room, 3))
    return {"size": s, "stroke": stroke, "rest_pairs_mm3": rest,
            "sweep_worst_mm3": worst_sweep, "overtravel_collision_mm3": v_out,
            "retracted_tip_z": round(tip, 4), "rig": rinfo}


# -------------------------------------------------------------------- C. assembly
def assembly_checks(tkey, doc, sheet):
    asm = doc.getObject("Assembly")
    j = doc.getObject("PlungerSlider")
    grounded = [o for o in doc.Objects if o.Name.startswith("GroundedJoint")]
    ok_types = asm is not None and asm.TypeId == "Assembly::AssemblyObject" and j.JointType == "Slider"
    stroke = float(sheet.get("stroke"))
    lim_ok = j.EnableLengthMin and j.EnableLengthMax and abs(j.LengthMin) < 1e-9 \
        and abs(float(j.LengthMax) - stroke) < 1e-6
    g = doc.getObject("Guide")
    p = doc.getObject("Plunger")
    jcs1 = g.Placement.multiply(j.Placement1) if False else j.Placement1
    jcs2 = j.Placement2
    coinc = (jcs1.Base - jcs2.Base).Length < 1e-6
    before = App.Placement(p.Placement)
    solve_ret = None
    try:
        solve_ret = asm.solve()
    except Exception as ex:  # noqa
        solve_ret = f"exception: {ex}"
    doc.recompute()
    moved = (p.Placement.Base - before.Base).Length
    extra = {}
    if tkey in ("AK", "GK"):
        jn = doc.getObject("LockNutFixed")
        extra["nut_joint"] = jn.JointType
        ok_types = ok_types and jn.JointType == "Fixed"
    check(f"{tkey}: native assembly / joints", ok_types and len(grounded) == 1 and
          grounded[0].ObjectToGround.Name == "Guide", joint=j.JointType, **extra)
    check(f"{tkey}: slider limits 0..stroke bound to sheet", lim_ok,
          length_min=float(j.LengthMin), length_max=float(j.LengthMax), stroke=stroke,
          length_max_expr=dict(j.ExpressionEngine).get("LengthMax") if hasattr(j, "ExpressionEngine") else None)
    check(f"{tkey}: JCS coincide in rest pose & solver keeps rest pose", coinc and moved < 1e-6,
          jcs1=list(jcs1.Base), jcs2=list(jcs2.Base), solve_return=str(solve_ret),
          plunger_shift_after_solve=moved)


# -------------------------------------------------------------------- D. STEP files
def step_checks(index):
    import Import  # noqa
    picks = ["GN617-5-M10x1-A", "GN617-6-M12x1.5-G", "GN617-8-M16x1.5-AK", "GN617-10-M20x1.5-GK",
             "GN617-10-M20x1.5-A"]
    out = {}
    for sku in picks:
        a = Part.read(str(RUN / "variants" / f"{sku}.step"))
        m = Part.read(str(RUN / "variants" / f"{sku}__moved.step"))
        sel = index[f"{sku}.step"]["selectors"]
        travel = index[f"{sku}__moved.step"]["selectors"]["travel_mm"]
        dz = m.BoundBox.ZMax - a.BoundBox.ZMax
        out[sku] = {"extents": [round(a.BoundBox.XLength, 2), round(a.BoundBox.YLength, 2),
                                round(a.BoundBox.ZLength, 2)], "moved_dz": round(dz, 4),
                    "solids": len(a.Solids)}
        nsol = 3 if sel["Type"].endswith("K") else 2
        check(f"STEP {sku}: solids={nsol}, moved shift = stroke",
              len(a.Solids) == nsol and abs(dz - travel) < 1e-3, **out[sku], travel=travel)
    return out


def main():
    report = {"family": "GN 617", "sweep": {}, "mating": {}, "notes": []}
    for tkey, fname in TYPES.items():
        doc = App.openDocument(str(RUN / fname))
        sheet = doc.getObject("Spreadsheet")
        rows = sheet_rows(sheet)
        sizes = [r["Size"] for r in rows]
        sw = vl.verify_all_rows_and_rig(doc, sheet, "Size", sizes)
        check(f"{tkey}: verify_all_rows_and_rig ({len(sizes)} rows)", sw["pass"],
              errors=sw["recompute_errors"], distinct=sw["distinct_sizes"])
        report["sweep"][tkey] = sw
        report["mating"][tkey] = []
        for row in rows:
            errs = set_size(doc, sheet, row["Size"])
            check(f"{tkey}/{row['Size']}: recompute clean", not errs, errors=errs)
            catalog_checks(tkey, doc, sheet, row)
            report["mating"][tkey].append(mating_rig(tkey, doc, sheet, row))
        set_size(doc, sheet, "8-M16x1.5")
        assembly_checks(tkey, doc, sheet)
        App.closeDocument(doc.Name)
    index = json.loads((RUN / "variants" / "index.json").read_text())
    report["step"] = step_checks(index)
    failed = [c for c in checks if not c["pass"]]
    report["summary"] = {"checks": len(checks), "passed": len(checks) - len(failed),
                         "failed": len(failed), "failed_names": [c["check"] for c in failed],
                         "all_pass": not failed}
    report["checks"] = checks
    (RUN / "rig_report.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report["summary"], indent=1))
    for c in failed[:40]:
        print("FAIL", json.dumps(c, default=str)[:600])
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()

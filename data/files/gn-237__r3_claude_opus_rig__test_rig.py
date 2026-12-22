#!/usr/bin/env python3
"""GN 237 "engineering intern" mating test rig.

Run:  <project>/experiments/bin/fcpython test_rig.py   (after build.py)

a) All-SKU sweep of model_A.FCStd / model_C.FCStd: vibe_fc_lib.verify_all_rows_and_rig + per-row
   catalog checks (bounding boxes l1 x l2 x h1(+l4), folded stack h4, pitches m1/m2, d2/d3,
   countersink side, joint frame on pin axis, assembly solve keeps rest pose).
b) Mating rig at 2 catalog sizes per Type: customer plates with tapped holes + DIN 7991
   countersunk screws (A) or clearance-holed plates over the studs (C); interference at rest
   pose < 0.2 mm^3; actuate moving leaf over its documented range -> 0 self-collision.
Writes rig_report.json; exit code 1 if any required check fails.
"""
import json
import math
import pathlib
import sys

import FreeCAD as App
import Part

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
import vibe_fc_lib as vfl  # noqa: E402
import build  # noqa: E402  (catalog rows + angle limits = single source of truth)

TOL = 0.02          # mm, bounding-box tolerance
VOL_TOL = 0.2       # mm^3, allowed interference
Y = App.Vector(0, 1, 0)
report = {"checks": [], "sweep": {}, "rig": {}, "motion": {}}
failures = []


def check(name, ok, **info):
    report["checks"].append(dict(name=name, ok=bool(ok), **info))
    if not ok:
        failures.append(name)
        print("FAIL", name, info)
    return ok


def sv(sh, al):
    return float(sh.get(al))


def rotated(shape, h3, theta):
    s = shape.copy()
    if theta:
        s.rotate(App.Vector(0, 0, -h3), Y, theta)
    return s


def first_material_radius(shape, x, y, z, rmax):
    r = 0.0
    while r < rmax:
        if shape.isInside(App.Vector(x + r, y, z), 1e-7, True):
            return round(r, 2)
        r += 0.02
    return None


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))


def cyl(r, z0, z1, x, y):
    return Part.makeCylinder(r, z1 - z0, App.Vector(x, y, z0), App.Vector(0, 0, 1))


def din7991(d, dk, z_head, z_tip, x, y):
    """Countersunk screw: 90deg cone (dk at z_head -> d) + shank d up to z_tip (+Z direction)."""
    hk = (dk - d) / 2.0
    head = Part.makeCone(dk / 2, d / 2, hk, App.Vector(x, y, z_head), App.Vector(0, 0, 1))
    shank = cyl(d / 2, z_head + hk, z_tip, x, y)
    return head.fuse(shank).removeSplitter()


# --------------------------------------------------------------------------- (a) sweep
def sweep(type_code):
    doc = App.openDocument(str(HERE / f"model_{type_code}.FCStd"))
    sh = doc.getObject("Spreadsheet")
    fx, mv = doc.getObject("FixedLeaf"), doc.getObject("MovingLeaf")
    asm, joint = doc.getObject("Assembly"), doc.getObject("HingeRevolute")
    rows = [r for r in build.CAT_ROWS if type_code == "A" or r["d1_nom"] > 0]
    sizes = [r["Size"] for r in rows]

    lib = vfl.verify_all_rows_and_rig(doc, sh, "Size", sizes)
    report["sweep"][f"vibe_fc_lib_{type_code}"] = lib
    check(f"{type_code}: vibe_fc_lib sweep 0 recompute errors / distinct sizes", lib["pass"],
          errors=lib["recompute_errors"])

    cell = sh.getCellFromAlias("Size")
    per_row = []
    for row in rows:
        sz = row["Size"]
        sh.set(cell, str(float(sz)))
        doc.recompute()
        tag = f"{type_code}-{sz}"
        bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
        check(f"{tag}: recompute clean", not bad, bad=bad)
        h3, h2, l4 = row["h3"], row["h2"], (row["l4_ZD"] if type_code == "C" else 0.0)
        comp = Part.makeCompound([fx.Shape, mv.Shape])
        bb = comp.BoundBox
        exp = dict(X=row["l1"], Y=row["l2"], zmin=-row["h1"], zmax=l4)
        got = dict(X=round(bb.XLength, 3), Y=round(bb.YLength, 3), zmin=round(bb.ZMin, 3), zmax=round(bb.ZMax, 3))
        check(f"{tag}: bbox l1 x l2, h1 below / l4 above mounting face",
              all(abs(got[k] - exp[k]) < TOL for k in exp), expected=exp, got=got)
        # folded 180 deg -> stack height h4 (+0.5)
        mv180 = rotated(mv.Shape, h3, build.ANGLE_MAX)
        fold = Part.makeCompound([fx.Shape, mv180]).BoundBox
        # mounting face of fixed leaf (z=0) to mounting face of folded leaf (studs excluded for C)
        stack = round(-fold.ZMin, 3) if type_code == "A" else round(-mv180.BoundBox.ZMin - l4, 3)
        check(f"{tag}: folded stack height = h4 (+0.5)", row["h4"] - TOL <= stack <= row["h4"] + 0.5,
              h4=row["h4"], got=stack)
        # pin diameter & pitch
        pin_r = first_material_radius(fx.Shape, 0, row["l2"] / 2 - 0.5, -h3 + 0.0, 2 * row["d3"])
        check(f"{tag}: pin axis at z=-h3, x=0 (material at centre)", pin_r == 0.0, got=pin_r)
        edge_r = None
        for e in fx.Shape.Edges:
            c = getattr(e, "Curve", None)
            if isinstance(c, Part.Circle) and abs(c.Center.y - row["l2"] / 2) < 1e-6 and (c.Center - App.Vector(0, row["l2"] / 2, -h3)).Length < 1e-6:
                edge_r = c.Radius if edge_r is None else min(edge_r, c.Radius)
        check(f"{tag}: pin diameter d3", edge_r is not None and abs(2 * edge_r - row["d3"]) < 1e-6,
              d3=row["d3"], got=None if edge_r is None else 2 * edge_r)
        m1, m2 = row["m1"], row["m2"]
        for body, sx in ((fx, -1), (mv, 1)):
            for sy in (-1, 1):
                x, y = sx * m1 / 2, sy * m2 / 2
                if type_code == "A":
                    r_top = first_material_radius(body.Shape, x, y, -0.05, 10)
                    r_bot = first_material_radius(body.Shape, x, y, -h2 + 0.05, 10)
                    ok = (r_top is not None and abs(r_top - row["d2"] / 2) <= 0.03
                          and r_bot is not None and r_bot > r_top + 1.0)
                    check(f"{tag}: {body.Name} hole ({x:+.1f},{y:+.1f}) d2 at mounting face, countersink opens on knuckle side",
                          ok, d2=row["d2"], r_at_mounting_face=r_top, r_at_knuckle_side=r_bot)
                else:
                    zt = l4 - 0.1
                    inside = body.Shape.isInside(App.Vector(x, y, zt), 1e-7, True)
                    r_out = None
                    rr = 0.0
                    while rr < 10:
                        if not body.Shape.isInside(App.Vector(x + rr, y, l4 / 2), 1e-7, True):
                            r_out = round(rr, 2)
                            break
                        rr += 0.02
                    ok = inside and r_out is not None and abs(r_out - row["d1_nom"] / 2) <= 0.03
                    check(f"{tag}: {body.Name} stud ({x:+.1f},{y:+.1f}) {row['d1']} x l4 on mounting face",
                          ok, d1=row["d1"], radius=r_out, l4=l4)
        # rest pose interference between hinge bodies
        iv = vfl.interference_volume_mm3([fx.Shape], [mv.Shape])
        check(f"{tag}: rest pose fixed/moving leaf interference", iv < 1e-3, volume=iv)
        # joint frame follows the pin axis at every size, solve keeps rest pose
        joint.Proxy.updateJCSPlacements(joint)
        p1, p2 = joint.Placement1, joint.Placement2
        target = App.Vector(0, row["l2"] / 2, -h3)
        zdir = p1.Rotation.multVec(App.Vector(0, 0, 1))
        rest = App.Placement(mv.Placement)
        rc = asm.solve()
        ok = ((p1.Base - target).Length < 1e-6 and (p2.Base - target).Length < 1e-6
              and abs(abs(zdir.y) - 1) < 1e-9 and rc == 0 and mv.Placement.isSame(rest, 1e-6))
        check(f"{tag}: revolute JCS on pin axis, solve keeps rest pose", ok,
              p1=str(p1.Base), p2=str(p2.Base), jcs_z=str(zdir), solve_rc=rc,
              limits_joint_deg=[joint.AngleMin.Value, joint.AngleMax.Value])
        per_row.append(dict(size=sz, bbox=got, folded_stack=stack))
    report["sweep"][f"rows_{type_code}"] = per_row
    sh.set(cell, str(float(sizes[0])))
    doc.recompute()
    return doc


# --------------------------------------------------------------------------- (b) rig + motion
def motion(doc, type_code, size, extra_shapes_fixed=(), extra_shapes_moving=()):
    sh = doc.getObject("Spreadsheet")
    sh.set(sh.getCellFromAlias("Size"), str(float(size)))
    doc.recompute()
    fx, mv = doc.getObject("FixedLeaf"), doc.getObject("MovingLeaf")
    h3 = sv(sh, "h_3")
    amin = build.ANGLE_MIN if type_code == "A" else build.ANGLE_MIN_C
    angles = sorted(set([amin + i * 5.0 for i in range(int((build.ANGLE_MAX - amin) / 5) + 1)] + [amin, 0.0, 90.0, build.ANGLE_MAX]))
    worst = 0.0
    hits = []
    for a in angles:
        v = vfl.interference_volume_mm3([fx.Shape], [rotated(mv.Shape, h3, a)])
        worst = max(worst, v)
        if v > 1e-3:
            hits.append((a, v))
    res = dict(range_deg=[amin, build.ANGLE_MAX], steps=len(angles), max_self_interference_mm3=worst, hits=hits)
    check(f"{type_code}-{size}: 0 self-collision over documented range {amin}..{build.ANGLE_MAX} deg",
          not hits, **res)
    # negative control: the detector must see the hard stop just beyond the catalog limits
    beyond = {a: vfl.interference_volume_mm3([fx.Shape], [rotated(mv.Shape, h3, a)]) for a in (-110.0, 200.0)}
    res["beyond_limits_interference_mm3"] = beyond
    check(f"{type_code}-{size}: detector sanity - leaves collide beyond the stops (-110 / +200 deg)",
          all(v > 1.0 for v in beyond.values()), volumes=beyond)
    # informative: full catalog -90 for the studded type (why ANGLE_MIN_C exists)
    if type_code == "C":
        first = None
        a = 0.0
        while a >= -90.0:
            v = vfl.interference_volume_mm3([fx.Shape], [rotated(mv.Shape, h3, a)])
            if v > 1e-3:
                first = a
                break
            a -= 1.0
        res["first_stud_contact_deg_towards_-90"] = first
        check(f"C-{size}: Type C limit {amin} deg lies inside collision-free range",
              first is None or first < amin, first_contact=first)
    # with customer plates: report installation-limited range (informative)
    if extra_shapes_moving:
        free = []
        for a in range(-90, 181, 5):
            v = vfl.interference_volume_mm3(list(extra_shapes_fixed) + [fx.Shape],
                                            [rotated(s, h3, a) for s in list(extra_shapes_moving) + [mv.Shape]])
            free.append((a, v))
        ok_angles = [a for a, v in free if v < VOL_TOL]
        res["installed_collision_free_angles"] = [min(ok_angles), max(ok_angles)] if ok_angles else None
        res["installed_sweep"] = free
    return res


def mating_rig(doc, type_code, size):
    sh = doc.getObject("Spreadsheet")
    sh.set(sh.getCellFromAlias("Size"), str(float(size)))
    doc.recompute()
    fx, mv = doc.getObject("FixedLeaf"), doc.getObject("MovingLeaf")
    g = {k: sv(sh, k) for k in ("l_1", "l_2", "h_2", "h_3", "m_1", "m_2", "kz2", "d_2", "scr_d", "scr_dk", "dcs")}
    row = next(r for r in build.CAT_ROWS if r["Size"] == size)
    T = 2.0 * g["scr_d"] if type_code == "A" else row["l4_ZD"] - 4.0   # plate thickness
    holes = {s: [(s * g["m_1"] / 2, t * g["m_2"] / 2) for t in (-1, 1)] for s in (-1, 1)}
    plates, fasteners = {}, {}
    for s in (-1, 1):
        x_in, x_out = s * g["kz2"], s * (g["l_1"] / 2 + 15)
        p = box(min(x_in, x_out), max(x_in, x_out), -g["l_2"] / 2 - 10, g["l_2"] / 2 + 10, 0.0, T)
        if type_code == "A":
            # tapped holes modelled at thread nominal (major) diameter, through
            for x, y in holes[s]:
                p = p.cut(cyl(g["scr_d"] / 2, -1, T + 1, x, y))
            # DIN 7991 screws seated in the countersinks from the knuckle side (0.05 mm head clearance)
            z_head = -g["h_2"] + (g["dcs"] - g["scr_dk"]) / 2 - 0.05
            fasteners[s] = [din7991(g["scr_d"], g["scr_dk"], z_head, T - 1.0, x, y) for x, y in holes[s]]
        else:
            # ISO 273 medium clearance holes for M5/M6/M8 studs
            clr = {5: 5.5, 6: 6.6, 8: 9.0}[int(row["d1_nom"])]
            for x, y in holes[s]:
                p = p.cut(cyl(clr / 2, -1, T + 1, x, y))
            fasteners[s] = []
        plates[s] = p
    pairs = {
        "screws_vs_plates": ([f for s in (-1, 1) for f in fasteners[s]], [plates[-1], plates[1]]),
        "screws_vs_hinge": ([f for s in (-1, 1) for f in fasteners[s]], [fx.Shape, mv.Shape]),
        "plates_vs_hinge": ([plates[-1], plates[1]], [fx.Shape, mv.Shape]),
    }
    res = {"plate_thickness": T}
    for k, (a, b) in pairs.items():
        res[k + "_mm3"] = vfl.interference_volume_mm3(a, b)
        check(f"{type_code}-{size}: rig rest pose {k} < {VOL_TOL} mm^3", res[k + "_mm3"] < VOL_TOL, volume=res[k + "_mm3"])
    # contact sanity: plate actually bears on mounting face (touching, zero gap)
    for s, body in ((-1, fx), (1, mv)):
        d = plates[s].distToShape(body.Shape)[0]
        check(f"{type_code}-{size}: plate {s:+d} seated on flat mounting face", d < 1e-6, gap=d)
    if type_code == "A":
        for s in (-1, 1):
            for f, (x, y) in zip(fasteners[s], holes[s]):
                bb = f.BoundBox
                ok = abs(bb.Center.x - x) < 1e-6 and abs(bb.Center.y - y) < 1e-6 and bb.ZMin > -g["h_2"]
                check(f"A-{size}: screw at ({x:+.1f},{y:+.1f}) on catalog pitch, head recessed in knuckle-side countersink",
                      ok, head_face_z=round(bb.ZMin, 3), knuckle_face_z=-g["h_2"])
    else:
        for s, body in ((-1, fx), (1, mv)):
            v = vfl.interference_volume_mm3([body.Shape], [plates[s]])
            check(f"C-{size}: studs pass plate clearance holes (leaf {s:+d})", v < VOL_TOL, volume=v)
    res["motion"] = motion(doc, type_code, size, extra_shapes_fixed=[plates[-1]] + fasteners[-1],
                           extra_shapes_moving=[plates[1]] + fasteners[1])
    return res


def main():
    for type_code, rig_sizes in (("A", (30, 60)), ("C", (40, 60))):
        doc = sweep(type_code)
        for size in rig_sizes:
            report["rig"][f"{type_code}-{size}"] = mating_rig(doc, type_code, size)
        # motion (self-collision only) for every remaining size too
        rows = [r["Size"] for r in build.CAT_ROWS if type_code == "A" or r["d1_nom"] > 0]
        for size in rows:
            if size not in rig_sizes:
                report["motion"][f"{type_code}-{size}"] = motion(doc, type_code, size)
        App.closeDocument(doc.Name)
    report["summary"] = dict(n_checks=len(report["checks"]), n_failed=len(failures), failed=failures,
                             all_pass=not failures)
    (HERE / "rig_report.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report["summary"], indent=1))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()

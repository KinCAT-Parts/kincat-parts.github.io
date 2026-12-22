#!/usr/bin/env python3
"""GN 237 hinge family -> native parametric FreeCAD 1.1 documents + STEP variants.

Run:  <project>/experiments/bin/fcpython build.py

Frame (all documents):
  X  across the hinge width l1 (fixed leaf on -X, moving leaf on +X), centred on the pin axis
  Y  along the pin / hinge length l2, centred
  Z  normal to the leaves; z = 0 is the FLAT MOUNTING FACE (bears on door/frame),
     the knuckle boss protrudes to z = -h1 (free side), pin axis at (x=0, z=-h3).
Motion: catalog angle theta = rotation of MovingLeaf about +Y through the pin axis.
  theta = +180  -> folded to the knuckle side (stack height h4 = 2*h3)
  theta = -90   -> swung towards the mounting-face side (perpendicular)

Topology changes with Type (A = countersunk bores, C = threaded studs; C not in size 30),
so two documents are produced: model_A.FCStd (also saved as model.FCStd) and model_C.FCStd.
"""
import json
import math
import os
import pathlib
import shutil
import sys

import FreeCAD as App
import Part
import Sketcher
import Import

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
import vibe_fc_lib as vfl  # noqa: E402

VARIANTS = HERE / "variants"

# FreeCAD 1.1 JointObject.Joint.__init__ requires a type_index argument that
# vibe_fc_lib.create_native_assembly() does not pass -> default it (JointType is set afterwards).
import JointObject  # noqa: E402
if "type_index" in JointObject.Joint.__init__.__code__.co_varnames[:3]:
    _joint_init = JointObject.Joint.__init__

    def _joint_init_compat(self, joint, type_index=1):
        _joint_init(self, joint, type_index)

    JointObject.Joint.__init__ = _joint_init_compat

# ----------------------------------------------------------------------------- catalog data
# Metric table (pdf_pages/page-1.png, family.json). l3/l4 per material sub-column.
# DIN 7991 columns are standard data for the screw implied by d2 (M4/M5/M6/M8).
CAT_ROWS = [
    dict(Size=30, l1=30, l2=30, d1="-", d1_nom=0, d2=4.3, d3=3, h1=7.5, h2=4, h3=4.3, h4=8.6,
         l3_ZD=10.7, l3_NI_A4_AL=10.7, l4_ZD=0, l4_NI=0, m1=18, m2=18, scr_d=4, scr_dk=8.0),
    dict(Size=40, l1=40, l2=40, d1="M5", d1_nom=5, d2=5.3, d3=4, h1=9, h2=5, h3=5.5, h4=11,
         l3_ZD=14, l3_NI_A4_AL=16, l4_ZD=12, l4_NI=11, m1=25, m2=25, scr_d=5, scr_dk=10.0),
    dict(Size=50, l1=50, l2=50, d1="M6", d1_nom=6, d2=6.4, d3=6, h1=11.5, h2=6, h3=6.5, h4=13,
         l3_ZD=18.5, l3_NI_A4_AL=21, l4_ZD=12, l4_NI=13, m1=30, m2=30, scr_d=6, scr_dk=12.0),
    dict(Size=60, l1=60, l2=60, d1="M8", d1_nom=8, d2=8.3, d3=8, h1=15, h2=8, h3=8.5, h4=17,
         l3_ZD=21.5, l3_NI_A4_AL=26, l4_ZD=14, l4_NI=17, m1=36, m2=36, scr_d=8, scr_dk=16.0),
]
COLUMNS = ["Size", "l1", "l2", "d1", "d1_nom", "d2", "d3", "h1", "h2", "h3", "h4",
           "l3_ZD", "l3_NI_A4_AL", "l4_ZD", "l4_NI", "m1", "m2", "scr_d", "scr_dk"]

ASSUMPTIONS = {
    "seg_gap": (0.2, "axial clearance between interleaved knuckle segments (not dimensioned)"),
    "bore_cl": (0.1, "diametral running clearance of moving-leaf knuckle bore on pin d3"),
    "csk_extra": (0.4, "countersink opening = DIN 7991 dk + 0.4 so the head sits just below the face"),
    "relief": (0.5, "extra 45deg relief at inner mounting-face edge (drawing notch above pin)"),
    "outer_ch_k": (0.25, "outer free-side edge chamfer = k*h2 (drawing chamfers, not dimensioned)"),
}

ANGLE_MIN = -90.0   # catalog: negative 90 deg (towards mounting face)
ANGLE_MAX = 180.0   # catalog: positive 180 deg (folded to knuckle side)
# Type C: the 2x2 studs on the mounting faces meet each other when swinging towards the
# mounting face.  test_rig.py found the first stud/stud contact at -60 / -67 / -64 deg
# (sizes 40 / 50 / 60), so the studded variant is limited to -45 deg (>=15 deg margin, see report.md).
ANGLE_MIN_C = -45.0

# derived cells written next to the library-generated sheet (column E/F)
DERIVED = [
    ("l3", "=l3_ZD", "flat leaf width used for geometry (ZD column; see report)"),
    ("l4", "=l4_ZD", "stud projection (ZD column)"),
    ("kz2", "=l_1 / 2 - l3", "half knuckle-zone width (leaf inner edge to axis)"),
    ("Rk", "=h_1 - h_3", "knuckle boss radius (axis to boss bottom = h1)"),
    ("cin", "=(h_3 - kz2 > 0 ? h_3 - kz2 : 0) + relief", "inner 45deg relief so -90deg stop is clear"),
    ("cho", "=outer_ch_k * h_2", "outer free-side chamfer"),
    ("seg", "=l_2 / 4", "nominal knuckle segment length (4 segments)"),
    ("bx", "=d_3 / 2 + 0.6", "bridge start x (keeps bridge out of pin bore)"),
    ("dcs", "=scr_dk + csk_extra", "countersink opening diameter on knuckle side"),
    ("csk_depth", "=(dcs - d_2) / 2", "90deg countersink depth"),
    ("dbore", "=d_3 + bore_cl", "moving knuckle bore"),
]


# ----------------------------------------------------------------------------- helpers
class Ctx:
    def __init__(self, doc, sh):
        self.doc, self.sh = doc, sh

    def vals(self):
        out = {}
        for c in self.sh.getUsedCells():
            al = self.sh.getAlias(c)
            if al:
                try:
                    out[al] = float(self.sh.get(c))
                except Exception:
                    pass
        return out

    def ev(self, expr):
        return float(eval(expr, {"math": math}, self.vals()))


def fc(expr):
    """Python-evaluable expression -> FreeCAD expression on Spreadsheet aliases."""
    import re
    return re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)\b",
                  lambda m: m.group(1) if m.group(1) in ("math",) else f"Spreadsheet.{m.group(1)}",
                  expr)


def place_sketch(ctx, sk, plane, offset_expr):
    sk.MapMode = "Deactivated"
    if plane == "XZ":   # sketch (u,v) -> world (u, y0, v); normal -Y
        sk.Placement = App.Placement(App.Vector(0, ctx.ev(offset_expr), 0), App.Rotation(App.Vector(1, 0, 0), 90))
        sk.setExpression(".Placement.Base.y", fc(offset_expr))
    else:               # XY: (u,v) -> (u, v, z0); normal +Z
        sk.Placement = App.Placement(App.Vector(0, 0, ctx.ev(offset_expr)), App.Rotation())
        sk.setExpression(".Placement.Base.z", fc(offset_expr))


def poly_sketch(ctx, body, name, plane, offset_expr, pts):
    sk = body.newObject("Sketcher::SketchObject", name)
    place_sketch(ctx, sk, plane, offset_expr)
    n = len(pts)
    num = [(ctx.ev(x), ctx.ev(y)) for x, y in pts]
    for i in range(n):
        a, b = num[i], num[(i + 1) % n]
        sk.addGeometry(Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0)), False)
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1))
    for i, (x, y) in enumerate(pts):
        vfl.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, i, 1, num[i][0]), fc(x))
        vfl.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, i, 1, num[i][1]), fc(y))
    return sk


def circle_sketch(ctx, body, name, plane, offset_expr, circles):
    """circles: list of (cx_expr, cy_expr, diameter_expr)."""
    sk = body.newObject("Sketcher::SketchObject", name)
    place_sketch(ctx, sk, plane, offset_expr)
    for i, (cx, cy, d) in enumerate(circles):
        x, y, dd = ctx.ev(cx), ctx.ev(cy), ctx.ev(d)
        sk.addGeometry(Part.Circle(App.Vector(x, y, 0), App.Vector(0, 0, 1), dd / 2), False)
        vfl.add_expr_constraint(sk, Sketcher.Constraint("Diameter", i, dd), fc(d))
        vfl.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", -1, 1, i, 3, x), fc(cx))
        vfl.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", -1, 1, i, 3, y), fc(cy))
    return sk


def pad(ctx, body, name, sk, length_expr, midplane=False):
    p = body.newObject("PartDesign::Pad", name)
    p.Profile = sk
    p.Length = ctx.ev(length_expr)
    p.setExpression("Length", fc(length_expr))
    p.Midplane = midplane
    sk.Visibility = False
    return p


def segment_range(k):
    """Return (top_y_expr, length_expr) of knuckle segment k (0 = bottom, y=-l2/2)."""
    lo = f"(-l_2 / 2 + {k} * seg" + (" + seg_gap / 2)" if k > 0 else ")")
    hi = f"(-l_2 / 2 + {k + 1} * seg" + (" - seg_gap / 2)" if k < 3 else ")")
    return hi, f"({hi} - {lo})"


# ----------------------------------------------------------------------------- leaf builder
def build_leaf(ctx, name, side, segments, type_code):
    """side = -1 fixed leaf (-X), +1 moving leaf (+X)."""
    s = side
    sx = (lambda e: f"-({e})") if s < 0 else (lambda e: f"({e})")
    body = ctx.doc.addObject("PartDesign::Body", name)

    # 1) flat leaf plate: outer edge at l1/2, inner edge at kz2, thickness h2 (z -h2..0),
    #    45deg relief cin at inner mounting-face corner, chamfer cho at outer free-side corner.
    pts = [
        (sx("l_1 / 2"), "0"),
        (sx("kz2 + cin"), "0"),
        (sx("kz2"), "-cin"),
        (sx("kz2"), "-h_2"),
        (sx("l_1 / 2 - cho"), "-h_2"),
        (sx("l_1 / 2"), "-h_2 + cho"),
    ]
    if s > 0:
        pts = list(reversed(pts))
    sk = poly_sketch(ctx, body, "PlateSketch", "XZ", "l_2 / 2", pts)
    pad(ctx, body, "Plate", sk, "l_2")

    # 2) knuckle segments (boss + bridge to plate)
    for k in segments:
        top, ln = segment_range(k)
        circles = [("0", "-h_3", "2 * Rk")]
        if s > 0:
            circles.append(("0", "-h_3", "dbore"))     # journal bore on the pin
        sk = circle_sketch(ctx, body, f"KnuckleSketch{k}", "XZ", top, circles)
        pad(ctx, body, f"Knuckle{k}", sk, ln)
        bpts = [(sx("bx"), "-h_3"), (sx("kz2 + 0.5"), "-h_3"), (sx("kz2 + 0.5"), "-h_2 + 1"), (sx("bx"), "-h_2 + 1")]
        if s > 0:
            bpts = list(reversed(bpts))
        sk = poly_sketch(ctx, body, f"BridgeSketch{k}", "XZ", top, bpts)
        pad(ctx, body, f"Bridge{k}", sk, ln)

    # 3) pin (rigidly pressed into the fixed leaf's knuckles)
    if s < 0:
        sk = circle_sketch(ctx, body, "PinSketch", "XZ", "l_2 / 2", [("0", "-h_3", "d_3")])
        pad(ctx, body, "Pin", sk, "l_2")

    holes = [(sx("m_1 / 2"), "m_2 / 2"), (sx("m_1 / 2"), "-m_2 / 2")]
    if type_code == "A":
        # countersink opens on the KNUCKLE (free) side z=-h2, narrow d2 exits the flat mounting face
        sk = circle_sketch(ctx, body, "CountersinkSketch", "XY", "-h_2", [(x, y, "dcs") for x, y in holes])
        pk = body.newObject("PartDesign::Pocket", "Countersink")
        pk.Profile = sk
        pk.Type = "Length"
        pk.Length = ctx.ev("csk_depth")
        pk.setExpression("Length", fc("csk_depth"))
        pk.Reversed = True          # cut towards +Z (into the leaf from the knuckle side)
        pk.TaperAngle = -45.0       # cone narrows going in (90deg DIN 7991)
        sk.Visibility = False
        sk = circle_sketch(ctx, body, "BoreSketch", "XY", "-h_2", [(x, y, "d_2") for x, y in holes])
        pk = body.newObject("PartDesign::Pocket", "Bore")
        pk.Profile = sk
        pk.Type = "ThroughAll"
        pk.Midplane = True
        sk.Visibility = False
    else:
        # threaded studs d1 (nominal major dia) projecting l4 from the flat mounting face
        sk = circle_sketch(ctx, body, "StudSketch", "XY", "0", [(x, y, "d1_nom") for x, y in holes])
        pad(ctx, body, "Studs", sk, "l4")
    return body


def find_circle_edge(body, center, radius):
    for i, e in enumerate(body.Shape.Edges, 1):
        c = getattr(e, "Curve", None)
        if isinstance(c, Part.Circle) and abs(c.Radius - radius) < 1e-6 and (c.Center - center).Length < 1e-6:
            return f"Edge{i}"
    raise RuntimeError(f"no circle edge r={radius} at {center} on {body.Name}")


def set_angle(doc, moving, theta_deg):
    h3 = float(doc.getObject("Spreadsheet").get("h_3"))
    moving.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), theta_deg),
                                     App.Vector(0, 0, -h3))


def build_document(type_code):
    rows = [r for r in CAT_ROWS if type_code == "A" or r["d1_nom"] > 0]
    doc = App.newDocument(f"GN237_{type_code}")
    sh, amap = vfl.build_catalog_sheet(doc, selectors={"Size": rows[0]["Size"]}, columns=COLUMNS,
                                       rows=rows, assumptions=ASSUMPTIONS)
    sh.set("D1", "=== DERIVED (formulas) ===")
    for i, (al, f, note) in enumerate(DERIVED, start=2):
        sh.set(f"D{i}", al)
        sh.set(f"E{i}", f)
        sh.setAlias(f"E{i}", al)
        sh.set(f"F{i}", f"'{note}")
    sh.set("D14", "Type")
    sh.set("E14", f"'{type_code}")
    sh.set("D15", "Material(geometry)")
    sh.set("E15", "'ZD")
    doc.recompute()
    ctx = Ctx(doc, sh)

    fixed = build_leaf(ctx, "FixedLeaf", -1, [0, 2], type_code)
    moving = build_leaf(ctx, "MovingLeaf", +1, [1, 3], type_code)
    doc.recompute()

    v = ctx.vals()
    ctr = App.Vector(0, v["l_2"] / 2, -v["h_3"])
    ref1 = find_circle_edge(fixed, ctr, v["d_3"] / 2)
    ref2 = find_circle_edge(moving, ctr, v["Rk"])
    amin = ANGLE_MIN if type_code == "A" else ANGLE_MIN_C
    # FreeCAD 1.1 joint refs are [element, vertex]; giving the circle edge twice = circle centre.
    # The circle edges' JCS Z axis points along -Y, so joint angle phi = -theta (catalog angle about +Y):
    #   catalog theta in [amin, +180]  <=>  joint phi in [-180, -amin]
    asm = vfl.create_native_assembly(doc, [fixed, moving], fixed, [dict(
        name="HingeRevolute", type="Revolute", body1=fixed, ref1=(ref1, ref1), body2=moving, ref2=(ref2, ref2),
        angle_min=-ANGLE_MAX, angle_max=-amin)])
    joint = doc.getObject("HingeRevolute")
    joint.Proxy.updateJCSPlacements(joint)
    doc.recompute()
    before = App.Placement(moving.Placement)
    rc = asm.solve()
    if rc != 0 or not moving.Placement.isSame(before, 1e-6):
        raise RuntimeError(f"assembly solve moved the rest pose: rc={rc} {moving.Placement}")
    return doc, sh, fixed, moving, amin


def main():
    if VARIANTS.exists():
        shutil.rmtree(VARIANTS)
    VARIANTS.mkdir()
    for f in HERE.glob("model*.FCStd"):
        f.unlink()
    index = {}
    for type_code in ("A", "C"):
        doc, sh, fixed, moving, amin = build_document(type_code)
        docname = f"model_{type_code}.FCStd"
        sizes = [r["Size"] for r in CAT_ROWS if type_code == "A" or r["d1_nom"] > 0]
        cell = sh.getCellFromAlias("Size")
        for size in sizes:
            sh.set(cell, str(float(size)))
            doc.recompute()
            bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
            if bad:
                raise RuntimeError(f"recompute errors {type_code}-{size}: {bad}")
            desig = f"GN 237-ZD-{size}-{size}-{type_code}"
            for theta, suffix in ((0.0, ""), (ANGLE_MAX, "__moved")):
                set_angle(doc, moving, theta)
                fn = f"GN237-ZD-{size}-{size}-{type_code}{suffix}.step"
                Import.export([fixed, moving], str(VARIANTS / fn))
                index[fn] = {"designation": desig, "document": docname,
                             "selectors": {"Size": size, "Type": type_code, "Material": "ZD"},
                             "angle_deg": theta}
            set_angle(doc, moving, 0.0)
        sh.set(cell, str(float(sizes[0])))
        doc.recompute()
        doc.saveAs(str(HERE / docname))
        if type_code == "A":
            shutil.copyfile(HERE / docname, HERE / "model.FCStd")
        App.closeDocument(doc.Name)
    (VARIANTS / "index.json").write_text(json.dumps(index, indent=2))
    print("built", len(index), "STEP variants")


if __name__ == "__main__":
    main()

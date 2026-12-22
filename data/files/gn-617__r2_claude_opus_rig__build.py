#!/usr/bin/env python3
"""GN 617 Indexing Plunger (non lock-out) -- native parametric FreeCAD 1.1 product family.

Run:  <project>/experiments/bin/fcpython build.py

Produces (inside this run folder only):
  model.FCStd        Type A  / AN  (knob, no lock nut)
  model_AK.FCStd     Type AK / AKN (knob + lock nut body)
  model_G.FCStd      Type G        (threaded stud instead of knob)
  model_GK.FCStd     Type GK       (threaded stud + lock nut body)
  variants/<SKU>.step, variants/<SKU>__moved.step, variants/index.json

Coordinate convention (all documents):
  Z axis = plunger axis.  Z = 0 is the hex underside (= mounting seating face).
  Threaded sleeve d2 runs from Z = 0 down to Z = -l3, the pin exits at the free thread
  end (Z < -l3) -- opposite the hex/knob (polarity landmark: hex collar).
  Retraction (pulling the knob) is +Z, stroke = l2 (tip ends flush with thread end).
"""
from __future__ import annotations

import json
import math
import re
import pathlib
import shutil
import sys

import FreeCAD as App
import Part
import Sketcher

import vibe_fc_lib as vl

RUN = pathlib.Path(__file__).resolve().parent
VAR = RUN / "variants"
FAMILY = json.loads((RUN / "family.json").read_text())

# --------------------------------------------------------------------------------------
# Catalog table (from family.json / pdf page-2).  Size key = "<d1>-<d2 thread>".
# --------------------------------------------------------------------------------------
INCH_MAJOR = {"3/8x24": 9.525, "1/2x13": 12.7, "5/8x11": 15.875}
# Lock nut across-flats: ISO 8675 (metric fine thin nut) / ANSI B18.2.2 jam nut (inch).
NUT_AF = {"M10x1": 16.0, "M12x1.5": 18.0, "M16x1.5": 24.0, "M20x1.5": 30.0,
          "3/8x24": 14.288, "1/2x13": 19.05, "5/8x11": 23.813}


def thread_major(d2: str) -> float:
    if d2.startswith("M"):
        return float(d2[1:].split("x")[0])
    return INCH_MAJOR[d2]


ROWS = []
for r in FAMILY["table"]["rows"]:
    ROWS.append({
        "Size": f"{int(r['d1'])}-{r['d2']}",
        "d1": r["d1"], "d2": thread_major(r["d2"]), "d3": r["d3"],
        "d4": float(r["d4"][1:]), "e_hex": r["e"], "AF": r["AF"],
        "l1": r["l1"], "l2": r["l2"], "l3": r["l3"], "l4": r["l4"], "l5_min": r["l5_min"],
        "l6": r["l6"], "l7": r["l7"], "nut_AF": NUT_AF[r["d2"]],
        "metric": 1 if r["series"] == "metric" else 0,
        "F_steel_init": r["spring_steel_initial_N"], "F_steel_end": r["spring_steel_end_N"],
        "F_ss_init": r["spring_ss_initial_N"], "F_ss_end": r["spring_ss_end_N"],
        "_thread": r["d2"], "_series": r["series"],
    })
COLUMNS = ["Size", "d1", "d2", "d3", "d4", "e_hex", "AF", "l1", "l2", "l3", "l4", "l5_min",
           "l6", "l7", "nut_AF", "metric", "F_steel_init", "F_steel_end", "F_ss_init", "F_ss_end"]

# Proportional / engineering assumptions (internal geometry is NOT dimensioned in the catalog).
ASSUMPTIONS = {
    "clr": (0.05, "radial running clearance pin<->guide bore (pin d1 -0.02/-0.05)"),
    "guide_f": (0.30, "length of d1 guide bore at thread end = guide_f*l3"),
    "collar_f": (0.12, "pin collar height = collar_f*l3"),
    "collar_clr": (0.30, "radial clearance collar<->spring chamber"),
    "cap_f": (0.35, "closed cap thickness at hex top = cap_f*l4"),
    "tip_f": (0.15, "pin tip chamfer (domed tip approx) = tip_f*d1"),
    "end_f": (0.06, "thread end chamfer = end_f*d2"),
    "neck_b": (0.28, "knob neck radius at hex = neck_b*d3"),
    "neck_t": (0.32, "knob neck radius at top of neck = neck_t*d3"),
    "neck_h": (0.57, "knob neck height fraction of knob height"),
    "flare_h": (0.67, "knob flare end fraction of knob height"),
    "knob_ch": (0.06, "knob top edge chamfer = knob_ch*d3"),
    "relief_f": (0.2, "G/GK stud thread-runout relief length = relief_f*d4 (dia 0.8*d4)"),
    "stud_ch": (0.08, "G/GK stud end chamfer = stud_ch*d4"),
    "stroke_f": (1.0, "stroke = stroke_f*l2 (tip flush with thread end when retracted)"),
    "nut_h_f": (0.5, "lock nut height = 0.5*d2 (drawing AK)"),
}

TYPES = {  # document file, has knob, has lock nut
    "A": ("model.FCStd", True, False),
    "AK": ("model_AK.FCStd", True, True),
    "G": ("model_G.FCStd", False, False),
    "GK": ("model_GK.FCStd", False, True),
}
DEFAULT_SIZE = "8-M16x1.5"
S = "Spreadsheet."
_TOK = re.compile(r"(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)(?![\w(])")
_FUNCS = {"sqrt", "abs", "cos", "sin", "pi"}


def q(expr: str) -> str:
    """Prefix every bare identifier with 'Spreadsheet.' (idempotent)."""
    expr = expr.replace(S, "")
    return _TOK.sub(lambda m: m.group(1) if m.group(1) in _FUNCS else S + m.group(1), expr)


def P(x, y):
    return App.Vector(x, y, 0)


def poly_sketch(body, name, pts, exprs):
    """Closed polyline sketch in XZ plane (sketch X = radius, sketch Y = global Z).

    pts: list of (r, z) numeric seeds; exprs: list of (r_expr|None, z_expr) -- r_expr None
    means the point lies on the revolution axis (PointOnObject V_Axis).
    Every vertex fully constrained by DistanceX/DistanceY bound to Spreadsheet expressions.
    """
    sk = body.newObject("Sketcher::SketchObject", name)
    xz = next(f for f in body.Origin.OriginFeatures if f.Role == "XZ_Plane")
    sk.AttachmentSupport = [(xz, "")]
    sk.MapMode = "FlatFace"
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        sk.addGeometry(Part.LineSegment(P(*a), P(*b)), False)
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % n, 1))
    for i, ((r, z), (re_, ze)) in enumerate(zip(pts, exprs)):
        if re_ is None:
            sk.addConstraint(Sketcher.Constraint("PointOnObject", i, 1, -2))
        else:
            vl.add_expr_constraint(sk, Sketcher.Constraint("DistanceX", i, 1, r), q(re_))
        vl.add_expr_constraint(sk, Sketcher.Constraint("DistanceY", i, 1, z), q(ze))
    return sk


def revolve(body, name, sk, groove=False):
    f = body.newObject("PartDesign::Groove" if groove else "PartDesign::Revolution", name)
    f.Profile = sk
    f.ReferenceAxis = (sk, ["V_Axis"])
    f.Angle = 360.0
    sk.Visibility = False
    return f


def row_of(size):
    return next(r for r in ROWS if r["Size"] == size)


def numeric_env(size):
    env = {k: v for k, v in row_of(size).items() if not k.startswith("_") and k != "Size"}
    env.update({k: v[0] for k, v in ASSUMPTIONS.items()})
    return env


def build_doc(tkey: str, size: str = DEFAULT_SIZE):
    fname, has_knob, has_nut = TYPES[tkey]
    doc = App.newDocument("GN617_" + tkey)
    sheet, amap = vl.build_catalog_sheet(
        doc, selectors={"Size": size}, columns=COLUMNS,
        rows=[{c: r[c] for c in COLUMNS} for r in ROWS],
        selector_columns={"Size": "Size"}, assumptions=ASSUMPTIONS)
    sheet.Label = "Spreadsheet"
    # Derived quantities kept in the sheet (single source of truth)
    derived = {
        "Dc": "=(d_1 + d_2) / 2",                       # spring chamber diameter
        "z_shoulder": "=-l_3 + guide_f * l_3",          # guide bore -> chamber step
        "z_captop": "=l_4 - cap_f * l_4",               # chamber ceiling under cap
        "z_tip": "=-(l_3 + l_2)",                       # pin tip, extended
        "z_knobtop": "=l_1 - l_3 - l_2",                # knob top, extended (l1 ~)
        "stroke": "=stroke_f * l_2",
        "nut_h": "=nut_h_f * d_2",
        "z_nut_top": "=-(l_3 - l5_min)",                # nut seated at top of usable thread
        "type_code": f"'{tkey}",
    }
    rr = 60
    sheet.set(f"A{rr}", "=== DERIVED (assumption-based) ===")
    for i, (k, v) in enumerate(derived.items()):
        sheet.set(f"A{rr + 1 + i}", k)
        sheet.set(f"B{rr + 1 + i}", v)
        sheet.setAlias(f"B{rr + 1 + i}", k)
    doc.recompute()
    env = numeric_env(size)
    env.update(Dc=(env["d1"] + env["d2"]) / 2, z_shoulder=-env["l3"] + env["guide_f"] * env["l3"],
               z_captop=env["l4"] - env["cap_f"] * env["l4"], z_tip=-(env["l3"] + env["l2"]),
               z_knobtop=env["l1"] - env["l3"] - env["l2"])
    E = env

    # ---------------------------------------------------------------- Guide (grounded)
    guide = doc.addObject("PartDesign::Body", "Guide")
    guide.Label = "Guide_ThreadedSleeve_Hex"
    hexp = guide.newObject("PartDesign::AdditivePrism", "HexCollar")
    hexp.Polygon = 6
    hexp.Circumradius = E["AF"] / math.sqrt(3)
    hexp.setExpression("Circumradius", S + "AF / sqrt(3)")   # = e (across corners)
    hexp.Height = E["l4"]
    hexp.setExpression("Height", S + "l_4")
    c2 = E["end_f"] * E["d2"]
    sk = poly_sketch(guide, "SleeveSketch",
                     [(0, -E["l3"]), (E["d2"] / 2 - c2, -E["l3"]), (E["d2"] / 2, -E["l3"] + c2),
                      (E["d2"] / 2, E["l4"] / 2), (0, E["l4"] / 2)],
                     [(None, "-l_3"), (S + "d_2/2 - " + S + "end_f*" + S + "d_2", "-l_3"),
                      (S + "d_2/2", "-l_3 + " + S + "end_f*" + S + "d_2"),
                      (S + "d_2/2", S + "l_4/2"), (None, S + "l_4/2")])
    revolve(guide, "ThreadSleeve_d2", sk)
    rb = E["d1"] / 2 + E["clr"]
    skb = poly_sketch(guide, "BoreSketch",
                      [(0, -E["l3"] - 1), (rb, -E["l3"] - 1), (rb, E["z_shoulder"]),
                       (E["Dc"] / 2, E["z_shoulder"]), (E["Dc"] / 2, E["z_captop"]),
                       (rb, E["z_captop"]), (rb, E["l4"] + 1), (0, E["l4"] + 1)],
                      [(None, "-l_3 - 1"), (S + "d_1/2 + " + S + "clr", "-l_3 - 1"),
                       (S + "d_1/2 + " + S + "clr", S + "z_shoulder"), (S + "Dc/2", S + "z_shoulder"),
                       (S + "Dc/2", S + "z_captop"), (S + "d_1/2 + " + S + "clr", S + "z_captop"),
                       (S + "d_1/2 + " + S + "clr", S + "l_4 + 1"), (None, S + "l_4 + 1")])
    revolve(guide, "GuideBore_SpringChamber", skb, groove=True)

    # ---------------------------------------------------------------- Plunger (moving link)
    pin = doc.addObject("PartDesign::Body", "Plunger")
    pin.Label = "PlungerPin_Knob" if has_knob else "PlungerPin_Stud"
    rc = E["Dc"] / 2 - E["collar_clr"]
    hc = E["collar_f"] * E["l3"]
    ct = E["tip_f"] * E["d1"]
    r1 = E["d1"] / 2
    pts = [(0, E["z_tip"]), (r1 - ct, E["z_tip"]), (r1, E["z_tip"] + ct),
           (r1, E["z_shoulder"]), (rc, E["z_shoulder"]), (rc, E["z_shoulder"] + hc),
           (r1, E["z_shoulder"] + hc)]
    ex = [(None, S + "z_tip"), (S + "d_1/2 - " + S + "tip_f*" + S + "d_1", S + "z_tip"),
          (S + "d_1/2", S + "z_tip + " + S + "tip_f*" + S + "d_1"),
          (S + "d_1/2", S + "z_shoulder"), (S + "Dc/2 - " + S + "collar_clr", S + "z_shoulder"),
          (S + "Dc/2 - " + S + "collar_clr", S + "z_shoulder + " + S + "collar_f*" + S + "l_3"),
          (S + "d_1/2", S + "z_shoulder + " + S + "collar_f*" + S + "l_3")]
    if has_knob:
        H = E["z_knobtop"] - E["l4"]
        hk = S + "(z_knobtop - l_4)"
        hk = "(" + S + "z_knobtop - " + S + "l_4)"
        d3 = E["d3"]
        pts += [(r1, E["l4"]), (E["neck_b"] * d3, E["l4"]),
                (E["neck_t"] * d3, E["l4"] + E["neck_h"] * H),
                (d3 / 2, E["l4"] + E["flare_h"] * H),
                (d3 / 2, E["z_knobtop"] - E["knob_ch"] * d3),
                (d3 / 2 - E["knob_ch"] * d3, E["z_knobtop"]), (0, E["z_knobtop"])]
        ex += [(S + "d_1/2", S + "l_4"), (S + "neck_b*" + S + "d_3", S + "l_4"),
               (S + "neck_t*" + S + "d_3", S + "l_4 + " + S + "neck_h*" + hk),
               (S + "d_3/2", S + "l_4 + " + S + "flare_h*" + hk),
               (S + "d_3/2", S + "z_knobtop - " + S + "knob_ch*" + S + "d_3"),
               (S + "d_3/2 - " + S + "knob_ch*" + S + "d_3", S + "z_knobtop"),
               (None, S + "z_knobtop")]
    else:
        # Threaded stud d4 x l6 integral with the pin (one revolve -> identical topology for all
        # sizes, even where d4 == d1).  Small thread-runout relief (0.8*d4) at the stud root.
        d4, l4, l6 = E["d4"], E["l4"], E["l6"]
        u, ch = E["relief_f"] * d4, E["stud_ch"] * d4
        pts += [(r1, l4), (0.4 * d4, l4), (0.4 * d4, l4 + u), (d4 / 2, l4 + u),
                (d4 / 2, l4 + l6 - ch), (d4 / 2 - ch, l4 + l6), (0, l4 + l6)]
        ex += [("d_1/2", "l_4"), ("0.4*d_4", "l_4"), ("0.4*d_4", "l_4 + relief_f*d_4"),
               ("d_4/2", "l_4 + relief_f*d_4"), ("d_4/2", "l_4 + l_6 - stud_ch*d_4"),
               ("d_4/2 - stud_ch*d_4", "l_4 + l_6"), (None, "l_4 + l_6")]
    skp = poly_sketch(pin, "PinSketch", pts, ex)
    revolve(pin, "PinCollarKnob" if has_knob else "PinCollarStud_d4", skp)

    bodies = [guide, pin]
    nut = None
    if has_nut:
        nut = doc.addObject("PartDesign::Body", "LockNut")
        nut.Label = "LockNut_ISO8675"
        np_ = nut.newObject("PartDesign::AdditivePrism", "NutHex")
        np_.Polygon = 6
        np_.Circumradius = E["nut_AF"] / math.sqrt(3)
        np_.setExpression("Circumradius", S + "nut_AF / sqrt(3)")
        np_.Height = E["nut_h_f"] * E["d2"]
        np_.setExpression("Height", S + "nut_h")
        zt = -(E["l3"] - E["l5_min"]) - E["nut_h_f"] * E["d2"]
        np_.Placement = App.Placement(App.Vector(0, 0, zt), App.Rotation())
        np_.setExpression(".Placement.Base.z", S + "z_nut_top - " + S + "nut_h")
        hole = nut.newObject("PartDesign::SubtractiveCylinder", "NutThread_d2")
        hole.Radius = E["d2"] / 2
        hole.setExpression("Radius", S + "d_2 / 2")
        hole.Height = E["d2"] + 2
        hole.setExpression("Height", S + "nut_h + 2")
        hole.Placement = App.Placement(App.Vector(0, 0, zt - 1), App.Rotation())
        hole.setExpression(".Placement.Base.z", S + "z_nut_top - " + S + "nut_h - 1")
        bodies.append(nut)
    doc.recompute()

    # ---------------------------------------------------------------- Native assembly
    def circ_edge(body, z, r):
        for i, e in enumerate(body.Shape.Edges):
            c = e.Curve
            if isinstance(c, Part.Circle) and abs(c.Radius - r) < 1e-4 and abs(c.Center.z - z) < 1e-4:
                return f"Edge{i + 1}"
        raise RuntimeError(f"no circular edge r={r} z={z} on {body.Name}")

    zs = E["z_shoulder"]
    joints = [{
        "name": "PlungerSlider", "type": "Slider",
        "body1": guide, "ref1": [circ_edge(guide, zs, E["Dc"] / 2)] * 2,   # internal shoulder
        "body2": pin, "ref2": [circ_edge(pin, zs, rc)] * 2,                # collar seat
        "length_min": 0.0, "length_max": E["l2"],   # 0 = extended (rest), l2 = retracted
    }]
    if has_nut:
        joints.append({
            "name": "LockNutFixed", "type": "Fixed",
            "body1": guide, "ref1": [circ_edge(guide, 0.0, E["d2"] / 2)] * 2,
            "body2": nut, "ref2": [circ_edge(nut, -(E["l3"] - E["l5_min"]), E["d2"] / 2)] * 2,
        })
    # FreeCAD 1.1 compat: JointObject.Joint.__init__ requires `type_index`; vibe_fc_lib calls it
    # with one argument.  Patch a default (class stays the native JointObject.Joint, so the saved
    # .FCStd needs no extra script); the lib then sets JointType explicitly.
    import JointObject
    if not getattr(JointObject.Joint.__init__, "_gn617_compat", False):
        _orig_init = JointObject.Joint.__init__

        def _init(self, joint, type_index=0):
            _orig_init(self, joint, type_index)
        _init._gn617_compat = True
        JointObject.Joint.__init__ = _init
    asm = vl.create_native_assembly(doc, bodies, guide, joints, assembly_name="Assembly")
    # Limits documented and bound to the sheet
    for j in asm.Group:
        pass
    jslider = doc.getObject("PlungerSlider")
    try:
        jslider.setExpression("LengthMax", S + "stroke")
    except Exception:
        pass
    if has_nut:
        # JCS1 sits at the hex underside (z=0); the nut top must sit at z = -(l3 - l5min)
        # (top of the usable thread).  Offset1 is expressed in JCS1's frame -> respect its axis sign.
        jn = doc.getObject("LockNutFixed")
        zsign = jn.Placement1.Rotation.multVec(App.Vector(0, 0, 1)).z
        sgn = "" if zsign > 0 else "-"
        jn.Offset1 = App.Placement(App.Vector(0, 0, (1 if zsign > 0 else -1) * -(E["l3"] - E["l5_min"])),
                                   App.Rotation())
        jn.setExpression(".Offset1.Base.z", f"{sgn}{S}z_nut_top")
    doc.recompute()
    return doc, sheet


def body_shapes(doc, travel=0.0):
    out = {}
    for b in doc.Objects:
        if b.TypeId != "PartDesign::Body":
            continue
        s = b.Shape.copy()
        if b.Name == "Plunger" and travel:
            s.translate(App.Vector(0, 0, travel))
        out[b.Name] = s
    return out


def export_step(doc, path, travel=0.0):
    shapes = body_shapes(doc, travel)
    Part.makeCompound(list(shapes.values())).exportStep(str(path))


def set_size(doc, sheet, size):
    sheet.set(sheet.getCellFromAlias("Size"), f"'{size}")
    doc.recompute()
    bad = [o.Name for o in doc.Objects if any(s in ("Invalid", "Error") for s in o.State)]
    if bad:
        raise RuntimeError(f"recompute errors for {size}: {bad}")


def main():
    if VAR.exists():
        shutil.rmtree(VAR)
    VAR.mkdir()
    for f in RUN.glob("model*.FCStd"):
        f.unlink()
    index = {}
    for tkey, (fname, has_knob, has_nut) in TYPES.items():
        doc, sheet = build_doc(tkey)
        for r in ROWS:
            size = r["Size"]
            set_size(doc, sheet, size)
            sku = f"GN617-{size}-{tkey}".replace("/", "_")
            designation = f"GN 617-{size.upper() if r['_series']=='inch' else size}-{tkey}"
            stroke = float(sheet.get("stroke"))
            export_step(doc, VAR / f"{sku}.step")
            export_step(doc, VAR / f"{sku}__moved.step", travel=stroke)
            sel = {"Size": size, "Type": tkey, "series": r["_series"], "thread": r["_thread"]}
            index[f"{sku}.step"] = {"designation": designation, "document": fname,
                                    "selectors": dict(sel, state="extended (rest)", travel_mm=0.0)}
            index[f"{sku}__moved.step"] = {"designation": designation, "document": fname,
                                           "selectors": dict(sel, state="retracted (far limit)",
                                                             travel_mm=stroke)}
        set_size(doc, sheet, DEFAULT_SIZE)
        doc.saveAs(str(RUN / fname))
        App.closeDocument(doc.Name)
        print(f"built {fname}")
    (VAR / "index.json").write_text(json.dumps(index, indent=1))
    print(f"exported {len(index)} STEP files")


if __name__ == "__main__":
    main()

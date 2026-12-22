# build.py - regenerates the GN 2295 library entry from scratch.
# Run (from this folder):  freecadcmd build.py
# Produces model.FCStd, variants/*.step, variants/index.json, components/*.stl, dimension_map.json
# Env: GN_STAGE=M0 additionally copies model.FCStd into M0/ ; GN_REVIEW=<dir> writes per-selection STLs for review.
import os, json, shutil
import FreeCAD as App, Part, Sketcher, Import, MeshPart, Mesh
import JointObject

HERE = os.getcwd()
# optional build options (used during review rounds): work/build_opts.json {"stage": "M0", "review": "work/stl_M0"}
OPTS = json.load(open("work/build_opts.json")) if os.path.exists("work/build_opts.json") else {}
OUT_DOC = os.path.join(HERE, "model.FCStd")
V = App.Vector

# ---------------------------------------------------------------- catalog table (mm), from manufacturer.pdf p.1
COLS = ["l2", "l1_TypeA", "l1_TypeI", "d1", "d2", "k", "l3", "l4", "l5", "l6", "m1_TypeA", "m1_TypeI", "m2", "m3", "m4", "s"]
ROWS = [
    [125, 72, 86, 6.6, 14, 40, 40, 40, 36, 43, 40.8, 55, 42.5, "-", "-", 3.5],
    [165, 72, 86, 6.6, 14, 40, 40, 80, 36, 43, 40.8, 55, "-", 37.5, 50, 3.5],
    [335, 72, 86, 6.6, 14, 40, 40, 250, 36, 43, 40.8, 55, "-", 72.5, 150, 3.5],
    [485, 72, 86, 6.6, 14, 40, 40, 400, 36, 43, 40.8, 55, "-", 72.5, 150, 3.5],
]
SIZES = [r[0] for r in ROWS]
TYPES = ["A", "I"]
L1 = {"A": 72, "I": 86}

# ---------------------------------------------------------------- assumptions (not given by the documents)
ASSUMPTIONS = [
    ("bore_d", "10", "knuckle bore = bearing-bushing sleeve outer diameter (not documented)"),
    ("pin_d", "6", "tapered dowel pin ISO 8741 nominal diameter = bushing inner diameter (not documented)"),
    ("bush_sleeve", "10", "bushing sleeve length into each adjacent knuckle (not documented)"),
    ("collar_d", "=d2", "bushing collar diameter: drawn/photographed flush with the knuckle"),
    ("cap_t", "1.5", "cover cap head protrusion beyond the leaf end, estimated from DRW (knuckle drawn ~1.5 mm beyond l2)"),
    ("cap_d", "=d2 - 1", "cover cap head diameter, estimated from PH (black cap slightly inside knuckle outline)"),
    ("cap_plug", "5", "cover cap plug depth into the knuckle bore (not documented)"),
    ("chamf", "0.5", "edge chamfer at knuckle-segment ends and pin/cap ends, estimated from DRW/PH"),
    ("csk_d", "12.4", "countersink diameter for DIN 7991 M6 (M6 inferred from d1 = 6.6)"),
    ("csk_angle", "90", "countersink angle, DIN 7991 head angle"),
    ("hole_e", "=l3 / 2", "outer-leaf hole centre from outer leaf end (drawn centred; fits every m2/m3/m4 chain)"),
]


def build_sheet(doc):
    sh = doc.addObject("Spreadsheet::Sheet", "Params")
    sh.Label = "Params"
    sh.set("A1", "GN 2295 catalog table (mm); '-' = not applicable. Table is data; the CURRENT cells below drive the model")
    for j, c in enumerate(COLS):
        sh.set(f"{chr(66 + j)}2", c)
    sh.set("A2", "row")
    for i, r in enumerate(ROWS):
        sh.set(f"A{3 + i}", f"row{i + 1}")
        for j, v in enumerate(r):
            sh.set(f"{chr(66 + j)}{3 + i}", str(v) if v != "-" else "'-")
    sh.set("A9", "SELECTORS (edit these)")
    sh.set("A10", "Size (l2)"); sh.set("B10", "125"); sh.setAlias("B10", "Size")
    sh.set("C10", "allowed: 125 / 165 / 335 / 485")
    sh.set("A11", "Type"); sh.set("B11", "A"); sh.setAlias("B11", "Type")
    sh.set("C11", "allowed: A (exterior leaves, l1=72) / I (interior leaves, l1=86); l1 is coupled to Type")
    sh.set("A12", "Identification"); sh.set("B12", "C"); sh.setAlias("B12", "Identification")
    sh.set("C12", "data only: C = with countersunk holes (single value)")
    sh.set("A13", "Finish"); sh.set("B13", "EL"); sh.setAlias("B13", "Finish")
    sh.set("C13", "data only: EL = anodized natural colour (not geometric)")

    def pick(col):
        L = chr(66 + COLS.index(col))
        return f"(Size == 125 ? {L}3 : (Size == 165 ? {L}4 : (Size == 335 ? {L}5 : {L}6)))"

    cur = [
        ("l1", f"=Type == <<A>> ? {pick('l1_TypeA')} : {pick('l1_TypeI')}", "overall width (implied = 2*l5 or 2*l6; not driving)"),
        ("l2", f"={pick('l2')}", "overall length (drives z of upper outer leaf)"),
        ("d1", f"={pick('d1')}", "countersunk hole bore diameter"),
        ("d2", f"={pick('d2')}", "knuckle diameter"),
        ("k", f"={pick('k')}", "DATA ONLY: customer profile width in assembly instruction, not a product dimension"),
        ("l3", f"={pick('l3')}", "outer leaf length"),
        ("l4", f"={pick('l4')}", "middle leaf length"),
        ("l5", f"={pick('l5')}", "axis to free edge, Type A"),
        ("l6", f"={pick('l6')}", "axis to free edge, Type I"),
        ("m1", f"=Type == <<A>> ? {pick('m1_TypeA')} : {pick('m1_TypeI')}", "hole to hole across the axis"),
        ("m2", f"=Size == 125 ? {pick('m2')} : 0", "0 = not applicable (l2 != 125)"),
        ("m3", f"=Size == 125 ? 0 : {pick('m3')}", "0 = not applicable (l2 = 125)"),
        ("m4", f"=Size == 125 ? 0 : {pick('m4')}", "0 = not applicable (l2 = 125)"),
        ("s_", f"={pick('s')}", "leaf thickness s (alias s_ because 's' is a reserved unit name)"),
    ]
    sh.set("A15", "CURRENT CATALOG DIMENSIONS")
    row = 16
    for a, e, note in cur:
        sh.set(f"A{row}", a); sh.set(f"B{row}", e); sh.setAlias(f"B{row}", a); sh.set(f"C{row}", note); row += 1
    row += 1
    sh.set(f"A{row}", "DERIVED (from the table)"); row += 1
    derived = [
        ("gap", "=(l2 - 2 * l3 - l4) / 2", "axial gap between leaves = bushing collar, implied by table (2.5)"),
        ("leaf_w", "=Type == <<A>> ? l5 : l6", "axis to free leaf edge for current Type (drives leaf width)"),
        ("hole_x", "=m1 / 2", "hole centre distance from axis (m1 split symmetrically about the axis)"),
        ("n_mid", "=Size == 125 ? 1 : (Size == 485 ? 3 : 2)", "number of middle-leaf holes (DRW views)"),
        ("m_first", "=Size == 125 ? m2 : m3", "outer hole to first middle hole"),
        ("pitch", "=n_mid > 1 ? m4 : 1", "pattern pitch (dummy 1 when only one hole)"),
        ("leaf_y0", "=Type == <<A>> ? d2 / 2 - s_ : -s_ / 2", "y of countersunk leaf face (faces -Y, the viewer of DRW top views)"),
        ("leaf_y1", "=leaf_y0 + s_", "y of flat mounting leaf face"),
    ]
    for a, e, note in derived:
        sh.set(f"A{row}", a); sh.set(f"B{row}", e); sh.setAlias(f"B{row}", a); sh.set(f"C{row}", note); row += 1
    row += 1
    sh.set(f"A{row}", "ASSUMPTIONS (not given by the documents)"); row += 1
    for a, v, note in ASSUMPTIONS:
        sh.set(f"A{row}", a); sh.set(f"B{row}", v); sh.setAlias(f"B{row}", a); sh.set(f"C{row}", note); row += 1
    row += 1
    sh.set(f"A{row}", "STANDARD PARTS (data)"); row += 1
    for a, e in [("pin_designation", "'ISO 8741 (called 'tapered dowel pin' in the catalog), size not documented"),
                 ("screw_designation", "'DIN 7991 M6 (inferred from d1; screw is not part of the product)")]:
        sh.set(f"A{row}", a); sh.set(f"B{row}", e); sh.setAlias(f"B{row}", a); row += 1
    row += 1
    sh.set(f"A{row}", "INTERFACE (design-around values, model coordinates)"); row += 1
    iface = [
        ("axis_x", "=0", "knuckle (rotation) axis = model Z axis through x=0, y=0"),
        ("axis_y", "=0", ""),
        ("mount_face_y", "=leaf_y1", "flat mounting face of all leaves (profile side)"),
        ("csk_face_y", "=leaf_y0", "countersunk face of all leaves (screw head side)"),
        ("hole_x_outer", "=hole_x", "x of outer-leaf holes"),
        ("hole_x_middle", "=-hole_x", "x of middle-leaf holes"),
        ("hole_z_upper", "=l2 - hole_e", "upper outer-leaf hole"),
        ("hole_z_lower", "=hole_e", "lower outer-leaf hole"),
        ("hole_z_mid_first", "=l2 - hole_e - m_first", "first middle-leaf hole; further holes every m4 downward (n_mid holes)"),
        ("leaf_end_upper", "=l2", "z of outer end of upper outer leaf"),
        ("leaf_end_lower", "=0", "z of outer end of lower outer leaf"),
        ("rot_range", "'not documented", "rotation range of middle leaf: not documented (joint has no limits)"),
    ]
    for a, e, note in iface:
        sh.set(f"A{row}", a); sh.set(f"B{row}", e); sh.setAlias(f"B{row}", a); sh.set(f"C{row}", note); row += 1
    return sh


# ---------------------------------------------------------------- sketch helpers
SH = None


def ev(e):
    return 0.0 if e == "0" else float(SH.evalExpression(e))


def add_poly(sk, pts):
    """closed polygon; every vertex driven by DistanceX/Y expressions to the sketch origin."""
    n = len(pts)
    g0 = sk.GeometryCount
    P = [V(ev(x), ev(y), 0) for x, y in pts]
    for i in range(n):
        sk.addGeometry(Part.LineSegment(P[i], P[(i + 1) % n]), False)
    sk.addConstraint([Sketcher.Constraint("Coincident", g0 + i, 2, g0 + (i + 1) % n, 1) for i in range(n)])
    for i, (xe, ye) in enumerate(pts):
        for kind, e in (("DistanceX", xe), ("DistanceY", ye)):
            if e == "0":
                sk.addConstraint(Sketcher.Constraint("PointOnObject", g0 + i, 1, -2 if kind == "DistanceX" else -1))
            else:
                c = sk.addConstraint(Sketcher.Constraint(kind, -1, 1, g0 + i, 1, ev(e)))
                sk.setExpression(f"Constraints[{c}]", e)


def add_circle(sk, xe, ye, re):
    g = sk.addGeometry(Part.Circle(V(ev(xe), ev(ye), 0), V(0, 0, 1), ev(re)), False)
    for kind, e in (("DistanceX", xe), ("DistanceY", ye)):
        if e == "0":
            sk.addConstraint(Sketcher.Constraint("PointOnObject", g, 3, -2 if kind == "DistanceX" else -1))
        else:
            c = sk.addConstraint(Sketcher.Constraint(kind, -1, 1, g, 3, ev(e)))
            sk.setExpression(f"Constraints[{c}]", e)
    c = sk.addConstraint(Sketcher.Constraint("Diameter", g, 2 * ev(re)))
    sk.setExpression(f"Constraints[{c}]", f"2 * ({re})")


R_XZ = App.Rotation(V(1, 0, 0), 90)   # sketch u->X, v->Z, normal -Y
R_XY = App.Rotation()


def sketch(body, name, rot, base_expr=None):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.MapMode = "Deactivated"
    pl = App.Placement(V(0, 0, 0), rot)
    for k, e in (base_expr or {}).items():
        setattr(pl.Base, k, ev(e))
    sk.Placement = pl
    for k, e in (base_expr or {}).items():
        sk.setExpression(f".Placement.Base.{k}", e)
    return sk


def revolve(body, name, sk):
    r = body.newObject("PartDesign::Revolution", name)
    r.Profile = sk
    r.ReferenceAxis = (sk, ["V_Axis"])
    r.Angle = 360
    sk.Visibility = False
    return r


P = "Params."


def barrel(body, z0, z1, name="Knuckle"):
    """knuckle segment with chamfered ends z0..z1"""
    c = f"{P}chamf"
    pts = [("0", z0), (f"{P}d2 / 2 - {c}", z0), (f"{P}d2 / 2", f"{z0} + {c}"), (f"{P}d2 / 2", f"{z1} - {c}"),
           (f"{P}d2 / 2 - {c}", z1), ("0", z1)]
    sk = sketch(body, name + "Profile", R_XZ)
    add_poly(sk, pts)
    return revolve(body, name, sk)


def leaf_pad(body, side, z0, length, name="Leaf"):
    sk = sketch(body, name + "Sketch", R_XY, {"z": z0})
    w = f"{P}leaf_w"
    if side > 0:
        pts = [("0", f"{P}leaf_y0"), (w, f"{P}leaf_y0"), (w, f"{P}leaf_y1"), ("0", f"{P}leaf_y1")]
    else:
        pts = [(f"-{w}", f"{P}leaf_y0"), ("0", f"{P}leaf_y0"), ("0", f"{P}leaf_y1"), (f"-{w}", f"{P}leaf_y1")]
    add_poly(sk, pts)
    pad = body.newObject("PartDesign::Pad", name)
    pad.Profile = sk
    pad.setExpression("Length", length)
    sk.Visibility = False
    return pad


def bore(body, zmid):
    sk = sketch(body, "BoreSketch", R_XY, {"z": zmid})
    add_circle(sk, "0", "0", f"{P}bore_d / 2")
    p = body.newObject("PartDesign::Pocket", "Bore")
    p.Profile = sk; p.Type = "ThroughAll"; p.SideType = "Symmetric"
    sk.Visibility = False
    return p


def csk_hole(body, xe, ze, name="Hole"):
    sk = sketch(body, name + "Sketch", R_XZ, {"y": f"{P}leaf_y0"})
    add_circle(sk, xe, ze, f"{P}d1 / 2")
    h = body.newObject("PartDesign::Hole", name)
    h.Profile = sk
    h.Threaded = False
    h.setExpression("Diameter", f"{P}d1")
    h.DepthType = "ThroughAll"
    h.HoleCutType = "Countersink"
    h.setExpression("HoleCutDiameter", f"{P}csk_d")
    h.setExpression("HoleCutCountersinkAngle", f"{P}csk_angle")
    h.DrillPoint = "Flat"
    sk.Visibility = False
    return h


def make_leaf(doc, name, side, z0, length, hole):
    b = doc.addObject("PartDesign::Body", name)
    kn = barrel(b, z0, f"{z0} + {length}")
    leaf_pad(b, side, z0, length)
    bore(b, f"{z0} + {length} / 2")
    doc.recompute()
    h = csk_hole(b, hole[0], hole[1])
    doc.recompute()
    return b, kn, h


def make_bushing(doc, name, zb):
    """collar sits in the gap zb..zb+gap; sleeves reach bush_sleeve into both adjacent knuckle bores"""
    b = doc.addObject("PartDesign::Body", name)
    ri, rs, rc, sl, g = f"{P}pin_d / 2", f"{P}bore_d / 2", f"{P}collar_d / 2", f"{P}bush_sleeve", f"{P}gap"
    pts = [(ri, f"{zb} - {sl}"), (rs, f"{zb} - {sl}"), (rs, zb), (rc, zb), (rc, f"{zb} + {g}"), (rs, f"{zb} + {g}"),
           (rs, f"{zb} + {g} + {sl}"), (ri, f"{zb} + {g} + {sl}")]
    sk = sketch(b, "BushingProfile", R_XZ); add_poly(sk, pts)
    return b, revolve(b, "Bushing", sk)


def make_pin(doc, name, zb):
    b = doc.addObject("PartDesign::Body", name)
    r, c, sl, g = f"{P}pin_d / 2", f"{P}chamf", f"{P}bush_sleeve", f"{P}gap"
    z0, z1 = f"{zb} - {sl}", f"{zb} + {g} + {sl}"
    pts = [("0", z0), (f"{r} - {c}", z0), (r, f"{z0} + {c}"), (r, f"{z1} - {c}"), (f"{r} - {c}", z1), ("0", z1)]
    sk = sketch(b, "PinProfile", R_XZ); add_poly(sk, pts)
    return b, revolve(b, "Pin", sk)


def make_cap(doc, name, zend, sgn):
    """sgn=+1: cap on the top end (head above zend); -1: bottom end"""
    b = doc.addObject("PartDesign::Body", name)
    rp, rh, t, c, pl = f"{P}bore_d / 2", f"{P}cap_d / 2", f"{P}cap_t", f"{P}chamf", f"{P}cap_plug"
    op, iop = ("+", "-") if sgn > 0 else ("-", "+")
    pts = [("0", f"{zend} {iop} {pl}"), (rp, f"{zend} {iop} {pl}"), (rp, zend), (rh, zend),
           (rh, f"{zend} {op} {t} {iop} {c}"), (f"{rh} - {c}", f"{zend} {op} {t}"), ("0", f"{zend} {op} {t}")]
    sk = sketch(b, "CapProfile", R_XZ); add_poly(sk, pts)
    return b, revolve(b, "Cap", sk)


def circle_edge(feat, r, z, tol=1e-4):
    """edge name in the body's tip shape (assembly references resolve against the tip)"""
    feat = feat.getParentGeoFeatureGroup().Tip
    for i, e in enumerate(feat.Shape.Edges):
        if isinstance(e.Curve, Part.Circle) and abs(e.Curve.Radius - r) < tol and abs(e.Curve.Center.z - z) < tol:
            return f"Edge{i + 1}"
    raise RuntimeError(f"no circle r={r} z={z} in {feat.Name}")


def build():
    global SH
    if os.path.exists(OUT_DOC):
        os.remove(OUT_DOC)
    doc = App.newDocument("GN2295")
    sh = build_sheet(doc)
    doc.recompute()
    SH = sh
    bodies = {}
    bodies["OuterLeaf_Upper"], knU, _ = make_leaf(doc, "OuterLeaf_Upper", +1, f"{P}l2 - {P}l3", f"{P}l3",
                                                 (f"{P}hole_x", f"{P}l2 - {P}hole_e"))
    bodies["OuterLeaf_Lower"], knL, _ = make_leaf(doc, "OuterLeaf_Lower", +1, "0", f"{P}l3", (f"{P}hole_x", f"{P}hole_e"))
    bm, knM, hm = make_leaf(doc, "MiddleLeaf", -1, f"{P}l3 + {P}gap", f"{P}l4",
                            (f"-{P}hole_x", f"{P}l2 - {P}hole_e - {P}m_first"))
    bodies["MiddleLeaf"] = bm
    lp = bm.newObject("PartDesign::LinearPattern", "MiddleHolePattern")
    lp.Originals = [hm]
    lp.Direction = (bm.Origin.OriginFeatures[2], [""])  # body Z axis
    lp.Reversed = True
    lp.Mode = "Spacing"
    lp.setExpression("Offset", f"{P}pitch")
    lp.setExpression("Occurrences", f"{P}n_mid")
    bm.Tip = lp
    zbU = f"{P}l2 - {P}l3 - {P}gap"
    bodies["Bushing_Upper"], buU = make_bushing(doc, "Bushing_Upper", zbU)
    bodies["Bushing_Lower"], buL = make_bushing(doc, "Bushing_Lower", f"{P}l3")
    bodies["Pin_Upper"], piU = make_pin(doc, "Pin_Upper", zbU)
    bodies["Pin_Lower"], piL = make_pin(doc, "Pin_Lower", f"{P}l3")
    bodies["Cap_Upper"], caU = make_cap(doc, "Cap_Upper", f"{P}l2", +1)
    bodies["Cap_Lower"], caL = make_cap(doc, "Cap_Lower", "0", -1)
    doc.recompute()

    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    jg = asm.newObject("Assembly::JointGroup", "Joints")
    for b in bodies.values():
        asm.addObject(b)
    doc.recompute()
    # Every body carries a datum coordinate system 'AxisFrame' on the knuckle axis (model origin, Z = knuckle axis).
    # All component geometry is modelled in assembled coordinates, so joints connect AxisFrame to AxisFrame;
    # datum references survive size/type changes (edge references in the leaves are renumbered when hole counts change).
    frames = {}
    for n, b in bodies.items():
        f = b.newObject("PartDesign::CoordinateSystem", "AxisFrame")
        f.Label = n + "_AxisFrame"
        f.MapMode = "Deactivated"
        f.Placement = App.Placement()
        frames[n] = f
    doc.recompute()
    g = jg.newObject("App::FeaturePython", "GroundedJoint")
    JointObject.GroundedJoint(g, bodies["OuterLeaf_Upper"])

    def joint(label, typ, n1, n2):
        j = jg.newObject("App::FeaturePython", label)
        JointObject.Joint(j, typ)
        j.Label = label
        f1, f2 = frames[n1].Name, frames[n2].Name
        j.Proxy.setJointConnectors(j, [[bodies[n1], [f"{f1}.", f"{f1}."]], [bodies[n2], [f"{f2}.", f"{f2}."]]])
        return j

    joint("Fixed_OuterLeafLower", 0, "OuterLeaf_Upper", "OuterLeaf_Lower")   # both screwed to the same frame part
    joint("Fixed_BushingUpper", 0, "OuterLeaf_Upper", "Bushing_Upper")
    joint("Fixed_PinUpper", 0, "Bushing_Upper", "Pin_Upper")
    joint("Fixed_CapUpper", 0, "OuterLeaf_Upper", "Cap_Upper")
    joint("Fixed_BushingLower", 0, "OuterLeaf_Lower", "Bushing_Lower")
    joint("Fixed_PinLower", 0, "Bushing_Lower", "Pin_Lower")
    joint("Fixed_CapLower", 0, "OuterLeaf_Lower", "Cap_Lower")
    joint("Revolute_MiddleLeaf", 1, "Pin_Upper", "MiddleLeaf")   # middle leaf turns on the pins/bushings about Z
    # rotation range is not documented -> no limits enabled (see report)
    doc.recompute()
    asm.solve()
    doc.recompute()
    return doc, sh, asm, bodies


# ---------------------------------------------------------------- selection / export helpers
def variant_name(size, typ):
    return f"GN2295-{L1[typ]}-{size}-{typ}-C-EL"


def select(doc, sh, asm, size, typ):
    sh.set("Size", str(size)); sh.set("Type", typ)
    doc.recompute(); asm.solve(); doc.recompute()
    bad = [o.Name for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    if bad:
        raise RuntimeError(f"objects in error for {size}/{typ}: {bad}")


def write_stls(bodies, outdir):
    os.makedirs(outdir, exist_ok=True)
    files = []
    for n, b in bodies.items():
        m = MeshPart.meshFromShape(Shape=b.Shape, LinearDeflection=0.05, AngularDeflection=0.2)
        f = os.path.join(outdir, n + ".stl"); m.write(f); files.append(f)
    return files


def dims_for(sh, size, typ):
    """dimension points in model coordinates for the current (flat, main view) state"""
    g = lambda a: float(sh.get(a))
    l2, l3, l4, gap, w, hx, y0, y1 = g("l2"), g("l3"), g("l4"), g("gap"), g("leaf_w"), g("hole_x"), g("leaf_y0"), g("leaf_y1")
    d1, d2, s, he, n, mf = g("d1"), g("d2"), g("s_"), g("hole_e"), int(round(g("n_mid"))), g("m_first")
    pitch = g("pitch")
    zU, zL = l2 - he, he
    zmid = [zU - mf - i * pitch for i in range(n)]
    zm_leaf = l3 + gap + l4 / 2
    D = []
    add = lambda sym, view, p1, p2, val, kind="length": D.append(
        {"symbol": sym, "view": view, "kind": kind, "state": "main", "p1": [round(v, 4) for v in p1],
         "p2": [round(v, 4) for v in p2], "table_value": val})
    topv = "top_125" if size == 125 else ("top_165_335" if size in (165, 335) else "top_485")
    secv = "section_A" if typ == "A" else "section_I"
    if size == 125:
        add("l1", topv, (-w, y1, zm_leaf), (w, y1, zm_leaf), L1[typ])
    else:
        add("l1", topv, (-w, y1, zm_leaf), (w, y1, zm_leaf), L1[typ])
    add("l2", topv, (w, y1, 0.0), (w, y1, l2), l2)
    add("l3", topv, (w, y1, l2 - l3), (w, y1, l2), l3)
    add("l3", topv, (w, y1, 0.0), (w, y1, l3), l3)
    add("l4", topv, (-w, y1, l3 + gap), (-w, y1, l3 + gap + l4), l4)
    if typ == "A":
        add("l5", secv, (0.0, y1, zU), (w, y1, zU), g("l5"))
    else:
        add("l6", secv, (0.0, 0.0, zU), (w, 0.0, zU), g("l6"))
    add("d1", secv, (hx - d1 / 2, y1, zU), (hx + d1 / 2, y1, zU), d1, "diameter")
    add("d2", secv, (-d2 / 2, 0.0, zU), (d2 / 2, 0.0, zU), d2, "diameter")
    add("s", secv, (w, y0, zU), (w, y1, zU), s)
    add("m1", topv, (-hx, y1, zmid[0]), (hx, y1, zmid[0]), g("m1"))
    if size == 125:
        add("m2", topv, (hx, y1, zU), (hx, y1, zmid[0]), g("m2"))
        add("m2", topv, (hx, y1, zL), (hx, y1, zmid[-1]), g("m2"))
    else:
        add("m3", topv, (hx, y1, zU), (hx, y1, zmid[0]), g("m3"))
        add("m3", topv, (hx, y1, zL), (hx, y1, zmid[-1]), g("m3"))
        for i in range(n - 1):
            add("m4", topv, (-hx, y1, zmid[i]), (-hx, y1, zmid[i + 1]), g("m4"))
    D.append({"symbol": "k", "view": "assembly_A" if typ == "A" else "assembly_I", "kind": "length", "state": "main",
              "p1": None, "p2": None, "table_value": g("k"),
              "reason": "k is the width of the customer's aluminium profile in the assembly instruction, not a dimension of the product"})
    return D


def main():
    doc, sh, asm, bodies = build()
    doc.saveAs(OUT_DOC)
    if OPTS.get("stage"):
        os.makedirs(OPTS["stage"], exist_ok=True)
        shutil.copy(OUT_DOC, os.path.join(OPTS["stage"], "model.FCStd"))
    os.makedirs("variants", exist_ok=True)
    index, dmap = {}, {"sizes": {}, "motions": [
        {"name": "rotation of the middle leaf about the knuckle axis", "joint": "Revolute_MiddleLeaf", "kind": "angle",
         "min": None, "max": None, "source": "not documented"}]}
    review = OPTS.get("review")
    for typ in TYPES:
        for size in SIZES:
            select(doc, sh, asm, size, typ)
            for n, b in bodies.items():
                if not b.Placement.isIdentity(1e-6):
                    raise RuntimeError(f"{n} moved off its modelled position: {b.Placement}")
            name = variant_name(size, typ)
            Import.export(list(bodies.values()), os.path.join("variants", name + ".step"))
            index[name + ".step"] = {"designation": f"GN 2295-{L1[typ]}-{size}-{typ}-C-EL", "document": "model.FCStd",
                                     "selectors": {"Size": size, "Type": typ, "Identification": "C", "Finish": "EL"},
                                     "pose": "main drawing view (leaves flat, Revolute_MiddleLeaf angle 0)"}
            dmap["sizes"][name] = dims_for(sh, size, typ)
            if review:
                write_stls(bodies, os.path.join(review, f"{size}_{typ}"))
    index["_note"] = "File names use '-' instead of spaces; no motion-end variants exist because the rotation range is not documented."
    json.dump(index, open("variants/index.json", "w"), indent=1)
    json.dump(dmap, open("dimension_map.json", "w"), indent=1)
    select(doc, sh, asm, 125, "A")
    write_stls(bodies, "components")
    doc.save()
    print("BUILD_DONE")


main()

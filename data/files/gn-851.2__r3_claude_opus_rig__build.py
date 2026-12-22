#!/usr/bin/env python3
"""build.py - GN 851.2 horizontal latch-type toggle clamp, native parametric FreeCAD 1.1 family.

Run:
  <project>/experiments/bin/fcpython build.py

Produces (from scratch, every run):
  model.FCStd        Type T4 (with U-bolt latch + DIN 985 nuts, with catch)
  model_T.FCStd      Type T  (without U-bolt latch, with catch) - a body disappears -> own document
  variants/<SKU>.step, variants/<SKU>__moved.step (lever at the documented-open limit), variants/index.json

Coordinate frame (identical for every size, clamped rest pose = catalog main drawing):
  +X  along the latch axis, from the catch toward the handle
  +Z  up (handle top side);  Y transverse (side-view drawing normal)
  X = 0  catch-side (bearing) face of the vertical mounting flange
  Z = 0  latch axis (U-bolt leg axes / trunnion axis)
"""
from __future__ import annotations

import json
import math
import pathlib
import re
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))

import FreeCAD as App  # noqa: E402
import Part  # noqa: E402
import Sketcher  # noqa: E402

import vibe_fc_lib as vl  # noqa: E402

FAMILY = json.loads((HERE / "family.json").read_text())
SIZES = [row["Size"] for row in FAMILY["table"]["rows"]]
DEFAULT_SIZE = SIZES[0]

# ----------------------------------------------------------------------------------------------
# Engineering assumptions (NOT in the catalog) - every one is documented in report.md
# ----------------------------------------------------------------------------------------------
THETA_OPEN = 150.0     # minimum lever opening angle, scaled from the phantom outline (questions.md Q4)
THETA_MAX = 175.0      # search ceiling for the per-size opening angle (see kinematic_solve)
PIVOT_MARGIN = 0.01    # pivot centre must sit >= this far behind the flange catch face (x = 0)
K_PIVOT = 0.25         # lever pivot height above latch axis = min(K*L, z_ht - R_e - 0.3) -> over-centre
DIN985 = {4: (7.0, 5.0), 6: (10.0, 6.0), 8: (13.0, 8.0)}      # thread -> (across flats, height)
ISO4762 = {4: (7.0, 4.0), 6: (10.0, 6.0), 8: (13.0, 8.0)}     # rig screws: thread -> (head dia, head height)


def kinematic_solve(row: dict) -> dict:
    """Size the simplified 3-link toggle so the U-bolt end travels exactly w1 between clamped and open.

    Lever pivot P, trunnion T on the lever, |P->T| horizontal component L, P is z_p above the latch
    axis (over-centre lock: the latch pull produces a closing moment). At theta_open the U-bolt is
    tilted (psi) so that its bight end sits back on the latch-axis height (phantom outline).

    theta_open = smallest angle >= THETA_OPEN (phantom-scaled 150 deg) for which the pivot centre lies at
    or behind the flange's catch-side face (P_x >= 0, "lever eye above the base" in the side view).
    test_rig.py caught P_x < 0 at a fixed 150 deg: the pivot boss overhung the customer seat and the
    catch screw head (Base|Fixture 2.37 mm^3, Base|CatchScrew2 0.22 mm^3 at size 320).
    """
    d1, s, r, w1 = float(row["d1n"]), float(row["s"]), float(row["r"]), float(row["w1"])
    z_ht = float(row["h1"]) - float(row["m2"]) - float(row["b1"])
    r_e = d1 / 2 + 0.2 + s
    x_t0 = -(float(row["l2"]) + float(row["b4"])) - d1 + r      # trunnion x before subtracting gap_b

    def f(L, th):
        zp = min(K_PIVOT * L, z_ht - r_e - 0.3)
        x_rel = L * math.cos(th) + zp * math.sin(th)
        z_rel = L * math.sin(th) - zp * math.cos(th)
        rise = z_rel + zp
        psi = math.asin(min(1.0, max(0.0, rise / r)))
        # Bight outer end = bight-centre - d1/2, bight centre sits (r - d1/2) from the trunnion along the
        # U-bolt. Tilting the U-bolt by psi SHORTENS its horizontal reach by (r - d1/2)(1 - cos psi), so it
        # is subtracted from the trunnion travel (test_rig.py caught the former '+' sign: stroke ~12% short).
        return (L - x_rel) - (r - d1 / 2) * (1 - math.cos(psi)), zp, psi

    def solve(theta_deg):
        th = math.radians(theta_deg)
        lo, hi = 1.0, 400.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if f(mid, th)[0] < w1:
                lo = mid
            else:
                hi = mid
        L = 0.5 * (lo + hi)
        _, zp, psi = f(L, th)
        # dead-centre overshoot of the trunnion (+X) during opening = zp^2/(2L); keep 0.15 mm extra
        gap = zp * zp / (2 * L) + 0.15
        return L, zp, psi, gap, x_t0 - gap - L

    theta = THETA_OPEN
    L, zp, psi, gap, p_x = solve(theta)
    while p_x < PIVOT_MARGIN and theta < THETA_MAX:
        theta += 0.25
        L, zp, psi, gap, p_x = solve(theta)
    if p_x < PIVOT_MARGIN:
        raise RuntimeError(f"size {row['Size']}: no opening angle <= {THETA_MAX} keeps pivot behind flange")
    return {"L_pt": round(L, 4), "z_p": round(zp, 4), "psi_t": round(math.degrees(psi), 4),
            "gap_b": round(gap, 4), "theta_open": theta}


def catalog_rows() -> tuple[list[str], list[dict]]:
    # 'a' and 's' are renamed a_c / s_t: 's' (second) and 'psi' are FreeCAD unit tokens -> invalid aliases
    cols = ["Size", "F_H", "a_c", "b1", "b2", "b3", "b4", "b5", "d1", "d2", "h1", "h2", "l1", "l2",
            "m1", "m2", "m3", "m4", "m5", "r", "s_t", "w1", "w2",
            "theta_open", "L_pt", "z_p", "psi_t", "gap_b", "nut_af", "nut_m", "dk", "k_head"]
    rows = []
    for src in FAMILY["table"]["rows"]:
        row = dict(src)
        d1n = int(str(src["d1"]).upper().replace("M", "").strip())
        row["d1n"] = d1n
        row.update(kinematic_solve(row))
        row["d1"] = float(d1n)                  # numeric nominal thread diameter (M4 -> 4.0)
        row["a_c"], row["s_t"] = src["a"], src["s"]
        row["nut_af"], row["nut_m"] = DIN985[d1n]
        row["dk"], row["k_head"] = ISO4762[d1n]
        rows.append({c: row[c] for c in cols})
    return cols, rows


# Derived dimensions: written as Spreadsheet formulas AND evaluated in Python (seed values).
DERIVED = [
    ("c_gap", "0.5"),                         # running clearance lever cheek <-> base web
    ("t_c", "s_t"),                             # catch sheet thickness (assumed = s_t)
    ("x_cf", "-(l_2 + b_4)"),                 # catch front end (catch rear sits l2 from flange)
    ("x_cr", "-l_2"),
    ("x_b", "x_cf - d_1 - gap_b"),            # U-bolt bight outer end (hooked in front of catch nose)
    ("x_bc", "x_b + d_1 / 2"),
    ("x_t", "x_b + r"),                       # U-bolt latch pivot point (r at w2 = 0)
    ("x_end", "x_b + l_1"),                   # handle end (l1 overall)
    ("z_fb", "-(m_2 + b_1)"),                 # flange bottom
    ("z_ft", "-m_2"),                         # flange top (m2 below latch axis)
    ("z_hc", "-(m_2 + b_1 / 2)"),             # hole pattern centre
    ("z_ht", "h_1 - m_2 - b_1"),              # handle top (h1 above flange bottom)
    ("P_x", "x_t - L_pt"),                    # lever pivot on base
    ("R_e", "d_1 / 2 + 0.2 + s_t"),             # pivot eye / boss radius
    ("d_pin", "d_1"),
    ("d_pinhole", "d_1 + 0.4"),
    ("y_in", "s_t + c_gap"),                    # lever cheek inner face
    ("y_out", "2 * s_t + c_gap"),               # lever cheek outer face
    ("leg_y", "(b_3 - d_1) / 2"),             # U-bolt leg axis offset
    ("y_tr", "leg_y + d_1 / 2 + 1"),          # trunnion half length
    ("D_t", "1.8 * d_1 + 1"),                 # trunnion diameter
    ("D_th", "D_t + 0.4"),                    # trunnion bearing hole in lever cheeks
    ("D_col", "D_t + 1"),                     # trunnion thrust collar between cheeks
    ("R_t", "D_t / 2 + 1.7"),                 # lever lobe radius around trunnion
    ("x_k", "x_t + R_t"),
    ("x_g", "s_t + 0.85 * b_1"),                # gusset reach behind flange
    ("z_gs", "-(m_2 + 0.28 * b_1)"),
    ("x_gb", "s_t + 0.15 * b_1"),
    ("x_nk", "P_x + 0.7 * R_e"),              # neck that carries the pivot boss
    ("z_nk", "-(m_2 + 0.5)"),
    ("nut_r", "nut_af * 0.5773502692"),       # hex circumradius
    ("x_n1", "x_t - D_t / 2 - nut_m"),
    ("x_n2", "x_t + D_t / 2"),
    ("tail_end", "x_t + D_t / 2 + nut_m + 1.5 * d_1"),
    ("x_h0", "tail_end + 2"),                 # grip start
    ("H_g", "0.3 * h_1"),
    ("W_g", "b_3 - 2 * d_1 - 1"),             # grip width (< inner gap of U-bolt legs)
    ("w_lip", "b_3 - 2 * d_1 - 1"),           # catch nose width (legs pass beside it)
    ("L_lip", "m_4 - dk / 2 - 0.5"),          # catch nose return (stops before screw head)
    ("z_cb", "-a_c"),                           # catch underside
    ("z_ct", "h_2 - a_c"),                      # catch top
    ("x_ch1", "x_cf + m_4"),
    ("x_ch2", "x_cf + m_4 + m_5"),
    ("lev_dx", "x_t - P_x"),
    ("lev_dz", "-z_p"),
    ("lev_len", "sqrt(lev_dx * lev_dx + lev_dz * lev_dz)"),
    ("n_x", "-lev_dz / lev_len * R_e"),
    ("n_z", "lev_dx / lev_len * R_e"),
    ("pk_x0", "P_x - R_e - 1"),
    ("pk_x1", "x_t + R_t + 0.5"),
    ("pk_z0", "-(R_t + R_e + 2)"),
    ("pk_z1", "z_p + R_e + R_t + 2"),
]
DERIVED_ROW0 = 120
FUNCS = {"sqrt": math.sqrt}
IDENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


class Params:
    """Python mirror of the active Spreadsheet row (seed values for constraints)."""

    def __init__(self, row: dict, alias_map: dict):
        self.v = {}
        for col, val in row.items():
            al = alias_map.get(col, vl.safe_alias(col))
            try:
                self.v[al] = float(val)
            except (TypeError, ValueError):
                pass
        for name, expr in DERIVED:
            self.v[name] = self.ev(expr)

    def ev(self, expr: str) -> float:
        return float(eval(expr, {"__builtins__": {}}, {**FUNCS, **self.v}))

    def __getitem__(self, k):
        return self.v[k]


def sheet_expr(expr: str) -> str:
    return IDENT.sub(lambda m: m.group(0) if m.group(0) in FUNCS else f"Spreadsheet.{m.group(0)}", expr)


# ----------------------------------------------------------------------------------------------
# Sketch helpers (sign-safe: global coordinates are mapped onto whatever local axes the plane has)
# ----------------------------------------------------------------------------------------------
CANON = {"XZ_Plane": (0, 2), "YZ_Plane": (1, 2), "XY_Plane": (0, 1)}


def _axis(vec):
    comps = [vec.x, vec.y, vec.z]
    i = max(range(3), key=lambda k: abs(comps[k]))
    return i, (1 if comps[i] > 0 else -1)


class Sk:
    def __init__(self, doc, body, P: Params, role: str, name: str, offset: str | None = None):
        self.doc, self.P, self.role = doc, P, role
        planes = {f.Role: f for f in body.Origin.OriginFeatures}
        sk = body.newObject("Sketcher::SketchObject", name)
        sk.AttachmentSupport = (planes[role], [""])
        sk.MapMode = "FlatFace"
        doc.recompute()
        rot = sk.Placement.Rotation
        self.u = _axis(rot.multVec(App.Vector(1, 0, 0)))
        self.v = _axis(rot.multVec(App.Vector(0, 1, 0)))
        self.n = _axis(rot.multVec(App.Vector(0, 0, 1)))
        if offset is not None:
            # move the sketch plane along its normal to global coordinate `offset`
            val = self.n[1] * P.ev(offset)
            sk.AttachmentOffset = App.Placement(App.Vector(0, 0, val), App.Rotation())
            sk.setExpression("AttachmentOffset.Base.z", f"{self.n[1]} * ({sheet_expr(offset)})")
            doc.recompute()
        self.sk = sk

    # global (A, B) along the plane's canonical axes -> local (u, v)
    def _local(self, a: str, b: str):
        ca, cb = CANON[self.role]
        g = {ca: a, cb: b}
        return (self.u[1], g[self.u[0]]), (self.v[1], g[self.v[0]])

    def _fix(self, gi: int, pos: int, sign: int, expr: str, horiz: bool):
        if expr.strip() == "0":
            self.sk.addConstraint(Sketcher.Constraint("PointOnObject", gi, pos, -2 if horiz else -1))
            return
        val = sign * self.P.ev(expr)
        kind = "DistanceX" if horiz else "DistanceY"
        vl.add_expr_constraint(self.sk, Sketcher.Constraint(kind, -1, 1, gi, pos, val),
                               f"{sign} * ({sheet_expr(expr)})")

    def _uv(self, a: str, b: str):
        (su, eu), (sv, ev) = self._local(a, b)
        return su * self.P.ev(eu), sv * self.P.ev(ev), (su, eu), (sv, ev)

    def polygon(self, pts: list[tuple[str, str]]):
        n = len(pts)
        uv = [self._uv(a, b) for a, b in pts]
        first = None
        for i in range(n):
            u0, v0 = uv[i][0], uv[i][1]
            u1, v1 = uv[(i + 1) % n][0], uv[(i + 1) % n][1]
            gi = self.sk.addGeometry(Part.LineSegment(App.Vector(u0, v0, 0), App.Vector(u1, v1, 0)))
            first = gi if first is None else first
        for i in range(n):
            gi, gn = first + i, first + (i + 1) % n
            self.sk.addConstraint(Sketcher.Constraint("Coincident", gi, 2, gn, 1))
        for i in range(n):
            (su, eu), (sv, ev) = uv[i][2], uv[i][3]
            self._fix(first + i, 1, su, eu, True)
            self._fix(first + i, 1, sv, ev, False)

    def circle(self, a: str, b: str, dia: str):
        u, v, (su, eu), (sv, ev) = self._uv(a, b)
        gi = self.sk.addGeometry(Part.Circle(App.Vector(u, v, 0), App.Vector(0, 0, 1), self.P.ev(dia) / 2))
        self._fix(gi, 3, su, eu, True)
        self._fix(gi, 3, sv, ev, False)
        vl.add_expr_constraint(self.sk, Sketcher.Constraint("Diameter", gi, self.P.ev(dia)), sheet_expr(dia))

    def rect(self, a0, b0, a1, b1):
        self.polygon([(a0, b0), (a1, b0), (a1, b1), (a0, b1)])

    def hexagon(self, ca: str, cb: str, rr: str):
        """Hex nut profile, flats facing +-A (A = Y for a YZ sketch) - circumradius rr."""
        k = 0.8660254038
        self.polygon([
            (f"{ca}", f"{cb} + {rr}"),
            (f"{ca} - {k} * {rr}", f"{cb} + 0.5 * {rr}"),
            (f"{ca} - {k} * {rr}", f"{cb} - 0.5 * {rr}"),
            (f"{ca}", f"{cb} - {rr}"),
            (f"{ca} + {k} * {rr}", f"{cb} - 0.5 * {rr}"),
            (f"{ca} + {k} * {rr}", f"{cb} + 0.5 * {rr}"),
        ])


def _symmetric(f):
    """FreeCAD 1.1: symmetric extrusion is SideType = 'Symmetric' (Midplane kept for older builds)."""
    if "SideType" in f.PropertiesList:
        f.SideType = "Symmetric"
    else:
        f.Midplane = True


def pad(body, sk: Sk, name, length: str, P: Params, midplane=False, along_positive=True):
    f = body.newObject("PartDesign::Pad", name)
    f.Profile = sk.sk
    f.Length = P.ev(length)
    f.setExpression("Length", sheet_expr(length))
    if midplane:
        _symmetric(f)
    else:
        f.Reversed = (sk.n[1] < 0) == along_positive
    return f


def pad_two(body, sk: Sk, name, pos_len: str, neg_len: str, P: Params):
    """Extrude from the sketch plane pos_len toward +global normal axis and neg_len toward -axis."""
    f = body.newObject("PartDesign::Pad", name)
    f.Profile = sk.sk
    f.SideType = "Two sides"          # FreeCAD 1.1 (replaces Type = "TwoLengths")
    f.Type2 = "Length"
    a, b = (pos_len, neg_len) if sk.n[1] > 0 else (neg_len, pos_len)
    f.Length, f.Length2 = P.ev(a), P.ev(b)
    f.setExpression("Length", sheet_expr(a))
    f.setExpression("Length2", sheet_expr(b))
    return f


def pocket_through(body, sk: Sk, name):
    f = body.newObject("PartDesign::Pocket", name)
    f.Profile = sk.sk
    f.Type = "ThroughAll"
    _symmetric(f)
    return f


def pocket_mid(body, sk: Sk, name, length: str, P: Params):
    f = body.newObject("PartDesign::Pocket", name)
    f.Profile = sk.sk
    f.Length = P.ev(length)
    f.setExpression("Length", sheet_expr(length))
    _symmetric(f)
    return f


# ----------------------------------------------------------------------------------------------
# Bodies (one PartDesign::Body per rigid link)
# ----------------------------------------------------------------------------------------------
def build_base(doc, P):
    b = doc.addObject("PartDesign::Body", "Base")
    s = Sk(doc, b, P, "YZ_Plane", "FlangeSketch")
    s.rect("-b_2 / 2", "z_fb", "b_2 / 2", "z_ft")
    for sy in ("-", ""):
        for sz in ("-", "+"):
            s.circle(f"{sy}m_1 / 2", f"z_hc {sz} m_3 / 2", "d_2")       # 4 plain through holes d2
    pad(b, s, "Flange", "s_t", P)                                          # x = 0 .. s (catch face at x=0)
    s = Sk(doc, b, P, "XZ_Plane", "GussetSketch")
    s.polygon([("0", "z_fb"), ("0", "z_ft"), ("x_g", "z_ft"), ("x_g", "z_gs"), ("x_gb", "z_fb")])
    pad(b, s, "Gusset", "2 * s_t", P, midplane=True)                     # two bent halves back-to-back
    s = Sk(doc, b, P, "XZ_Plane", "NeckSketch")
    s.rect("0", "z_nk", "x_nk", "z_p")
    pad(b, s, "Neck", "2 * s_t", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "BossSketch")
    s.circle("P_x", "z_p", "2 * R_e")
    pad(b, s, "PivotBoss", "2 * y_in", P, midplane=True)               # thrust faces at +-y_in
    s = Sk(doc, b, P, "XZ_Plane", "PivotHoleSketch")
    s.circle("P_x", "z_p", "d_pinhole")
    pocket_through(b, s, "PivotHole")
    return b


def build_lever(doc, P):
    b = doc.addObject("PartDesign::Body", "Lever")
    s = Sk(doc, b, P, "XZ_Plane", "CheekBandSketch")
    s.polygon([("P_x + n_x", "z_p + n_z"), ("P_x - n_x", "z_p - n_z"),
               ("x_t - n_x", "-n_z"), ("x_t + n_x", "n_z")])
    pad(b, s, "CheekBand", "2 * y_out", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "CheekEyeSketch")
    s.circle("P_x", "z_p", "2 * R_e")
    pad(b, s, "CheekEye", "2 * y_out", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "CheekLobeSketch")
    s.circle("x_t", "0", "2 * R_t")
    pad(b, s, "CheekLobe", "2 * y_out", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "CheekGapSketch")
    s.rect("pk_x0", "pk_z0", "pk_x1", "pk_z1")
    pocket_mid(b, s, "CheekGap", "2 * y_in", P)                         # two cheeks straddle the base
    s = Sk(doc, b, P, "XZ_Plane", "TrunnionBoreSketch")
    s.circle("x_t", "0", "D_th")
    pocket_through(b, s, "TrunnionBore")
    s = Sk(doc, b, P, "XZ_Plane", "PinSketch")
    s.circle("P_x", "z_p", "d_pin")
    pad(b, s, "PivotPin", "2 * y_out", P, midplane=True)               # rivet pin through base boss
    s = Sk(doc, b, P, "XZ_Plane", "ArmSketch")
    s.polygon([("x_k - 1", "-R_t"), ("x_h0 + 2", "z_ht - H_g + 1"),
               ("x_h0 + 2", "z_ht - 0.12 * H_g - 1"), ("x_k - 1", "R_t")])
    pad(b, s, "Arm", "2 * y_out", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "GripSketch")
    s.polygon([("x_h0", "z_ht - H_g"), ("x_end - 0.4 * H_g", "z_ht - H_g"),
               ("x_end", "z_ht - 0.5 * H_g"), ("x_end", "z_ht"), ("x_h0", "z_ht - 0.12 * H_g")])
    pad(b, s, "Grip", "W_g", P, midplane=True)                         # red plastic handle
    return b


def build_trunnion_features(doc, b, P):
    s = Sk(doc, b, P, "XZ_Plane", "TrunnionSketch")
    s.circle("x_t", "0", "D_t")
    pad(b, s, "Trunnion", "2 * y_tr", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "CollarSketch")
    s.circle("x_t", "0", "D_col")
    pad(b, s, "Collar", "2 * y_in", P, midplane=True)


def build_ubolt(doc, P):
    b = doc.addObject("PartDesign::Body", "UBolt")
    build_trunnion_features(doc, b, P)
    s = Sk(doc, b, P, "YZ_Plane", "LegSketch")
    s.circle("-leg_y", "0", "d_1")                                     # M d1 nominal thread cylinders
    s.circle("leg_y", "0", "d_1")
    pad_two(b, s, "Legs", "tail_end", "-x_bc", P)
    s = Sk(doc, b, P, "XZ_Plane", "BightSketch")
    s.circle("x_bc", "0", "d_1")
    pad(b, s, "Bight", "b_3", P, midplane=True)                       # square U, outer width b3
    for nm, x0 in (("NutsFront", "x_n1"), ("NutsRear", "x_n2")):
        s = Sk(doc, b, P, "YZ_Plane", nm + "Sketch", offset=x0)
        s.hexagon("-leg_y", "0", "nut_r")
        s.hexagon("leg_y", "0", "nut_r")
        pad(b, s, nm, "nut_m", P)                                      # DIN 985 nuts lock U-bolt
    return b


def build_trunnion_only(doc, P):
    b = doc.addObject("PartDesign::Body", "Trunnion")
    build_trunnion_features(doc, b, P)
    return b


def build_catch(doc, P):
    b = doc.addObject("PartDesign::Body", "Catch")
    s = Sk(doc, b, P, "XZ_Plane", "CatchPlateSketch")
    s.rect("x_cf", "z_cb", "x_cr", "z_cb + t_c")
    pad(b, s, "CatchPlate", "b_5", P, midplane=True)
    s = Sk(doc, b, P, "XZ_Plane", "CatchNoseSketch")
    s.polygon([("x_cf", "z_cb + 0.5 * t_c"), ("x_cf + t_c", "z_cb + 0.5 * t_c"),
               ("x_cf + t_c", "z_ct - t_c"), ("x_cf + L_lip", "z_ct - t_c"),
               ("x_cf + L_lip", "z_ct"), ("x_cf", "z_ct")])
    pad(b, s, "CatchNose", "w_lip", P, midplane=True)
    s = Sk(doc, b, P, "XY_Plane", "CatchHoleSketch")
    s.circle("x_ch1", "0", "d_2")
    s.circle("x_ch2", "0", "d_2")
    pocket_through(b, s, "CatchHoles")
    return b


# ----------------------------------------------------------------------------------------------
def find_circle_edge(body, center, radius, tol=1e-3):
    c = App.Vector(*center)
    for i, e in enumerate(body.Shape.Edges, start=1):
        cur = e.Curve
        if isinstance(cur, Part.Circle) and abs(cur.Radius - radius) < tol and (cur.Center - c).Length < tol:
            return f"Edge{i}"
    raise RuntimeError(f"no circular edge r={radius} at {center} on {body.Name}")


def invalid_objects(doc):
    return [o.Name for o in doc.Objects if any(st in ("Invalid", "Error") for st in o.State)]


def build_document(type_code: str):
    doc = App.newDocument(f"GN851_2_{type_code}")
    cols, rows = catalog_rows()
    row0 = next(r for r in rows if str(int(r["Size"])) == DEFAULT_SIZE)
    sheet, amap = vl.build_catalog_sheet(doc, selectors={"Size": DEFAULT_SIZE}, columns=cols, rows=rows,
                                         selector_columns={"Size": "Size"})
    r = DERIVED_ROW0
    sheet.set(f"A{r - 1}", "=== DERIVED (formulas of catalog row + documented assumptions) ===")
    for name, expr in DERIVED:
        sheet.set(f"A{r}", name)
        sheet.set(f"B{r}", expr if re.fullmatch(r"[0-9.]+", expr) else "=" + expr)
        sheet.setAlias(f"B{r}", name)
        r += 1
    sheet.set(f"A{r + 1}", "Type")
    sheet.set(f"B{r + 1}", f"'{type_code}")
    sheet.set(f"C{r + 1}", "'document-level option: T4 = with U-bolt latch, T = without (model_T.FCStd)")
    doc.recompute()
    P = Params(row0, amap)

    base = build_base(doc, P)
    lever = build_lever(doc, P)
    latch = build_ubolt(doc, P) if type_code == "T4" else build_trunnion_only(doc, P)
    catch = build_catch(doc, P)
    doc.recompute()
    bad = invalid_objects(doc)
    if bad:
        raise RuntimeError(f"recompute errors before assembly: {bad}")

    yi = P["y_in"]
    joints = [
        {"name": "LeverPivot", "type": "Revolute",
         "body1": base, "ref1": find_circle_edge(base, (P["P_x"], yi, P["z_p"]), P["d_pinhole"] / 2),
         "body2": lever, "ref2": find_circle_edge(lever, (P["P_x"], yi, P["z_p"]), P["d_pin"] / 2),
         "angle_min": 0.0, "angle_max": P["theta_open"]},
        {"name": "LatchPivot", "type": "Revolute",
         "body1": lever, "ref1": find_circle_edge(lever, (P["x_t"], yi, 0.0), P["D_th"] / 2),
         "body2": latch, "ref2": find_circle_edge(latch, (P["x_t"], yi, 0.0), P["D_t"] / 2),
         "angle_min": P["psi_t"] - P["theta_open"], "angle_max": 0.0},
        {"name": "CatchMount", "type": "Fixed",
         "body1": base, "ref1": find_circle_edge(base, (0.0, P["m_1"] / 2, P["z_hc"] + P["m_3"] / 2), P["d_2"] / 2),
         "body2": catch, "ref2": find_circle_edge(catch, (P["x_ch1"], 0.0, P["z_cb"]), P["d_2"] / 2)},
    ]
    # FreeCAD 1.1 compat: JointObject.Joint.__init__(joint, type_index) has no default, but
    # vibe_fc_lib calls Joint(jobj) and sets JointType afterwards. Give type_index a default for the
    # duration of the call only; the proxy class stays JointObject.Joint so the .FCStd reopens natively.
    import JointObject
    _orig_init = JointObject.Joint.__init__
    JointObject.Joint.__init__ = lambda self, joint, type_index=1: _orig_init(self, joint, type_index)
    try:
        asm = vl.create_native_assembly(doc, [base, lever, latch, catch], base, joints, "Assembly")
    finally:
        JointObject.Joint.__init__ = _orig_init

    # Pin every joint coordinate system to the exact physical axis (sheet-driven, sign-defined):
    # revolute JCS z-axis = -Y so a positive angle opens the lever (handle up and over the catch).
    jinfo = {}
    rot = App.Rotation(App.Vector(0, 0, 1), App.Vector(0, -1, 0))
    jcs = {"LeverPivot": (App.Placement(App.Vector(P["P_x"], 0, P["z_p"]), rot), ("P_x", "0", "z_p")),
           "LatchPivot": (App.Placement(App.Vector(P["x_t"], 0, 0), rot), ("x_t", "0", "0")),
           "CatchMount": (App.Placement(), None)}
    for j in doc.Objects:
        lbl = next((k for k in jcs if j.Name.startswith(k)), None)
        if lbl is None:
            continue
        info = {"type": getattr(j, "JointType", "?")}
        try:
            if hasattr(j, "Detach1"):
                j.Detach1 = True
                j.Detach2 = True
            pl, exprs = jcs[lbl]
            j.Placement1 = pl
            j.Placement2 = pl
            if exprs:
                for prop in ("Placement1", "Placement2"):
                    for ax, ex in zip("xyz", exprs):
                        if ex != "0":
                            j.setExpression(f"{prop}.Base.{ax}", sheet_expr(ex))
            info["jcs"] = "detached, sheet-bound"
        except Exception as exc:  # keep reference-derived JCS
            info["jcs"] = f"reference-derived ({exc})"
        try:
            if lbl == "LeverPivot":
                j.setExpression("AngleMax", "Spreadsheet.theta_open")
            elif lbl == "LatchPivot":
                j.setExpression("AngleMin", "Spreadsheet.psi_t - Spreadsheet.theta_open")
        except Exception:
            pass
        jinfo[lbl] = info
    for bdy in (base, lever, latch, catch):
        bdy.Placement = App.Placement()          # rest pose == modelled pose
    doc.recompute()
    bad = invalid_objects(doc)
    if bad:
        raise RuntimeError(f"recompute errors after assembly: {bad}")
    return doc, sheet, {"base": base, "lever": lever, "latch": latch, "catch": catch}, jinfo


def sheet_val(sheet, alias):
    v = sheet.get(alias)
    return float(getattr(v, "Value", v))


def posed_shapes(sheet, bodies, theta_deg: float, phi_deg: float):
    """Rigid-body pose: lever rotated theta about the pivot, latch absolute tilt phi (both about -Y)."""
    px, zp, xt = sheet_val(sheet, "P_x"), sheet_val(sheet, "z_p"), sheet_val(sheet, "x_t")
    ax = App.Vector(0, -1, 0)
    plev = App.Placement(App.Vector(), App.Rotation(ax, theta_deg), App.Vector(px, 0, zp))
    prel = App.Placement(App.Vector(), App.Rotation(ax, phi_deg - theta_deg), App.Vector(xt, 0, 0))
    out = {}
    for k, b in bodies.items():
        s = b.Shape.copy()
        if k == "lever":
            s.Placement = plev.multiply(s.Placement)
        elif k == "latch":
            s.Placement = plev.multiply(prel).multiply(s.Placement)
        out[k] = s
    return out


def main():
    out_var = HERE / "variants"
    if out_var.exists():
        shutil.rmtree(out_var)
    out_var.mkdir()
    for old in HERE.glob("model*.FCStd"):
        old.unlink()
    index, summary = {}, {}
    for type_code, fname in (("T4", "model.FCStd"), ("T", "model_T.FCStd")):
        doc, sheet, bodies, jinfo = build_document(type_code)
        summary[fname] = {"joints": jinfo, "sizes": {}}
        cell = sheet.getCellFromAlias("Size")
        for size in SIZES:
            sheet.set(cell, str(float(size)))
            doc.recompute()
            bad = invalid_objects(doc)
            if bad:
                raise RuntimeError(f"{fname} size {size}: recompute errors {bad}")
            sku = f"851.2-{size}-{type_code}"
            rest = Part.makeCompound([b.Shape.copy() for b in bodies.values()])
            rest.exportStep(str(out_var / f"{sku}.step"))
            th, psi = sheet_val(sheet, "theta_open"), sheet_val(sheet, "psi_t")
            moved = Part.makeCompound(list(posed_shapes(sheet, bodies, th, psi).values()))
            moved.exportStep(str(out_var / f"{sku}__moved.step"))
            sel = {"Size": size, "Type": type_code}
            index[f"{sku}.step"] = {"designation": f"GN 851.2-{size}-{type_code}", "document": fname,
                                    "selectors": sel, "pose": "clamped (over-centre locked, rest)"}
            index[f"{sku}__moved.step"] = {"designation": f"GN 851.2-{size}-{type_code}", "document": fname,
                                           "selectors": sel,
                                           "pose": f"open limit: lever +{th:g} deg about pivot, latch tilt {psi:.2f} deg"}
            bb = rest.BoundBox
            summary[fname]["sizes"][size] = [round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)]
        sheet.set(cell, str(float(DEFAULT_SIZE)))
        doc.recompute()
        doc.saveAs(str(HERE / fname))
        App.closeDocument(doc.Name)
    (out_var / "index.json").write_text(json.dumps(index, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

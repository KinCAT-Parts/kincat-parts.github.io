# Carr Lane PHRP: hand-retractable plunger, pull ring, locking type.
# Built from Carr Lane's product page (size table + dimensioned drawing SVG + "Extended"/"Retracted" operation
# section views): https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type
#
# Axes: plunger axis = Z.  z = 0 is the threaded (nose) end of the body, the nose points down (-Z) into the work,
# the plain head and the pull ring are at the top.  The cross-hole in the plunger knob (and the head slot) run along Y.
from build123d import *

IN = 25.4

part = {
    "family": "PHRP",
    "title": "Hand-retractable plunger, pull ring, locking type (Carr Lane PHRP)",
    "vendor": "Carr Lane Mfg.",
    "category": "plungers",
    "source_url": "https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type",
    "model": "Claude Opus 5.5 (claude-opus-5-5)",
    # Every row of Carr Lane's table (steel CL-x-PHRP and stainless CL-x-PHRP-S share one set of dimensions).
    # Letters follow Carr Lane's drawing, converted from inches to mm:
    #   A thread (TPI -> pitch P), B plunger (nose) dia, C nose projection = stroke, D thread length,
    #   E body length (thread end to head end face), F pull-ring dia, H knob projection beyond the head face,
    #   J head dia.  Forces are Carr Lane's initial / final end force in lbf.
    "sizes": [
        {"label": "CL-4-PHRP 1/4-20 steel", "P": IN / 20, "B": 0.156 * IN, "C": 0.25 * IN, "D": 13 / 16 * IN, "E": 1.125 * IN,
         "F": 1.0 * IN, "H": 7 / 64 * IN, "J": 0.25 * IN, "F_init_lbf": 1.0, "F_final_lbf": 2.5, "stainless": 0},
        {"label": "CL-6-PHRP 3/8-16 steel", "P": IN / 16, "B": 0.250 * IN, "C": 0.375 * IN, "D": 1.25 * IN, "E": 1.6875 * IN,
         "F": 1.25 * IN, "H": 3 / 16 * IN, "J": 0.375 * IN, "F_init_lbf": 2.0, "F_final_lbf": 4.0, "stainless": 0},
        {"label": "CL-8-PHRP 1/2-13 steel", "P": IN / 13, "B": 0.312 * IN, "C": 0.5 * IN, "D": 1.4375 * IN, "E": 2.0 * IN,
         "F": 1.375 * IN, "H": 0.25 * IN, "J": 0.5 * IN, "F_init_lbf": 2.5, "F_final_lbf": 5.0, "stainless": 0},
        {"label": "CL-4-PHRP-S 1/4-20 stainless", "P": IN / 20, "B": 0.156 * IN, "C": 0.25 * IN, "D": 13 / 16 * IN, "E": 1.125 * IN,
         "F": 1.0 * IN, "H": 7 / 64 * IN, "J": 0.25 * IN, "F_init_lbf": 1.0, "F_final_lbf": 2.5, "stainless": 1},
        {"label": "CL-6-PHRP-S 3/8-16 stainless", "P": IN / 16, "B": 0.250 * IN, "C": 0.375 * IN, "D": 1.25 * IN, "E": 1.6875 * IN,
         "F": 1.25 * IN, "H": 3 / 16 * IN, "J": 0.375 * IN, "F_init_lbf": 2.0, "F_final_lbf": 4.0, "stainless": 1},
        {"label": "CL-8-PHRP-S 1/2-13 stainless", "P": IN / 13, "B": 0.312 * IN, "C": 0.5 * IN, "D": 1.4375 * IN, "E": 2.0 * IN,
         "F": 1.375 * IN, "H": 0.25 * IN, "J": 0.5 * IN, "F_init_lbf": 2.5, "F_final_lbf": 5.0, "stainless": 1},
    ],
    "defaults": {
        "wire_k": 0.18,    # ring wire dia / J            (estimated from the product picture)
        "knob_k": 0.60,    # knob dia / J                 (measured off the drawing, ~0.61)
        "stem_k": 0.55,    # plunger stem dia / B         (estimated from the section view)
        "nose_in_k": 0.12, # nose length inside body / E  (estimated from the section view)
        "pocket_k": 0.55,  # spring-pocket depth / E      (estimated from the section view)
        "gap": 0.25,       # wire clearance above the head face when fully retracted
    },
    "motions": [
        {"name": "retract", "min": 0, "max": 12.7, "unit": "mm", "states": {"extended": 0, "retracted (full stroke C)": 12.7}},
        {"name": "lock_turn", "min": 0, "max": 90, "unit": "deg", "states": {"retracted, unlocked": 0, "locked": 90}},
        {"name": "ring_fold", "min": -90, "max": 90, "unit": "deg", "states": {"upright": 0, "folded": 90, "folded other side": -90}},
    ],
    "facts": {
        "components": "threaded body with plain head (one piece, cross-slotted end), plunger with nose/stem/knob, "
                      "pull ring through the knob's cross-hole, nylon locking element on the thread; internal compression spring",
        "motion": "pull the ring: the plunger slides back by the full nose projection C (nose ends flush with the body). "
                  "Turn ring + plunger 90 deg: the ring wire leaves the head slot and rests on the head end face, holding the "
                  "plunger retracted. The ring also swings +/-90 deg on the knob cross-hole so it folds out of the way.",
        "stroke_mm": "C: 6.35 / 9.53 / 12.7 for 1/4-20 / 3/8-16 / 1/2-13",
        "end_force": "initial 1 / 2 / 2.5 lbf, final 2.5 / 4 / 5 lbf",
        "materials": "steel: 1215 steel plunger (case hardened), body and head, zinc plated clear chromate, 17-7PH spring; "
                     "-S: 300-series stainless throughout",
        "mounting": "screws into a tapped hole (A thread, length D); locking element resists loosening",
    },
    "doubts": [
        "Stroke = C (nose projection) taken from the 'Retracted' view, where the nose ends flush with the body; Carr Lane gives no explicit stroke.",
        "Ring wire diameter is estimated (0.18 x J); F is taken as the ring's outside diameter.",
        "The real ring is a split (two-turn) key ring; modelled as a single closed torus.",
        "Internal layout (nose length inside body, spring pocket, stem dia, knob dia, bore steps, cross-hole and slot depth) is estimated from the section views, not dimensioned.",
        "Head slot width is sized so the ring can fold flat; the real slot may be narrower.",
        "Threads are cosmetic annular V-grooves (not helical); the knurl mentioned in the text is not shown on the drawing and is not modelled.",
        "The compression spring is not modelled (a spring cannot be shown compressing with rigid motions).",
        "Drawing shows the knob sticking out H past the head face at rest; the schematic 'Extended' operation view shows it inside the head. Followed the dimensioned drawing.",
        "Motion 'retract' runs 0-12.7 mm (largest stroke) and stops at each size's own stroke C; 'lock_turn' is shown at full retraction.",
    ],
}


def turn(origin, axis, deg):
    """Rotation by deg degrees about the axis through `origin` with direction `axis`."""
    return Pos(*origin) * Location((0, 0, 0), axis, deg) * Pos(*[-x for x in origin])


def dims(p):
    """Derived (estimated) internal dimensions, all from the table values."""
    J, B, C, E, P = p["J"], p["B"], p["C"], p["E"], p["P"]
    w = p["wire_k"] * J                     # ring wire dia
    Rr = (p["F"] - w) / 2                   # ring centreline radius
    K = p["knob_k"] * J                     # knob dia
    S = p["stem_k"] * B                     # stem dia
    hd = C - w / 2 - p["gap"]               # cross-hole centre below the head face at rest
    zh = E - hd                             # cross-hole height at rest
    hole = w + 0.5                          # cross-hole dia
    z2 = zh - hole / 2 - max(1.0, 0.25 * K)  # knob bottom / head-bore step
    zn = p["nose_in_k"] * E                 # nose shoulder (top of the B-diameter nose)
    z1 = max(p["pocket_k"] * E, zn + C + 2.0)  # top of spring pocket (step to stem bore)
    sag = Rr - (Rr ** 2 - (J / 2) ** 2) ** 0.5
    slot_w = w + 2 * sag + 0.5              # lets the ring fold flat through the slot
    slot_d = hd + w / 2 + 0.3               # slot bottom just below the wire
    return dict(w=w, Rr=Rr, K=K, S=S, hd=hd, zh=zh, hole=hole, z2=z2, zn=zn, z1=z1, slot_w=slot_w, slot_d=slot_d,
                rmaj=J / 2, rmin=J / 2 - 0.54 * P)


def pose(p, motion, v):
    d = dims(p)
    if motion == "retract":
        loc = Pos(0, 0, min(v, p["C"]))   # stroke = C; the slider covers the largest size
        return {"plunger": loc, "pull_ring": loc}
    if motion == "lock_turn":
        loc = Pos(0, 0, p["C"]) * turn((0, 0, 0), (0, 0, 1), v)
        return {"plunger": loc, "pull_ring": loc}
    if motion == "ring_fold":
        return {"pull_ring": turn((0, 0, d["zh"]), (0, 1, 0), v)}
    return {}


def build(p):
    J, B, C, D, E, H, P = p["J"], p["B"], p["C"], p["D"], p["E"], p["H"], p["P"]
    d = dims(p)
    rmaj, rmin = d["rmaj"], d["rmin"]

    # ---- body: threaded shank (cosmetic V-grooves) + plain head, one piece ----
    ch = 0.06 * J
    pts = [(0, 0), (rmin, 0)]
    n = int(D // P)
    for k in range(n):
        pts += [(rmaj, k * P + P / 2), (rmin, (k + 1) * P)]
    pts += [(rmaj, min(D, n * P + P / 2))]
    if D > n * P + P / 2:
        pts += [(rmaj, D)]
    pts += [(rmaj, E - ch), (rmaj - ch, E), (0, E)]
    outer = revolve(Plane.XZ * Polygon(*pts, align=None), Axis.Z)
    body = outer
    body -= Pos(0, 0, -1) * Cylinder((B + 0.1) / 2, d["z1"] + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body -= Pos(0, 0, d["z1"] - 0.01) * Cylinder((d["S"] + 0.2) / 2, d["z2"] - d["z1"] + 0.02, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body -= Pos(0, 0, d["z2"]) * Cylinder((d["K"] + 0.2) / 2, E - d["z2"] + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    body -= Pos(0, 0, E - d["slot_d"] / 2 + 0.5) * Box(d["slot_w"], J + 2, d["slot_d"] + 1)

    # ---- nylon locking element: fills the thread grooves over a 70 deg sector, mid-thread ----
    zl0, zl1 = 0.35 * D, 0.65 * D
    sector = revolve(Plane.XZ * Polygon((rmin + 0.02, zl0), (rmaj, zl0), (rmaj, zl1), (rmin + 0.02, zl1), align=None), Axis.Z, 70)
    patch = Rot(0, 0, -125) * sector - outer

    # ---- plunger: nose (B) + stem (S) + knob (K) with cross-hole along Y ----
    cb, ck = 0.1 * B, 0.08 * d["K"]
    S2, K2, top = d["S"] / 2, d["K"] / 2, E + H
    prof = [(0, -C), (B / 2 - cb, -C), (B / 2, -C + cb), (B / 2, d["zn"]), (S2, d["zn"]), (S2, d["z2"] + 0.05),
            (K2, d["z2"] + 0.05), (K2, top - ck), (K2 - ck, top), (0, top)]
    plunger = revolve(Plane.XZ * Polygon(*prof, align=None), Axis.Z)
    plunger -= Pos(0, 0, d["zh"]) * Rot(90, 0, 0) * Cylinder(d["hole"] / 2, d["K"] + 2)

    # ---- pull ring: torus in the YZ plane, passing through the cross-hole (tangent along Y) ----
    ring = Pos(0, 0, d["zh"] + d["Rr"]) * Rot(0, 90, 0) * Torus(d["Rr"], d["w"] / 2)

    st = p.get("stainless", 0)
    return [
        {"name": "body", "shape": body, "color": "#b8bcc2" if st else "#a9b0b8"},
        {"name": "plunger", "shape": plunger, "color": "#d2d5d9" if st else "#8f969e"},
        {"name": "pull_ring", "shape": ring, "color": "#c9ccd0"},
        {"name": "locking_element", "shape": patch, "color": "#d0302a"},
    ]

"""Carr Lane PHRP Hand-Retractable Plungers – Pull Ring (Locking Type).

Built from scratch from Carr Lane's product page, catalog size table,
dimensioned SVG drawing, product photo, and Extended/Retracted section views:
https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type

Units: mm, Z up.
Coordinate convention (rest = extended, ring upright aligned with slot):
  - Plunger centerline along Z axis.
  - z = 0 is the front face of the threaded body (where plunger nose exits).
  - Plunger nose extends downward to z = -C.
  - Threaded body section runs from z = 0 to z = D (major dia A = J).
  - Smooth rear body sleeve runs from z = D to z = E (outer dia J).
  - When retracted by C along +Z, plunger nose is flush at z = 0 and plunger
    head protrudes above body rear face (z = E) by exact dimension H.
"""
import math
from build123d import *

INCH = 25.4


def _size_row(
    sku,
    thread_label,
    tpi,
    init_lbs,
    final_lbs,
    B_in,
    C_in,
    D_in,
    E_in,
    F_in,
    H_in,
    J_in,
    material,
    wire_d_mm,
):
    J = round(J_in * INCH, 3)
    return {
        "label": f"{sku} ({thread_label}, {material})",
        "sku": sku,
        "thread": thread_label,
        "material": material,
        "tpi": tpi,
        "pitch": round(INCH / tpi, 4),
        "initial_force_lbs": init_lbs,
        "final_force_lbs": final_lbs,
        "A": J,                         # Nominal thread major diameter (= J)
        "B": round(B_in * INCH, 3),     # Plunger nose diameter (+0.001/-0.002 in)
        "C": round(C_in * INCH, 3),     # Plunger nose extension (stroke)
        "D": round(D_in * INCH, 3),     # Threaded body length
        "E": round(E_in * INCH, 3),     # Overall body length
        "F": round(F_in * INCH, 3),     # Pull ring outside diameter
        "H": round(H_in * INCH, 3),     # Head protrusion when retracted
        "J": J,                         # Unthreaded sleeve outside diameter
        "wire_d": wire_d_mm,            # Estimated split-ring wire diameter
    }


part = {
    "family": "PHRP",
    "title": "Carr Lane Hand-Retractable Plungers – Pull Ring (Locking Type)",
    "vendor": "Carr Lane Mfg.",
    "category": "plungers",
    "source_url": "https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type",
    "model": "Gemini Helium (High)",
    "sizes": [
        # Steel (zinc plated, clear chromate) — 1215 steel body/plunger, 17-7PH SS spring
        _size_row("CL-4-PHRP", "1/4-20", 20, 1.0, 2.5, 0.156, 1/4, 13/16, 1 + 1/8, 1.0, 7/64, 1/4, "Steel", 0.80),
        _size_row("CL-6-PHRP", "3/8-16", 16, 2.0, 4.0, 0.250, 3/8, 1 + 1/4, 1 + 11/16, 1 + 1/4, 3/16, 3/8, "Steel", 1.10),
        _size_row("CL-8-PHRP", "1/2-13", 13, 2.5, 5.0, 0.312, 1/2, 1 + 7/16, 2.0, 1 + 3/8, 1/4, 1/2, "Steel", 1.40),
        # Stainless Steel (-S) — 300-series stainless steel throughout
        _size_row("CL-4-PHRP-S", "1/4-20", 20, 1.0, 2.5, 0.156, 1/4, 13/16, 1 + 1/8, 1.0, 7/64, 1/4, "Stainless Steel", 0.80),
        _size_row("CL-6-PHRP-S", "3/8-16", 16, 2.0, 4.0, 0.250, 3/8, 1 + 1/4, 1 + 11/16, 1 + 1/4, 3/16, 3/8, "Stainless Steel", 1.10),
        _size_row("CL-8-PHRP-S", "1/2-13", 13, 2.5, 5.0, 0.312, 1/2, 1 + 7/16, 2.0, 1 + 3/8, 1/4, 1/2, "Stainless Steel", 1.40),
    ],
    "defaults": {
        "clearance": 0.08,   # Radial sliding fit clearance in bore
        "gap_head_top": 0.08, # Axial gap between ring wire and body top rim when retracted
    },
    "motions": [
        {
            "name": "retract",
            "min": 0,
            "max": 100,
            "unit": "%",
            "states": {"extended": 0, "retracted": 100},
        },
        {
            "name": "lock",
            "min": 0,
            "max": 90,
            "unit": "deg",
            "states": {"extended": 0, "retracted": 45, "locked": 90},
        },
        {
            "name": "ring_fold",
            "min": 0,
            "max": 90,
            "unit": "deg",
            "states": {"upright": 0, "folded": 90},
        },
    ],
    "facts": {
        "components": "body (threaded with locking slot), plunger (stepped rod with nose, shaft, and cross-drilled head), split pull ring, internal compression spring, red nylon thread-locking element",
        "motion": "pull ring back by stroke C to retract nose flush with body front face (head protrudes by H above rear face), then rotate 90 deg about the plunger axis to lock retracted; ring also folds 90 deg out of the way when not in use",
        "materials": "Steel series: 1215 steel body and case-hardened plunger (zinc plated, clear chromate), 17-7PH stainless spring. Stainless (-S) series: 300-series stainless steel throughout.",
        "H_retracted_protrusion_mm": "CL-4: 2.778 (7/64 in), CL-6: 4.763 (3/16 in), CL-8: 6.350 (1/4 in); measured in the retracted state (not rest pose), so omitted from rest-pose dims().",
        "note_B_tolerance": "Dimension B has drawing tolerance +0.001 / -0.002 in.",
    },
    "doubts": [
        "Pull-ring wire diameter (0.80 / 1.10 / 1.40 mm) is estimated from the SVG drawing and cross-section wire/J ratios (~0.11–0.125 * J).",
        "Internal bore step, plunger shaft diameter (~0.38 * J), plunger nose embedment (~0.45 * J), and plunger head length are estimated from Carr Lane's Extended/Retracted cross-section SVGs.",
        "Thread grooves are modeled as revolved annular 60 deg UNC V-grooves at exact pitch and major diameter A (= J) rather than helical sweeps, for clean B-rep robustness and fast clash checks.",
        "Internal 17-7PH compression spring is modeled at its retracted/compressed axial span between the retracted nose shoulder and the internal bore neck so it remains inside the cavity without clashing under rigid transforms in partkit.",
        "The slot-bottom relief notch is sized to let the curved split ring clear the sleeve when folding 90 deg in the extended state.",
        "Red nylon locking element position (~42% of D from front face, ~2.5 pitches tall) is estimated from Carr Lane's product photo and drawing arrow.",
        "Motion 'retract' uses 0–100% rather than 0–C mm because partkit motion ranges are shared across all sizes; 100% corresponds to full stroke C for each size.",
        "Motion 'lock' sequences a straight retract (0–45 deg of slider travel: 0 to C axial lift) followed by the 90 deg locking twist (45–90 deg of slider travel) so the ring clears the body rim before turning.",
        "Dimensions B/C/D/E/F/H/J are exact inch-to-mm conversions (25.4 mm/in) rounded to 0.001 mm.",
        "Dimension H (plunger head protrusion in the retracted state) cannot be drawn in dims() because dims() is checked against the rest (extended) pose where the head is recessed by C - H.",
    ],
}


def turn(origin, axis, deg):
    """Rotation by deg degrees about the axis through `origin` with direction `axis`."""
    return Pos(*origin) * Location((0, 0, 0), axis, deg) * Pos(*[-x for x in origin])


def _geom(p):
    """Derived geometric constants shared across build(), pose(), and dims()."""
    J, B, C, D, E, F, H = p["J"], p["B"], p["C"], p["D"], p["E"], p["F"], p["H"]
    pitch = p["pitch"]
    w = p["wire_d"]
    wr = w / 2.0
    clr = p["clearance"]
    gap_top = p["gap_head_top"]

    r_maj = J / 2.0
    # Standard 60 deg external UNC thread depth 5H/8 = 0.54127 * pitch
    t_depth = 0.5413 * pitch
    r_min = r_maj - t_depth

    r_plunger = B / 2.0
    r_bore = r_plunger + clr
    r_shaft = 0.19 * J
    r_neck = r_shaft + 0.14

    # Cross-hole sits just above body top face (z = E) when retracted by C:
    z_hole_ret = E + wr + gap_top
    z_hole = z_hole_ret - C

    # Plunger head top sits at z = E + H when retracted, so at rest z = E - (C - H)
    z_head_top = E - (C - H)
    z_head_bot = z_hole - wr - 0.22 * J
    z_nose_back = 0.45 * J

    # Internal bore neck separates spring chamber (below) from plunger head bore (above)
    z_neck_top = z_head_bot - 0.25
    l_neck = 0.35 * J
    z_neck_bot = z_neck_top - l_neck

    # Ring geometry (exact OD = F)
    r_ring_mean = (F - w) / 2.0

    # Slot width & keyhole fold-relief radius
    slot_w = 1.25 * w
    sag_body = r_ring_mean - math.sqrt(max(0.0, r_ring_mean ** 2 - r_maj ** 2))
    r_fold_relief = sag_body + wr + 0.12
    sag_head = r_ring_mean - math.sqrt(max(0.0, r_ring_mean ** 2 - r_plunger ** 2))
    r_hole_x = wr + sag_head + 0.10

    # Chamfers
    nose_ch = min(0.14 * B, 0.10 * C)
    head_ch = min(0.10 * B, 0.10 * H)
    body_top_ch = 0.03 * J

    # Exact center of a flat thread crest near D/2 for dims()
    # (crest k starts at z = 0.75 * pitch + k * pitch and has width 0.07 * pitch)
    z_first_groove = 0.75 * pitch
    z_mid_target = D * 0.52
    n_crest = max(1, round((z_mid_target - z_first_groove) / pitch))
    z_crest_mid = z_first_groove + n_crest * pitch + 0.035 * pitch
    if z_crest_mid > D - 0.5 * pitch:
        z_crest_mid -= pitch

    return {
        "r_maj": r_maj,
        "r_min": r_min,
        "t_depth": t_depth,
        "r_plunger": r_plunger,
        "r_bore": r_bore,
        "r_shaft": r_shaft,
        "r_neck": r_neck,
        "w": w,
        "wr": wr,
        "z_hole": z_hole,
        "z_hole_ret": z_hole_ret,
        "z_head_top": z_head_top,
        "z_head_bot": z_head_bot,
        "z_nose_back": z_nose_back,
        "z_neck_top": z_neck_top,
        "z_neck_bot": z_neck_bot,
        "r_ring_mean": r_ring_mean,
        "slot_w": slot_w,
        "sag_body": sag_body,
        "sag_head": sag_head,
        "r_fold_relief": r_fold_relief,
        "r_hole_x": r_hole_x,
        "nose_ch": nose_ch,
        "head_ch": head_ch,
        "body_top_ch": body_top_ch,
        "z_crest_mid": z_crest_mid,
    }


def pose(p, motion, v):
    """Rigid poses for moving pieces at motion value v."""
    C = p["C"]
    g = _geom(p)

    if motion == "retract":
        dz = C * (max(0.0, min(100.0, float(v))) / 100.0)
        loc = Pos(0, 0, dz)
        return {"plunger": loc, "ring": loc}

    if motion == "lock":
        # 0..45: straight axial pull from 0 to C (ring stays aligned in slot)
        # 45..90: hold retracted at C, twist 90 deg about Z axis to lock on rim
        vv = max(0.0, min(90.0, float(v)))
        if vv <= 45.0:
            dz = C * (vv / 45.0)
            loc = Pos(0, 0, dz)
        else:
            ang = (vv - 45.0) * 2.0
            loc = turn((0, 0, 0), (0, 0, 1), ang) * Pos(0, 0, C)
        return {"plunger": loc, "ring": loc}

    if motion == "ring_fold":
        # Fold pull ring about X axis through cross-hole center toward -Y
        # (+deg about +X rotates +Z toward -Y by the right-hand rule)
        ang = max(0.0, min(90.0, float(v)))
        return {"ring": turn((0, 0, g["z_hole"]), (1, 0, 0), ang)}

    return {}


def dims(p):
    """Catalog lettered dimensions verified in the rest (extended) pose."""
    B, C, D, E, F, J = p["B"], p["C"], p["D"], p["E"], p["F"], p["J"]
    g = _geom(p)
    z_ring_c = g["z_hole"] + g["r_ring_mean"]
    y_E = (g["r_bore"] + g["r_maj"] - g["body_top_ch"]) / 2.0
    return [
        {"symbol": "A", "kind": "diameter", "p1": (-J / 2, 0, g["z_crest_mid"]), "p2": (J / 2, 0, g["z_crest_mid"])},
        {"symbol": "B", "kind": "diameter", "p1": (-B / 2, 0, -C / 2), "p2": (B / 2, 0, -C / 2)},
        {"symbol": "C", "kind": "length", "p1": (B / 2 - g["nose_ch"], 0, -C), "p2": (B / 2 - g["nose_ch"], 0, 0)},
        {"symbol": "D", "kind": "length", "p1": (0, g["r_min"], 0), "p2": (0, g["r_min"], D)},
        {"symbol": "E", "kind": "length", "p1": (0, y_E, 0), "p2": (0, y_E, E)},
        {"symbol": "F", "kind": "diameter", "p1": (-F / 2, 0, z_ring_c), "p2": (F / 2, 0, z_ring_c)},
        {"symbol": "J", "kind": "diameter", "p1": (0, -J / 2, (D + E) / 2), "p2": (0, J / 2, (D + E) / 2)},
    ]


def _build_body_profile(p, g):
    """Build revolved XZ cross-section polygon for the threaded body with stepped bore."""
    D, E, pitch = p["D"], p["E"], p["pitch"]
    r_maj = g["r_maj"]
    r_min = g["r_min"]
    r_bore = g["r_bore"]
    r_neck = g["r_neck"]
    body_top_ch = g["body_top_ch"]

    # Outer profile from z=0 up to z=E
    # Start at inner front bore corner (r_bore, 0)
    pts = [(r_bore, 0.0), (r_min, 0.0)]

    # Leading chamfer across first ~0.75 pitch
    z_first_groove = 0.75 * pitch
    # Build annular 60 deg UNC V-thread grooves from front to D
    # Each pitch has: flat crest (0.14*p), slope down (0.31*p), flat root (0.24*p), slope up (0.31*p)
    pts.append((r_maj, z_first_groove))
    z = z_first_groove
    half_crest = 0.07 * pitch
    slope = 0.31 * pitch
    root = 0.24 * pitch
    while z + pitch <= D - 0.15 * pitch:
        pts.append((r_maj, z + half_crest))
        pts.append((r_min, z + half_crest + slope))
        pts.append((r_min, z + half_crest + slope + root))
        pts.append((r_maj, z + half_crest + 2 * slope + root))
        z += pitch

    # Transition smoothly to smooth sleeve of diameter J at z = D
    if z < D - 0.01:
        pts.append((r_maj, D))
    pts.append((r_maj, E - body_top_ch))
    pts.append((r_maj - body_top_ch, E))

    # Inner stepped bore from top (z = E) back down to front (z = 0)
    pts.append((r_bore, E))
    pts.append((r_bore, g["z_neck_top"]))
    pts.append((r_neck, g["z_neck_top"]))
    pts.append((r_neck, g["z_neck_bot"]))
    pts.append((r_bore, g["z_neck_bot"]))
    return pts


def _build_helical_spring(r_mean, wire_r, z0, z1, turns):
    """Build a valid helical compression spring inside [z0, z1]."""
    z_start = z0 + wire_r + 0.02
    z_end = z1 - wire_r - 0.02
    h = z_end - z_start
    if h <= wire_r * 2:
        h = max(wire_r * 2, z1 - z0)
        z_start = z0
    helix = Helix(pitch=h / turns, height=h, radius=r_mean)
    p0 = helix.position_at(0)
    t0 = helix.tangent_at(0)
    profile = Plane(origin=p0, z_dir=t0) * Circle(wire_r)
    return Pos(0, 0, z_start) * sweep(profile, path=helix, is_frenet=True)


def _build_ring(p, g):
    """Build a two-coil split pull ring of exact outside diameter F."""
    F = p["F"]
    w = g["w"]
    wr = g["wr"]
    r_m = g["r_ring_mean"]
    z_c = g["z_hole"] + r_m

    # Main coil (passes through plunger cross-hole at (0, 0, z_hole), lies in XZ plane at y = 0)
    coil1 = Pos(0, 0, z_c) * Rot(90, 0, 0) * Torus(major_radius=r_m, minor_radius=wr)

    # Second coil offset in +Y so it sits tightly beside coil1 outside the body.
    # Use inner wire radius (r_m - wr) so even the inner hemisphere edge clears r_maj.
    x_clear = g["r_maj"] + wr + 0.08
    half_gap_deg = math.degrees(math.asin(min(0.95, x_clear / (r_m - wr))))
    start_deg = half_gap_deg
    sweep_deg = 360.0 - 2.0 * half_gap_deg
    # 0.80 * w offset keeps the two-torus boolean union valid in OCCT on all sizes
    y_off = w * 0.80
    arc_start = Rot(0, start_deg, 0) * (Plane.YZ * Pos(y_off, -r_m) * Circle(wr))
    coil2 = revolve(arc_start, axis=Axis((0, 0, 0), (0, 1, 0)), revolution_arc=sweep_deg)

    # Hemispherical end caps on coil2 for realistic split-ring ends
    a1 = math.radians(start_deg)
    a2 = math.radians(start_deg + sweep_deg)
    cap1 = Pos(-r_m * math.sin(a1), y_off, -r_m * math.cos(a1)) * Sphere(wr)
    cap2 = Pos(-r_m * math.sin(a2), y_off, -r_m * math.cos(a2)) * Sphere(wr)
    coil2 = Pos(0, 0, z_c) * (coil2 + cap1 + cap2).clean()

    return (coil1 + coil2).clean()


def build(p):
    J, B, C, D, E, F, H = p["J"], p["B"], p["C"], p["D"], p["E"], p["F"], p["H"]
    is_ss = "Stainless" in p.get("material", "")
    g = _geom(p)

    # Palette matched to Carr Lane zinc-plated steel vs 300-series stainless steel
    col_body = "#c2c9d0" if is_ss else "#98a1aa"
    col_plunger = "#d3d9de" if is_ss else "#b3bcc4"
    col_ring = "#dce1e5" if is_ss else "#c6ccd1"
    col_spring = "#8d969f" if is_ss else "#7d868f"
    col_patch = "#c0392b"

    # 1. Body (threaded sleeve + internal stepped bore + rear slot + fold relief)
    body_pts = _build_body_profile(p, g)
    body = revolve(Plane.XZ * Polygon(*body_pts, align=None), Axis.Z)

    # Rear diametral slot in XZ plane (open at +X, -X, and +Z top rim)
    # plus a clean continuous rounded fold-relief at the slot bottom along X
    # so the curved split ring clears the sleeve when folding 90 deg toward -Y.
    y_pos = g["slot_w"] / 2.0
    y_neg = -(g["sag_body"] + g["wr"] + 0.10)
    z_bot = g["z_hole"] - g["wr"] - 0.12
    z_rel_top = g["z_hole"] + g["sag_body"] + g["wr"] + 0.10
    z_top = E + 2.0
    # Single clean L/keyhole profile in YZ, extruded symmetrically along X:
    slot_pts = [
        (y_pos, z_bot),
        (y_pos, z_top),
        (-y_pos, z_top),
        (-y_pos, z_rel_top),
        (y_neg, z_rel_top),
        (y_neg, z_bot),
    ]
    slot_cut = Pos(-(J + 2.0) / 2.0, 0, 0) * extrude(Plane.YZ * Polygon(*slot_pts, align=None), amount=J + 2.0)
    body -= slot_cut

    # 2. Plunger (nose + inner shaft + cross-drilled head)
    nose_ch = g["nose_ch"]
    head_ch = g["head_ch"]
    r_p = g["r_plunger"]
    r_sh = g["r_shaft"]
    plunger_pts = [
        (0.0, -C),
        (r_p - nose_ch, -C),
        (r_p, -C + nose_ch),
        (r_p, g["z_nose_back"]),
        (r_sh, g["z_nose_back"]),
        (r_sh, g["z_head_bot"]),
        (r_p, g["z_head_bot"]),
        (r_p, g["z_head_top"] - head_ch),
        (r_p - head_ch, g["z_head_top"]),
        (0.0, g["z_head_top"]),
    ]
    plunger = revolve(Plane.XZ * Polygon(*plunger_pts, align=None), Axis.Z)

    # Cross-slot through plunger head along X axis sized to clear the ring's
    # sagitta both upright (rest) and folded 90 deg toward -Y with zero overlap.
    py_pos = g["wr"] + 0.14
    py_neg = -(g["sag_head"] + g["wr"] + 0.14)
    pz_bot = g["z_hole"] - g["wr"] - 0.14
    pz_top = g["z_hole"] + g["sag_head"] + g["wr"] + 0.14
    p_slot_pts = [
        (py_pos, pz_bot),
        (py_pos, pz_top),
        (py_neg, pz_top),
        (py_neg, pz_bot),
    ]
    plunger_slot = Pos(-(B + 2.0) / 2.0, 0, 0) * extrude(Plane.YZ * Polygon(*p_slot_pts, align=None), amount=B + 2.0)
    plunger -= plunger_slot

    # 3. Split pull ring
    ring = _build_ring(p, g)

    # 4. Internal compression spring (17-7PH SS) in retracted pocket so rigid pose() never clashes
    r_sp_mean = (g["r_shaft"] + g["r_bore"]) / 2.0
    sp_wire_r = min(0.28 * (g["r_bore"] - g["r_shaft"]), 0.045 * J)
    sp_z0 = g["z_nose_back"] + C + 0.15
    sp_z1 = g["z_neck_bot"] - 0.15
    turns = max(4, min(7, int(round((sp_z1 - sp_z0) / (sp_wire_r * 3.8)))))
    spring = _build_helical_spring(r_sp_mean, sp_wire_r, sp_z0, sp_z1, turns)

    # 5. Red nylon thread-locking element (patch recessed cleanly onto ~2 threads on +X side)
    pitch = p["pitch"]
    z_patch = 0.35 * D
    patch_h = 2.1 * pitch
    # 56-degree sector centered on +X (visible in standard front/iso views, clear of dims)
    ang_half = math.radians(28.0)
    x_far = g["r_maj"] + 2.0
    wedge_pts = [
        (0.0, 0.0),
        (x_far * math.cos(-ang_half), x_far * math.sin(-ang_half)),
        (x_far * math.cos(0.0), x_far * math.sin(0.0)),
        (x_far * math.cos(ang_half), x_far * math.sin(ang_half)),
    ]
    wedge = extrude(Pos(0, 0, -patch_h / 2.0 - 0.5) * Polygon(*wedge_pts, align=None), amount=patch_h + 1.0)
    # Trim a shallow pocket on the body crests so the red nylon element sits cleanly flush
    patch_pocket = Pos(0, 0, z_patch) * ((Cylinder(g["r_maj"] + 0.1, patch_h) - Cylinder(g["r_min"] + 0.02, patch_h + 0.2)) & wedge)
    body = body - patch_pocket
    lock_patch = Pos(0, 0, z_patch) * ((Cylinder(g["r_maj"] + 0.08, patch_h - 0.04) - Cylinder(g["r_min"] + 0.04, patch_h + 0.2)) & wedge)
    lock_patch = lock_patch - body

    return [
        {"name": "body", "shape": body, "color": col_body},
        {"name": "plunger", "shape": plunger, "color": col_plunger},
        {"name": "ring", "shape": ring, "color": col_ring},
        {"name": "spring", "shape": spring, "color": col_spring},
        {"name": "locking_element", "shape": lock_patch, "color": col_patch},
    ]

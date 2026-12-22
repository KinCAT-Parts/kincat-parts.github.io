"""Carr Lane PHRP. Independently reconstructed from Carr Lane drawings.

Dimensions are millimetres; the lower body face is Z=0, nose points down.
Manufacturer sources and all approximations are recorded in `part` below.
No manufacturer CAD or existing library model was used.
"""
from math import sin, cos, pi
from build123d import *

SOURCE = "https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type"
INCH = 25.4

# A major diameter, TPI, B nose diameter, C projection, D threaded length,
# E body length, F ring outside diameter, H head projection, J body OD.
CATALOG = [
    (4, .25, 20, .156, .25, 13/16, 1+1/8, 1, 7/64, .25, 1, 2.5),
    (6, .375, 16, .250, .375, 1+1/4, 1+11/16, 1+1/4, 3/16, .375, 2, 4),
    (8, .5, 13, .312, .5, 1+7/16, 2, 1+3/8, .25, .5, 2.5, 5),
]


def catalog_sizes():
    rows = []
    for stainless in (False, True):
        for n, a, tpi, b, c, d, e, f, h, j, initial, final in CATALOG:
            rows.append({
                "label": f"CL-{n}-PHRP" + ("-S" if stainless else ""),
                "A": a*INCH, "tpi": tpi, "pitch": INCH/tpi,
                "B": b*INCH, "C": c*INCH, "D": d*INCH,
                "E": e*INCH, "F": f*INCH, "H": h*INCH, "J": j*INCH,
                "initial_lbf": initial, "final_lbf": final,
                "stainless": stainless,
            })
    return rows


part = {
    "family": "PHRP",
    "title": "Hand-retractable plunger — pull ring, locking type",
    "vendor": "Carr Lane",
    "category": "plungers",
    "source_url": SOURCE,
    "model": "GPT-6 Astra",
    "sizes": catalog_sizes(),
    "defaults": {"clearance": .12, "wire_ratio": .04, "stem_ratio": .55,
                 "head_ratio": 1.0, "ring_turns": 1.8},
    "motions": [
        {"name": "pull", "min": 0, "max": 12.7, "unit": "mm",
         "states": {"extended": 0, "fully_retracted_all_sizes": 12.7}},
        {"name": "lock_at_full_retraction", "min": 0, "max": 90, "unit": "deg",
         "states": {"pulled_unlocked": 0, "locked": 90}},
        {"name": "fold_ring", "min": 0, "max": 90, "unit": "deg",
         "states": {"upright": 0, "folded": 90}},
    ],
    "facts": {
        "units": "mm; source inch values multiplied by exactly 25.4",
        "sources": [SOURCE,
            "https://www.carrlane.com/Portals/0/PartDrawings/1bb1f00f-698c-45b8-8887-8f847235e22a.svg",
            "https://www.carrlane.com/Portals/0/CustomTabImages/f3e98593-1027-4825-ac3a-ae8382c5ea7e.svg",
            "https://www.carrlane.com/Portals/0/CustomTabImages/e32e32c7-7454-41b7-aa5d-3b429f5c6521.svg"],
        "components": "slotted body, nose/stem, separate pull head, split pull ring, thread locking patch; concealed spring omitted",
        "motion": "Pull C to make nose flush; rotate head/ring 90 degrees at full retraction to lock. Ring folds about its transverse attachment.",
        "motion_ui": "pull uses actual millimetres and clamps at each size's C (6.35/9.525/12.7). Lock is a separate fully-retracted scenario; fold is a separate extended scenario. Do not combine independent viewer sliders.",
        "nose_tolerance": "B +0.001/-0.002 inch (+0.0254/-0.0508 mm); modeled at nominal B",
        "materials": "Steel: 1215 zinc/clear chromate, case-hardened plunger, 17-7PH spring. -S: 300-series stainless throughout, passivated.",
    },
    "doubts": [
        "E is interpreted as body length, D as threaded length, F as ring outside diameter and J as body OD from dimension endpoints.",
        "H is interpreted as the head projection in the locked/retracted position. The dimensioned illustration and operation sections show different head positions; operation sections govern the rest position.",
        "C is the published extended nose projection and is used as nominal flush-retraction stroke. Lock overtravel and seat depth are unspecified; zero overtravel is modeled.",
        "Estimated: ring wire diameter = 0.04 F, 1.8 turns, axial pitch = 1.1 wire diameters; smooth round split-ring section approximates the illustrated ring.",
        "Estimated: head diameter = B, head length = H; stem diameter = 0.55 B; slot, bore, clearances, nose bevel and hidden head attachment.",
        "Estimated: ring fold limit 90 degrees (illustrated folded/upright positions, no numerical stop specification).",
        "Thread uses pitch-spaced annular V grooves at nominal major diameter, not a manufacturing helical thread. Internal threads, knurl texture and small edge breaks are omitted.",
        "Thread locking element size, position and material are unspecified; a small red radial insert is illustrative, based on Carr Lane's product image.",
        "Concealed compression spring is omitted: wire, turns and seats are unspecified and partkit rigid Locations cannot represent spring compression. No force simulation is claimed.",
        "Lock retention is represented by the documented pull/turn kinematics and slotted sleeve, not a fully engineered internal detent or load-bearing latch.",
    ],
}


def turn(origin, axis, degrees):
    return Pos(*origin) * Location((0, 0, 0), axis, degrees) * Pos(*[-x for x in origin])


def dimensions(p):
    wire = p["F"]*p["wire_ratio"]
    head_bottom = p["E"]-p["C"]
    pivot = head_bottom+p["H"]/2
    return wire, head_bottom, pivot


def pose(p, motion, v):
    _, _, pivot = dimensions(p)
    moving = ("plunger", "pull_head", "pull_ring")
    if motion == "pull":
        loc = Pos(0, 0, max(0, min(v, p["C"])))
        return {name: loc for name in moving}
    if motion == "lock_at_full_retraction":
        # The rotation is only valid once the stem has been fully withdrawn.
        loc = Pos(0, 0, p["C"]) * turn((0, 0, 0), (0, 0, 1), v)
        return {name: loc for name in moving}
    if motion == "fold_ring":
        return {"pull_ring": turn((0, 0, pivot), (1, 0, 0), v)}
    return {}


def build(p):
    a, b, c, d, e, f, h, j = [p[k] for k in "ABCDEFGHJ" if k in p]
    gap, pitch = p["clearance"], p["pitch"]
    wire, head_bottom, pivot = dimensions(p)
    stem_r = p["stem_ratio"]*b/2

    # Revolved exterior with inexpensive cosmetic thread grooves. Values are
    # derived from pitch; they are deliberately not a claim of thread form fit.
    major = a/2
    root = major-.42*pitch
    profile = [(0, 0), (major-.18*pitch, 0), (major, .18*pitch)]
    z = .25*pitch
    while z+.75*pitch < d:
        profile.extend([(major,z), (root,z+.30*pitch),
                        (root,z+.40*pitch), (major,z+.70*pitch)])
        z += pitch
    profile.extend([(major,d), (j/2,d), (j/2,e-.15*pitch),
                    (j/2-.15*pitch,e), (0,e)])
    # A=J for this family; discard coincident profile points.
    profile = [q for i,q in enumerate(profile) if i == 0 or q != profile[i-1]]
    body = revolve(Plane.XZ * Polygon(*profile, align=None), Axis.Z)
    body -= Pos(0,0,e/2) * Cylinder(stem_r+gap, e+2)
    body -= Pos(0,0,.40*c) * Cylinder(b/2+gap, .80*c+.02)
    # Undimensioned internal spring chamber, hidden in normal views.
    chamber_low, chamber_high = .75*c, .78*d
    body -= Pos(0,0,(chamber_low+chamber_high)/2) * Cylinder(b/2+gap, chamber_high-chamber_low)
    body -= Pos(0,0,(head_bottom-gap+e)/2) * Cylinder(b/2+gap, e-head_bottom+gap+.02)
    slot_width = 2.75*wire+2*gap
    body -= Pos(0,0,(head_bottom-gap+e)/2) * Box(j+2,slot_width,e-head_bottom+gap+.04)

    # Small thread-lock insert, with a matching pocket: never fused to body.
    patch_r = .15*a
    patch_z = .42*d
    patch_depth = .22*a
    patch = Pos(major-patch_depth/2,0,patch_z) * Rot(0,90,0) * Cylinder(patch_r,patch_depth)
    # Trim insert to the thread envelope before cutting the mating pocket.
    patch = patch & body
    pocket = Pos(major-patch_depth/2,0,patch_z) * Rot(0,90,0) * Cylinder(patch_r+gap/2,patch_depth+gap)
    body -= pocket

    # One continuous nose/stem, with a 45-degree lead-in at its tip.
    bevel = .10*b
    plunger = revolve(Plane.XZ * Polygon(
        (0,-c), (b/2-bevel,-c), (b/2,-c+bevel),
        (b/2,.65*c), (stem_r,.65*c),
        (stem_r,head_bottom-gap/2), (0,head_bottom-gap/2), align=None), Axis.Z)

    head = Pos(0,0,head_bottom+h/2) * Cylinder(b*p["head_ratio"]/2,h)
    # Enlarged transverse bore accommodates the split ring's curved two wires.
    head -= Pos(0,0,pivot) * Rot(0,90,0) * Cylinder(1.30*wire,b+2)

    # A continuous open 1.8-turn wire sweep (one physical split ring).
    r = (f-wire)/2
    turns = p["ring_turns"]
    theta0, theta1 = -(turns-1)*pi, (turns+1)*pi
    pts = []
    count = 180
    for k in range(count+1):
        theta = theta0+(theta1-theta0)*k/count
        pts.append((r*sin(theta), (theta-pi)/(2*pi)*1.10*wire,
                    pivot+r-r*cos(theta)))
    path = Spline(*pts)
    section = Plane(origin=path@0, z_dir=path%0) * Circle(wire/2)
    ring = sweep(section,path=path,is_frenet=True)

    steel = "#b7bdc3" if p["stainless"] else "#9daab5"
    return [
        {"name":"body", "shape":body, "color":steel},
        {"name":"plunger", "shape":plunger, "color":"#d5d9dd"},
        {"name":"pull_head", "shape":head, "color":steel},
        {"name":"pull_ring", "shape":ring, "color":"#d0d3d6"},
        {"name":"thread_locking_patch", "shape":patch, "color":"#c64035"},
    ]

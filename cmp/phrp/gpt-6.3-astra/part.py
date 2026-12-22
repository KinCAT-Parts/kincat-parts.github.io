"""Carr Lane PHRP. Millimetres. The front face of the body is Z=0.
The pull direction is +Z. X is the ring pivot in the unlocked position.
Dimensions come from the Carr Lane family table and its lettered drawing.
"""
from math import cos, radians, sin, sqrt
from build123d import (
    Axis, Box, Circle, Cylinder, Helix, Location, Plane, Polygon, Pos, Rot,
    Spline, ThreePointArc, Torus, Wire, revolve, sweep,
)

SOURCE = ("https://www.carrlane.com/product/spring-loaded-devices/"
          "hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type")

# Catalog A (inches and tpi), B C D E F H J (inches), and end forces (lbf).
# Retain .156 and .312 as printed, not the nearest nominal fractions.
TABLE = [
    (4, 1/4, 20, .156, 1/4, 13/16, 1+1/8, 1,     7/64, 1/4, 1,   2.5),
    (6, 3/8, 16, .250, 3/8, 1+1/4, 1+11/16, 1+1/4, 3/16, 3/8, 2, 4),
    (8, 1/2, 13, .312, 1/2, 1+7/16, 2,    1+3/8, 1/4,  1/2, 2.5, 5),
]


def sizes():
    rows = []
    for suffix in ("", "-S"):
        for n, a, tpi, b, c, d, e, f, h, j, initial, final in TABLE:
            row = dict(label=f"CL-{n}-PHRP{suffix}", stainless=bool(suffix),
                       tpi=tpi, initial_lbf=initial, final_lbf=final)
            row.update({k: round(25.4*x, 7)
                        for k, x in zip("ABCDEFHJ", (a, b, c, d, e, f, h, j))})
            rows.append(row)
    return rows


part = {
    "family": "PHRP",
    "title": "Hand-retractable plungers – pull ring (locking type)",
    "vendor": "Carr Lane Manufacturing",
    "category": "plungers",
    "source_url": SOURCE,
    "model": "GPT-6.3 Astra",
    "sizes": sizes(),
    "motions": [
        # partkit has one motion range for a whole family. Input is actual
        # displacement in mm, stopped mechanically at each size's own C.
        {"name": "pull", "unit": "mm", "min": 0, "max": 12.7,
         "states": {"extended": 0, "4 flush": 6.35, "6 flush": 9.525, "8 flush": 12.7}},
        {"name": "lock", "unit": "deg", "min": 0, "max": 90,
         "states": {"pulled clear": 0, "locked": 90}},
        {"name": "fold", "unit": "deg", "min": -90, "max": 90,
         "states": {"folded back": -90, "upright": 0, "folded forward": 90}},
    ],
    "facts": {
        "components": "Slotted threaded body with locking element, stepped pin, cross-drilled head, split pull ring and return spring.",
        "motion": "Pull +Z until flush (C = 6.35 / 9.525 / 12.7 mm). Lock starts at full pull and turns the pin, head and ring 90 degrees across the rim. Reverse to release. The ring also folds about the transverse eye.",
        "mounting": "A is the external inch thread, D its length, E the body length, J the plain body diameter. B is the pin diameter (+.001/-.002 in). F is ring OD and H is locked head projection.",
        "materials": "Steel: clear chromated zinc on 1215, case-hardened pin, 17-7 PH stainless spring. -S: 300-series stainless.",
    },
    "doubts": [
        "C as stroke and H as head projection when locked are inferred from the flush retracted section and the two-position drawing.",
        "Estimated from the illustrations: wire gauge, split overlap, eye location and diameter, slot/relief, fold limits, all internal steps, stem, head attachment, fits and bevels. Smooth head per drawing; no knurl texture.",
        "Spring wire, pitch and seats are estimates. For rigid-body animation the spring is sectioned into eight moving turns, not a force simulation.",
        "Nominal right-hand thread with an estimated truncated 60-degree profile and runout. The red locking insert's outline, depth and position are estimates. No mating-thread or torque rating is implied.",
    ],
}

TURNS = 8


def geometry(p):
    # Infer the position of the eye by seating the curved wire just over
    # the inner edge of the rim at full stroke. F measures the OUTSIDE.
    a, e, c = p["A"], p["E"], p["C"]
    wire = .057 * a                     # wire radius
    radius = p["F"]/2 - wire
    bore = p["B"]/2 + .012*a
    seat = sqrt((radius+wire)**2 - bore**2) - radius + .004*a
    pivot = e - c + seat
    return wire, radius, bore, pivot


def turn(origin, axis, deg):
    return Pos(*origin) * Location((0, 0, 0), axis, deg) * Pos(*[-x for x in origin])


def pose(p, motion, v):
    if motion == "fold":
        pivot = geometry(p)[3]
        return {"Pull ring": turn((0, 0, pivot), (1, 0, 0), v)}
    if motion not in ("pull", "lock"):
        return {}
    dz = p["C"] if motion == "lock" else min(p["C"], max(0, v))
    drive = Pos(0, 0, dz) * Rot(0, 0, v if motion == "lock" else 0)
    loc = {key: drive for key in ("Plunger", "Eye head", "Pull ring")}
    # The first turn rides the moving shoulder and the last bears on the
    # fixed guide. Intermediate turns share the change in pitch.
    for i in range(TURNS):
        loc[f"Spring turn {i+1}"] = Pos(0, 0, dz*(1-i/(TURNS-1)))
    return loc


def turned(*points):
    return revolve(Plane.XZ * Polygon(*points, align=None), Axis.Z)


def axial(r, bottom, top):
    return Pos(0, 0, (bottom+top)/2) * Cylinder(r, top-bottom)


def ring(w, r, z):
    # A single length of wire, with one strand through the eye and two
    # closely spaced windings on the free side. Shift out of plane
    # smoothly after clearing the body, before the overlap begins.
    def point(deg):
        t = radians(deg)
        u = min(1., max(0., (abs(deg)-28)/44))
        y = (1 if deg > 0 else -1)*1.06*w*u*u*(3-2*u)
        return (r*sin(t), y, z+r*(1-cos(t)))

    def arc(start, end):
        return ThreePointArc(point(start), point((start+end)/2), point(end))

    def ramp(start, end):
        def tangent(t):
            return (cos(radians(t)), 0, sin(radians(t)))
        return Spline(*(point(t) for t in range(start, end+1, 4)),
                      tangents=[tangent(start), tangent(end)])

    spine = Wire([arc(-282, -72), ramp(-72, -28), arc(-28, 28),
                  ramp(28, 72), arc(72, 282)])
    section = Plane(origin=spine @ 0, z_dir=spine % 0) * Circle(w)
    return sweep(section, path=spine)


def threaded_body(p, bore, pivot, stem, guide, back):
    a, d, e, j = (p[k] for k in "ADEJ")
    pitch = 25.4 / p["tpi"]
    major = a/2
    minor = major - .60*pitch
    # Revolve the outside, stepped through-bore and spring stop together.
    body = turned((bore, 0), (minor-.025*pitch, 0), (major, .625*pitch),
                  (major, d), (j/2-.025*a, d), (j/2, d+.025*a),
                  (j/2, e-.035*a), (j/2-.035*a, e),
                  (bore, e), (bore, back), (stem+.012*a, back),
                  (stem+.012*a, guide), (bore, guide))

    # A helical cutting tool with truncated root and crest. Crossing the
    # front bevel starts the thread. Its far flank runs out at D.
    z0 = -.63*pitch
    helix = Helix(pitch, d-.46*pitch-z0, major, center=(0, 0, z0))
    tool = Plane.XZ * Polygon((minor, z0-.09*pitch), (minor, z0+.09*pitch),
                               (major+.07*pitch, z0+.477*pitch),
                               (major+.07*pitch, z0-.477*pitch), align=None)
    body -= sweep(tool, path=helix, is_frenet=True)

    # A circular relief at the bottom of the two slots permits the
    # curved wire to swivel there even when the ring is fully folded.
    w, r, _, _ = geometry(p)
    relief = r - sqrt(r*r-(j/2)**2) + w + .018*a
    body -= Pos(0, 0, pivot) * Rot(0, 90, 0) * Cylinder(relief, 2*a)
    body -= Pos(0, 0, pivot+e/2) * Box(2*a, 2*(w+.012*a), e)

    # Insert in a shallow radial pocket. Leave a little clearance around
    # the sides. Its outer face follows the cylindrical thread envelope.
    floor = minor-.045*pitch
    mid = d*.50
    def pocket(width, height, depth):
        return Pos(0, -(depth+a)/2, mid) * Box(width, a-depth, height)
    body -= pocket(.28*a, 1.68*pitch, floor)
    plug = axial(major+.018*pitch, 0, d) & pocket(.269*a, 1.63*pitch, floor)
    return body, plug


def build(p):
    a, b, c, e, h = (p[k] for k in "ABCEH")
    w, r, bore, pivot = geometry(p)
    stem = .17*a
    shoulder = .44*a
    back = e-c-.20*a
    guide = back-.40*a
    body, plug = threaded_body(p, bore, pivot, stem, guide, back)

    # The stepped nose projects C. A reduced tenon locates the eye head.
    joint = back+.016*a
    tenon = .13*a
    bevel = .105*a
    pin = turned((0, -c), (b/2-bevel, -c), (b/2, -c+bevel),
                 (b/2, shoulder), (stem, shoulder), (stem, joint),
                 (tenon, joint), (tenon, joint+.076*a), (0, joint+.076*a))
    top = e+h-c
    head = turned((0, joint+.080*a), (tenon+.003*a, joint+.080*a),
                  (tenon+.003*a, joint), (b/2, joint),
                  (b/2, top-.070*a), (b/2-.070*a, top), (0, top))
    eye = r - sqrt(r*r-(b/2)**2) + w + .014*a
    head -= Pos(0, 0, pivot) * Rot(0, 90, 0) * Cylinder(eye, 2*a)
    pull_ring = ring(w, r, pivot)

    zinc = ("#a8b6c2", "#d4dce2") if not p["stainless"] else ("#bbc0c3", "#e2e3df")
    items = []
    def add(name, shape, color):
        shape.label = name
        items.append(dict(name=name, shape=shape, color=color))
    add("Body", body, zinc[0])
    add("Locking element", plug, "#d83930")
    add("Plunger", pin, zinc[1])
    add("Eye head", head, zinc[1])
    add("Pull ring", pull_ring, "#d5d9dc")
    wire = .032*a
    first, last = shoulder+wire+.003*a, guide-wire-.003*a
    for i in range(TURNS):
        z = first+(last-first)*i/(TURNS-1)
        add(f"Spring turn {i+1}", Pos(0, 0, z)*Torus(.245*a, wire), "#788794")
    return items

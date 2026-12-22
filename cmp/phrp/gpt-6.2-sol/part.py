"""Carr Lane PHRP locking pull-ring plungers. Dimensions are in millimetres."""

from math import asin, cos, degrees, radians, sin, sqrt

from build123d import (
    Align, Axis, Box, Circle, Cylinder, Helix, Location, Plane, Polygon,
    Pos, Rot, revolve, sweep,
)

INCH = 25.4
SOURCE = (
    "https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/"
    "hand-retractable-plungers-pull-ring-locking-type"
)


def catalog_row(number, thread, tpi, b, c, d, e, f, h, j, force):
    a, b, c, d, e, f, h, j = (value * INCH for value in (thread, b, c, d, e, f, h, j))
    return {
        "label": f"CL-{number}-PHRP", "thread_diameter": a, "pitch": INCH / tpi,
        "nose_diameter": b, "projection": c, "thread_length": d, "body_length": e,
        "ring_diameter": f, "locked_head_projection": h, "shell_diameter": j,
        "initial_force_lbf": force[0], "final_force_lbf": force[1],
        "material": "zinc-plated steel",
    }


STEEL = [
    catalog_row(4, 1/4, 20, .156, 1/4, 13/16, 1+1/8, 1, 7/64, 1/4, (1, 2.5)),
    catalog_row(6, 3/8, 16, .250, 3/8, 1+1/4, 1+11/16, 1+1/4, 3/16, 3/8, (2, 4)),
    catalog_row(8, 1/2, 13, .312, 1/2, 1+7/16, 2, 1+3/8, 1/4, 1/2, (2.5, 5)),
]

part = {
    "family": "PHRP",
    "title": "Hand-Retractable Plunger – Pull Ring (Locking Type)",
    "vendor": "Carr Lane Mfg.",
    "category": "plungers",
    "source_url": SOURCE,
    "model": "GPT-6 (Codex)",
    "sizes": STEEL + [
        {**row, "label": row["label"] + "-S", "material": "stainless steel"} for row in STEEL
    ],
    "defaults": {"running_clearance": 0.10, "spring_turns": 8},
    "motions": [
        {
            "name": "Fold ring", "min": 0, "max": 90, "unit": "deg",
            "states": {"Folded": 0, "Ready to pull": 90},
        },
        {
            "name": "Pull and lock", "min": 0, "max": 100, "unit": "%",
            "states": {"Extended": 0, "Ring raised": 30, "Retracted": 65, "Locked": 100},
        },
    ],
    "facts": {
        "geometry": "Inch catalog dimensions converted to mm. Nose projects along −Z, ring pulls toward +Z.",
        "operation": "Raise the ring, pull until the nose is flush, then turn the plunger and ring 90° together.",
        "travel": "The nose goes flush in the operation section, so the nominal stroke equals column C.",
        "nose_tolerance": "Carr Lane drawing for B: +0.001/−0.002 in. The model uses nominal B.",
    },
    "doubts": [
        "Internal bore and stem diameters, shoulder locations, fits and chamfers are estimated from catalog sections.",
        "H is interpreted as the projection of the rotating head beyond the sleeve in the locked state.",
        "The plunger and its ring carrier are modeled as one stepped part, following the continuous section outline.",
        "The split-ring wire diameter, overlap, cross-hole, folding range and slot clearances are estimated.",
        "The spring shows an estimated eight-turn compressed envelope. The rigid poses do not deform its helix.",
        "Unified threads, thread runout, head finish and the red thread-locking insert are visual approximations.",
    ],
}


def ring_wire_radius(p):
    return 0.0225 * p["ring_diameter"]


def ring_pivot_z(p):
    # At full pull, the crossbar clears the rear face so it can rotate onto the lands.
    return p["body_length"] - p["projection"] + ring_wire_radius(p) + 0.02


def turn(origin, axis, degrees):
    return Pos(*origin) * Location((0, 0, 0), axis, degrees) * Pos(*(-x for x in origin))


def pose(p, motion, v):
    pivot = (0, 0, ring_pivot_z(p))
    if motion == "Fold ring":
        return {"pull_ring": turn(pivot, (1, 0, 0), -v)}
    if motion == "Pull and lock":
        # The ranges are percentages of the sequence. The axial stroke scales with C.
        fold = min(v / 30, 1) * 90
        pull = min(max((v - 30) / 35, 0), 1) * p["projection"]
        twist = max((v - 65) / 35, 0) * 90
        plunger = Pos(0, 0, pull) * Rot(0, 0, twist)
        return {
            "plunger_and_head": plunger,
            "pull_ring": plunger * turn(pivot, (1, 0, 0), -fold),
        }
    return {}


def tube_tool(radius, start, end):
    return Pos(0, 0, start) * Cylinder(
        radius, end - start, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )


def turned(profile):
    return revolve(Plane.XZ * Polygon(*profile, align=None), Axis.Z)


def threaded_blank(p):
    pitch = p["pitch"]
    outer = p["thread_diameter"] / 2
    rear = p["shell_diameter"] / 2
    depth = 0.61343 * pitch
    length = p["thread_length"]
    end = p["body_length"]
    bevel = 0.12 * pitch
    blank = turned([
        (0, 0), (outer - depth, 0), (outer, depth), (outer, length),
        (rear, length), (rear, end - bevel), (rear - bevel, end), (0, end),
    ] if outer != rear else [
        (0, 0), (outer - depth, 0), (outer, depth),
        (rear, end - bevel), (rear - bevel, end), (0, end),
    ])

    # Sweep the 60° groove past both trim planes and keep the stock behind D.
    start = -0.78 * pitch
    outer_margin = 0.25 * pitch
    half_width = (pitch - pitch / 8) / 2
    root = outer - depth
    groove = Plane.XZ * Polygon(
        (root, start - half_width + depth / sqrt(3)),
        (outer + outer_margin, start - half_width - outer_margin / sqrt(3)),
        (outer + outer_margin, start + half_width + outer_margin / sqrt(3)),
        (root, start + half_width - depth / sqrt(3)),
        align=None,
    )
    path = Helix(pitch, length + 2 * pitch, outer, center=(0, 0, start))
    cut = sweep(groove, path, is_frenet=True)
    limit = tube_tool(outer + pitch, -3 * pitch, length)
    return blank - (cut & limit)


def pull_ring(p):
    """Split wire ring with a straight bearing span through the head."""
    wire_r = ring_wire_radius(p)
    ring_r = p["ring_diameter"] / 2 - wire_r
    half_chord = p["shell_diameter"] / 2 + wire_r + 0.25
    bend_r = 1.8 * wire_r
    tangent_angle = asin(half_chord / (ring_r - bend_r))
    center_z = bend_r + (ring_r - bend_r) * cos(tangent_angle)

    def section(point, tangent):
        return Plane(origin=point, z_dir=tangent) * Circle(wire_r)

    def ring_arc(side, start, end):
        point = (side * ring_r * sin(start), 0, center_z - ring_r * cos(start))
        tangent = (side * cos(start), 0, sin(start))
        axis = Axis((0, 0, center_z), (0, -side, 0))
        return revolve(section(point, tangent), axis, degrees(end - start))

    def rounded_corner(side):
        profile = section((side * half_chord, 0, 0), (side, 0, 0))
        axis = Axis((side * half_chord, 0, bend_r), (0, -side, 0))
        return revolve(profile, axis, degrees(tangent_angle))

    # Tilt the overlapping tail about its tangent to clear the other free end.
    split_start = radians(102)
    tail_start = (ring_r * sin(split_start), 0, center_z - ring_r * cos(split_start))
    tail_tangent = (cos(split_start), 0, sin(split_start))
    tail = turn(tail_start, tail_tangent, -8) * ring_arc(1, split_start, radians(231))
    bridge = Rot(0, 90, 0) * Cylinder(wire_r, 2 * half_chord)
    ring = bridge.fuse(
        rounded_corner(1), rounded_corner(-1),
        ring_arc(1, tangent_angle, split_start),
        ring_arc(-1, tangent_angle, radians(155)), tail,
    )
    return Pos(0, 0, ring_pivot_z(p)) * Rot(90, 0, 0) * ring


def compression_spring(p, seat, nose_shoulder, stem_r, nose_r):
    # partkit poses are rigid. Fit the helix in the smallest chamber seen during the cycle.
    wire_r = 0.052 * p["nose_diameter"]
    radius = (stem_r + nose_r) / 2
    start = nose_shoulder + p["projection"] + wire_r + 0.06
    end = seat - wire_r - 0.06
    pitch = (end - start) / p["spring_turns"]
    path = Helix(pitch, end - start, radius, center=(0, 0, start))
    section = Plane(origin=path.position_at(0), z_dir=path.tangent_at(0)) * Circle(wire_r)
    return sweep(section, path, is_frenet=True)


def build(p):
    body_end = p["body_length"]
    outer_r = p["thread_diameter"] / 2
    pitch = p["pitch"]
    clearance = p["running_clearance"]
    nose_r = p["nose_diameter"] / 2
    wire_r = ring_wire_radius(p)
    pivot = ring_pivot_z(p)
    stem_r = 0.31 * p["nose_diameter"]
    nose_shoulder = 0.123 * body_end
    spring_seat = 0.553 * body_end
    head_start = p["thread_length"] - 0.70 * pitch
    head_end = body_end + p["locked_head_projection"] - p["projection"]
    guide_end = head_start - clearance

    sleeve = threaded_blank(p)
    front_bore = tube_tool(nose_r + clearance, -1, spring_seat)
    stem_bore = tube_tool(stem_r + clearance, spring_seat - 0.02, guide_end + 0.02)
    rear_bore = tube_tool(nose_r + clearance, guide_end, body_end + 1)
    sleeve = sleeve - front_bore - stem_bore - rear_bore

    span = 2 * p["shell_diameter"]
    slot_r = wire_r + clearance
    slot_floor = Pos(0, 0, pivot) * Rot(0, 90, 0) * Cylinder(slot_r, span)
    slot_mouth = Pos(0, 0, pivot) * Box(
        span, 2 * slot_r, body_end - pivot + 1,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    sleeve = sleeve - (slot_floor + slot_mouth)

    # A red thread-locking element is shown on the thread flank in the product photo.
    patch_r = 0.72 * pitch
    patch_bottom = outer_r - 0.75 * pitch
    patch_z = 0.30 * p["thread_length"]
    pocket = Pos(0, patch_bottom, patch_z) * Rot(-90, 0, 0) * Cylinder(
        patch_r, pitch, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )
    patch = pocket & tube_tool(outer_r + 0.10 * pitch, 0, p["thread_length"])
    sleeve = sleeve - pocket

    nose_tip = -p["projection"]
    nose_bevel = 0.12 * p["nose_diameter"]
    head_bevel = 0.12 * p["nose_diameter"]
    plunger = turned([
        (0, nose_tip), (nose_r - nose_bevel, nose_tip), (nose_r, nose_tip + nose_bevel),
        (nose_r, nose_shoulder), (stem_r, nose_shoulder), (stem_r, head_start),
        (nose_r, head_start), (nose_r, head_end - head_bevel),
        (nose_r - head_bevel, head_end), (0, head_end),
    ])
    plunger -= Pos(0, 0, pivot) * Rot(0, 90, 0) * Cylinder(slot_r, span)
    spring = compression_spring(p, spring_seat, nose_shoulder, stem_r, nose_r)
    sleeve_color = "#adb3b7" if p["material"] == "stainless steel" else "#a9b3bd"
    return [
        {"name": "threaded_sleeve", "shape": sleeve, "color": sleeve_color},
        {"name": "plunger_and_head", "shape": plunger, "color": "#87949f"},
        {"name": "pull_ring", "shape": pull_ring(p), "color": "#c2cbd2"},
        {"name": "compression_spring", "shape": spring, "color": "#75818c"},
        {"name": "thread_locking_element", "shape": patch, "color": "#bc3035"},
    ]

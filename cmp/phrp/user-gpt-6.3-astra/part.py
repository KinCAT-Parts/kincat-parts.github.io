"""Carr Lane PHRP • mm, +Z towards pull ring, z=0 at nose of housing.
Source: the inch tables and the Extended / Retracted section views on
Carr Lane's product page. No vendor geometry. For a different viewer size i,
set part["motions"] = motions_for(part["sizes"][i]) before running --size i.
"""
from math import asin, degrees, sqrt
from build123d import Line, CenterArc, Wire, ThreePointArc
from build123d import (Axis, Box, Circle, Color, Cylinder, Location,
                       Plane, Polygon, Pos, Rot, revolve, sweep)

def catalog():
    # No., A, TPI, B, C, D, E, F, H, J, initial and final force in lbf
    rows = [
        (4, 1/4,20,.156,1/4,13/16,1+1/8,1,7/64,1/4,1,2.5),
        (6, 3/8,16,.250,3/8,1+1/4,1+11/16,1+1/4,3/16,3/8,2,4),
        (8, 1/2,13,.312,1/2,1+7/16,2,1+3/8,1/4,1/2,2.5,5),
    ]
    for suffix, material in [("", "Zinc-plated steel"), ("-S", "Stainless steel")]:
        for n,a,tpi,b,c,d,e,f,h,j,f0,f1 in rows:
            yield dict(label=f"CL-{n}-PHRP{suffix}", material=material,
                       thread={4:"1/4-20",6:"3/8-16",8:"1/2-13"}[n],
                       tpi=tpi, initial_lbf=f0, final_lbf=f1,
                       **{k:round(x*25.4,6) for k,x in zip("ABCDEFHJ",(a,b,c,d,e,f,h,j))})

def motions_for(size):
    c = size["C"]
    return [
        dict(name="pull", min=0, max=c, unit="mm", states={"extended":0,"retracted":c}),
        dict(name="lock", min=0, max=90, unit="deg", states={"pulled":0,"locked":90}),
        dict(name="fold", min=-90, max=90, unit="deg", states={"flat left":-90,"upright":0,"flat right":90})
    ]

sizes = list(catalog())
part = {
    "family":"PHRP", "title":"Hand-Retractable Plungers – Pull Ring (Locking Type)",
    "vendor":"Carr Lane Manufacturing", "category":"plungers", "model":"GPT-6 Codex",
    "source_url":"https://www.carrlane.com/product/spring-loaded-devices/hand-retractable-plungers/hand-retractable-plungers-pull-ring-locking-type",
    "sizes":sizes, "motions":motions_for(sizes[0]),
    "facts":{
        "components":"Slotted threaded body, thread-locking patch, stepped plunger, pull head, split ring and compression spring. PHRP is zinc-plated steel with a 17-7 PH spring. PHRP-S is 300-series stainless.",
        "motion":"Pull the ring by C (6.35, 9.525 or 12.7 mm) until the nose is flush. Lock starts fully pulled. Turn 90 degrees to hold the ring across the rim. Reverse to release. The ring also folds about its wire through the head.",
        "mounting":"Thread A into a tapped hole. D is the threaded length. B is the nominal nose diameter (+.001/-.002 in). End forces are in lbf."
    },
    "doubts":[
        "Stroke taken as projection C to the flush retracted position in the section view. Small operating overtravel is unknown. Fold limits estimated as 90 degrees each way from the drawing.",
        "Estimated from the illustrations: wire gauge, split overlap, eye and slot clearances, head attachment, internal steps, spring dimensions, coil profile and chamfers. Smooth head as illustrated.",
        "The rigid viewer shows the spring at compressed length against its fixed seat throughout. It does not simulate elastic deformation or spring force.",
        "UNC pitch and nominal diameter follow A. Crests are revolved at pitch, without helical lead. Runouts and the red locking patch are approximate. This is a motion model for layout."
    ]
}

def turn(origin, axis, deg):
    return Pos(*origin) * Location((0,0,0), axis, deg) * Pos(*[-x for x in origin])

def pivot(p):
    return p["E"] - p["C"] + .055*p["C"]

def pose(p, motion, v):
    if motion == "fold":
        return {"split_ring": turn((0,0,pivot(p)), (1,0,0), v)}
    if motion == "pull":
        # Partkit shares a single viewer range across the catalog. Apply
        # the same fraction of the actual stroke to every other size.
        move = Pos(0,0,p["C"]*v/part["motions"][0]["max"])
    elif motion == "lock":
        move = Pos(0,0,p["C"]) * turn((0,0,0),(0,0,1),v)
    else:
        return {}
    return {name:move for name in ("plunger","pull_head","split_ring")}

def lathe(points, span=360):
    return revolve(Plane.XZ * Polygon(*points, align=None), Axis.Z, revolution_arc=span)

def split_ring(p):
    # One wire in the eye, two overlaid up the sides. Flatten the short
    # tangent at the eye so the ring can lie flat through the slotted rim.
    c = p["C"]
    wire = .106*c
    r = (p["F"]-wire)/2
    half = .515*c
    bend = .42*r
    cy = bend+sqrt((r-bend)**2-half**2)
    angle = degrees(asin(half/(r-bend)))
    # Planar arcs either side of a short straight tangent. The two ends
    # cross over the top with smooth offsets of one wire diameter.
    def arm(sign):
        path = [CenterArc((sign*half,bend),bend,-90,sign*angle),
                CenterArc((0,cy),r,-90+sign*angle,sign*(90-angle))]
        offset = sign*1.10*wire
        end = Pos(0,0,offset)*CenterArc((0,cy),r,-90+sign*270,sign*30)
        apex = (0,cy+sqrt(r*r+offset**2/4),offset/2)
        bridge = ThreePointArc(path[-1]@1,apex,end@0)
        return [*path,bridge,end]
    line=Wire([*(q.reversed() for q in reversed(arm(-1))),Line((-half,0),(half,0)),*arm(1)],sequenced=True)
    # Use the outward tip of the first arm as the section plane.
    cross=Plane(origin=line@0,z_dir=line%0)*Circle(wire/2)
    return Pos(0,0,pivot(p))*Rot(90,0,0)*sweep(cross,path=line)

def build(p):
    a,b,c,d,e,h,j = [p[k] for k in "ABCDEHJ"]
    pitch = 25.4/p["tpi"]
    root = a/2 - .54*pitch
    shoulder = .48*c
    seat = d - .55*c
    stem = .27*b
    hole = b/2 + .012*c
    guide = stem+.012*c
    # Hollow housing, with a reduced guide between spring and pull head.
    # Symbolic thread: repeat the axial profile at the catalog pitch.
    thread=[]
    for i in range(int(d/pitch)):
        z=(i+.5)*pitch
        thread.extend([(root,z-.39*pitch),(a/2,z-.07*pitch),
                       (a/2,z+.07*pitch),(root,z+.39*pitch)])
    body = lathe([(hole,0),(root-.026*c,0),*thread,(root,d),
                  (j/2-.035*c,d),(j/2,d+.035*c),(j/2,e-.035*c),
                  (j/2-.035*c,e),(hole,e),(hole,d-.08*c),
                  (guide,d-.08*c),(guide,seat),(hole,seat)])
    eye=pivot(p)
    slot_r = .085*c
    body -= Pos(0,0,eye)*Rot(0,90,0)*Cylinder(slot_r,2*j)
    body -= Pos(0,0,eye+c)*Box(2*j,2*slot_r,2*c)
    patch = Rot(0,0,-82)*lathe([(a/2,.45*d),(a/2+.009*c,.46*d),
                                (a/2+.009*c,.46*d+1.4*pitch),(a/2,.47*d+1.4*pitch)],43)
    joint = e-c-.135*c
    pin = lathe([(0,-c),(b/2-.075*c,-c),(b/2,-.925*c),(b/2,shoulder),
                 (stem,shoulder),(stem,joint),(0,joint)])
    top = e-c+h
    head = lathe([(0,joint),(b/2,joint),(b/2,top-.07*c),(b/2-.07*c,top),(0,top)])
    head -= Pos(0,0,eye)*Rot(0,90,0)*Cylinder(.078*c,2*j)
    ring=split_ring(p)
    # Compressed spring envelope fits the narrowest gap at full travel.
    wire=.066*c
    sr=(stem+hole)/2
    length=seat-shoulder-c-wire-.01*c
    # Tangent half turns in alternating inclined planes.
    step = length/16
    arcs=[]
    for k in range(16):
        sign = (-1)**k
        arcs.append(ThreePointArc((sign*sr,0,k*step),
                    (0,sign*sqrt(sr**2+step**2/4),(k+.5)*step),
                    (-sign*sr,0,(k+1)*step)))
    coil=Wire(arcs,sequenced=True)
    spring=Pos(0,0,seat-length-wire/2-.005*c)*sweep(
        Plane(origin=coil@0,z_dir=coil%0)*Circle(wire/2),path=coil)
    steel = "#b2bcc8" if p["material"].startswith("Zinc") else "#c5c6c4"
    def piece(name,s,color):
        s.label=name
        s.color=Color(color)
        return dict(name=name,shape=s,color=color)
    return [piece("body",body,steel),piece("locking_patch",patch,"#cf362e"),
            piece("plunger",pin,"#818f9c"),piece("pull_head",head,"#919ea9"),
            piece("split_ring",ring,"#d0d5dc"),piece("spring",spring,"#687988")]

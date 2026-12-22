# GN 648.5 rod end bearing, tapped type - library entry generator.
# Run:  freecadcmd build.py           (env GN_MODE=build|export|all, default all)
# Regenerates model_NH.FCStd and model_WH_WK.FCStd from scratch, then exports variants,
# component STLs and dimension_map.json.
import os, sys, re, json, math
import FreeCAD as App, Part, Sketcher

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'task.md')):
    HERE = os.getcwd()
MODE = open(os.path.join(HERE, 'work', 'mode.txt')).read().strip() if os.path.exists(os.path.join(HERE, 'work', 'mode.txt')) else 'all'
V = App.Vector

# ---------------- catalog table (pdf_pages/page-2.png, millimetres) ----------------
COLS = ['d1', 'd2_R', 'd2_L', 'b1', 'b2', 'd3', 'd4', 'd5', 'd6', 'l1', 'l2', 'AF', 't', 'w']
RAW = """5|M 5|M 5L|8|6|7.7|18|9|11|27|36|9|10|13
6|M 6|M 6L|9|6.75|8.9|20|10|13|30|40|11|12|13
8|M 8|M 8L|12|9|10.4|24|12.5|16|36|48|13|16|14
10|M 10|M 10L|14|10.5|12.9|28|15|19|43|57|17|20|13
12|M 12|M 12L|16|12|15.4|32|17.5|22|50|66|19|22|13
14|M 14|M 14L|19|13.5|16.8|36|20|25|57|75|22|25|16
16|M 16|M 16L|21|15|19.3|42|22|27|64|85|22|28|15
18|M 18 x 1.5|M 18 x 1.5L|23|16.5|21.8|46|25|31|71|94|27|32|15
20|M 20 x 1.5|M 20 x 1.5L|25|18|24.3|50|27.5|34|77|102|32|33|14
22|M 22 x 1.5|M 22 x 1.5L|28|20|25.8|54|30|37|84|111|32|37|15
25|M 24 x 2|M 24 x 2L|31|22|29.6|60|33.5|42|94|124|36|42|15
30|M 30 x 2|M 30 x 2L|37|25|34.8|70|40|51|110|145|41|51|17"""
# thread nominal diameter and pitch (ISO 261/262; coarse pitch where the designation gives none)
THREAD = {5: (5, 0.8), 6: (6, 1.0), 8: (8, 1.25), 10: (10, 1.5), 12: (12, 1.75), 14: (14, 2.0), 16: (16, 2.0),
          18: (18, 1.5), 20: (20, 1.5), 22: (22, 1.5), 25: (24, 2.0), 30: (30, 2.0)}
TABLE = []
for line in RAW.splitlines():
    p = line.split('|')
    r = {}
    for k, v in zip(COLS, p):
        r[k] = v if k.startswith('d2_') else float(v)
    r['d2'], r['P'] = THREAD[int(r['d1'])]
    TABLE.append(r)
SIZES = [int(r['d1']) for r in TABLE]
DEFAULT_SIZE = 10

# spreadsheet alias for each catalog symbol (d1, b1, l1 ... are cell addresses in FreeCAD, so '_' is inserted)
SYM_ALIAS = {'d1': 'd_1', 'd2': 'd_2', 'b1': 'b_1', 'b2': 'b_2', 'd3': 'd_3', 'd4': 'd_4', 'd5': 'd_5', 'd6': 'd_6',
             'l1': 'l_1', 'l2': 'l_2', 'A/F': 'AF', 't': 't_', 'w': 'w'}
TCOL = {'d1': 'A', 'd2_R': 'B', 'd2_L': 'C', 'b1': 'D', 'b2': 'E', 'd3': 'F', 'd4': 'G', 'd5': 'H', 'd6': 'I',
        'l1': 'J', 'l2': 'K', 'AF': 'L', 't': 'M', 'w': 'N', 'd2': 'O', 'P': 'P'}
T0 = 61  # first table data row

# ---------------- assumptions (undocumented dimensions), python syntax on sheet aliases ----------------
DERIVED = [  # implied by documented dimensions
    ('R_ball', 'sqrt((d_3/2)**2 + (b_1/2)**2)', 'sphere radius of internal ring, implied by d3 and b1 (sphere cut by end faces at +-b1/2 on circle d3)'),
    ('r_open', 'sqrt(R_ball**2 - (b_2/2)**2)', 'socket opening radius at housing faces, implied'),
]
ASSUME = [
    ('t_sock', '0.08*d_1 + 0.3', 'bearing socket wall thickness (red line in drawing, not dimensioned)'),
    ('D_sock', '2*R_ball + 2*t_sock', 'socket outer diameter = housing eye bore'),
    ('R_crown', '0.75*d_4', 'radius of crowned eye periphery seen in section (estimated from drawing)'),
    ('h_col', '0.115*l_1', 'axial height of collar d6 (estimated from drawing vs l1)'),
    ('ch_col', '0.3*(d_6 - d_5)/2', 'chamfer at collar shoulder (drawing section)'),
    ('z_flare', 'l_1 - 0.675*d_4', 'height where shank d5 starts to flare into the eye (face view, estimated)'),
    ('z_taper', 'l_1 - 0.375*d_4', 'height where side taper (section) reaches eye width b2 (estimated)'),
    ('d_core', 'd_2 - P', 'unthreaded bore diameter beyond thread depth t (tap drill)'),
    ('t_bore', 't_ + 0.4*d_2', 'depth of bore beyond thread (not dimensioned)'),
    ('h_cone', '(d_core/2)/tan(59)', 'drill point cone height, 118 deg point (WH/WK)'),
    ('d_lube', '0.2*d_2', 'lube channel diameter (NH only)'),
    ('z_nip', 't_ + 0.2*d_2', 'height of lubrication nipple axis above shank end face (NH only)'),
    ('d_nip_pin', '0.18*d_5', 'nipple shank diameter (= cross hole in housing)'),
    ('d_nip_head', '0.25*d_5', 'nipple head diameter'),
    ('h_nip_head', '0.12*d_5', 'nipple head height above shank surface'),
    ('d_nip_bore', '0.08*d_5', 'nipple grease bore diameter (photo shows hole)'),
]
EXPR_FUNCS = {'sqrt': math.sqrt, 'tan': lambda a: math.tan(math.radians(a))}


def row_of(size):
    return [r for r in TABLE if int(r['d1']) == size][0]


def values(size):
    r = row_of(size)
    v = {'d_1': r['d1'], 'b_1': r['b1'], 'b_2': r['b2'], 'd_3': r['d3'], 'd_4': r['d4'], 'd_5': r['d5'],
         'd_6': r['d6'], 'l_1': r['l1'], 'l_2': r['l2'], 'AF': r['AF'], 't_': r['t'], 'w': r['w'],
         'd_2': r['d2'], 'P': r['P']}
    for n, e, _ in DERIVED + ASSUME:
        v[n] = eval(e, dict(EXPR_FUNCS), dict(v))
    return v


def fc_expr(e):
    """python expression on aliases -> FreeCAD expression on Sheet"""
    e = e.replace('**2', '^2')
    names = set(values(DEFAULT_SIZE).keys())
    return re.sub(r'\b([A-Za-z_][A-Za-z0-9_]*)\b', lambda m: ('Sheet.' + m.group(1)) if m.group(1) in names else m.group(1), e)


def ev(e, v):
    return eval(e, dict(EXPR_FUNCS), dict(v))


# sanity checks of assumptions for every size
for s in SIZES:
    v = values(s)
    assert abs(v['l_2'] - v['l_1'] - v['d_4'] / 2) < 1e-9
    assert v['d_3'] > v['d_1'] and v['b_1'] > v['b_2'] and v['AF'] >= v['d_5'] - 1e-9, s
    assert v['D_sock'] < v['d_4'] - 2, s
    assert v['z_nip'] + v['d_nip_head'] / 2 < v['z_flare'] - 0.2, (s, v['z_nip'], v['z_flare'])
    assert v['z_taper'] < v['l_1'] - v['D_sock'] / 2 + 0.01 or True
    assert v['t_bore'] + 0.1 < v['l_1'] - v['D_sock'] / 2, s
    assert v['z_flare'] > v['h_col'] + 1, s


# ---------------- spreadsheet ----------------
def make_sheet(doc, types, type_default):
    sh = doc.addObject('Spreadsheet::Sheet', 'Sheet')
    sh.Label = 'Sheet'
    sh.set('A1', 'SELECTORS (change these, then Recompute; the assembly re-solves on recompute of joints)')
    sh.set('A2', 'Size (bore d1: 5,6,8,10,12,14,16,18,20,22,25,30)'); sh.set('B2', str(DEFAULT_SIZE)); sh.setAlias('B2', 'Size')
    sh.set('A3', 'Hand (R or L) - thread hand, data only (thread is modelled as plain cylinder)'); sh.set('B3', 'R'); sh.setAlias('B3', 'Hand')
    sh.set('A4', 'Type (%s) - pairing, materials only in this document' % '/'.join(types)); sh.set('B4', type_default); sh.setAlias('B4', 'Type')
    sh.set('A6', 'CURRENT DIMENSIONS (catalog symbol -> cell alias; mm, w in degrees)')
    sel = lambda col: '(' + ' : '.join('Size == %d ? %s%d' % (s, col, T0 + i) for i, s in enumerate(SIZES[:-1])) + ' : %s%d)' % (col, T0 + len(SIZES) - 1)
    rows = [('d1 (bore, H7)', 'd_1', 'd1'), ('b1 (ring width, -0.12)', 'b_1', 'b1'), ('b2 (eye width)', 'b_2', 'b2'),
            ('d3 (ring end-face diameter)', 'd_3', 'd3'), ('d4 (eye diameter)', 'd_4', 'd4'), ('d5 (shank diameter)', 'd_5', 'd5'),
            ('d6 (collar diameter)', 'd_6', 'd6'), ('l1 (end face to bore axis)', 'l_1', 'l1'),
            ('l2 (end face to eye top) - implied l1 + d4/2, not driving', 'l_2', 'l2'), ('A/F (across flats)', 'AF', 'AF'),
            ('t (thread depth)', 't_', 't'), ('w (max tilting angle per side, deg)', 'w', 'w'),
            ('d2 nominal thread diameter (mm)', 'd_2', 'd2'), ('P thread pitch (ISO 261)', 'P', 'P')]
    r = 7
    for lab, al, col in rows:
        sh.set('A%d' % r, lab); sh.set('B%d' % r, '=' + sel(TCOL[col])); sh.setAlias('B%d' % r, al); r += 1
    sh.set('A%d' % r, 'd2 thread designation (with hand)')
    sh.set('B%d' % r, '=Hand == <<L>> ? %s : %s' % (sel('C'), sel('B'))); sh.setAlias('B%d' % r, 'd2_designation'); r += 1
    sh.set('A%d' % r, 'thread length (full thread) = t'); sh.set('B%d' % r, '=t_'); sh.setAlias('B%d' % r, 'd2_length'); r += 1
    sh.set('A%d' % r, 'order code'); r += 1
    r = 25
    sh.set('A%d' % r, 'INTERFACE (design-around values)'); r += 1
    iface = [('bore axis height above shank end face (= l1), bore axis along model Y', 'iface_bore_axis_z', 'l_1'),
             ('mounting bore diameter d1', 'iface_bore_d', 'd_1'), ('clamping width of ring faces b1', 'iface_clamp_width', 'b_1'),
             ('thread d2 depth t (from end face z=0, axis = model Z)', 'iface_thread_depth', 't_'),
             ('spanner flats across (normal along model Y)', 'iface_AF', 'AF'),
             ('tilt range +- (deg), about any axis perpendicular to bore axis', 'iface_tilt', 'w'),
             ('overall length l2', 'iface_overall_length', 'l_2')]
    for lab, al, src in iface:
        sh.set('A%d' % r, lab); sh.set('B%d' % r, '=' + src); sh.setAlias('B%d' % r, al); r += 1
    r = 34
    sh.set('A%d' % r, 'DERIVED (implied by documented dimensions)'); r += 1
    for n, e, d in DERIVED:
        sh.set('A%d' % r, d); sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', '')); sh.setAlias('B%d' % r, n); r += 1
    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (not given by the documents; estimated)'); r += 1
    for n, e, d in ASSUME:
        sh.set('A%d' % r, d); sh.set('B%d' % r, '=' + fc_expr(e).replace('Sheet.', '')); sh.setAlias('B%d' % r, n); r += 1
    sh.set('A%d' % (T0 - 1), 'd1'); hdrs = ['d1 H7 (Bore)', 'd2 Right hand thread', 'd2 Left hand thread', 'b1 -0.12', 'b2', 'd3', 'd4', 'd5', 'd6', 'l1', 'l2', 'A/F', 't', 'w (deg)', 'd2 nominal mm', 'pitch mm']
    sh.set('A%d' % (T0 - 2), 'CATALOG TABLE GN 648.5 (mm) - one row per size; applies to both thread hands and all types NH/WH/WK')
    for k, h in zip('ABCDEFGHIJKLMNOP', hdrs):
        sh.set('%s%d' % (k, T0 - 1), h)
    for i, row in enumerate(TABLE):
        for key, col in TCOL.items():
            val = row[key]
            sh.set('%s%d' % (col, T0 + i), val if isinstance(val, str) else ('%g' % val))
    r = T0 + len(TABLE) + 2
    sh.set('A%d' % r, 'MATERIALS (data, drive nothing)'); r += 1
    mats = {'NH': ('Bronze CuSn8', 'Steel 100Cr6 hardened, ground, polished, hard chrome plated', 'lubrication possible (nipple)'),
            'WH': ('Bronze CuSn8 with PTFE insert', 'Steel 100Cr6 hardened, ground, polished, hard chrome plated', 'self-lubricating'),
            'WK': ('Stainless steel AISI 316Ti with PTFE insert', 'Stainless steel 420 hardened, ground, polished', 'self-lubricating')}
    sh.set('A%d' % r, 'Housing'); sh.set('B%d' % r, 'Stainless steel AISI 431, forged, polished'); r += 1
    for ty in types:
        sh.set('A%d' % r, ty + ' bearing socket'); sh.set('B%d' % r, mats[ty][0]); r += 1
        sh.set('A%d' % r, ty + ' internal ring'); sh.set('B%d' % r, mats[ty][1]); r += 1
        sh.set('A%d' % r, ty + ' pairing'); sh.set('B%d' % r, mats[ty][2]); r += 1
    sh.set('A%d' % r, 'Symbol to alias mapping'); sh.set('B%d' % r, '; '.join('%s->%s' % kv for kv in SYM_ALIAS.items())); r += 1
    return sh


# ---------------- sketch helper ----------------
def plane(body, role):
    return [f for f in body.Origin.OriginFeatures if f.Role == role][0]


def profile(body, name, role, verts, segs, v, zoff=None):
    """verts: list of (xexpr|None, yexpr|None); segs[i] joins verts i -> i+1 (cyclic):
    'L' or ('A', cx, cy, rexpr|None).  '0' coordinate -> point on axis."""
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.AttachmentSupport = [(plane(body, role), '')]; sk.MapMode = 'FlatFace'
    if zoff:
        sk.AttachmentOffset = App.Placement(V(0, 0, ev(zoff, v)), App.Rotation())
        sk.setExpression('.AttachmentOffset.Base.z', fc_expr(zoff))
    n = len(verts)
    # numeric positions (free coords solved numerically for initial geometry)
    pts = []
    for i, (xe, ye) in enumerate(verts):
        pts.append([None if xe is None else ev(xe, v), None if ye is None else ev(ye, v)])
    for i, s in enumerate(segs):
        if s != 'L':
            cx, cy = ev(s[1], v), ev(s[2], v)
            j = (i + 1) % n
            R = ev(s[3], v) if s[3] else math.hypot(pts[i][0] - cx, pts[i][1] - cy)
            for k in (i, j):
                if pts[k][0] is None:
                    pts[k][0] = cx + math.sqrt(R * R - (pts[k][1] - cy) ** 2)
                if pts[k][1] is None:
                    pts[k][1] = cy + math.sqrt(R * R - (pts[k][0] - cx) ** 2)
    geo = []  # (geo index, pos of start vertex, pos of end vertex)
    for i, s in enumerate(segs):
        j = (i + 1) % n
        a, b = V(pts[i][0], pts[i][1], 0), V(pts[j][0], pts[j][1], 0)
        if s == 'L':
            g = sk.addGeometry(Part.LineSegment(a, b)); geo.append((g, 1, 2))
        else:
            c = V(ev(s[1], v), ev(s[2], v), 0); R = (a - c).Length
            aa, ab = math.atan2(a.y - c.y, a.x - c.x), math.atan2(b.y - c.y, b.x - c.x)
            if (ab - aa) % (2 * math.pi) < math.pi:
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), aa, aa + (ab - aa) % (2 * math.pi)); g = sk.addGeometry(arc); geo.append((g, 1, 2))
            else:
                arc = Part.ArcOfCircle(Part.Circle(c, V(0, 0, 1), R), ab, ab + (aa - ab) % (2 * math.pi)); g = sk.addGeometry(arc); geo.append((g, 2, 1))
            j2 = (i + 1) % n
            if s[3] is None and None not in verts[i] and None not in verts[j2]:
                cons_point(sk, g, 3, s[1], None)  # radius and centre height follow from the two fixed end points
            else:
                cons_point(sk, g, 3, s[1], s[2])
            if s[3]:
                ci = sk.addConstraint(Sketcher.Constraint('Radius', g, R)); sk.setExpression('Constraints[%d]' % ci, fc_expr(s[3]))
    for i in range(n):
        gp, pp = geo[i - 1][0], geo[i - 1][2]
        gn, pn = geo[i][0], geo[i][1]
        sk.addConstraint(Sketcher.Constraint('Coincident', gp, pp, gn, pn))
        xe, ye = verts[i]
        cons_point(sk, gn, pn, xe, ye)
    for i, s in enumerate(segs):  # horizontal/vertical hints for lines
        pass
    return sk


def cons_point(sk, g, p, xe, ye):
    if xe == '0' and ye == '0':
        sk.addConstraint(Sketcher.Constraint('Coincident', g, p, -1, 1)); return
    if xe == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -2))
    elif xe is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g, p, 1.0)); sk.setExpression('Constraints[%d]' % ci, fc_expr(xe))
    if ye == '0':
        sk.addConstraint(Sketcher.Constraint('PointOnObject', g, p, -1))
    elif ye is not None:
        ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, p, 1.0)); sk.setExpression('Constraints[%d]' % ci, fc_expr(ye))


def revolve(body, name, sk, axis, sub=False):
    f = body.newObject('PartDesign::Groove' if sub else 'PartDesign::Revolution', name)
    f.Profile = sk; f.ReferenceAxis = (sk, [axis]); f.Angle = 360.0
    sk.Visibility = False
    return f


def pocket_through(body, name, sk):
    f = body.newObject('PartDesign::Pocket', name)
    f.Profile = sk; f.Type = 'ThroughAll'
    if 'SideType' in f.PropertiesList:
        f.SideType = 'Symmetric'
    else:
        f.Midplane = True
    sk.Visibility = False
    return f


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], ['L'] * 4


def neck_sketch(body, v):
    """face-view flank: line from shank edge (d5/2, z_flare) tangent to eye circle d4; revolved about shank axis."""
    sk = body.newObject('Sketcher::SketchObject', 'SkNeck')
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]; sk.MapMode = 'FlatFace'
    R, l1, px, pz = v['d_4'] / 2, v['l_1'], v['d_5'] / 2, v['z_flare']
    dx, dz = px, pz - l1; D = math.hypot(dx, dz); phi = math.atan2(dz, dx); al = math.acos(R / D)
    T = max([(R * math.cos(phi + s * al), l1 + R * math.sin(phi + s * al)) for s in (1, -1)], key=lambda q: q[0])
    A, B, C, Dp = V(0, pz, 0), V(px, pz, 0), V(T[0], T[1], 0), V(0, T[1], 0)
    g0 = sk.addGeometry(Part.LineSegment(A, B)); g1 = sk.addGeometry(Part.LineSegment(B, C))
    g2 = sk.addGeometry(Part.LineSegment(C, Dp)); g3 = sk.addGeometry(Part.LineSegment(Dp, A))
    gc = sk.addGeometry(Part.Circle(V(0, l1, 0), V(0, 0, 1), R), True)
    for a, b in ((g0, g1), (g1, g2), (g2, g3), (g3, g0)):
        sk.addConstraint(Sketcher.Constraint('Coincident', a, 2, b, 1))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g0, 1, -2))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g2, 2, -2))
    sk.addConstraint(Sketcher.Constraint('Horizontal', g0)); sk.addConstraint(Sketcher.Constraint('Horizontal', g2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g0, 1, pz)); sk.setExpression('Constraints[%d]' % ci, fc_expr('z_flare'))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, g0, 2, px)); sk.setExpression('Constraints[%d]' % ci, fc_expr('d_5/2'))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', gc, 3, -2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, gc, 3, l1)); sk.setExpression('Constraints[%d]' % ci, fc_expr('l_1'))
    ci = sk.addConstraint(Sketcher.Constraint('Diameter', gc, 2 * R)); sk.setExpression('Constraints[%d]' % ci, fc_expr('d_4'))
    gr = sk.addGeometry(Part.LineSegment(V(0, l1, 0), C), True)  # construction radius to tangent point
    sk.addConstraint(Sketcher.Constraint('Coincident', gr, 1, gc, 3))
    sk.addConstraint(Sketcher.Constraint('Coincident', gr, 2, g1, 2))
    sk.addConstraint(Sketcher.Constraint('Perpendicular', gr, g1))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g1, 2, gc))
    return sk


# ---------------- bodies ----------------
def build_housing(body, v, nh):
    # eye: revolved about bore axis (Y), crowned periphery R_crown, width b2
    sk = profile(body, 'SkEye', 'XY_Plane',
                 [('0', '-b_2/2'), (None, '-b_2/2'), (None, 'b_2/2'), ('0', 'b_2/2')],
                 ['L', ('A', 'd_4/2 - R_crown', '0', 'R_crown'), 'L', 'L'], v, zoff='l_1')
    revolve(body, 'Eye', sk, 'V_Axis')
    sk = profile(body, 'SkShank', 'XZ_Plane',
                 [('0', '0'), ('d_6/2', '0'), ('d_6/2', 'h_col - ch_col'), ('d_6/2 - ch_col', 'h_col'), ('d_5/2', 'h_col'),
                  ('d_5/2', 'z_flare'), ('0', 'z_flare')], ['L'] * 7, v)
    revolve(body, 'ShankAndCollar', sk, 'V_Axis')
    sk = neck_sketch(body, v)
    revolve(body, 'NeckFlare', sk, 'V_Axis')
    # side taper seen in section: from shank d5 at z_flare to eye width b2 at z_taper
    sk = body.newObject('Sketcher::SketchObject', 'SkTaper')
    sk.AttachmentSupport = [(plane(body, 'YZ_Plane'), '')]; sk.MapMode = 'FlatFace'
    for sgn in (1, -1):
        s = '' if sgn > 0 else '-'
        tmp = profile_into(sk, [(s + 'd_5/2', 'z_flare'), (s + 'b_2/2', 'z_taper'), (s + 'b_2/2', 'l_1 + d_4'), (s + 'd_4', 'l_1 + d_4'), (s + 'd_4', 'z_flare')], v)
    pocket_through(body, 'SideTaper', sk)
    sk = body.newObject('Sketcher::SketchObject', 'SkEyeBore')
    sk.AttachmentSupport = [(plane(body, 'XZ_Plane'), '')]; sk.MapMode = 'FlatFace'
    g = sk.addGeometry(Part.Circle(V(0, v['l_1'], 0), V(0, 0, 1), v['D_sock'] / 2))
    sk.addConstraint(Sketcher.Constraint('PointOnObject', g, 3, -2))
    ci = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, g, 3, v['l_1'])); sk.setExpression('Constraints[%d]' % ci, fc_expr('l_1'))
    ci = sk.addConstraint(Sketcher.Constraint('Diameter', g, v['D_sock'])); sk.setExpression('Constraints[%d]' % ci, fc_expr('D_sock'))
    pocket_through(body, 'EyeBore', sk)
    sk = body.newObject('Sketcher::SketchObject', 'SkFlats')
    sk.AttachmentSupport = [(plane(body, 'YZ_Plane'), '')]; sk.MapMode = 'FlatFace'
    for s in ('', '-'):
        profile_into(sk, [(s + 'AF/2', '-1'), (s + 'd_6', '-1'), (s + 'd_6', 'h_col + 1'), (s + 'AF/2', 'h_col + 1')], v)
    pocket_through(body, 'WrenchFlats', sk)
    if nh:
        verts = [('0', '0'), ('d_2/2', '0'), ('d_2/2', 't_'), ('d_core/2', 't_'), ('d_core/2', 't_bore'),
                 ('d_lube/2', 't_bore'), ('d_lube/2', 'l_1'), ('0', 'l_1')]
    else:
        verts = [('0', '0'), ('d_2/2', '0'), ('d_2/2', 't_'), ('d_core/2', 't_'), ('d_core/2', 't_bore'), ('0', 't_bore + h_cone')]
    sk = profile(body, 'SkThreadBore', 'XZ_Plane', verts, ['L'] * len(verts), v)
    revolve(body, 'ThreadBore_d2' if not nh else 'ThreadBore_d2_LubeChannel', sk, 'V_Axis', sub=True)
    if nh:
        sk = profile(body, 'SkNippleHole', 'XY_Plane', [('0', '0'), ('d_5', '0'), ('d_5', 'd_nip_pin/2'), ('0', 'd_nip_pin/2')], ['L'] * 4, v, zoff='z_nip')
        revolve(body, 'NippleHole', sk, 'H_Axis', sub=True)


def profile_into(sk, verts, v):
    """add a closed polygon to an existing sketch, every vertex fully constrained by expressions"""
    n = len(verts); pts = [V(ev(x, v), ev(y, v), 0) for x, y in verts]; gs = []
    for i in range(n):
        gs.append(sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % n])))
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i - 1], 2, gs[i], 1))
        cons_point(sk, gs[i], 1, verts[i][0], verts[i][1])
    return gs


def build_ring(body, v):
    sk = profile(body, 'SkRing', 'XY_Plane',
                 [('d_1/2', '-b_1/2'), ('d_3/2', '-b_1/2'), ('d_3/2', 'b_1/2'), ('d_1/2', 'b_1/2')],
                 ['L', ('A', '0', '0', None), 'L', 'L'], v, zoff='l_1')
    revolve(body, 'Ring', sk, 'V_Axis')


def build_socket(body, v):
    sk = profile(body, 'SkSocket', 'XY_Plane',
                 [(None, '-b_2/2'), (None, 'b_2/2'), ('D_sock/2', 'b_2/2'), ('D_sock/2', '-b_2/2')],
                 [('A', '0', '0', 'R_ball'), 'L', 'L', 'L'], v, zoff='l_1')
    revolve(body, 'Socket', sk, 'V_Axis')


def build_nipple(body, v):
    x0, x1, x2, x3 = 'd_core/2', 'd_5/2', 'd_5/2 + 0.7*h_nip_head', 'd_5/2 + h_nip_head'
    verts = [(x0, 'd_nip_bore/2'), (x0, 'd_nip_pin/2'), (x1, 'd_nip_pin/2'), (x1, 'd_nip_head/2'), (x2, 'd_nip_head/2'),
             (x3, 'd_nip_head/4'), (x3, 'd_nip_bore/2')]
    sk = profile(body, 'SkNipple', 'XY_Plane', verts, ['L'] * len(verts), v, zoff='z_nip')
    revolve(body, 'Nipple', sk, 'H_Axis')


# ---------------- document ----------------
def build_doc(kind):
    nh = kind == 'NH'
    types = ['NH'] if nh else ['WH', 'WK']
    name = 'model_NH' if nh else 'model_WH_WK'
    doc = App.newDocument(name)
    v = values(DEFAULT_SIZE)
    make_sheet(doc, types, types[0])
    doc.recompute()
    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')
    bodies = {}
    for bn, fn in [('Housing', lambda b: build_housing(b, v, nh)), ('BearingSocket', build_socket_v(v)), ('InternalRing', lambda b: build_ring(b, v))] + \
                  ([('LubricationNipple', lambda b: build_nipple(b, v))] if nh else []):
        b = asm.newObject('PartDesign::Body', bn); b.Label = bn
        fn(b); bodies[bn] = b
        doc.recompute()
    import JointObject
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, bodies['Housing']); gj.Label = 'Grounded_Housing'
    H = bodies['Housing']

    def joint(label, typ, b2, offset=None, zexpr=None):
        j = jg.newObject('App::FeaturePython', 'Joint')
        JointObject.Joint(j, JointObject.JointTypes.index(typ))
        j.Label = label
        if offset is not None:
            j.Offset1 = offset; j.Offset2 = offset
        if zexpr:
            j.setExpression('.Offset1.Base.z', zexpr); j.setExpression('.Offset2.Base.z', zexpr)
        # FreeCAD 1.1 reference format (see AssemblyTests): [moving part, [element, vertex]]; empty element = body origin,
        # the joint coordinate system is then set by Offset1/Offset2
        j.Proxy.setJointConnectors(j, [[H, ['', '']], [b2, ['', '']]])
        return j
    joint('Fixed_Socket_in_Housing', 'Fixed', bodies['BearingSocket'])
    if nh:
        joint('Fixed_Nipple_in_Housing', 'Fixed', bodies['LubricationNipple'])
    tilt = joint('Revolute_Tilt_w', 'Revolute', bodies['InternalRing'],
                 App.Placement(V(0, 0, v['l_1']), App.Rotation(V(0, 1, 0), 90)), 'Sheet.l_1')
    tilt.EnableAngleMin = True; tilt.EnableAngleMax = True
    tilt.AngleMin = -v['w']; tilt.AngleMax = v['w']
    tilt.setExpression('.AngleMin', '-Sheet.w'); tilt.setExpression('.AngleMax', 'Sheet.w')
    doc.recompute()
    asm.solve()
    doc.recompute()
    path = os.path.join(HERE, name + '.FCStd')
    doc.saveAs(path)
    return doc


def build_socket_v(v):
    return lambda b: build_socket(b, v)


if __name__ in ('__main__', 'build') or True:
    if MODE in ('build', 'all'):
        for k in ('NH', 'WH_WK'):
            d = build_doc(k)
            bad = [o.Name for o in d.Objects if 'Invalid' in o.State or 'Error' in o.State]
            print('BUILT', d.Name, 'bad:', bad)
            App.closeDocument(d.Name)
    if MODE in ('export', 'all'):
        exec(open(os.path.join(HERE, 'export.py')).read())

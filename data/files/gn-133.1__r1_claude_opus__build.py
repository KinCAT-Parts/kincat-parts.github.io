# build.py - regenerates the GN 133.1 library entry from scratch.
# Run:  freecadcmd build.py            (from this folder; writes model_B.FCStd, model_G.FCStd,
#        variants/, components/, dimension_map.json)
import os, sys, re, json, math
import FreeCAD as App
import Part, Sketcher, Mesh, Import

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'task.md')):
    HERE = os.getcwd()
sys.path.append(App.getHomePath() + "Mod/Assembly")
import JointObject

V = App.Vector
# ------------------------------------------------------------------ catalog table (P, mm)
SIZES = [  # row 1, row 2
    dict(code_B='B30 - B18', code_G='G30 - B18', code_GN1332='G30 - G18', d_3='M4', d_4='M3',
         k_1=40, k_2=36, l_1=81.5, l_2=40, l_3=26, m_=27, z_1='M8-25', z_2='M6-20',
         l4_z1a=63, l4_z1b=78, l4_z2a=45, l4_z2b=63, d_1=30, d_2=18),
    dict(code_B='B50 - B30', code_G='G50 - B30', code_GN1332='G50 - G30', d_3='M6', d_4='M4',
         k_1=65, k_2=59, l_1=122, l_2=65, l_3=40, m_=45, z_1='M10-50', z_2='M8-25',
         l4_z1a=78, l4_z1b=92, l4_z2a=63, l4_z2b=78, d_1=50, d_2=30),
]
# ISO 4762 / DIN 912 socket cap screws: dk, k, s(socket), pitch ; DIN 985 nuts: s, m
DIN912 = {4: (7, 4, 3, 0.7), 6: (10, 6, 5, 1.0), 8: (13, 8, 6, 1.25), 10: (16, 10, 8, 1.5)}
DIN985 = {6: (10, 6), 8: (13, 8), 10: (17, 10)}


def scr(s):
    d, L = s.replace('M', '').split('-')
    return int(d), float(L)


def assumptions(t):
    """Values the documents do not give (estimated from drawing.png, 5 px/mm in the left views)."""
    a = round(0.393 * t['l_1'], 1)                    # d1 axis -> z1 lug end (drawing 160 px of 408)
    b = t['l_1'] - t['m_'] - a
    z1d, z1L = scr(t['z_1']); z2d, z2L = scr(t['z_2']); d3 = int(t['d_3'][1:])
    A = dict(
        a_lug1=a,
        w_lug1=round(0.30 * t['k_1'], 1),             # half width of z1 lug at its root (drawing 12 mm of k1 40)
        w_lug1e=round(0.195 * t['k_1'], 1),           # half width at its end (7.8 of 40)
        w_lug2=round(0.26 * t['k_2'], 1),             # half height of z2 lug at its root (9.4 of 36)
        w_lug2e=round(0.18 * t['k_2'], 1),            # half height at its end (6.5 of 36)
        s_slit=round(0.06 * t['l_2'], 1),             # slit width (drawn ~3.3 mm, reduced to a realistic 2.4)
        z1_x=round(-(t['l_2'] / 2 + 0.12 * (a - t['l_2'] / 2)), 1),   # z1 screw axis X (drawing -21.4)
        z2_x=round(t['m_'] + 0.636 * b, 1),           # z2 screw axis X (drawing 41.3)
        p_3=round(0.633 * t['k_1'], 1),               # d3 hole pitch along d1 axis (drawing 25.3)
        d3_hole=d3 + 0.5,                             # clearance hole for d3 screws
        d3_sf=2.5 * d3,                               # spot face (grey annulus) diameter
        d3_L={4: 10, 6: 12}[d3],                      # d3 screw length (not given)
        t_sleeve={30: 1.5, 50: 2.0}[t['d_1']],        # PTFE sleeve wall (G only, not given)
        z1_d=z1d, z1_L=z1L, z1_dk=DIN912[z1d][0], z1_k=DIN912[z1d][1], z1_s=DIN912[z1d][2], z1_P=DIN912[z1d][3],
        z2_d=z2d, z2_L=z2L, z2_dk=DIN912[z2d][0], z2_k=DIN912[z2d][1], z2_s=DIN912[z2d][2], z2_P=DIN912[z2d][3],
        n1_s=DIN985[z1d][0], n1_m=DIN985[z1d][1], n2_s=DIN985[z2d][0], n2_m=DIN985[z2d][1],
        d3_d=d3, d3_dk=DIN912[d3][0], d3_k=DIN912[d3][1], d3_s=DIN912[d3][2], d3_P=DIN912[d3][3],
    )
    return A


# derived cells (expressions on current values) -> (alias, expression)
DERIVED = [
    ('b_lug2', 'l_1 - m_ - a_lug1'),                     # implied: z2 lug end = l1 - m - a
    ('bore1', 'd_1 + 2 * t_sl'),                         # body bore for d1 (sleeve OD for G)
    ('z1_hole', 'z1_d + 1'), ('z2_hole', 'z2_d + 1'),
    ('z1_cb', 'z1_dk + 1'), ('z2_cb', 'z2_dk + 1'),
    ('n1_pk', 'n1_s + 0.4'), ('n2_pk', 'n2_s + 0.4'),
    ('z1_end', 'k_2 / 2 - z1_k - z1_L'),                 # screw tip Z (head on +Z, same face as d3 screws)
    ('n1_bot', '-k_2 / 2 + 0'),                          # nut seated flush with the -Z face (keeps it clear of the d1 bore/sleeve)
    ('n1_top', 'n1_bot + n1_m'),
    ('z2_end', '-l_3 / 2 + z2_k + z2_L'),                # screw tip Y (head on -Y)
    ('n2_out', 'z2_end < l_3 / 2 ? z2_end : l_3 / 2'),
    ('n2_in', 'n2_out - n2_m'),
    ('d3_sfd', 'l_2 / 2 - sqrt((l_2 / 2) ^ 2 - (d3_sf / 2) ^ 2) + 0.3'),  # spot-face depth (full flat circle)
    ('d3_zh', 'l_2 / 2 - d3_sfd'),                       # head seat Z of d3 screws
    ('lug1_xt', '-l_2 / 2'), ('lug2_xt', 'm_ + l_3 / 2'),
]
NUM_TABLE = ['d_1', 'd_2', 'k_1', 'k_2', 'l_1', 'l_2', 'l_3', 'm_']
STR_TABLE = ['d_3', 'z_1', 'z_2']
DATA_TABLE = ['code_B', 'code_G', 'code_GN1332', 'd_4', 'l4_z1a', 'l4_z1b', 'l4_z2a', 'l4_z2b']
SYMBOL_MAP = {'d1': 'd_1', 'd2': 'd_2', 'd3': 'd_3', 'k1': 'k_1', 'k2': 'k_2', 'l1': 'l_1', 'l2': 'l_2',
              'l3': 'l_3', 'm': 'm_', 'z1': 'z_1', 'z2': 'z_2'}


def current_values(row, opt):
    t = dict(SIZES[row]); A = assumptions(t); v = {}
    v.update({k: t[k] for k in NUM_TABLE}); v.update(A); v['t_sl'] = A['t_sleeve'] if opt == 'G' else 0.0
    env = dict(v); env['sqrt'] = math.sqrt
    for al, ex in DERIVED:
        e = ex.replace('^', '**')
        e = re.sub(r'(\S+) < (\S+ / 2) \? (\S+) : (\S+ / 2)', r'(\1 if \1 < \2 else \4)', e)
        e = re.sub(r'(\S+) > (-\S+ / 2) \? (\S+) : (-\S+ / 2)', r'(\1 if \1 > \2 else \4)', e)
        env[al] = v[al] = eval(e, {}, env)
    return v


# ------------------------------------------------------------------ document helpers
class Ctx:
    def __init__(self, doc, sheet, vals):
        self.doc, self.sheet, self.vals = doc, sheet, vals
        self.names = sorted(vals.keys(), key=len, reverse=True)

    def fx(self, e):   # FreeCAD expression
        return re.sub(r'\b([A-Za-z_][A-Za-z0-9_]*)\b',
                      lambda mo: 'Spreadsheet.' + mo.group(1) if mo.group(1) in self.vals else mo.group(1), str(e))

    def ev(self, e):   # numeric value for initial geometry
        env = dict(self.vals); env['sqrt'] = math.sqrt
        return float(eval(str(e).replace('^', '**'), {}, env))


PLANES = {'XY': App.Rotation(), 'XZ': App.Rotation(V(1, 0, 0), 90)}   # XZ: sketch x->X, y->Z, normal -Y
PLANE_OFFS = {'XY': 'z', 'XZ': 'y'}


def sketch(ctx, body, name, plane, offset='0'):
    sk = body.newObject('Sketcher::SketchObject', name)
    sk.MapMode = 'Deactivated'
    off = ctx.ev(offset)
    base = V(0, 0, off) if plane == 'XY' else V(0, off, 0)
    sk.Placement = App.Placement(base, PLANES[plane])
    if str(offset) != '0':
        sk.setExpression('.Placement.Base.' + PLANE_OFFS[plane], ctx.fx(offset))
    return sk


def _dist(ctx, sk, kind, g, pos, e):
    i = sk.addConstraint(Sketcher.Constraint(kind, -1, 1, g, pos, ctx.ev(e)))
    sk.setExpression('Constraints[%d]' % i, ctx.fx(e))


def circle(ctx, sk, cx, cy, dia):
    g = sk.addGeometry(Part.Circle(V(ctx.ev(cx), ctx.ev(cy), 0), V(0, 0, 1), ctx.ev(dia) / 2))
    _dist(ctx, sk, 'DistanceX', g, 3, cx); _dist(ctx, sk, 'DistanceY', g, 3, cy)
    i = sk.addConstraint(Sketcher.Constraint('Diameter', g, ctx.ev(dia)))
    sk.setExpression('Constraints[%d]' % i, ctx.fx(dia))


def poly(ctx, sk, pts):
    n = len(pts); P = [V(ctx.ev(x), ctx.ev(y), 0) for x, y in pts]; gs = []
    for i in range(n):
        gs.append(sk.addGeometry(Part.LineSegment(P[i], P[(i + 1) % n])))
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint('Coincident', gs[i], 2, gs[(i + 1) % n], 1))
    for i in range(n):
        _dist(ctx, sk, 'DistanceX', gs[i], 1, pts[i][0]); _dist(ctx, sk, 'DistanceY', gs[i], 1, pts[i][1])


def rect(ctx, sk, x0, x1, y0, y1):
    poly(ctx, sk, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def hexagon(ctx, sk, cx, cy, s):   # across flats s, flats parallel to sketch x
    pts = []
    for i in range(6):
        ang = math.radians(60 * i)
        pts.append(('%s + %s * %.6f' % (cx, s, math.cos(ang) / math.sqrt(3)),
                    '%s + %s * %.6f' % (cy, s, math.sin(ang) / math.sqrt(3))))
    poly(ctx, sk, pts)


def pad(ctx, body, name, sk, length):
    f = body.newObject('PartDesign::Pad', name); f.Profile = sk; f.Midplane = True
    f.Length = ctx.ev(length); f.setExpression('Length', ctx.fx(length)); sk.Visibility = False
    return f


def pocket(ctx, body, name, sk, length=None):
    f = body.newObject('PartDesign::Pocket', name); f.Profile = sk; f.Midplane = True
    if length is None:
        f.Type = 'ThroughAll'
    else:
        f.Type = 'Length'; f.Length = ctx.ev(length); f.setExpression('Length', ctx.fx(length))
    sk.Visibility = False
    return f


# ------------------------------------------------------------------ spreadsheet
def build_sheet(doc, opt):
    sh = doc.addObject('Spreadsheet::Sheet', 'Spreadsheet'); sh.Label = 'Table'
    r = 1
    sh.set('A1', 'GN 133.1 Two-Way Linear Actuator Connector - option %s (%s sleeve bearing in d1)' % (
        opt, 'with PTFE' if opt == 'G' else 'without'))
    sh.set('A3', 'SELECTOR Size (1 = row d1-d2 30-18, 2 = row d1-d2 50-30)'); sh.set('D3', '1'); sh.setAlias('D3', 'Size')
    sh.set('A4', 'Option d1 bearing (document-level option, data only)'); sh.set('D4', "'" + opt)
    sh.setAlias('D4', 'Bearing')
    sh.set('A5', 'Identification no. (data)'); sh.set('D5', "'2 - with 2 stainless socket cap screws DIN 912")
    sh.setAlias('D5', 'IdentNo')
    sh.set('A6', 'Finish (data)'); sh.set('D6', "'SW - black RAL 9005 textured"); sh.setAlias('D6', 'Finish')
    sh.set('A8', 'CATALOG TABLE (mm)'); sh.set('B8', 'row 1'); sh.set('C8', 'row 2'); sh.set('D8', 'current'); sh.set('E8', 'catalog symbol')
    r = 9
    rows_sym = {}
    for key in NUM_TABLE + STR_TABLE:
        sh.set('A%d' % r, key)
        for c, t in zip('BC', SIZES):
            val = t[key]
            sh.set('%s%d' % (c, r), ("'" + val) if isinstance(val, str) else str(val))
        sh.set('D%d' % r, '=Size == 1 ? B%d : C%d' % (r, r)); sh.setAlias('D%d' % r, key)
        sym = [s for s, a in SYMBOL_MAP.items() if a == key][0]; sh.set('E%d' % r, "'" + sym)
        r += 1
    sh.set('A%d' % r, 'designation'); sh.set('B%d' % r, "'GN 133.1-%s-2-SW" % SIZES[0]['code_' + opt].replace(' ', ''))
    sh.set('C%d' % r, "'GN 133.1-%s-2-SW" % SIZES[1]['code_' + opt].replace(' ', ''))
    sh.set('D%d' % r, '=Size == 1 ? B%d : C%d' % (r, r)); sh.setAlias('D%d' % r, 'Designation'); r += 2
    sh.set('A%d' % r, 'TABLE COLUMNS KEPT AS DATA (drive nothing)'); r += 1
    for key in DATA_TABLE:
        sh.set('A%d' % r, key)
        for c, t in zip('BC', SIZES):
            val = t[key]; sh.set('%s%d' % (c, r), ("'" + val) if isinstance(val, str) else str(val))
        r += 1
    r += 1
    sh.set('A%d' % r, 'ASSUMPTIONS (not given by the documents; see report.md)'); r += 1
    A0, A1 = assumptions(SIZES[0]), assumptions(SIZES[1])
    for key in A0:
        sh.set('A%d' % r, key); sh.set('B%d' % r, str(A0[key])); sh.set('C%d' % r, str(A1[key]))
        sh.set('D%d' % r, '=Size == 1 ? B%d : C%d' % (r, r)); sh.setAlias('D%d' % r, key); r += 1
    sh.set('A%d' % r, 't_sl (sleeve wall used in this document)')
    sh.set('D%d' % r, '=t_sleeve' if opt == 'G' else '0'); sh.setAlias('D%d' % r, 't_sl'); r += 2
    sh.set('A%d' % r, 'DERIVED / INTERFACE CELLS'); r += 1
    for al, ex in DERIVED:
        sh.set('A%d' % r, al); sh.set('D%d' % r, '=' + ex); sh.setAlias('D%d' % r, al); r += 1
    iface = [('IF_d1_axis', "'axis Y through origin (d1 guide bore, slides on tube)"),
             ('IF_d2_axis', "'axis Z through (m_, 0) (d2 clamp bore)"),
             ('IF_d3_holes', "'2 x d3 on +Z face, at X=0, Y=+-p_3/2, axis Z, into d1 bore"),
             ('IF_motion', "'no internal motion; product travels with actuator along d1 axis, range not documented")]
    for al, ex in iface:
        sh.set('A%d' % r, al); sh.set('D%d' % r, ex); r += 1
    return sh


# ------------------------------------------------------------------ components
def build_body(ctx, opt):
    b = ctx.doc.addObject('PartDesign::Body', 'Body'); b.Label = 'Body_connector_clamp'
    s = sketch(ctx, b, 'SkRingD1', 'XZ'); circle(ctx, s, '0', '0', 'l_2'); pad(ctx, b, 'RingD1_l2_k1', s, 'k_1')
    s = sketch(ctx, b, 'SkClampD1', 'XY')
    poly(ctx, s, [('0', '-w_lug1'), ('lug1_xt', '-w_lug1'), ('-a_lug1', '-w_lug1e'), ('-a_lug1', 'w_lug1e'),
                  ('lug1_xt', 'w_lug1'), ('0', 'w_lug1')])
    pad(ctx, b, 'ClampLugZ1_k2', s, 'k_2')
    s = sketch(ctx, b, 'SkWeb', 'XY'); rect(ctx, s, '0', 'm_', '-l_3 / 2', 'l_3 / 2'); pad(ctx, b, 'Web_l3_k2', s, 'k_2')
    s = sketch(ctx, b, 'SkRingD2', 'XY'); circle(ctx, s, 'm_', '0', 'l_3'); pad(ctx, b, 'RingD2_l3_k2', s, 'k_2')
    s = sketch(ctx, b, 'SkLugZ2', 'XZ')
    poly(ctx, s, [('m_', '-w_lug2'), ('lug2_xt', '-w_lug2'), ('m_ + b_lug2', '-w_lug2e'), ('m_ + b_lug2', 'w_lug2e'),
                  ('lug2_xt', 'w_lug2'), ('m_', 'w_lug2')])
    pad(ctx, b, 'ClampLugZ2', s, 'l_3')
    s = sketch(ctx, b, 'SkBoreD1', 'XZ'); circle(ctx, s, '0', '0', 'bore1'); pocket(ctx, b, 'BoreD1', s)
    s = sketch(ctx, b, 'SkSlitD1', 'XZ'); rect(ctx, s, '-a_lug1 - 1', '0', '-s_slit / 2', 's_slit / 2'); pocket(ctx, b, 'SlitD1', s)
    s = sketch(ctx, b, 'SkBoreD2', 'XY'); circle(ctx, s, 'm_', '0', 'd_2'); pocket(ctx, b, 'BoreD2', s)
    s = sketch(ctx, b, 'SkSlitD2', 'XY'); rect(ctx, s, 'm_', 'm_ + b_lug2 + 1', '-s_slit / 2', 's_slit / 2'); pocket(ctx, b, 'SlitD2', s)
    # z1: screw axis Z. Socket head in a hexagonal recess on +Z (drawing upper view: hexagon with hex socket
    # inside; photo: z1 head on the face with the d3 screws); DIN 985 nut in a hex pocket on -Z.
    s = sketch(ctx, b, 'SkZ1Hole', 'XY'); circle(ctx, s, 'z1_x', '0', 'z1_hole'); pocket(ctx, b, 'Z1ClearanceHole', s)
    s = sketch(ctx, b, 'SkZ1Cb', 'XY', 'k_2 / 2'); hexagon(ctx, s, 'z1_x', '0', 'n1_pk'); pocket(ctx, b, 'Z1HeadHexRecess', s, '2 * z1_k')
    s = sketch(ctx, b, 'SkZ1Nut', 'XY', '-k_2 / 2'); hexagon(ctx, s, 'z1_x', '0', 'n1_pk'); pocket(ctx, b, 'Z1NutPocket', s, '2 * (n1_top + k_2 / 2)')
    # z2: screw axis Y. Socket head in a hexagonal recess on -Y (drawing lower view, photo), nut pocket on +Y.
    s = sketch(ctx, b, 'SkZ2Hole', 'XZ'); circle(ctx, s, 'z2_x', '0', 'z2_hole'); pocket(ctx, b, 'Z2ClearanceHole', s)
    s = sketch(ctx, b, 'SkZ2Cb', 'XZ', '-l_3 / 2'); hexagon(ctx, s, 'z2_x', '0', 'n2_pk'); pocket(ctx, b, 'Z2HeadHexRecess', s, '2 * z2_k')
    s = sketch(ctx, b, 'SkZ2Nut', 'XZ', 'l_3 / 2'); hexagon(ctx, s, 'z2_x', '0', 'n2_pk'); pocket(ctx, b, 'Z2NutPocket', s, '2 * (l_3 / 2 - n2_in)')
    # d3 mounting holes with spot face (grey annulus)
    s = sketch(ctx, b, 'SkD3Holes', 'XY', 'l_2 / 2'); circle(ctx, s, '0', '-p_3 / 2', 'd3_hole'); circle(ctx, s, '0', 'p_3 / 2', 'd3_hole')
    pocket(ctx, b, 'D3Holes', s, 'l_2')
    s = sketch(ctx, b, 'SkD3Spot', 'XY', 'l_2 / 2'); circle(ctx, s, '0', '-p_3 / 2', 'd3_sf'); circle(ctx, s, '0', 'p_3 / 2', 'd3_sf')
    pocket(ctx, b, 'D3SpotFaces', s, '2 * d3_sfd')
    return b


def build_sleeve(ctx):
    b = ctx.doc.addObject('PartDesign::Body', 'Sleeve'); b.Label = 'Sleeve_bearing_PTFE'
    s = sketch(ctx, b, 'SkSleeve', 'XZ'); circle(ctx, s, '0', '0', 'bore1'); circle(ctx, s, '0', '0', 'd_1')
    pad(ctx, b, 'SleeveTube_k1', s, 'k_1')
    s = sketch(ctx, b, 'SkSleeveSlit', 'XZ'); rect(ctx, s, '-bore1 / 2 - 1', '-d_1 / 2 + 1', '-s_slit / 2', 's_slit / 2')
    pocket(ctx, b, 'SleeveSlit', s)
    s = sketch(ctx, b, 'SkSleeveD3', 'XY', 'd_1 / 2'); circle(ctx, s, '0', '-p_3 / 2', 'd3_hole'); circle(ctx, s, '0', 'p_3 / 2', 'd3_hole')
    pocket(ctx, b, 'SleeveD3Holes', s, '4 * t_sl + 2')
    return b


def build_screw_z(ctx, name, label, p, cx, cy, plane, zface, sgn):
    """Socket cap screw.  zface: expression of the head's outer face along the axis; sgn: +1 if the shank
    runs toward +axis from the head.  plane 'XY' -> axis Z, 'XZ' -> axis Y (sketch normal -Y)."""
    b = ctx.doc.addObject('PartDesign::Body', name); b.Label = label
    # for XZ sketches the axis coordinate is Y, same sign convention via Base.y
    s = sketch(ctx, b, 'SkHead', plane, '%s + %d * %s_k / 2' % (zface, sgn, p)); circle(ctx, s, cx, cy, p + '_dk')
    pad(ctx, b, 'Head', s, p + '_k')
    s = sketch(ctx, b, 'SkShank', plane, '%s + %d * (%s_k + %s_L / 2)' % (zface, sgn, p, p)); circle(ctx, s, cx, cy, p + '_d')
    pad(ctx, b, 'Shank_nominal', s, p + '_L')
    s = sketch(ctx, b, 'SkSocket', plane, zface); hexagon(ctx, s, cx, cy, p + '_s'); pocket(ctx, b, 'HexSocket', s, '1.2 * %s_k' % p)
    return b


def build_nut(ctx, name, label, p, pn, cx, cy, plane, zlo, zhi):
    b = ctx.doc.addObject('PartDesign::Body', name); b.Label = label
    s = sketch(ctx, b, 'SkNut', plane, '(%s + %s) / 2' % (zlo, zhi)); hexagon(ctx, s, cx, cy, pn + '_s')
    pad(ctx, b, 'NutHex', s, pn + '_m')
    s = sketch(ctx, b, 'SkNutBore', plane, '(%s + %s) / 2' % (zlo, zhi)); circle(ctx, s, cx, cy, p + '_d')
    pocket(ctx, b, 'NutThreadBore', s)
    return b


def build_doc(opt):
    name = 'model_' + opt
    doc = App.newDocument(name)
    sh = build_sheet(doc, opt); doc.recompute()
    ctx = Ctx(doc, sh, current_values(0, opt))
    parts = [build_body(ctx, opt)]
    if opt == 'G':
        parts.append(build_sleeve(ctx))
    # z1: axis Z. head outer face flush at Z=+k2/2, shank toward -Z
    parts.append(build_screw_z(ctx, 'ScrewZ1', 'Screw_z1_DIN912', 'z1', 'z1_x', '0', 'XY', 'k_2 / 2', -1))
    parts.append(build_nut(ctx, 'NutZ1', 'Nut_z1_DIN985', 'z1', 'n1', 'z1_x', '0', 'XY', 'n1_bot', 'n1_top'))
    # z2: axis Y. head outer face flush at Y=-l3/2, shank toward +Y
    parts.append(build_screw_z(ctx, 'ScrewZ2', 'Screw_z2_DIN912', 'z2', 'z2_x', '0', 'XZ', '-l_3 / 2', +1))
    parts.append(build_nut(ctx, 'NutZ2', 'Nut_z2_DIN985', 'z2', 'n2', 'z2_x', '0', 'XZ', 'n2_in', 'n2_out'))
    for i, yy in ((1, '-p_3 / 2'), (2, 'p_3 / 2')):
        b = ctx.doc.addObject('PartDesign::Body', 'ScrewD3_%d' % i); b.Label = 'Screw_d3_drive_key_%d' % i
        s = sketch(ctx, b, 'SkHead', 'XY', 'd3_zh + d3_k / 2'); circle(ctx, s, '0', yy, 'd3_dk'); pad(ctx, b, 'Head', s, 'd3_k')
        s = sketch(ctx, b, 'SkShank', 'XY', 'd3_zh - d3_L / 2'); circle(ctx, s, '0', yy, 'd3_d'); pad(ctx, b, 'Shank_nominal', s, 'd3_L')
        s = sketch(ctx, b, 'SkSocket', 'XY', 'd3_zh + d3_k'); hexagon(ctx, s, '0', yy, 'd3_s'); pocket(ctx, b, 'HexSocket', s, '1.2 * d3_k')
        parts.append(b)
    doc.recompute()
    # ---- assembly
    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    for p in parts:
        asm.addObject(p)
    jg = asm.newObject('Assembly::JointGroup', 'Joints')
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint'); JointObject.GroundedJoint(gj, parts[0])
    gj.Label = 'Grounded_Body'
    for p in parts[1:]:
        j = jg.newObject('App::FeaturePython', 'Fixed_' + p.Name); JointObject.Joint(j, 0)
        j.Label = 'Fixed_Body_' + p.Name
        # whole-body references (body origin to body origin; every body is modelled in assembly
        # coordinates with identity placement).  Referencing the Assembly itself creates a cycle.
        j.Proxy.setJointConnectors(j, [[parts[0], ['', '']], [p, ['', '']]])
    doc.recompute()
    return doc, sh, parts, asm


def set_size(doc, sh, size):
    sh.set('Size', str(size)); doc.recompute(); doc.recompute()


def errors(doc):
    bad = []
    for o in doc.Objects:
        st = o.State
        if 'Invalid' in st or 'Error' in st or 'Touched' in st:
            bad.append((o.Name, st))
        if hasattr(o, 'Shape') and o.isDerivedFrom('PartDesign::Body') and (o.Shape.isNull() or not o.Shape.isValid()):
            bad.append((o.Name, 'invalid shape'))
    return bad


# ------------------------------------------------------------------ dimension map
def dim_entries(v, t, opt):
    d1, d2, k1, k2, l1, l2, l3, m = (v[k] for k in ['d_1', 'd_2', 'k_1', 'k_2', 'l_1', 'l_2', 'l_3', 'm_'])
    a, b = v['a_lug1'], v['b_lug2']
    zl = v['w_lug2e'] / 2
    E = []

    def add(sym, view, kind, p1, p2, val, **kw):
        e = dict(symbol=sym, view=view, kind=kind, state='main', p1=p1, p2=p2, table_value=val); e.update(kw); E.append(e)
    add('d1', 'lower_d1_axis', 'diameter', [0, -k1 / 2, d1 / 2], [0, -k1 / 2, -d1 / 2], d1,
        note='running bore' + (' = inner diameter of the PTFE sleeve' if opt == 'G' else ''))
    add('d2', 'upper_d2_axis', 'diameter', [m, d2 / 2, k2 / 2], [m, -d2 / 2, k2 / 2], d2)
    zs = v['d3_zh'] - 1.0
    add('d3', 'upper_d2_axis', 'diameter', [v['d3_d'] / 2, -v['p_3'] / 2, zs], [-v['d3_d'] / 2, -v['p_3'] / 2, zs], v['d3_d'],
        note='thread %s: nominal diameter of the modelled d3 screw shank (plain cylinder)' % t['d_3'])
    add('k1', 'upper_d2_axis', 'length', [0, -k1 / 2, l2 / 2], [0, k1 / 2, l2 / 2], k1)
    yk = -(d2 / 2 + l3 / 2) / 2
    add('k2', 'lower_d1_axis', 'length', [m, yk, -k2 / 2], [m, yk, k2 / 2], k2)
    add('l1', 'lower_d1_axis', 'length', [-a, l3 / 4, zl], [m + b, l3 / 4, zl], l1)
    add('l2', 'lower_d1_axis', 'diameter', [0, -k1 / 2, l2 / 2], [0, -k1 / 2, -l2 / 2], l2)
    add('l3', 'upper_d2_axis', 'length', [m, -l3 / 2, k2 / 2], [m, l3 / 2, k2 / 2], l3)
    add('m', 'lower_d1_axis', 'length', [0, 0, 0], [m, 0, 0], m, note='d1 axis to d2 axis (centre lines)')
    zc = (v['z1_end'] + (k2 / 2 - v['z1_k'])) / 2
    add('z1', 'upper_d2_axis', 'diameter', [v['z1_x'] - v['z1_d'] / 2, 0, zc], [v['z1_x'] + v['z1_d'] / 2, 0, zc], v['z1_d'],
        note='screw location z1 = %s: nominal thread diameter of the clamp screw shank' % t['z_1'])
    yc = (v['z2_end'] + (-l3 / 2 + v['z2_k'])) / 2
    add('z2', 'lower_d1_axis', 'diameter', [v['z2_x'], yc, v['z2_d'] / 2], [v['z2_x'], yc, -v['z2_d'] / 2], v['z2_d'],
        note='screw location z2 = %s: nominal thread diameter of the clamp screw shank' % t['z_2'])
    return E


def main():
    out = HERE
    for d in ('variants', 'components'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    index, dmap, report = {}, {'sizes': {}, 'motions': [],
                               'note': 'GN 133.1 has no internal operating motion (family.json); no moving joint, no motion entries.'}, []
    for opt in ('B', 'G'):
        doc, sh, parts, asm = build_doc(opt)
        for size in (1, 2):
            set_size(doc, sh, size)
            t = SIZES[size - 1]; v = current_values(size - 1, opt)
            err = errors(doc)
            report.append('%s size %d: errors=%s' % (opt, size, err))
            desig = 'GN 133.1-%s-2-SW' % t['code_' + opt].replace(' ', '')
            fname = desig.replace(' ', '_').replace('.', '_')
            Import.export(parts, os.path.join(out, 'variants', fname + '.step'))
            index[fname + '.step'] = dict(designation=desig, document='model_%s.FCStd' % opt,
                                          selectors={'Size': size}, option={'d1 bearing': opt},
                                          note="'.' and ' ' in the designation replaced by '_' in the file name")
            dmap['sizes'][fname] = dim_entries(v, t, opt)
        set_size(doc, sh, 1)
        if opt == 'B':
            for p in parts:
                p.Shape.exportStl(os.path.join(out, 'components', p.Name + '.stl'))
        doc.saveAs(os.path.join(out, 'model_%s.FCStd' % opt))
        App.closeDocument(doc.Name)
    json.dump(index, open(os.path.join(out, 'variants', 'index.json'), 'w'), indent=1)
    json.dump(dmap, open(os.path.join(out, 'dimension_map.json'), 'w'), indent=1)
    print('\n'.join(report))


main()

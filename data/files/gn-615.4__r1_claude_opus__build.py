# build.py - regenerates the GN 615.4 library entry from scratch.
# Run:  freecadcmd build.py        (from this folder; paths are resolved relative to this file)
import os, sys, json, math
import FreeCAD as App
import Part, Sketcher
from FreeCAD import Vector, Placement, Rotation

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in dir() else os.getcwd()
if not os.path.exists(os.path.join(HERE, 'family.json')):
    HERE = os.getcwd()
OUT_DOC = os.path.join(HERE, 'model.FCStd')

# ---------------- catalog table (manufacturer.pdf p.1, metric table, mm) ----------------
SIZES = [4, 5, 6, 8, 10, 12, 16, 20, 24]
TABLE = {  # d1 : (d2, l, w, AF, std_init, std_end, high_init, high_end, w_tol)
    4: (1.8, 12, 1.5, 2, 4.5, 12.5, None, None, '+0.3/-0.4'),
    5: (2.4, 14, 2, 2.5, 5, 13, None, None, ''),
    6: (2.7, 15, 2, 3, 6, 17, 11, 25, ''),
    8: (3.8, 18, 2, 4, 16, 33, 23, 59, ''),
    10: (4.5, 23, 2.5, 5, 19, 42, 20, 54, ''),
    12: (6.2, 26, 3.5, 6, 22, 57, 38, 96, ''),
    16: (8.5, 33, 4.5, 8, 38, 78, 50, 100, '+-0.3'),
    20: (10, 43, 6.5, 10, 39, 81, 52, 133, ''),
    24: (13, 48, 8, 12, 72, 155, 91, 223, ''),
}
# ASSUMPTION: ISO coarse pitch (pitch is not printed in the catalog)
PITCH = {4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 16: 2.0, 20: 2.5, 24: 3.0}
TYPES = ['B', 'BS', 'BN', 'BSN']
TYPE_SIZES = {'B': SIZES, 'BN': SIZES, 'BS': SIZES[2:], 'BSN': SIZES[2:]}
DEFAULT_SIZE, DEFAULT_TYPE = 10, 'B'

# ---------------- assumptions (fractions read from drawing.png proportions) ----------------
ASSUME = [  # alias, expression, note
    ('a_rear_chamfer', '0.1 * d1', 'rear 45 deg chamfer leg (drawing: ~0.1 d1)'),
    ('a_front_face_dia', 'd2 + 0.5 * (d1 - d2)', 'diameter of flat front face at end of front cone (drawing: ~0.73 d1)'),
    ('a_front_cone_len', '0.25 * d1', 'axial length of front cone chamfer (drawing: ~0.25 d1)'),
    ('a_lip_thk', '0.19 * d1', 'thickness of housing front lip retaining the pin collar (drawing: ~0.19 d1)'),
    ('a_lip_hole_dia', 'd2 + 0.1', 'pin hole in lip: d2 + 0.1 mm running clearance (d2 tolerance is -0.1)'),
    ('a_bore_dia', 'd2 + 0.3 * (d1 - d2)', 'spring/pin bore diameter (drawing: ~0.63 d1)'),
    ('a_collar_dia', 'd2 + 0.15 * (d1 - d2)', 'pin collar diameter (drawing: ~0.54 d1)'),
    ('a_collar_len', '0.25 * d1', 'pin collar length (drawing: ~0.25 d1)'),
    ('a_dome_r', 'd2 / 2', 'pin tip dome radius: full hemisphere as drawn'),
    ('a_socket_depth', '0.9 * AF', 'depth of the hex flats of the socket (drawing: ~0.9 A/F)'),
    ('a_socket_cone_h', 'AF / sqrt(3) / tan(59deg)', 'drill-point cone below socket, 118 deg on hex circumcircle'),
    ('a_web', '0.25 * d1', 'solid web between socket cone tip and bore bottom (drawing: ~0.28 d1)'),
]
DERIVED = [
    ('AF_corner', 'AF / cos(30deg)', 'hex socket across corners (follows from A/F)'),
    ('x_bore0', 'a_socket_depth + a_socket_cone_h + a_web', 'axial position of bore bottom'),
    ('x_lip', 'l_ - a_lip_thk', 'axial position of lip inner face (slider joint origin)'),
    ('x_dome', 'l_ + w - a_dome_r', 'axial position of dome centre (pin extended)'),
    ('L_overall', 'l_ + w', 'overall length, pin extended (implied, not printed)'),
    ('thread_len', 'l_','thread length (cosmetic, plain cylinder at nominal d1)'),
    ('travel_min', '0', 'pin travel lower limit (extended)'),
    ('travel_max', 'w', 'pin travel upper limit = w (Compression)'),
]


def colname(i):
    return chr(ord('A') + i)


def build():
    doc = App.newDocument('GN615_4')
    sh = doc.addObject('Spreadsheet::Sheet', 'Spreadsheet')
    sh.Label = 'Spreadsheet'
    # --- table block ---
    hdr = ['d1 (thread, nominal mm)', 'designation', 'd2 (-0.1)', 'l', 'w (Compression)', 'w tolerance', 'A/F',
           'pitch (ASSUMED coarse)', 'Load std initial N', 'Load std end N', 'Load high initial N', 'Load high end N',
           'Types available']
    sh.set('A1', 'CATALOG TABLE GN 615.4 (mm, manufacturer.pdf p.1)')
    for j, h in enumerate(hdr):
        sh.set(f'{colname(j)}2', "'" + h)
    for i, s in enumerate(SIZES):
        r = 3 + i
        d2, l, w, af, si, se, hi, he, wt = TABLE[s]
        vals = [s, "'M %d" % s, d2, l, w, "'" + (wt or '-'), af, PITCH[s], si, se,
                ("'-" if hi is None else hi), ("'-" if he is None else he),
                "'B, BN" if s < 6 else "'B, BS, BN, BSN"]
        for j, v in enumerate(vals):
            sh.set(f'{colname(j)}{r}', str(v))
    # --- selectors ---
    sh.set('A14', 'SELECTORS')
    sh.set('A15', "'size_d1 (thread nominal: 4,5,6,8,10,12,16,20,24)")
    sh.set('B15', str(DEFAULT_SIZE)); sh.setAlias('B15', 'size_d1')
    sh.set('A16', "'type (B / BS / BN / BSN) - data only, no geometric effect")
    sh.set('B16', "'" + DEFAULT_TYPE); sh.setAlias('B16', 'type')

    def pick(col):
        # nested conditional over the table rows, driven by the size selector
        expr = f'{colname(col)}{3 + len(SIZES) - 1}'
        for i in range(len(SIZES) - 2, -1, -1):
            expr = f'(size_d1 == {SIZES[i]} ? {colname(col)}{3 + i} : {expr})'
        return '=' + expr

    # --- current dimensions ---
    sh.set('A18', 'CURRENT SELECTION - catalog dimensions')
    cur = [('d1', 0, 'thread nominal (major) diameter'), ('d2', 2, 'nose pin diameter'), ('l_', 3, 'housing length (catalog symbol l; alias l is rejected by FreeCAD: litre unit)'),
           ('w', 4, 'pin protrusion = compression stroke'), ('AF', 6, 'hex socket across flats (catalog symbol A/F)'),
           ('thread_pitch', 7, 'ASSUMED ISO coarse pitch')]
    r = 19
    for alias, col, note in cur:
        sh.set(f'A{r}', "'" + alias); sh.set(f'B{r}', pick(col)); sh.setAlias(f'B{r}', alias); sh.set(f'C{r}', "'" + note)
        r += 1
    sh.set(f'A{r}', "'thread_designation"); sh.set(f'B{r}', pick(1)); sh.setAlias(f'B{r}', 'thread_designation'); r += 1
    sh.set(f'A{r}', "'spring_load_initial_N (std types; high: see table)"); sh.set(f'B{r}', pick(8)); sh.setAlias(f'B{r}', 'load_std_initial'); r += 1
    sh.set(f'A{r}', "'spring_load_end_N (std types)"); sh.set(f'B{r}', pick(9)); sh.setAlias(f'B{r}', 'load_std_end'); r += 1
    r += 1
    sh.set(f'A{r}', 'ASSUMPTIONS (not given by the documents)'); r += 1
    for alias, expr, note in ASSUME:
        sh.set(f'A{r}', "'" + alias); sh.set(f'B{r}', '=' + expr); sh.setAlias(f'B{r}', alias); sh.set(f'C{r}', "'" + note); r += 1
    r += 1
    sh.set(f'A{r}', 'DERIVED / INTERFACE'); r += 1
    for alias, expr, note in DERIVED:
        sh.set(f'A{r}', "'" + alias); sh.set(f'B{r}', '=' + expr); sh.setAlias(f'B{r}', alias); sh.set(f'C{r}', "'" + note); r += 1
    r += 1
    sh.set(f'A{r}', 'NOTES'); r += 1
    for t in ['Symbol mapping: catalog "A/F" -> cell AF; catalog "l" -> cell l_ ("l" is rejected by FreeCAD as an alias: litre unit); d1, d2, w as printed.',
              'Interface: thread d1 x pitch over full length l; hex socket AF in rear face (x=0); axis = model X; pin tip at x = l + w (extended).',
              'Slider joint origin at x_lip on the axis; travel 0 (extended) .. w (pushed in).',
              'Compression spring (AISI 631) is a delivered component but is not modelled as geometry (task rule: springs left out; motion representable without it).',
              'Type B/BS steel (blackened housing, hardened pin); BN/BSN stainless AISI 303 (nitrided pin); S = high spring load. BS/BSN not available in M4, M5.']:
        sh.set(f'A{r}', "'" + t); r += 1
    doc.recompute()

    S = 'Spreadsheet.'

    # ---------------- helper: polygon sketch with every vertex driven by expressions ----------------
    def poly_sketch(body, name, pts):
        sk = body.newObject('Sketcher::SketchObject', name)
        sk.AttachmentSupport = [(body.Origin.OriginFeatures[3], '')]  # XY plane? replaced below
        xz = [f for f in body.Origin.OriginFeatures if f.Role == 'XZ_Plane'][0]
        sk.AttachmentSupport = [(xz, '')]
        sk.MapMode = 'FlatFace'
        n = len(pts)
        vals = []
        for (ex, ez) in pts:
            vals.append((float(App.ActiveDocument.Spreadsheet.evalExpression(ex)) if ex not in ('0',) else 0.0,
                         float(App.ActiveDocument.Spreadsheet.evalExpression(ez)) if ez not in ('0',) else 0.0))
        for i in range(n):
            a = vals[i]; b = vals[(i + 1) % n]
            sk.addGeometry(Part.LineSegment(Vector(a[0], a[1], 0), Vector(b[0], b[1], 0)))
        cons = []
        for i in range(n):
            cons.append(Sketcher.Constraint('Coincident', i, 2, (i + 1) % n, 1))
        for c in cons:
            sk.addConstraint(c)
        for i, (ex, ez) in enumerate(pts):
            if ex == '0':
                sk.addConstraint(Sketcher.Constraint('PointOnObject', i, 1, -2))
            else:
                k = sk.addConstraint(Sketcher.Constraint('DistanceX', -1, 1, i, 1, vals[i][0]))
                sk.setExpression(f'Constraints[{k}]', ex)
            if ez == '0':
                sk.addConstraint(Sketcher.Constraint('PointOnObject', i, 1, -1))
            else:
                k = sk.addConstraint(Sketcher.Constraint('DistanceY', -1, 1, i, 1, vals[i][1]))
                sk.setExpression(f'Constraints[{k}]', ez)
        return sk

    def E(s):  # prefix spreadsheet aliases in a small expression
        import re
        return re.sub(r'\b([A-Za-z_][A-Za-z_0-9]*)\b', lambda m: m.group(1) if m.group(1) in ('sqrt', 'tan', 'cos', 'deg') else S + m.group(1), s)

    # ---------------- Housing ----------------
    hb = doc.addObject('PartDesign::Body', 'Housing')
    hb.Label = 'Housing'
    # profile in XZ plane: sketch x = model X (axis), sketch y = model Z (radius)
    hpts = [
        ('0', '0'),
        ('0', E('d1 / 2 - a_rear_chamfer')),
        (E('a_rear_chamfer'), E('d1 / 2')),
        (E('l_ - a_front_cone_len'), E('d1 / 2')),
        (E('l_'), E('a_front_face_dia / 2')),
        (E('l_'), E('a_lip_hole_dia / 2')),
        (E('x_lip'), E('a_lip_hole_dia / 2')),
        (E('x_lip'), E('a_bore_dia / 2')),
        (E('x_bore0'), E('a_bore_dia / 2')),
        (E('x_bore0'), '0'),
    ]
    hsk = poly_sketch(hb, 'HousingProfile', hpts)
    rev = hb.newObject('PartDesign::Revolution', 'HousingRevolution')
    rev.Profile = hsk
    rev.ReferenceAxis = (hsk, ['H_Axis'])
    rev.Angle = 360
    doc.recompute()
    # hex socket: subtractive hexagonal prism from rear face, along +X, corners at +-Z (as drawn)
    yz = [f for f in hb.Origin.OriginFeatures if f.Role == 'YZ_Plane'][0]
    hexp = hb.newObject('PartDesign::SubtractivePrism', 'HexSocket')
    hexp.Polygon = 6
    hexp.AttachmentSupport = [(yz, '')]
    hexp.MapMode = 'FlatFace'
    hexp.setExpression('Circumradius', S + 'AF_corner / 2')
    hexp.setExpression('Height', S + 'a_socket_depth')
    hexp.AttachmentOffset = Placement(Vector(0, 0, 0), Rotation(Vector(0, 0, 1), 30))  # corners at +-Z, flats normal to Y
    doc.recompute()
    # drill-point cone at bottom of socket
    cone = hb.newObject('PartDesign::SubtractiveCone', 'SocketDrillPoint')
    cone.AttachmentSupport = [(yz, '')]
    cone.MapMode = 'FlatFace'
    cone.setExpression('Radius1', S + 'AF_corner / 2')
    cone.Radius2 = 0
    cone.setExpression('Height', S + 'a_socket_cone_h')
    cone.setExpression('.AttachmentOffset.Base.z', S + 'a_socket_depth')
    doc.recompute()
    # thread is represented as plain cylinder at nominal d1 (designation/pitch/length are spreadsheet cells)
    hb.Tip = cone

    # ---------------- Nose pin ----------------
    pb = doc.addObject('PartDesign::Body', 'NosePin')
    pb.Label = 'NosePin'
    ppts = [
        (E('x_lip - a_collar_len'), '0'),
        (E('x_lip - a_collar_len'), E('a_collar_dia / 2')),
        (E('x_lip'), E('a_collar_dia / 2')),
        (E('x_lip'), E('d2 / 2')),
        (E('x_dome'), E('d2 / 2')),
        (E('x_dome'), '0'),
    ]
    psk = poly_sketch(pb, 'PinProfile', ppts)
    prev = pb.newObject('PartDesign::Revolution', 'PinRevolution')
    prev.Profile = psk
    prev.ReferenceAxis = (psk, ['H_Axis'])
    prev.Angle = 360
    doc.recompute()
    pyz = [f for f in pb.Origin.OriginFeatures if f.Role == 'YZ_Plane'][0]
    dome = pb.newObject('PartDesign::AdditiveSphere', 'PinDome')
    dome.AttachmentSupport = [(pyz, '')]
    dome.MapMode = 'FlatFace'
    dome.setExpression('Radius', S + 'a_dome_r')
    dome.setExpression('.AttachmentOffset.Base.z', S + 'x_dome')
    doc.recompute()
    pb.Tip = dome

    # joint frames (datum coordinate systems on the axis at the lip inner face, Z along model +X)
    def lcs(body, name):
        c = body.newObject('PartDesign::CoordinateSystem', name)
        c.MapMode = 'Deactivated'
        c.setExpression('.Placement.Base.x', S + 'x_lip')
        c.Placement = Placement(Vector(1, 0, 0), Rotation(Vector(0, 1, 0), 90))
        c.setExpression('.Placement.Base.x', S + 'x_lip')
        return c
    lh = lcs(hb, 'LCS_HousingAxis')
    lp = lcs(pb, 'LCS_PinAxis')
    hb.Tip = cone
    pb.Tip = dome
    doc.recompute()

    # ---------------- Assembly ----------------
    import JointObject
    asm = doc.addObject('Assembly::AssemblyObject', 'Assembly')
    jg = asm.newObject('Assembly::JointGroup', 'Joints')
    asm.addObject(hb)
    asm.addObject(pb)
    doc.recompute()
    gj = jg.newObject('App::FeaturePython', 'GroundedJoint')
    JointObject.GroundedJoint(gj, hb)
    gj.Label = 'Grounded_Housing'
    j = jg.newObject('App::FeaturePython', 'PinSlider')
    JointObject.Joint(j, JointObject.JointTypes.index('Slider'))
    j.Label = 'PinSlider'
    if os.environ.get('JREF', 'body') == 'asm':
        refs = [[asm, [hb.Name + '.' + lh.Name + '.', hb.Name + '.' + lh.Name + '.']],
                [asm, [pb.Name + '.' + lp.Name + '.', pb.Name + '.' + lp.Name + '.']]]
    else:
        refs = [[hb, [lh.Name + '.', lh.Name + '.']],
                [pb, [lp.Name + '.', lp.Name + '.']]]
    j.Proxy.setJointConnectors(j, refs)
    j.EnableLengthMin = True
    j.EnableLengthMax = True
    # pin moves toward -X (into the housing): slider coordinate -w (pushed in) .. 0 (extended, as drawn)
    j.setExpression('LengthMin', '-' + S + 'w')
    j.LengthMax = 0
    doc.recompute()
    return doc, sh, hb, pb, asm, j


if __name__ == '__main__' or True:
    doc, sh, hb, pb, asm, j = build()
    doc.recompute()
    doc.saveAs(OUT_DOC)
    print('SAVED', OUT_DOC)
    for o in doc.Objects:
        if o.State and ('Invalid' in o.State or 'Error' in o.State):
            print('ERROR STATE', o.Name, o.State)
    print('pin placement', pb.Placement, 'housing', hb.Placement)
    print('joint props', [p for p in j.PropertiesList])
    print('housing bbox', hb.Shape.BoundBox, hb.Shape.isValid(), hb.Shape.Volume)
    print('pin bbox', pb.Shape.BoundBox, pb.Shape.isValid())

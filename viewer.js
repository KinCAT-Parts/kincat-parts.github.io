// Multi-viewer 3D engine: adapted directly from active-work/browser/web/viewer.js with V3.setExplode & V3.setPartVisible.
// One WebGL canvas, one scissored viewport per cell, orthographic cameras, B-Rep crease edges, joint glyphs & gizmo.
// Requires three.js r128 (global THREE).
const V3 = (function () {
  const PAL = [0x5c8fc0, 0xdb9c59, 0x8c999e, 0x75a37d, 0xb380b3, 0xbfb866, 0x73b3b8, 0xcc7373, 0x9a7f5e, 0x6f86c9];
  const REF_PAL = [0xc9763c, 0x8f9aa6, 0xd9b26b, 0x7d9a86, 0xb38a6d, 0xa3a37a, 0x9c8fb0, 0xc28f8f];
  const GLASS = /glass|window|lens|transparent/i;
  const AXC = [0xd9473b, 0x34a853, 0x3b6fd9], GZ = 66, GZPAD = 6, ROT = 0.008;
  let canvas, renderer, dirty = true, giz = null; const viewers = []; const meshCache = {};
  const S = {linked: true, edges: true, section: true, inertia: true, persp: false};
  function init() {
    canvas = document.createElement('canvas'); canvas.id = 'gl'; document.body.appendChild(canvas);
    try { renderer = new THREE.WebGLRenderer({canvas, antialias: true, alpha: true, preserveDrawingBuffer: true}); } catch (e) { return false; }
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); renderer.localClippingEnabled = true; renderer.autoClear = false; renderer.setClearColor(0x000000, 0);
    addEventListener('resize', () => { dirty = true; }); document.addEventListener('scroll', () => { dirty = true; }, true);
    giz = makeGizmo();
    let last = '';
    const sig = () => { let s = innerWidth + 'x' + innerHeight + '@' + (window.devicePixelRatio || 1) + '|' + (document.documentElement.dataset.theme || ''); const rt = document.querySelector('.right');
      if (rt) { const q = rt.getBoundingClientRect(); s += '|' + Math.round(q.top) + ',' + Math.round(q.left) + ',' + Math.round(q.width) + ',' + Math.round(q.height); }
      for (const v of viewers) { const r = v.el.getBoundingClientRect(); s += '|' + Math.round(r.left) + ',' + Math.round(r.top) + ',' + Math.round(r.width) + ',' + Math.round(r.height); }
      return s; };
    (function loop() { animate(performance.now()); const g = sig(); if (dirty || g !== last) { last = g; dirty = false; draw(); } requestAnimationFrame(loop); })();
    return true;
  }
  // ---- gizmo: one shared scene, drawn with each viewer's camera orientation
  function label(txt, col) {
    const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d');
    x.font = 'bold 44px sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillStyle = col; x.fillText(txt, 32, 34);
    const t = new THREE.CanvasTexture(c); const s = new THREE.Sprite(new THREE.SpriteMaterial({map: t, depthTest: false})); s.scale.set(0.62, 0.62, 1); return s;
  }
  function makeGizmo() {
    const sc = new THREE.Scene(), names = ['X', 'Y', 'Z'];
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((a, i) => {
      const e = new THREE.Vector3(...a), col = AXC[i], m = new THREE.MeshBasicMaterial({color: col});
      const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.85, 8), m); cyl.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), e); cyl.position.copy(e).multiplyScalar(0.425); sc.add(cyl);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.25, 12), m); cone.quaternion.copy(cyl.quaternion); cone.position.copy(e).multiplyScalar(0.95); sc.add(cone);
      const neg = new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8), new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: 0.55})); neg.position.copy(e).multiplyScalar(-0.75); sc.add(neg);
      const l = label(names[i], '#' + col.toString(16).padStart(6, '0')); l.position.copy(e).multiplyScalar(1.35); sc.add(l);
    });
    sc.add(new THREE.Mesh(new THREE.SphereGeometry(0.07, 10, 8), new THREE.MeshBasicMaterial({color: 0x888888})));
    return {scene: sc, cam: new THREE.OrthographicCamera(-1.7, 1.7, 1.7, -1.7, 0.1, 10)};
  }
  function gizRect(v) { const r = v.el.getBoundingClientRect(); return {left: r.left + GZPAD, top: r.bottom - GZPAD - GZ, size: GZ}; }
  function gizEnds(v) {
    const g = gizRect(v), cx = g.left + GZ / 2, cy = g.top + GZ / 2, k = GZ / 2 / 1.7;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(v.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(v.st.q), out = [];
    [[1, 0, 0], [0, 1, 0], [0, 0, 1]].forEach((a, i) => [1, -1].forEach(sg => {
      const e = new THREE.Vector3(...a).multiplyScalar(sg), r = sg > 0 ? 1.0 : 0.75;
      out.push({axis: e, x: cx + e.dot(right) * r * k, y: cy - e.dot(up) * r * k, front: e.dot(new THREE.Vector3(0, 0, 1).applyQuaternion(v.st.q))});
    }));
    return out;
  }
  const bg = () => getComputedStyle(document.documentElement).getPropertyValue('--view').trim() || '#e9e8e3';
  function draw() {
    const w = innerWidth, h = innerHeight, pr = Math.min(2, window.devicePixelRatio || 1);
    if (renderer.getPixelRatio() !== pr) renderer.setPixelRatio(pr);
    if (canvas.width !== Math.floor(w * renderer.getPixelRatio()) || canvas.height !== Math.floor(h * renderer.getPixelRatio())) renderer.setSize(w, h, false);
    renderer.setScissorTest(false); renderer.setClearColor(0x000000, 0); renderer.clear();
    renderer.setScissorTest(true);
    const col = new THREE.Color(bg());
    const clipTop = document.querySelector('.right') ? document.querySelector('.right').getBoundingClientRect() : {top: 0, bottom: h, left: 0, right: w};
    for (const v of viewers) {
      const r = v.el.getBoundingClientRect();
      const top = Math.max(r.top, clipTop.top), bottom = Math.min(r.bottom, clipTop.bottom);
      if (bottom <= top || r.right < 0 || r.left > w || !v.el.offsetParent) continue;
      const x = r.left, y = h - r.bottom, ww = r.width, hh = r.height;
      renderer.setViewport(x, y, ww, hh); renderer.setScissor(x, h - bottom, ww, bottom - top);
      renderer.setClearColor(col, 1); renderer.clear();
      if (!v.ready) continue;
      updateCamera(v, ww / hh);
      renderer.clippingPlanes = (S.section && v.clip) ? [v.clip] : [];
      { const k = 2 * v.st.halfH / hh * 0.5; v.labels.forEach(sp => sp.scale.set(sp.userData.px[0] * 2 * k, sp.userData.px[1] * 2 * k, 1)); }
      if (v.jscalers && v.jscalers.length) { const k = 2 * v.st.halfH / hh; v.jscalers.forEach(S => { S.scale.setScalar(k * S.userData.px * (S.userData.boost || 1));
        if (S.userData.billboard) { const pq = new THREE.Quaternion(); S.parent.getWorldQuaternion(pq); S.quaternion.copy(pq.invert().multiply(v.cam.quaternion)); } }); v.scene.updateMatrixWorld(); }
      renderer.render(v.scene, v.cam);
      if (S.edges && v.edges.length) {
        v.edges.forEach(e => { e.visible = e.userData.mesh.visible; e.matrix.copy(e.userData.mesh.matrix); e.matrixWorldNeedsUpdate = true; });
        v.cam.projectionMatrix.elements[14] -= S.persp ? 0.0004 * Math.abs(v.cam.projectionMatrix.elements[14]) : 0.0004; renderer.render(v.edgeScene, v.cam); v.cam.updateProjectionMatrix();
      }
      renderer.clippingPlanes = [];
      const g = gizRect(v);
      if (g.top >= top && g.top + GZ <= bottom) {
        renderer.setViewport(g.left, h - g.top - GZ, GZ, GZ); renderer.setScissor(g.left, h - g.top - GZ, GZ, GZ); renderer.clearDepth();
        const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(v.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(v.st.q);
        giz.cam.position.copy(dir).multiplyScalar(5); giz.cam.up.copy(up); giz.cam.lookAt(0, 0, 0); giz.cam.updateProjectionMatrix();
        renderer.render(giz.scene, giz.cam);
      }
    }
    renderer.clippingPlanes = [];
  }
  function updateCamera(v, aspect) {
    const s = v.st, dir = new THREE.Vector3(0, 0, 1).applyQuaternion(s.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(s.q), right = new THREE.Vector3(1, 0, 0).applyQuaternion(s.q);
    const R = v.radius || 1;
    if (!v.ocam) { v.ocam = v.cam; v.pcam = new THREE.PerspectiveCamera(30, 1, 1, 1000); }
    v.cam = S.persp ? v.pcam : v.ocam;
    if (S.persp) {   // same framing as the orthographic view: halfH is the half-height seen at the target
      const D = s.halfH / Math.tan(15 * Math.PI / 180);
      v.cam.aspect = aspect; v.cam.position.copy(s.target).addScaledVector(dir, D); v.cam.near = Math.max(D * 0.02, D - R * 3); v.cam.far = D + R * 4;
    } else {
      v.cam.left = -s.halfH * aspect; v.cam.right = s.halfH * aspect; v.cam.top = s.halfH; v.cam.bottom = -s.halfH;
      v.cam.position.copy(s.target).addScaledVector(dir, R * 10); v.cam.near = R * 1.5; v.cam.far = R * 18.5;
    }
    v.cam.up.copy(up); v.cam.lookAt(s.target); v.cam.updateProjectionMatrix();
    v.key.position.copy(dir).addScaledVector(up, 0.9).addScaledVector(right, -0.6); v.fill.position.copy(dir).addScaledVector(up, -0.6).addScaledVector(right, 0.8);
  }
  async function loadMesh(name) {
    if (!meshCache[name]) meshCache[name] = fetch(/^https?:/.test(name) ? name : 'data/mesh/' + name).then(r => { if (!r.ok) throw new Error('mesh ' + name + ' ' + r.status); return r.arrayBuffer(); });
    return meshCache[name];
  }
  function poseMatrix(p) { const m = new THREE.Matrix4(); m.set(p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], 0, 0, 0, 1); return m; }
  async function create(el, mj, opts = {}) {
    const v = {el, st: {q: new THREE.Quaternion(), target: new THREE.Vector3(), halfH: 10}, ready: false, edges: [], meshes: [], basePoses: [], partCenters: [], clip: null, opts, labels: []};
    viewers.push(v);
    v.scene = new THREE.Scene(); v.edgeScene = new THREE.Scene(); v.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
    v.scene.add(new THREE.AmbientLight(0xffffff, 0.42));
    v.key = new THREE.DirectionalLight(0xffffff, 0.72); v.fill = new THREE.DirectionalLight(0xffffff, 0.28); v.scene.add(v.key, v.fill);
    await setModel(v, mj, opts);
    v.st.target.copy(v.center); v.st.halfH = v.radius;
    attach(v); dirty = true; return v;
  }
  async function setModel(v, mj, opts = v.opts) {
    const buf = await loadMesh(mj.mesh);
    v.jglyphs = []; v.jlabels = [];
    v.meshes.forEach(m => { if (m) { v.scene.remove(m); m.geometry.dispose(); } }); v.edges.forEach(e => { v.edgeScene.remove(e); e.geometry.dispose(); });
    v.meshes = []; v.edges = []; v.basePoses = []; v.partCenters = [];
    const pos = new Float32Array(buf, 0, mj.nv * 3), idx = new Uint32Array(buf, mj.nv * 12, mj.ni);
    const pal = opts.ref ? REF_PAL : PAL; v.colors = [];
    mj.parts.forEach((p, i) => {
      if (!p.nv || !p.ni) { v.meshes.push(null); v.colors.push(null); v.basePoses.push(null); v.partCenters.push(null); return; }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos.slice(p.v0 * 3, (p.v0 + p.nv) * 3), 3));
      g.setIndex(new THREE.BufferAttribute(idx.slice(p.i0, p.i0 + p.ni), 1));
      g.computeBoundingBox();
      const flat = g.toNonIndexed(); flat.computeVertexNormals();
      const c = pal[i % pal.length]; v.colors.push(c);
      const pm = poseMatrix(p.pose);
      v.basePoses.push(pm.clone());
      v.partCenters.push(g.boundingBox.getCenter(new THREE.Vector3()).applyMatrix4(pm));
      const m = new THREE.Mesh(flat, new THREE.MeshStandardMaterial({color: c, roughness: 0.82, metalness: 0.0, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 + (i % 6) * 2}));
      if (GLASS.test(p.label || '') || GLASS.test(p.name || '')) {
        m.material.transparent = true; m.material.opacity = 0.25; m.material.depthWrite = false; m.renderOrder = 5; m.userData.glass = true; }
      m.matrixAutoUpdate = false; m.matrix.copy(pm); m.matrixWorldNeedsUpdate = true; m.userData.local = g;
      m.userData.hidden = !!p.hidden; m.visible = !p.hidden || !!v.showHidden;
      const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 28), new THREE.LineBasicMaterial({color: 0x141414}));
      e.matrixAutoUpdate = false; e.userData.mesh = m; v.edgeScene.add(e); v.edges.push(e); v.scene.add(m); v.meshes.push(m);
    });
    v.scene.updateMatrixWorld(true);
    const bb = bounds(v); v.radius = bb.getSize(new THREE.Vector3()).length() / 2 || 1; v.center = bb.getCenter(new THREE.Vector3());
    v.baseCenter = v.center.clone(); v.explodeFactor = 0;
    v.ready = true; v.mj = mj; dirty = true;
  }
  // ---- dimensions drawn like an engineering drawing
  function textSprite(txt, color, bgc) {
    const fs = 30, pad = 6, c = document.createElement('canvas'), x = c.getContext('2d');
    x.font = `${fs}px sans-serif`; const w = Math.ceil(x.measureText(txt).width) + 2 * pad, hgt = fs + 2 * pad;
    c.width = w; c.height = hgt; x.font = `${fs}px sans-serif`; x.fillStyle = bgc; x.fillRect(0, 0, w, hgt); x.fillStyle = color; x.textBaseline = 'middle'; x.fillText(txt, pad, hgt / 2 + 1);
    const t = new THREE.CanvasTexture(c); t.minFilter = THREE.LinearFilter;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({map: t, depthTest: false, depthWrite: false})); s.renderOrder = 20;
    s.userData.px = [w / 2, hgt / 2]; return s;
  }
  function setDims(v, items, viewDir) {
    if (v.dims) { v.scene.remove(v.dims); v.dims.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.map && o.material.map.dispose(); }); }
    v.dims = null; v.labels = []; if (!items || !items.length) { dirty = true; return; }
    const css = getComputedStyle(document.documentElement), fg = css.getPropertyValue('--fg').trim() || '#111', bad = css.getPropertyValue('--bad').trim() || '#c00', bgc = css.getPropertyValue('--view').trim() || '#eee';
    const G = new THREE.Group(); v.dims = G; const size = v.radius * 2;
    const pts = []; v.meshes.forEach(m => { if (!m || !m.visible) return; const a = m.userData.local.attributes.position.array, st = Math.max(1, Math.floor(a.length / 3 / 3000)) * 3;
      for (let i = 0; i < a.length; i += st) pts.push(new THREE.Vector3(a[i], a[i + 1], a[i + 2]).applyMatrix4(m.matrix)); });
    const al = size * 0.03, gap0 = size * 0.015, over = size * 0.025, slots = {};
    const camDir = viewDir ? new THREE.Vector3(...viewDir).normalize() : new THREE.Vector3(0, 0, 1).applyQuaternion(v.st.q);
    const sorted = items.slice().sort((a, b) => dist(a) - dist(b));
    function dist(it) { return Math.hypot(it.p2[0] - it.p1[0], it.p2[1] - it.p1[1], it.p2[2] - it.p1[2]); }
    for (const it of sorted) {
      const p1 = new THREE.Vector3(...it.p1), p2 = new THREE.Vector3(...it.p2), L = p1.distanceTo(p2); if (L < 1e-6) continue;
      const t = p2.clone().sub(p1).normalize(), mid = p1.clone().add(p2).multiplyScalar(0.5);
      const d = it._viewDir ? new THREE.Vector3(...it._viewDir).normalize() : camDir;
      let n = mid.clone().sub(v.center); n.addScaledVector(t, -n.dot(t)); n.addScaledVector(d, -n.dot(d));
      if (n.length() < size * 0.02) { n = new THREE.Vector3().crossVectors(d, t); if (n.length() < 1e-6) n = new THREE.Vector3().crossVectors(t, Math.abs(t.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0)); if (n.dot(mid.clone().sub(v.center)) < 0) n.negate(); }
      n.normalize();
      let reach = 0; for (const q of pts) { const s = q.clone().sub(p1); const along = s.dot(t); if (along < -al || along > L + al) continue; reach = Math.max(reach, s.dot(n)); }
      const key = [n.x, n.y, n.z].map(x => Math.round(x * 4)).join(',') + '|' + (it.view || '');
      const slot = slots[key] = (slots[key] ?? -1) + 1;
      const off = Math.max(0, reach) + size * 0.06 + slot * size * 0.07;
      const col = it._bad ? bad : fg, mat = new THREE.LineBasicMaterial({color: new THREE.Color(col), depthTest: false, transparent: true}), amat = new THREE.MeshBasicMaterial({color: new THREE.Color(col), depthTest: false, transparent: true});
      const seg = (a, b) => { const g = new THREE.BufferGeometry().setFromPoints([a, b]); const l = new THREE.Line(g, mat); l.renderOrder = 15; G.add(l); };
      const arrow = (tip, dirv) => { const c = new THREE.Mesh(new THREE.ConeGeometry(al * 0.28, al, 10), amat); c.renderOrder = 16;
        c.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dirv.clone().normalize()); c.position.copy(tip).addScaledVector(dirv.clone().normalize(), -al / 2); G.add(c); };
      const a = p1.clone().addScaledVector(n, off), b = p2.clone().addScaledVector(n, off);
      seg(p1.clone().addScaledVector(n, gap0), p1.clone().addScaledVector(n, off + over));
      seg(p2.clone().addScaledVector(n, gap0), p2.clone().addScaledVector(n, off + over));
      const label = (it.kind === 'diameter' ? '\u2300' : it.kind === 'radius' ? 'R' : '') + it.symbol;
      const spr = textSprite(label, col, bgc); spr.userData.item = it;
      const labelW = spr.userData.px[0] * 2 * (2 * v.st.halfH) / Math.max(1, v.el.getBoundingClientRect().height) * 0.5;
      if (L > 2.4 * al + labelW * 1.2) {
        seg(a, b); arrow(a, t.clone().negate()); arrow(b, t); spr.position.copy(a.clone().add(b).multiplyScalar(0.5));
      } else {
        seg(a.clone().addScaledVector(t, -2.2 * al), b.clone().addScaledVector(t, 2.2 * al)); seg(a, b);
        arrow(a, t); arrow(b, t.clone().negate());
        spr.position.copy(b).addScaledVector(t, 2.2 * al + labelW * 0.6);
      }
      G.add(spr); v.labels.push(spr);
    }
    v.scene.add(G); dirty = true;
  }

  // ---- joints overlay: glyphs in each joint's own frame, attached to the component they belong to, so they move with it
  function jointStatus(mj, j, R) {
    const i1 = mj.parts.findIndex(p => p.name === j.part1), i2 = mj.parts.findIndex(p => p.name === j.part2);
    if (!j.frame1 || !j.frame2) return {ok: false, reason: 'no joint frame could be read from the file'};
    if (i1 < 0 || i2 < 0) return {ok: false, reason: 'a joint reference does not resolve to an assembly component'};
    if (i1 === i2) return {ok: false, reason: 'both references are the same component'};
    if (!['Revolute', 'Slider', 'Cylindrical', 'Ball', 'Screw', 'Fixed'].includes(j.type)) return {ok: false, reason: j.type + ' joint: no glyph for this type'};
    const res = j.saved_residual, tol = Math.max(0.05, R * 0.01);
    if (res && (res[0] > tol || res[1] > 1)) return {ok: false, reason: `the two joint frames disagree at the saved pose (${(+res[0]).toFixed(2)} mm, ${(+res[1]).toFixed(1)}°): axis would be ambiguous`};
    return {ok: true, i1, i2};
  }
  function limitsOf(j) {
    const L = j.limits || {}, g = k => (L[k] && L[k].enabled ? L[k].value : null);
    return {amin: g('AngleMin'), amax: g('AngleMax'), lmin: g('LengthMin'), lmax: g('LengthMax')};
  }
  const RIG = ['#ff5d8f', '#4cc9f0', '#f9c74f', '#90be6d', '#c77dff', '#f8961e', '#43aa8b', '#f94144', '#577590', '#ff9f1c'];
  let tip = null;
  function setJoints(v, mj, opt = {}) {
    (v.jglyphs || []).forEach(g => g.parent && g.parent.remove(g)); v.jglyphs = []; v.jlabels = []; v.jscalers = []; v.jinfo = []; v.jpinned = v.jpinned || new Set();
    if (!opt.on || !mj || !mj.joints) { dirty = true; return; }
    const R = v.radius, V = (x, y, z) => new THREE.Vector3(x, y, z);
    const lineMat = col => new THREE.LineBasicMaterial({color: col, depthTest: false, transparent: true, opacity: 0.8});
    const line = (G, pts, col, dashed) => { const m = dashed ? new THREE.LineDashedMaterial({color: col, dashSize: 0.25, gapSize: 0.18, depthTest: false, transparent: true, opacity: 0.8}) : lineMat(col);
      const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), m); if (dashed) l.computeLineDistances(); l.renderOrder = 30; G.add(l); return l; };
    const circle = (n, rr, z = 0) => { const p = []; for (let k = 0; k <= n; k++) { const t = k / n * Math.PI * 2; p.push(V(rr * Math.cos(t), rr * Math.sin(t), z)); } return p; };
    const frameGroup = (mesh, poseArr, frameArr) => { const G = new THREE.Group(); G.matrixAutoUpdate = false;
      G.matrix.copy(poseMatrix(poseArr).invert().multiply(poseMatrix(frameArr))); mesh.add(G); v.jglyphs.push(G); return G; };
    const scaler = (G, px) => { const S = new THREE.Group(); S.userData.px = px; G.add(S); v.jscalers.push(S); return S; };
    let n = 0;
    for (const j of mj.joints) {
      if (j.suppressed) continue;
      if (j.type === 'Fixed' && !opt.fixed) continue;
      const st = jointStatus(mj, j, R); if (!st.ok) continue;
      const m1 = v.meshes[st.i1], m2 = v.meshes[st.i2]; if (!m1 || !m2) continue;
      const col = new THREE.Color(RIG[n++ % RIG.length]), lim = limitsOf(j);
      const G1 = frameGroup(m1, mj.parts[st.i1].pose, j.frame1), G2 = frameGroup(m2, mj.parts[st.i2].pose, j.frame2);
      const S1 = scaler(G1, 9), all = [];
      if (j.type === 'Revolute' || j.type === 'Cylindrical' || j.type === 'Screw') { all.push(line(S1, circle(24, 1), col)); all.push(line(S1, [V(0, 0, -1.7), V(0, 0, 1.7)], col)); }
      if (j.type === 'Slider' || j.type === 'Cylindrical') {
        const L = j.type === 'Cylindrical' ? 2.4 : 1.8;
        all.push(line(S1, [V(0, 0, -L), V(0, 0, L)], col), line(S1, [V(-0.5, 0, L - 0.6), V(0, 0, L), V(0.5, 0, L - 0.6)], col), line(S1, [V(-0.5, 0, -L + 0.6), V(0, 0, -L), V(0.5, 0, -L + 0.6)], col));
      }
      if (j.type === 'Ball') { all.push(line(S1, circle(20, 0.9), col), line(S1, circle(20, 0.9).map(p => V(p.x, 0, p.y)), col), line(S1, circle(20, 0.9).map(p => V(0, p.x, p.y)), col)); }
      if (j.type === 'Fixed') { const d = new THREE.Mesh(new THREE.SphereGeometry(0.3, 8, 6), new THREE.MeshBasicMaterial({color: col, depthTest: false, transparent: true, opacity: 0.7})); d.renderOrder = 30; S1.add(d); }
      const g2 = m2.userData.local; g2.computeBoundingBox(); const c2 = g2.boundingBox.getCenter(V());
      const o2 = V(0, 0, 0).applyMatrix4(poseMatrix(mj.parts[st.i2].pose).invert().multiply(poseMatrix(j.frame2)));
      if (j.type !== 'Fixed' && o2.distanceTo(c2) > R * 0.02) {
        const bone = new THREE.Line(new THREE.BufferGeometry().setFromPoints([o2, c2]), new THREE.LineBasicMaterial({color: col, depthTest: false, transparent: true, opacity: 0.35})); bone.renderOrder = 29; m2.add(bone); v.jglyphs.push(bone); all.push(bone);
      }
      const rg = new THREE.Group(); rg.visible = false; G1.add(rg); const r = Math.min(Math.max(g2.boundingBox.getSize(V()).length() * 0.16, R * 0.05), R * 0.16);
      if ((j.type === 'Revolute' || j.type === 'Cylindrical')) { const has = lim.amin != null && lim.amax != null && lim.amax > lim.amin, a0 = has ? lim.amin : -180, a1 = has ? lim.amax : 180, pts = [];
        for (let k = 0; k <= 48; k++) { const t = (a0 + (a1 - a0) * k / 48) * Math.PI / 180; pts.push(V(r * Math.cos(t), r * Math.sin(t), 0)); }
        const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), has ? lineMat(col) : new THREE.LineDashedMaterial({color: col, dashSize: r * 0.09, gapSize: r * 0.06, depthTest: false, transparent: true})); if (!has) l.computeLineDistances(); l.renderOrder = 31; rg.add(l);
        for (const a of [lim.amin, lim.amax]) if (a != null) { const t = a * Math.PI / 180; const tk = new THREE.Line(new THREE.BufferGeometry().setFromPoints([V(0.8 * r * Math.cos(t), 0.8 * r * Math.sin(t), 0), V(1.2 * r * Math.cos(t), 1.2 * r * Math.sin(t), 0)]), lineMat(col)); tk.renderOrder = 31; rg.add(tk); } }
      if ((j.type === 'Slider' || j.type === 'Cylindrical') && lim.lmin != null && lim.lmax != null) { const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints([V(0, 0, lim.lmin), V(0, 0, lim.lmax)]), lineMat(col)); l.renderOrder = 31; rg.add(l); }
      const lt = [];
      if (lim.amin != null || lim.amax != null) lt.push(`angle ${lim.amin ?? '−∞'}° to ${lim.amax ?? '∞'}°`);
      if (lim.lmin != null || lim.lmax != null) lt.push(`travel ${lim.lmin ?? '−∞'} to ${lim.lmax ?? '∞'} mm`);
      if (!lt.length && ['Revolute', 'Slider', 'Cylindrical'].includes(j.type)) lt.push('no limits stored');
      const p1 = mj.parts[st.i1].label, p2 = mj.parts[st.i2].label;
      v.jinfo.push({key: j.name, G: G1, S: S1, range: rg, lines: all, col: '#' + col.getHexString(), text: `${j.label}\n${j.type}: ${p1} → ${p2}${lt.length ? '\n' + lt.join(', ') : ''}`});
    }
    for (const g of (mj.grounded || [])) {
      const i = mj.parts.findIndex(p => p.name === g), m = v.meshes[i]; if (!m) continue;
      const gb = m.userData.local; gb.computeBoundingBox(); const G = new THREE.Group(); G.position.copy(gb.boundingBox.getCenter(V())); m.add(G); v.jglyphs.push(G);
      const S = scaler(G, 6); S.userData.billboard = true; const gc = 0x9a8f85;
      [[-1, 1], [-0.65, 0.65], [-0.3, 0.3]].forEach(([x0, x1], k) => line(S, [V(x0, -k * 0.45, 0), V(x1, -k * 0.45, 0)], gc));
      v.jinfo.push({key: '__ground', G, S, range: null, lines: [], col: '#9a8f85', text: `grounded: ${mj.parts[i].label}`});
    }
    for (const it of v.jinfo) applyHighlight(v, it, v.jpinned.has(it.key));
    v.scene.updateMatrixWorld(true); dirty = true;
  }
  function applyHighlight(v, it, on) {
    if (it.range) it.range.visible = on;
    it.lines.forEach(l => { l.material.opacity = on ? 1 : (l.renderOrder === 29 ? 0.35 : 0.8); });
    if (it.S) it.S.userData.boost = on ? 1.5 : 1; dirty = true;
  }
  function highlightJoint(v, key, on, pin) {
    if (!v.jinfo) return false; const it = v.jinfo.find(x => x.key === key); if (!it) return false;
    if (pin != null) { pin ? v.jpinned.add(key) : v.jpinned.delete(key); }
    applyHighlight(v, it, on || v.jpinned.has(key)); return true;
  }
  const showJointLabel = highlightJoint;
  function jointHover(v, e) {
    if (!v.jinfo || !v.jinfo.length) { if (tip) tip.hidden = true; return; }
    const r = v.el.getBoundingClientRect(); updateCamera(v, r.width / r.height); v.cam.updateMatrixWorld(true);
    let best = null;
    for (const it of v.jinfo) { const p = new THREE.Vector3().setFromMatrixPosition(it.G.matrixWorld).project(v.cam);
      const x = r.left + (p.x + 1) / 2 * r.width, y = r.top + (1 - p.y) / 2 * r.height, d = Math.hypot(x - e.clientX, y - e.clientY);
      if (d < 14 && (!best || d < best.d)) best = {it, d}; }
    if (v.jhover && (!best || best.it !== v.jhover)) { highlightJoint(v, v.jhover.key, false); v.jhover = null; }
    if (!tip) { tip = document.createElement('div'); tip.className = 'jtip'; document.body.appendChild(tip); }
    if (!best) { tip.hidden = true; return; }
    v.jhover = best.it; highlightJoint(v, best.it.key, true);
    tip.hidden = false; tip.textContent = best.it.text; tip.style.borderColor = best.it.col; tip.style.left = (e.clientX + 14) + 'px'; tip.style.top = (e.clientY + 12) + 'px';
  }

  let snapR = null;
  async function snapshot(mj, opt = {}) {
    const w = opt.w || 360, h = opt.h || 240;
    if (!snapR) { snapR = new THREE.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: true}); snapR.setPixelRatio(2); snapR.autoClear = false; }
    snapR.setSize(w, h, false);
    const v = {el: {getBoundingClientRect: () => ({left: 0, top: 0, right: w, bottom: h, width: w, height: h})}, st: {q: new THREE.Quaternion(), target: new THREE.Vector3(), halfH: 10},
      edges: [], meshes: [], basePoses: [], partCenters: [], labels: [], jlabels: [], opts: {}, clip: null};
    v.scene = new THREE.Scene(); v.edgeScene = new THREE.Scene(); v.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
    v.scene.add(new THREE.AmbientLight(0xffffff, 0.42)); v.key = new THREE.DirectionalLight(0xffffff, 0.72); v.fill = new THREE.DirectionalLight(0xffffff, 0.28); v.scene.add(v.key, v.fill);
    await setModel(v, mj, {ref: !!opt.ref});
    v.st.target.copy(v.center); setView(v, opt.d || [1, -1, 1], opt.u || [0, 0, 1], {iso: opt.iso !== false});
    v.st.halfH *= 1.04; updateCamera(v, w / h); v.cam.updateMatrixWorld(true);
    if (opt.bg === 'transparent') snapR.setClearColor(0x000000, 0); else snapR.setClearColor(new THREE.Color(opt.bg || bg()), 1); snapR.clear(); snapR.render(v.scene, v.cam);
    v.edges.forEach(e => { e.visible = e.userData.mesh.visible; e.matrix.copy(e.userData.mesh.matrix); e.matrixWorldNeedsUpdate = true; });
    v.cam.projectionMatrix.elements[14] -= 0.0004; snapR.render(v.edgeScene, v.cam);
    const url = snapR.domElement.toDataURL('image/png');
    v.scene.traverse(o => { o.geometry && o.geometry.dispose(); o.material && o.material.dispose && o.material.dispose(); }); v.edgeScene.traverse(o => { o.geometry && o.geometry.dispose(); });
    return url;
  }
  function bounds(v) {
    const b = new THREE.Box3();
    v.meshes.forEach(m => { if (m && m.visible) { m.updateMatrixWorld(true); const g = m.userData.local; g.computeBoundingBox(); b.union(g.boundingBox.clone().applyMatrix4(m.matrix)); } });
    return b;
  }
  function fit(v, margin = 1.1) {
    if (!v.ready) return;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(v.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(v.st.q);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity; const p = new THREE.Vector3();
    const planes = (S.section && v.clip) ? v.clip : null;
    v.meshes.forEach(m => {
      if (!m || !m.visible) return; const a = m.userData.local.attributes.position.array, step = Math.max(1, Math.floor(a.length / 3 / 4000)) * 3;
      for (let i = 0; i < a.length; i += step) {
        p.set(a[i], a[i + 1], a[i + 2]).applyMatrix4(m.matrix);
        if (planes && planes.distanceToPoint(p) < 0) continue;
        const x = p.dot(right), y = p.dot(up); if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      }
    });
    if (v.dims) v.dims.children.forEach(o => {
      const add = q => { const x = q.dot(right), y = q.dot(up); if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; };
      if (o.isLine) { const a = o.geometry.attributes.position.array; for (let i = 0; i < a.length; i += 3) add(p.set(a[i], a[i + 1], a[i + 2])); }
      else if (o.isSprite) add(o.position);
    });
    if (!isFinite(x0)) return;
    const r = v.el.getBoundingClientRect(), aspect = r.width / Math.max(1, r.height);
    const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(v.st.q), depth = v.center.dot(dir);
    v.st.target.copy(right).multiplyScalar((x0 + x1) / 2).addScaledVector(up, (y0 + y1) / 2).addScaledVector(dir, depth);
    v.st.halfH = Math.max((y1 - y0) / 2, (x1 - x0) / 2 / aspect) * margin || v.radius;
    dirty = true;
  }
  function quatFrom(d, u) {
    const z = new THREE.Vector3(...d).normalize(); let y = new THREE.Vector3(...u); y.addScaledVector(z, -y.dot(z));
    if (y.length() < 1e-6) { y = Math.abs(z.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(0, 1, 0); y.addScaledVector(z, -y.dot(z)); }
    y.normalize(); const x = new THREE.Vector3().crossVectors(y, z);
    return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(x, y, z));
  }
  const local = (ax, ay, az, ang) => new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(ax, ay, az).normalize(), ang);
  function setView(v, d, u, opts = {}) {
    v.anim = null; v.spin = null;
    if (opts.iso) {   // three-quarter view from the front-right, a little above, with the up axis vertical on screen
      const U = new THREE.Vector3(...u).normalize(), D = new THREE.Vector3(...d).normalize(), hz = D.clone().addScaledVector(U, -D.dot(U)).normalize();
      hz.applyAxisAngle(U, -15 * Math.PI / 180); const el = 24 * Math.PI / 180;
      d = hz.multiplyScalar(Math.cos(el)).addScaledVector(U, Math.sin(el)).toArray();
    }
    v.st.q.copy(quatFrom(d, u));
    fit(v); dirty = true;
  }
  function setClip(v, sec) {
    if (!sec) { v.clip = null; dirty = true; return; }
    const n = new THREE.Vector3(...sec.normal).normalize(), p = new THREE.Vector3(...sec.point);
    v.clip = new THREE.Plane(n.clone().negate(), n.dot(p)); dirty = true;
  }
  const linkedSet = src => (S.linked ? viewers.filter(v => v.ready) : [src]);
  function apply(src, fn) { linkedSet(src).forEach(fn); dirty = true; }
  const WZ = new THREE.Vector3(0, 0, 1);
  function orbit(w, yaw, pitch) {
    w.st.q.premultiply(new THREE.Quaternion().setFromAxisAngle(WZ, yaw));
    const q1 = w.st.q.clone().multiply(local(1, 0, 0, pitch)), up = new THREE.Vector3(0, 1, 0).applyQuaternion(q1);
    if (up.z > -1e-4) w.st.q.copy(q1);          // stop at straight-down / straight-up instead of flipping over
    w.st.q.normalize();
  }
  function rotate(src, yaw, pitch) { apply(src, w => { w.anim = null; orbit(w, yaw, pitch); }); }
  function pan(src, dx, dy) {
    const hpx = src.el.getBoundingClientRect().height || 1, fx = dx * 2 / hpx, fy = dy * 2 / hpx;
    apply(src, w => { const right = new THREE.Vector3(1, 0, 0).applyQuaternion(w.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(w.st.q);
      w.st.target.addScaledVector(right, -fx * w.st.halfH).addScaledVector(up, fy * w.st.halfH); });
  }
  function zoom(src, factor, clientX, clientY) {
    const r = src.el.getBoundingClientRect(), nx = clientX == null ? 0 : ((clientX - r.left) / r.width) * 2 - 1, ny = clientY == null ? 0 : 1 - ((clientY - r.top) / r.height) * 2, aspect = r.width / Math.max(1, r.height);
    apply(src, w => {
      const f = Math.min(Math.max(w.st.halfH * factor, w.radius * 0.004), w.radius * 40) / w.st.halfH;
      const right = new THREE.Vector3(1, 0, 0).applyQuaternion(w.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(w.st.q);
      w.st.target.addScaledVector(right, nx * w.st.halfH * aspect * (1 - f)).addScaledVector(up, ny * w.st.halfH * (1 - f));
      w.st.halfH *= f;
    });
  }
  function snapAxis(v, axis) {
    const e = axis.clone().normalize(), up = Math.abs(e.z) > 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
    const q1 = quatFrom([e.x, e.y, e.z], [up.x, up.y, up.z]), delta = v.st.q.clone().invert().multiply(q1);
    const t0 = performance.now();
    linkedSet(v).forEach(w => { w.spin = null; w.anim = {q0: w.st.q.clone(), q1: w === v ? q1 : w.st.q.clone().multiply(delta), t0, dur: 260}; });
    if (API.onSnap) API.onSnap(v, e, linkedSet(v)); dirty = true;
  }
  function animate(t) {
    for (const v of viewers) {
      if (v.anim) { const k = Math.min(1, (t - v.anim.t0) / v.anim.dur), s = k * k * (3 - 2 * k); v.st.q.copy(v.anim.q0).slerp(v.anim.q1, s); if (k >= 1) v.anim = null; dirty = true; }
      if (v.spin) { orbit(v, v.spin.yaw, v.spin.pitch); v.spin.yaw *= 0.9; v.spin.pitch *= 0.9; if (Math.hypot(v.spin.yaw, v.spin.pitch) < 0.0006) v.spin = null; dirty = true; }
    }
  }
  function pickGizmo(v, cx, cy) {
    const g = gizRect(v); if (cx < g.left || cx > g.left + GZ || cy < g.top || cy > g.top + GZ) return null;
    const ends = gizEnds(v).map(e => Object.assign(e, {d: Math.hypot(e.x - cx, e.y - cy)})).sort((a, b) => a.d - b.d || b.front - a.front);
    return ends[0] && ends[0].d < 13 ? ends[0].axis : 'none';
  }
  function attach(v) {
    const el = v.el; let drag = null;
    el.addEventListener('contextmenu', e => e.preventDefault());
    el.addEventListener('pointerdown', e => {
      const ax = pickGizmo(v, e.clientX, e.clientY);
      if (ax) { if (ax !== 'none') snapAxis(v, ax); return; }
      try { el.setPointerCapture(e.pointerId); } catch (_) {}
      linkedSet(v).forEach(w => { w.spin = null; w.anim = null; });
      drag = {x: e.clientX, y: e.clientY, pan: e.button === 2 || e.button === 1 || e.shiftKey, t: performance.now(), last: null}; el.classList.add('drag');
    });
    el.addEventListener('pointermove', e => {
      if (!drag) { jointHover(v, e); return; } const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY;
      if (drag.pan) pan(v, dx, dy);
      else if (dx || dy) { rotate(v, -dx * ROT, -dy * ROT); drag.last = {yaw: -dx * ROT, pitch: -dy * ROT, a: Math.hypot(dx, dy) * ROT, t: performance.now()}; }
    });
    const end = () => {
      if (drag && !drag.pan && drag.last && S.inertia && performance.now() - drag.last.t < 60 && drag.last.a > 0.002)
        linkedSet(v).forEach(w => { const k = Math.min(1, 0.08 / drag.last.a); w.spin = {yaw: drag.last.yaw * k, pitch: drag.last.pitch * k}; });
      drag = null; el.classList.remove('drag');
    };
    el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end);
    el.addEventListener('pointerleave', () => { if (tip) tip.hidden = true; if (v.jhover) { highlightJoint(v, v.jhover.key, false); v.jhover = null; } });
    el.addEventListener('wheel', e => { e.preventDefault(); zoom(v, Math.exp(e.deltaY * 0.0015), e.clientX, e.clientY); }, {passive: false});
    el.addEventListener('dblclick', e => {
      const r = el.getBoundingClientRect(); updateCamera(v, r.width / r.height); v.cam.updateMatrixWorld(true);
      const rc = new THREE.Raycaster(); rc.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), v.cam);
      const hit = rc.intersectObjects(v.meshes.filter(m => m && m.visible), false)[0];
      if (hit) { v.st.target.copy(hit.point); dirty = true; } else apply(v, w => fit(w));
    });
  }
  function project(v, p) {
    const r = v.el.getBoundingClientRect(); updateCamera(v, r.width / r.height); v.cam.updateMatrixWorld(true);
    const n = new THREE.Vector3(...p).project(v.cam); return [r.left + (n.x + 1) / 2 * r.width, r.top + (1 - n.y) / 2 * r.height];
  }
  // ---- motion and assembly explode
  function decompose(p) { const m = poseMatrix(p), t = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3(); m.decompose(t, q, s); return [t, q]; }
  function prepareMotion(m) {
    if (m._prep || !m.frames) return; m._prep = m.frames.map(f => (f.p || f.poses || []).map(decompose));
  }
  function setPose(v, motion, value) {
    if (!v || !v.ready) return;
    v.explodeFactor = 0;
    if (!motion) {
      v.mj.parts.forEach((p, i) => { if (v.meshes[i]) { v.meshes[i].matrix.copy(poseMatrix(p.pose)); v.meshes[i].matrixWorldNeedsUpdate = true; } });
      v.scene.updateMatrixWorld(true); dirty = true; return;
    }
    prepareMotion(motion); const F = motion.frames; let i = 0;
    while (i < F.length - 2 && F[i + 1].v < value) i++;
    const a = F[i].v, b = F[Math.min(i + 1, F.length - 1)].v; const t = b === a ? 0 : Math.max(0, Math.min(1, (value - a) / (b - a)));
    const A = motion._prep[i], B = motion._prep[Math.min(i + 1, F.length - 1)];
    v.meshes.forEach((m, k) => {
      if (!m || !A[k]) return; const p = A[k][0].clone().lerp(B[k][0], t), q = A[k][1].clone().slerp(B[k][1], t);
      m.matrix.compose(p, q, new THREE.Vector3(1, 1, 1)); m.matrixWorldNeedsUpdate = true;
    });
    v.scene.updateMatrixWorld(true); dirty = true;
  }
  function setExplode(v, factor) {
    if (!v || !v.ready) return;
    const f = Math.max(0, +factor || 0);
    v.explodeFactor = f;
    if (f <= 1e-6) { setPose(v, null); return; }
    const c0 = v.baseCenter || v.center, R = v.radius || 1, grounded = new Set((v.mj && v.mj.grounded) || []);
    let concIdx = 0;
    v.meshes.forEach((m, i) => {
      if (!m || !v.basePoses[i] || !v.partCenters[i]) return;
      const dir = v.partCenters[i].clone().sub(c0);
      let dist = 0;
      if (dir.length() > R * 0.04) {
        dist = (0.35 + 0.65 * Math.min(1, dir.length() / R)) * R * 0.85 * f;
        dir.normalize();
      } else if (!grounded.has(v.mj.parts[i].name) || v.meshes.length === 1) {
        concIdx++;
        const sg = concIdx % 2 === 1 ? 1 : -1;
        dir.set(0, 0.25 * sg, sg).normalize();
        dist = Math.ceil(concIdx / 2) * R * 0.55 * f;
      }
      const t = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
      v.basePoses[i].decompose(t, q, s);
      if (dist > 0) t.addScaledVector(dir, dist);
      m.matrix.compose(t, q, s); m.matrixWorldNeedsUpdate = true;
    });
    v.scene.updateMatrixWorld(true); dirty = true;
  }
  function setPartVisible(v, idx, on) {
    if (!v || !v.meshes[idx]) return;
    v.meshes[idx].visible = !!on;
    dirty = true;
  }
  function showHidden(v, on) { v.showHidden = on; v.meshes.forEach(m => { if (m) m.visible = !m.userData.hidden || on; }); const bb = bounds(v); v.center = bb.getCenter(new THREE.Vector3()); dirty = true; }
  function remove(v) { const i = viewers.indexOf(v); if (i >= 0) viewers.splice(i, 1); v.scene && v.scene.traverse(o => { o.geometry && o.geometry.dispose(); }); dirty = true; }
  function removeAll() { viewers.slice().forEach(remove); }
  // Small icon buttons in the viewer's corner: fit, standard views (cube with that face shaded), ortho/perspective.
  const CUBE = {t: '8,2 13.2,5 8,8 2.8,5', l: '2.8,5 8,8 8,14 2.8,11', r: '8,8 13.2,5 13.2,11 8,14'};
  const cubeIcon = f => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round">' +
    Object.entries(CUBE).map(([k, pts]) => `<polygon points="${pts}" ${f === 'all' ? 'fill="currentColor" fill-opacity=".18"' : k === f ? 'fill="currentColor"' : ''}/>`).join('') + '</svg>';
  const ICONS = {
    fit: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/><rect x="5.5" y="5.5" width="5" height="5" rx=".5" fill="currentColor" fill-opacity=".25" stroke-width="1"/></svg>',
    iso: cubeIcon('all'), front: cubeIcon('l'), right: cubeIcon('r'), top: cubeIcon('t'),
    ortho: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"><rect x="2" y="5" width="9" height="9"/><rect x="5" y="2" width="9" height="9"/><path d="M2 5l3-3M11 5l3-3M11 14l3-3M2 14l3-3"/></svg>',
    persp: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"><rect x="1.5" y="1.5" width="13" height="13"/><rect x="6" y="6" width="4" height="4"/><path d="M1.5 1.5L6 6M14.5 1.5L10 6M14.5 14.5L10 10M1.5 14.5L6 10"/></svg>'};
  function tools(v, extra = {}) {
    const box = document.createElement('div'); box.className = 'v3tools';
    const views = {iso: ['3D view', [1, -1, 1], [0, 0, 1], {iso: true}], front: ['Front view', [0, -1, 0], [0, 0, 1]], right: ['Right view', [1, 0, 0], [0, 0, 1]], top: ['Top view', [0, 0, 1], [0, 1, 0]]};
    const b = (icon, title, fn) => { const e = document.createElement('button'); e.type = 'button'; e.innerHTML = ICONS[icon]; e.title = title; e.setAttribute('aria-label', title);
      e.onpointerdown = ev => ev.stopPropagation(); e.onclick = ev => { ev.stopPropagation(); fn(e); }; box.appendChild(e); return e; };
    b('fit', 'Fit to view (or double-click empty space)', () => { linkedSet(v).forEach(w => fit(w, extra.margin || 1.1)); dirty = true; });
    Object.entries(views).forEach(([k, [title, ...a]]) => b(k, title, () => linkedSet(v).forEach(w => { setView(w, ...a); if (extra.margin) fit(w, extra.margin); })));
    const sep = document.createElement('span'); sep.className = 'sep'; box.appendChild(sep);
    const pmTitle = () => S.persp ? 'Perspective (click for orthographic: true sizes)' : 'Orthographic: true sizes (click for perspective)';
    const pb = b(S.persp ? 'persp' : 'ortho', pmTitle(), () => { S.persp = !S.persp; viewers.forEach(w => { w.cam = S.persp ? (w.pcam || w.cam) : (w.ocam || w.cam); });
      document.querySelectorAll('.v3tools .pm').forEach(x => { x.innerHTML = ICONS[S.persp ? 'persp' : 'ortho']; x.title = pmTitle(); x.setAttribute('aria-label', x.title); }); dirty = true; });
    pb.classList.add('pm');
    v.el.appendChild(box); return box;
  }
  const API = {tools, snapshot, showJointLabel, highlightJoint, isGlass: s => GLASS.test(s || ''), setJoints, jointStatus, init, create, setModel, setDims, showHidden, setPartVisible, setView, setClip, fit, setPose, setExplode, remove, removeAll, viewers, S, touch: () => { dirty = true; }, quatFrom, project, snapAxis, gizEnds}; return API;
})();

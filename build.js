// "Build it here": runs a chat-written part script (browser-build.md) with OpenCASCADE in a Web Worker,
// shows it in 3D with working joints, asks the contributor the yes/no checks, and submits to the library.
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
  OL.wireTheme($('b-theme'), () => { V.restyle(); });
  const LS = {get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }};
  const browserKey = () => { let k = LS.get('ol-key'); if (!k) { const a = new Uint8Array(32); crypto.getRandomValues(a); k = 'plk_' + btoa(String.fromCharCode(...a)).replace(/[+/=]/g, (c) => ({'+': '-', '/': '_', '=': ''})[c]); LS.set('ol-key', k); } return k; };

  // ---------- prompt ----------
  const PROMPT_URL = 'https://kincat-parts.github.io/browser-build.md';
  const promptFor = (what) => `Read ${PROMPT_URL} and follow it to help me add this part to the library: ${what || '(ask me which part)'}`;
  $('what').value = new URLSearchParams(location.search).get('part') || '';
  $('b-prompt').onclick = () => { OL.copyText(promptFor($('what').value.trim()), $('b-prompt')); $('prompt-note').textContent = 'Paste it into your chat app.'; };

  // ---------- 3D viewer (three.js r128, minimal orbit controls) ----------
  const V = (function () {
    const stage = $('stage');
    let renderer, scene, cam, root, edgesOn = true, bbox = null;
    const groups = {}; // name -> THREE.Group
    const st = {theta: -1.15, phi: 1.1, dist: 200, target: new THREE.Vector3()};
    function init() {
      renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, preserveDrawingBuffer: true});
      renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
      stage.insertBefore(renderer.domElement, stage.firstChild);
      scene = new THREE.Scene();
      cam = new THREE.PerspectiveCamera(30, 1, 0.1, 100000); cam.up.set(0, 0, 1);
      scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8a8a, 0.75));
      const d1 = new THREE.DirectionalLight(0xffffff, 0.55); d1.position.set(1, -1.5, 2); scene.add(d1);
      const d2 = new THREE.DirectionalLight(0xffffff, 0.25); d2.position.set(-1.5, 1, 0.5); scene.add(d2);
      cam.add(new THREE.PointLight(0xffffff, 0.12)); scene.add(cam);
      root = new THREE.Group(); scene.add(root);
      let drag = null;
      const el = renderer.domElement;
      el.addEventListener('contextmenu', (e) => e.preventDefault());
      el.addEventListener('pointerdown', (e) => { drag = {x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey}; el.setPointerCapture(e.pointerId); });
      el.addEventListener('pointerup', () => { drag = null; });
      el.addEventListener('pointermove', (e) => {
        if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY;
        if (drag.pan) {
          const s = st.dist * 0.0016; const right = new THREE.Vector3().setFromMatrixColumn(cam.matrix, 0), up = new THREE.Vector3().setFromMatrixColumn(cam.matrix, 1);
          st.target.addScaledVector(right, -dx * s).addScaledVector(up, dy * s);
        } else { st.theta -= dx * 0.008; st.phi = Math.max(0.05, Math.min(Math.PI - 0.05, st.phi - dy * 0.008)); }
        draw();
      });
      el.addEventListener('wheel', (e) => { e.preventDefault(); st.dist *= Math.exp(e.deltaY * 0.0012); draw(); }, {passive: false});
      el.addEventListener('dblclick', fit);
      new ResizeObserver(draw).observe(stage);
    }
    function draw() {
      if (!renderer) return;
      const w = stage.clientWidth, h = stage.clientHeight; renderer.setSize(w, h, false); cam.aspect = w / h;
      cam.position.set(st.target.x + st.dist * Math.sin(st.phi) * Math.cos(st.theta), st.target.y + st.dist * Math.sin(st.phi) * Math.sin(st.theta), st.target.z + st.dist * Math.cos(st.phi));
      cam.lookAt(st.target); cam.near = st.dist / 200; cam.far = st.dist * 50; cam.updateProjectionMatrix();
      renderer.render(scene, cam);
    }
    function fit() {
      if (!bbox) return; const c = bbox.getCenter(new THREE.Vector3()), r = bbox.getSize(new THREE.Vector3()).length() / 2 || 10;
      st.target.copy(c); st.dist = r / Math.sin((cam.fov * Math.PI / 180) / 2) * 1.05; draw();
    }
    const PAL = ['#7d93ad', '#c99a62', '#9aa0a6', '#7fa383', '#b38ab3', '#c4b86a', '#73b3b8', '#cc7a7a'];
    function show(parts, keepView) {
      if (!renderer) init();
      while (root.children.length) { const g = root.children.pop(); g.traverse((o) => { if (o.geometry) o.geometry.dispose(); }); }
      for (const k in groups) delete groups[k];
      parts.forEach((p, i) => {
        const g = new THREE.Group(); g.name = p.name;
        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.BufferAttribute(p.mesh.vertices, 3));
        geo.setAttribute('normal', new THREE.BufferAttribute(p.mesh.normals, 3));
        geo.setIndex(new THREE.BufferAttribute(p.mesh.triangles, 1));
        const col = new THREE.Color(p.color || PAL[i % PAL.length]);
        g.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({color: col, metalness: 0.25, roughness: 0.55, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1})));
        if (p.mesh.edges) {
          const eg = new THREE.BufferGeometry(); eg.setAttribute('position', new THREE.BufferAttribute(p.mesh.edges, 3));
          const ln = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({color: 0x1d1d1f, transparent: true, opacity: 0.55})); ln.userData.edge = true; ln.visible = edgesOn; g.add(ln);
        }
        // pivot wrapper so joints can move the part
        const pivot = new THREE.Group(); pivot.add(g); root.add(pivot); groups[p.name] = pivot;
        p.colorUsed = '#' + col.getHexString();
      });
      bbox = new THREE.Box3().setFromObject(root);
      if (!keepView) fit(); else draw();
      restyle();
    }
    function restyle() {
      const dark = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim().startsWith('#1');
      root && root.traverse((o) => { if (o.userData.edge) o.material.color.set(dark ? 0x0b0b0c : 0x1d1d1f); });
      draw();
    }
    function setEdges(on) { edgesOn = on; root && root.traverse((o) => { if (o.userData.edge) o.visible = on; }); draw(); }
    function moveJoint(j, v) {
      const o = new THREE.Vector3(...(j.origin || [0, 0, 0])), a = new THREE.Vector3(...(j.axis || [0, 0, 1])).normalize();
      for (const name of j.moving || []) {
        const piv = groups[name]; if (!piv) continue;
        piv.position.set(0, 0, 0); piv.quaternion.identity();
        if (j.type === 'slider' || j.type === 'prismatic') piv.position.copy(a.clone().multiplyScalar(v));
        else {
          const q = new THREE.Quaternion().setFromAxisAngle(a, v * Math.PI / 180); piv.quaternion.copy(q);
          piv.position.copy(o.clone().sub(o.clone().applyQuaternion(q)));
        }
      }
      draw();
    }
    const snapshot = () => new Promise((res) => { draw(); renderer.domElement.toBlob((b) => res(b), 'image/png'); });
    return {show, setEdges, moveJoint, restyle, snapshot, fit};
  })();

  // ---------- build in a worker ----------
  let worker = null, last = null, pending = null;
  const msg = (text, kind) => { const m = $('msg'); m.hidden = !text; m.className = kind || 'info'; m.textContent = text || ''; };
  function getWorker() {
    if (worker) return worker;
    worker = new Worker('build-worker.js', {type: 'module'});
    worker.onmessage = (ev) => {
      const d = ev.data;
      if (d.type === 'status') { msg(d.message, 'info'); return; }
      const done = pending; pending = null; $('b-build').disabled = false;
      if (d.type === 'error') {
        last = null;
        const text = `Build failed: ${d.message}${d.stack ? '\n' + d.stack : ''}${d.log && d.log.length ? '\n\nconsole:\n' + d.log.join('\n') : ''}`;
        msg(text, 'err'); $('b-copyerr').hidden = false;
        $('b-copyerr').onclick = () => OL.copyText(`The part script failed on the build page. Please fix it and send the full corrected script again.\n\n${text}`, $('b-copyerr'));
        return;
      }
      $('b-copyerr').hidden = true;
      last = d; d.code = done && done.code;
      const n = d.parts.length;
      msg(`Built ${n} part${n === 1 ? '' : 's'}${d.spec.sizes && d.spec.sizes.length > 1 ? ` · size ${d.sizeIndex + 1} of ${d.spec.sizes.length}` : ''}.${d.log.length ? '\n' + d.log.join('\n') : ''}`, 'ok');
      $('empty').hidden = true; $('hud').hidden = false;
      V.show(d.parts, done && done.keepView);
      renderControls(d, done && done.keepView);
      if (!(done && done.keepView)) renderChecks(d.spec);
      renderFacts(d);
      $('c-check').hidden = false; $('c-submit').hidden = false;
    };
    worker.onerror = (e) => { pending = null; $('b-build').disabled = false; msg('The build worker crashed: ' + (e.message || 'unknown error') + '\nReload the page and try again.', 'err'); worker = null; };
    return worker;
  }
  function build(size, keepView) {
    const code = $('code').value.trim();
    if (!code) { msg('Paste the script from your chat first (or press “Load example”).', 'err'); return; }
    LS.set('ol-build-code', code);
    $('b-build').disabled = true; msg(worker ? 'Building…' : 'Loading the CAD kernel (first time only, about 23 MB)…', 'info');
    pending = {code, keepView};
    getWorker().postMessage({type: 'build', code, size: size || 0});
  }
  $('b-build').onclick = () => build(0, false);
  $('b-example').onclick = async () => { $('code').value = await (await fetch('example-hinge.js')).text(); build(0, false); };
  $('code').value = LS.get('ol-build-code') || '';
  // ?src=<API>/files/.../model.js opens a community submission (only files stored by the library API are accepted)
  const src = new URLSearchParams(location.search).get('src');
  if (src && src.startsWith(OL.API + '/files/submissions/')) {
    fetch(src).then((r) => r.ok ? r.text() : Promise.reject(new Error('HTTP ' + r.status))).then((t) => { $('code').value = t; build(0, false); })
      .catch((e) => msg('Could not load that submission: ' + e.message, 'err'));
  }
  $('edges').onchange = (e) => V.setEdges(e.target.checked);

  function renderControls(d, keep) {
    $('ctl').hidden = false;
    const sizes = d.spec.sizes || [];
    $('size').innerHTML = sizes.map((s, i) => `<option value="${i}">${esc(s.label || s.name || 'size ' + (i + 1))}</option>`).join('') || '<option>one size</option>';
    $('size').value = d.sizeIndex; $('size').disabled = sizes.length < 2;
    $('size').onchange = () => build(+$('size').value, true);
    const js = (d.spec.joints || []);
    $('jctl').innerHTML = js.map((j, i) => {
      const min = +(j.min ?? (j.type === 'slider' ? 0 : -180)), max = +(j.max ?? (j.type === 'slider' ? 10 : 180));
      return `<label title="${esc(j.type || 'revolute')} joint">${esc(j.name || 'joint ' + (i + 1))} <input type="range" data-j="${i}" min="${min}" max="${max}" step="${(max - min) / 200}" value="${Math.max(min, Math.min(max, 0))}"><span class="small mut" data-jv="${i}"></span></label>`;
    }).join('');
    $('jctl').querySelectorAll('input[data-j]').forEach((inp) => {
      const j = js[+inp.dataset.j], out = $('jctl').querySelector(`[data-jv="${inp.dataset.j}"]`);
      const upd = () => { V.moveJoint(j, +inp.value); out.textContent = (+inp.value).toFixed(j.type === 'slider' ? 1 : 0) + (j.type === 'slider' ? ' mm' : '°'); };
      inp.oninput = upd; upd();
    });
  }
  function renderFacts(d) {
    const s = d.spec || {}, f = s.facts || {};
    $('c-facts').hidden = false;
    $('ftitle').textContent = [s.family, s.title].filter(Boolean).join(' · ') || 'Part';
    const parts = d.parts.map((p) => `<span class="pill"><span class="swatch" style="background:${esc(p.colorUsed)}"></span>${esc(p.name)}</span>`).join('');
    const rows = [['Parts', parts, true], ['What moves', f.motion], ['How it mounts', f.mounting], ['Made of', f.components],
      ['Sizes', (s.sizes || []).length ? `${s.sizes.length} (${esc(Object.keys(d.params).filter((k) => k !== 'label').join(', '))})` : '', true],
      ['Source', s.source_url ? `<a href="${esc(s.source_url)}" target="_blank" rel="noopener">${esc(s.source_url)}</a>` : '<span class="warn">no source link given</span>', true],
      ['The AI was unsure about', (s.doubts || []).map(esc).join('<br>'), true]];
    $('facts').innerHTML = '<dl>' + rows.filter((r) => r[1]).map(([k, v, raw]) => `<dt>${k}</dt><dd>${raw ? v : esc(v)}</dd>`).join('') + '</dl>';
  }
  const answers = {};
  function renderChecks(spec) {
    const cs = spec.checks || [];
    for (const k in answers) delete answers[k];
    $('checks').innerHTML = cs.length ? cs.map((c, i) => `<div class="q" data-i="${i}"><b>${i + 1}. ${esc(c.question)}</b><div class="ai">The AI says: ${esc(c.model_says)}</div>
      <div class="yn">${['yes', 'no', 'not sure'].map((a) => `<button data-a="${a}">${a}</button>`).join('')}</div><textarea placeholder="What's wrong? (optional)" hidden></textarea></div>`).join('')
      : '<p class="warn">The script has no checks. Ask the chat to add 3 to 6 yes/no checks to <code>part.checks</code>.</p>';
    $('checks').querySelectorAll('.q').forEach((q) => {
      const c = cs[+q.dataset.i]; const id = c.id || 'c' + (+q.dataset.i + 1);
      q.querySelectorAll('button').forEach((b) => b.onclick = () => {
        q.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
        answers[id] = Object.assign(answers[id] || {}, {id, answer: b.dataset.a});
        q.querySelector('textarea').hidden = b.dataset.a === 'yes';
      });
      q.querySelector('textarea').oninput = (e) => { answers[id] = Object.assign(answers[id] || {id}, {note: e.target.value}); };
    });
  }

  // ---------- downloads & submit ----------
  const slug = (s) => String(s || 'part').replace(/[^A-Za-z0-9._-]+/g, '_').slice(0, 60);
  const dl = (buf, name, type) => { if (!buf) return; const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([buf], {type})); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
  $('b-step').onclick = () => last && dl(last.step, slug(last.spec.family) + '.step', 'application/step');
  $('b-stl').onclick = () => last && dl(last.stl, slug(last.spec.family) + '.stl', 'model/stl');

  $('b-submit').onclick = async () => {
    const out = $('smsg');
    if (!last) { out.innerHTML = '<span class="bad">Build the part first.</span>'; return; }
    const s = last.spec, cs = s.checks || [];
    const answered = cs.filter((c, i) => answers[c.id || 'c' + (i + 1)]?.answer).length;
    if (cs.length && answered < cs.length && !confirm(`You answered ${answered} of ${cs.length} checks. Submit anyway? It will be marked as partly checked.`)) return;
    const anyNo = Object.values(answers).some((a) => a.answer === 'no');
    const overall = !cs.length || answered === 0 ? 'not reviewed' : anyNo ? 'has problems' : answered < cs.length ? 'partly checked by contributor' : Object.values(answers).some((a) => a.answer === 'not sure') ? 'checked, some unsure' : 'looks right';
    $('b-submit').disabled = true; out.textContent = 'Packing…';
    try {
      const {zipSync, strToU8} = await import('https://cdn.jsdelivr.net/npm/fflate@0.8.2/esm/browser.js');
      const png = new Uint8Array(await (await V.snapshot()).arrayBuffer());
      const enc = (o) => strToU8(JSON.stringify(o, null, 1));
      const fam = {family: String(s.family || 'Unnamed part'), title: s.title || '', vendor: s.vendor || '', source_url: s.source_url || '', units: s.units || 'mm',
        components: (s.facts || {}).components || last.parts.map((p) => p.name).join(', '), states_and_motion: (s.facts || {}).motion || '', mounting: (s.facts || {}).mounting || '',
        sizes: s.sizes || [], joints: s.joints || [], doubts: s.doubts || [], build: 'browser (replicad / OpenCASCADE WebAssembly)'};
      const files = {
        'submission_meta.json': enc({family: fam.family, contributor: $('who').value.trim() || 'Anonymous', model: s.model || 'unknown', agent: 'browser chat + build page', skill_version: 'browser-0.1', source_url: fam.source_url, verification: 'browser build (not FreeCAD)', human_review: overall, note: ''}),
        'family.json': enc(fam),
        'browser/model.js': strToU8(last.code || ''),
        'browser/build.json': enc({size_index: last.sizeIndex, params: last.params, parts: last.parts.map((p) => p.name), built_at: new Date().toISOString(), kernel: 'replicad 1.2.1'}),
        'review/checks.json': enc({checks: cs.map((c, i) => ({id: c.id || 'c' + (i + 1), question: c.question, model_says: c.model_says}))}),
        'review/confirmation.json': enc({overall, checks: Object.values(answers), corrections: Object.values(answers).filter((a) => a.note).map((a) => a.note)}),
        'review/model_3d.png': png,
      };
      if (last.step) files['browser/model.step'] = new Uint8Array(last.step);
      if (last.stl && last.stl.byteLength < 5e6) files['browser/model.stl'] = new Uint8Array(last.stl);
      const zip = zipSync(files, {level: 6});
      out.textContent = 'Uploading…';
      const r = await fetch(OL.API + '/submit', {method: 'POST', body: zip, headers: {'Content-Type': 'application/zip', 'X-Contributor-Key': browserKey(), 'X-Contributor': ($('who').value.trim() || 'Anonymous').slice(0, 80), 'X-Family': fam.family.slice(0, 120)}});
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || ('HTTP ' + r.status));
      out.innerHTML = `<span class="ok">Submitted. Thank you!</span> ${body && body.id ? `<a href="c.html?id=${encodeURIComponent(body.id)}">Open its page</a>` : '<a href="./">See it on the homepage</a>'}.`;
    } catch (e) {
      out.innerHTML = `<span class="bad">Upload failed: ${esc(e.message)}</span>. Use the download buttons and send the files to the maintainer.`;
      $('b-submit').disabled = false;
    }
  };
})();

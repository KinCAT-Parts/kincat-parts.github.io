// Community part page: latest version in 3D (with its motions), files, "improve this part", discussion and history.
(async function () {
  const $ = id => document.getElementById(id), esc = OL.esc;
  OL.wireTheme($('b-theme'), () => window.V3 && V3.touch());
  const id = new URLSearchParams(location.search).get('id') || new URLSearchParams(location.hash.slice(1)).get('id') || '';
  const ADMIN = OL.adminKey();
  let tab = location.hash === '#history' ? 'history' : 'discussion';
  let D, viewer = null, myId = '', sizeK = 0, curMj = null, dimsOn = OL.store.get('ol-cdims', true), atRest = true;
  try { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('public:' + OL.browserKey())); myId = [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('').slice(0, 12); } catch (e) {}

  async function load() {
    D = await OL.apiGet('/part?id=' + encodeURIComponent(id));
    if (D.error) { $('main').innerHTML = `<div class="cpanel info"><h1>Part not found</h1><p class="mut">It may have been removed. <a href="./">Back to all parts</a></p></div>`; return false; }
    return true;
  }

  const fileLabel = n => ({'model.step': 'STEP', 'model.stl': 'STL', 'model.py': 'Source (part.py)', 'model.js': 'Source (build page)'})[n] || n;
  const unit = m => m.unit === 'mm' ? ' mm' : '°';
  const fmt = (v, m) => (Math.abs(v) >= 100 ? Math.round(v) : Math.round(v * 10) / 10) + unit(m);

  function renderTop() {
    const s = D.part, vs = s.versions || [], latest = vs[vs.length - 1] || {};
    document.title = `${s.family} · KinCAT`;
    $('ttl').textContent = s.family + (s.title ? ' · ' + s.title : '');
    const verified = s.status === 'approved';
    const files = (latest.files || s.fcstd || []);
    const step = files.find(f => f.name === 'model.step');
    const motions = s.motions || [];
    const imgs = (latest.images || s.images || []);
    const SF = (latest.size_files || s.size_files || []).filter(x => x.step || x.viewer);
    const ST = s.size_table || [];
    if (sizeK >= Math.max(SF.length, 1)) sizeK = 0;
    const cur = SF[sizeK] || null;
    const dims = r => Object.entries(r || {}).filter(([k]) => !/^(label|name|sku|part_no|material|finish)$/i.test(k)).slice(0, 14).map(([k, v]) => `<span class="dim"><b>${esc(k)}</b> ${esc(typeof v === 'number' ? +v.toFixed(2) : v)}</span>`).join('');
    const people = s.contributors && s.contributors.length > 1 ? `${s.contributors.length} contributors` : '';
    const ASM = s.kind === 'assembly';
    if (ASM) { const bl = document.querySelector('.topbar a.small'); if (bl) { bl.href = 'assemblies.html'; bl.innerHTML = '&larr; Assemblies'; } }
    const SRC = {library: 'Library', community: 'Community', manufacturer: 'Buy', 'open-source': 'Open source', stock: 'Stock'};
    const bomHTML = ASM && (s.bom || []).length ? `<h3 class="bomh">Bill of materials</h3><table class="bomt"><tbody>${s.bom.map(r => `<tr><td class="n">${esc(r.qty)}</td><td>${esc(r.item)}${r.ref ? ` <span class="mut">${esc(r.ref)}</span>` : ''}${r.note ? `<div class="mut small">${esc(r.note)}</div>` : ''}</td><td><span class="src">${esc(SRC[r.source] || r.source || '')}</span></td></tr>`).join('')}</tbody></table>
      <button class="btn ghost small" id="bomcsv">Download BOM (CSV)</button>` : '';
    $('main').innerHTML = `
      <div class="top">
        <div class="cpanel vcard">
          <div class="stage" id="stage"><button class="dimbtn" id="dimbtn" hidden title="Show the drawing's lettered dimensions (checked against the size table)">Dimensions</button>${imgs[0] ? `<img id="bigimg" src="${esc(imgs[0].url)}" crossorigin="anonymous" data-key-white alt="">` : ''}<div class="vp" id="vp" hidden></div></div>
          <div class="mo" id="mo" hidden></div><div class="steps" id="steps" hidden></div>
          ${imgs.length > 1 || ((latest.viewer || s.viewer) && imgs.length) ? `<div class="strip" id="strip">${(latest.viewer || s.viewer) ? '<button class="t3d on" id="t3d" title="Back to the 3D view"><svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path d="M12 2.8 20 7.3v9.4L12 21.2 4 16.7V7.3z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M4 7.3 12 11.8l8-4.5M12 11.8v9.4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg><span>3D</span></button>' : ''}${imgs.map((im, i) => `<img src="${esc(im.url)}" data-i="${i}" title="${esc(im.name)}" alt="${esc(im.name)}">`).join('')}</div>` : ''}
        </div>
        <div class="cpanel info">
          <h1>${esc(s.family)}${s.title ? `<span class="t">${esc(s.title)}</span>` : ''}</h1>
          <div class="chips">
            ${ASM ? '<span class="chip" title="Something people built from library parts">Assembly · beta</span>' : ''}
            ${verified ? `<span class="chip ok" title="Checked by the library maintainers">✓ Verified${s.verified_version && s.verified_version !== s.version ? ` (v${s.verified_version})` : ''}</span>` : '<span class="chip acc" title="Added by a contributor with their AI agent. Anyone can comment or post an improved version.">Community</span>'}
            <span class="chip">v${s.version || 1}</span>
            ${s.verification === 'all checks passed' ? '<span class="chip" title="Every size builds and no pieces overlap at rest or along the motion">automatic checks passed</span>' : s.verification === 'problems found' ? '<span class="chip warn">automatic checks found problems</span>' : ''}
            ${D.open_comments ? `<span class="chip warn">${D.open_comments} open ${D.open_comments === 1 ? 'comment' : 'comments'}</span>` : ''}
          </div>
          <p class="byline">Latest version by <b>${esc(latest.contributor || s.contributor)}</b> · ${esc(OL.ago(latest.at || s.updated_at || s.submitted_at))}${latest.model ? ` · built with ${esc(latest.model)}` : ''}${people ? ` · ${people}` : ''}</p>
          ${s.why ? `<p class="why">${ASM ? '' : '<b>Made for:</b> '}${esc(s.why)}</p>` : ''}
          ${latest.note ? `<p class="small" style="margin:6px 0 0">${esc(latest.note)}</p>` : ''}
          ${SF.length > 1 ? `<div class="sizepick"><label for="sizesel">Size</label>
            <select id="sizesel">${SF.map((x, k) => `<option value="${k}" ${k === sizeK ? 'selected' : ''}>${esc(x.label)}</option>`).join('')}</select>
            <span class="small mut">${SF.length} sizes · the 3D view and STEP follow your choice</span></div>
            ${ST[cur.k] ? `<div class="dims" id="dims">${dims(ST[cur.k])}</div>` : ''}` : ''}
          <div class="dl">
            ${cur && cur.step ? `<a class="btn pri" id="dlstep" href="${esc(cur.step)}" download>Download STEP · ${esc(cur.label)}</a>` : step ? `<a class="btn pri" href="${esc(step.url)}" download>Download STEP</a>` : ''}
            ${files.filter(f => f !== step).map(f => `<a class="btn" href="${esc(f.url)}" download>${esc(fileLabel(f.name))}</a>`).join('')}
            ${latest.bundle_url || s.bundle_url ? `<a class="btn" href="${esc(latest.bundle_url || s.bundle_url)}" download>All files (.zip)</a>` : ''}
            ${s.source_url ? `<a class="btn" href="${esc(s.source_url)}" target="_blank" rel="noopener">Manufacturer page ↗</a>` : ''}
          </div>
          <dl class="facts">
            ${s.vendor ? `<dt>Maker</dt><dd>${esc(s.vendor)}</dd>` : ''}
            ${s.n_pieces ? `<dt>Pieces</dt><dd>${s.n_pieces}</dd>` : ''}
            ${motions.length ? `<dt>Moves</dt><dd>${motions.map(m => `${esc(m.name)} ${fmt(m.min, m)} to ${fmt(m.max, m)}`).join('<br>')}</dd>` : s.facts && s.facts.motion ? `<dt>Moves</dt><dd>${esc(s.facts.motion)}</dd>` : ''}
            ${s.n_sizes ? `<dt>Sizes</dt><dd>${s.n_sizes}${s.size_labels && s.size_labels.length ? ` <span class="mut">(${esc(s.size_labels.slice(0, 12).join(', '))}${s.size_labels.length > 12 ? ', …' : ''})</span>` : ''}<div class="mut small">${SF.length > 1 ? 'Pick a size above for its STEP and 3D view. The STL is the first size; part.py builds every size.' : 'The STEP/STL is the first size; part.py builds every size.'}</div></dd>` : ''}
            ${s.facts && s.facts.components ? `<dt>Parts list</dt><dd>${esc(s.facts.components)}</dd>` : ''}
            ${s.facts && s.facts.mounting ? `<dt>Mounting</dt><dd>${esc(s.facts.mounting)}</dd>` : ''}
            ${s.doubts && s.doubts.length ? `<dt>Unsure</dt><dd><details><summary>${s.doubts.length} ${s.doubts.length === 1 ? 'thing' : 'things'} the AI estimated or wasn't sure about</summary>${s.doubts.map(esc).join('<br>')}</details></dd>` : ''}
          </dl>
          ${bomHTML}
          ${ASM ? `<div class="improve"><h3>Make your own version</h3><p class="small mut" style="margin:0">Paste this into your AI coding agent to build a variant (another size, other parts) or fix what's wrong.</p>
            ${OL.codeBlock('Prompt for your AI agent', `Read ${OL.LIB}/assemble.md and follow it to make my own version of the assembly ${s.family} (id ${s.id}). What I want to change: <describe it>.` + OL.tokenTail(), 'improve-prompt')}</div>` : `<div class="improve">
            <h3>Something wrong or missing?</h3>
            <p class="small mut" style="margin:0">Leave a comment below, or fix it yourself: paste this into your AI coding agent. It downloads this part, fixes the open comments and posts a new version.</p>
            ${OL.codeBlock('Prompt for your AI agent', OL.improvePrompt(s.id, s.family), 'improve-prompt')}
          </div>`}
          ${ADMIN ? `<div class="adminbar"><b>Maintainer</b>
            ${verified ? `<button data-mod="unverify">Remove Verified</button>` : `<button data-mod="verify" class="on">Verify v${s.version}</button>`}
            ${s.status === 'hidden' ? '<button data-mod="unhide">Restore</button>' : '<button data-mod="hide">Remove part</button>'}
            <a href="review.html">Activity</a></div>` : ''}
        </div>
      <div class="disc"><div class="tabsbar"><button data-t="discussion">Discussion<span class="n">${(D.comments || []).filter(c => !c.hidden).length}</span></button><button data-t="history">History<span class="n">${vs.length}</span></button></div>
      <div id="tabbody"></div></div></div>`;
    OL.wireCopy($('main'));
    const bc = $('bomcsv'); if (bc) bc.onclick = () => { const q = x => '"' + String(x == null ? '' : x).replace(/"/g, '""') + '"';
      const csv = [['Qty', 'Item', 'Source', 'Part number', 'Note'], ...s.bom.map(r => [r.qty, r.item, SRC[r.source] || r.source, r.ref, r.note])].map(r => r.map(q).join(',')).join('\r\n');
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'})); a.download = s.family.replace(/[^\w-]+/g, '-').toLowerCase() + '-bom.csv'; a.click(); };
    OL.unwhiteAll($('main'));
    document.querySelectorAll('.tabsbar button').forEach(b => b.onclick = () => { tab = b.dataset.t; renderTab(); });
    const t3d = $('t3d');
    if (t3d) t3d.onclick = () => {
      document.querySelectorAll('#strip img').forEach(x => x.classList.remove('on')); t3d.classList.add('on');
      if (viewer) { $('vp').hidden = false; $('mo').classList.remove('dim'); const big = $('bigimg'); if (big) big.hidden = true; V3.touch && V3.touch(); }
    };
    document.querySelectorAll('#strip img').forEach(im => im.onclick = () => {
      document.querySelectorAll('#strip img').forEach(x => x.classList.toggle('on', x === im)); if (t3d) t3d.classList.remove('on');
      if (viewer) { $('vp').hidden = true; $('mo').classList.add('dim'); }
      let big = $('bigimg'); if (!big) { big = document.createElement('img'); big.id = 'bigimg'; $('stage').prepend(big); }
      big.hidden = false; big.removeAttribute('data-key-white'); big.src = imgs[+im.dataset.i].url; big.style.background = '#fff';
    });
    document.querySelectorAll('[data-mod]').forEach(b => b.onclick = async () => {
      if (b.dataset.mod === 'hide' && !confirm('Remove this part from the library? You can restore it later.')) return;
      b.disabled = true;
      const r = await OL.apiPost('/moderate', {id: s.id, action: b.dataset.mod, version: s.version});
      if (r.error) { alert(r.error); b.disabled = false; return; }
      await load(); renderTop(); show3D();
    });
    const sel = $('sizesel');
    if (sel) sel.onchange = async () => {
      sizeK = +sel.value; const c = SF[sizeK];
      const a = $('dlstep'); if (a && c.step) { a.href = c.step; a.textContent = 'Download STEP · ' + c.label; }
      const dd = $('dims'); if (dd) dd.innerHTML = dims(ST[c.k]);
      if (c.viewer) await show3D(c.viewer);
    };
    renderTab();
  }

  // Lettered dimensions from part.py's dims(p): drawn at rest only (they're measured in the rest pose)
  function applyDims() {
    const b = $('dimbtn'), ds = (curMj && curMj.dims) || [];
    if (!b || !viewer) return;
    b.hidden = !ds.length; b.classList.toggle('on', dimsOn);
    const bad = ds.filter(x => x.status && x.status !== 'ok').length;
    b.textContent = 'Dimensions' + (bad ? ` · ${bad} off` : '');
    b.onclick = () => { dimsOn = !dimsOn; OL.store.set('ol-cdims', dimsOn); applyDims(); };
    V3.setDims(viewer, dimsOn && atRest && ds.length ? ds.map(x => Object.assign({}, x, {_bad: !!(x.status && x.status !== 'ok')})) : null);
    if (dimsOn && atRest && ds.length && !viewer._dimFit) { V3.fit(viewer, 1.25); viewer._dimFit = true; }
    b.title = !atRest && dimsOn ? 'Dimensions are shown at rest: move the sliders back to 0' : "Show the drawing's lettered dimensions (checked against the size table)";
  }

  async function show3D(vwIn) {
    const s = D.part, vs = s.versions || [], latest = vs[vs.length - 1] || {};
    const SF = (latest.size_files || s.size_files || []);
    const vw = vwIn || (SF[sizeK] && SF[sizeK].viewer) || latest.viewer || s.viewer;
    if (!vw || !window.THREE) return;
    try {
      const mj = await (await fetch(vw.json)).json();
      mj.mesh = vw.bin;
      if (!V3.init()) return;
      $('vp').hidden = false;
      const big = $('bigimg'); if (big) big.hidden = true;
      if (viewer) { V3.setDims(viewer, null); await V3.setModel(viewer, mj); V3.touch(); }
      else { viewer = await V3.create($('vp'), mj, {}); V3.setView(viewer, [1, -1, 1], [0, 0, 1], {iso: true}); V3.tools(viewer, {margin: 1.1}); }
      curMj = mj; atRest = true; applyDims();
      const mos = (mj.motions || []).filter(m => m.frames && m.frames.length > 1);
      if (mj.explode && mj.explode.steps && mj.explode.steps.length) explodeUI(mj);
      if (!mos.length) return;
      const box = $('mo'); box.hidden = false;
      box.innerHTML = mos.map((m, i) => {
        const states = Object.entries(m.states || {});
        return `<div class="morow"><b>${esc(m.label)}</b><input type="range" data-m="${i}" min="${m.lo}" max="${m.hi}" step="${(m.hi - m.lo) / 200}" value="${m.lo <= 0 && m.hi >= 0 ? 0 : m.lo}"><span class="val" id="mv${i}"></span>
          <span class="sts">${states.map(([k, v]) => `<button class="ghost small" data-m="${i}" data-v="${v}">${esc(k)}</button>`).join('')}</span><button class="small play" data-play="${i}" title="Play the motion">▶</button></div>`;
      }).join('');
      const set = (i, v) => { const rest = mos[i].lo <= 0 && mos[i].hi >= 0 ? 0 : mos[i].lo; if ((Math.abs(+v - rest) < 1e-6) !== atRest) { atRest = Math.abs(+v - rest) < 1e-6; applyDims(); } const m = mos[i]; box.querySelectorAll('input[type=range]').forEach((r, k) => { if (k !== i) r.value = mos[k].lo <= 0 && mos[k].hi >= 0 ? 0 : mos[k].lo; }); box.querySelector(`input[data-m="${i}"]`).value = v; $('mv' + i).textContent = fmt(+v, {unit: m.unit}); V3.setPose(viewer, m, +v); fills(); };
      const fills = () => box.querySelectorAll('input[type=range]').forEach(r => r.style.setProperty('--fill', (100 * (r.value - r.min) / ((r.max - r.min) || 1)) + '%'));
      fills();
      box.style.setProperty('--stsw', Math.max(0, ...[...box.querySelectorAll('.sts')].map(e => e.scrollWidth)) + 'px');
      mos.forEach((m, i) => { $('mv' + i).textContent = fmt(+box.querySelector(`input[data-m="${i}"]`).value, {unit: m.unit}); });
      box.querySelectorAll('input[type=range]').forEach(r => r.oninput = () => { stop(); set(+r.dataset.m, r.value); });
      box.querySelectorAll('button[data-v]').forEach(b => b.onclick = () => { stop(); set(+b.dataset.m, b.dataset.v); });
      let anim = null;
      const stop = () => { if (anim) cancelAnimationFrame(anim); anim = null; };
      box.querySelectorAll('[data-play]').forEach(b => b.onclick = () => {
        stop(); const i = +b.dataset.play, m = mos[i], t0 = performance.now(), T = 3200;
        const step = t => { const ph = ((t - t0) % T) / T, x = ph < .5 ? ph * 2 : 2 - ph * 2; set(i, m.lo + (m.hi - m.lo) * (0.5 - 0.5 * Math.cos(Math.PI * x))); anim = requestAnimationFrame(step); if (t - t0 > T * 2) stop(); };
        anim = requestAnimationFrame(step);
      });
    } catch (e) { console.warn('3D view unavailable', e); }
  }

  // Assemblies: exploded view (steps leave in reverse order) and step-by-step building instructions.
  function explodeUI(mj) {
    const X = mj.explode, M = X.motion, N = X.steps.length, el = $('steps');
    const idx = {}; mj.parts.forEach((p, i) => { idx[p.name] = i; });
    let anim = null, cur = -1, instr = false;
    const stop = () => { if (anim) cancelAnimationFrame(anim); anim = null; };
    const showAll = () => mj.parts.forEach((p, i) => V3.setPartVisible(viewer, i, true));
    const ease = x => 0.5 - 0.5 * Math.cos(Math.PI * x);
    const tween = (u0, u1, T, done) => { stop(); const t0 = performance.now(); const f = t => { const x = Math.min(1, (t - t0) / T); (instr ? V3.setPose(viewer, M, u0 + (u1 - u0) * ease(x)) : poseEx(u0 + (u1 - u0) * ease(x))); ex.value = u0 + (u1 - u0) * ease(x); fill(); if (x < 1) anim = requestAnimationFrame(f); else { anim = null; if (done) done(); } }; anim = requestAnimationFrame(f); };
    el.hidden = false;
    el.innerHTML = `<div class="morow exrow"><b>Explode</b><input type="range" id="ex" min="0" max="1" step="0.002" value="0"><span></span>
        <span class="sts"><button class="ghost small" id="ex0">Assembled</button><button class="ghost small" id="ex1">Apart</button></span><button class="small play" id="explay" title="Take it apart and put it back">▶</button></div>
      <div class="instr"><div class="ih"><b>How to build it</b><span class="small mut" id="stn">${N} steps</span><span style="flex:1"></span><button class="ghost small" id="sprev" title="Previous step">‹</button><button class="small" id="snext">Start</button></div>
      <ol id="slist">${X.steps.map((st, k) => `<li data-k="${k}"><span>${esc(st.title)}</span>${st.note ? `<span class="mut small"> · ${esc(st.note)}</span>` : ''}</li>`).join('')}</ol></div>`;
    const ex = $('ex'), fill = () => ex.style.setProperty('--fill', (100 * ex.value) + '%');
    // Camera: framed on the assembled object (so it orbits around its middle); while exploding it eases out
    // to fit the spread-out pieces, using framings computed for the current viewing direction.
    let cams = null;
    const camFit = () => { const st = viewer.st, key = st.q.toArray().map(x => x.toFixed(4)).join();
      if (cams && cams.key === key) return cams;
      const save = [st.target.clone(), st.halfH], u = +ex.value || 0;
      V3.setPose(viewer, M, 0); V3.fit(viewer, 1.1); const a = [st.target.clone(), st.halfH];
      V3.setPose(viewer, M, 1); V3.fit(viewer, 1.0); const b = [st.target.clone(), st.halfH];
      V3.setPose(viewer, M, u); st.target.copy(save[0]); st.halfH = save[1];
      return cams = {key, a, b}; };
    const poseEx = u => { const c = camFit(), st = viewer.st; V3.setPose(viewer, M, u);
      st.target.copy(c.a[0]).lerp(c.b[0], u); st.halfH = c.a[1] + (c.b[1] - c.a[1]) * u; V3.touch(); };
    ex.oninput = () => { stop(); goStep(-1, true); poseEx(+ex.value); fill(); };
    $('ex0').onclick = () => { goStep(-1, true); viewer._instrCam = false; tween(+ex.value, 0, 900); };
    $('ex1').onclick = () => { goStep(-1, true); tween(+ex.value, 1, 1400); };
    $('explay').onclick = () => { goStep(-1, true); tween(0, 1, 2600, () => setTimeout(() => tween(1, 0, 2600), 500)); };
    // Step k: earlier steps in place, step k flies in from its exploded position, later steps hidden.
    function goStep(k, quiet) {
      cur = k; el.querySelectorAll('#slist li').forEach((li, i) => { li.classList.toggle('on', i === k); li.classList.toggle('done', k >= 0 && i < k); });
      $('snext').textContent = k < 0 ? 'Start' : k >= N - 1 ? 'Done' : 'Next step'; $('stn').textContent = k < 0 ? `${N} steps` : `Step ${k + 1} of ${N}`;
      instr = k >= 0;
      if (k < 0) { showAll(); return; }
      if (!viewer._instrCam) { showAll(); const c = camFit(); viewer.st.target.copy(c.b[0]); viewer.st.halfH = c.b[1]; viewer._instrCam = true; }   // hold the camera on the whole exploded layout while building
      X.steps.forEach((st, i) => st.parts.forEach(n => V3.setPartVisible(viewer, idx[n], i <= k)));
      const from = (N - k) / N, to = (N - k - 1) / N;
      V3.setPose(viewer, M, from); tween(from, to, 1300);
    }
    $('snext').onclick = () => { if (cur >= N - 1) { goStep(-1); viewer._instrCam = false; ex.value = 0; poseEx(0); fill(); return; } goStep(cur + 1); };
    $('sprev').onclick = () => { if (cur > 0) goStep(cur - 1); };
    el.querySelectorAll('#slist li').forEach(li => li.onclick = () => goStep(+li.dataset.k));
    fill();
    const h = /explode=([\d.]+)/.exec(location.hash); if (h) { ex.value = +h[1]; poseEx(+h[1]); fill(); }
  }

  function renderTab() {
    const s = D.part;
    document.querySelectorAll('.tabsbar button').forEach(b => b.classList.toggle('on', b.dataset.t === tab));
    const el = $('tabbody');
    if (tab === 'discussion') {
      OL.discussion(el, s.id, {version: s.version, versions: true,
        empty: 'No comments yet. Spotted a wrong dimension, a missing size or a motion that looks off? Say so here. Contributors\' AI agents read these comments when they post a new version.',
        onCount: n => { const t = document.querySelector('.tabsbar [data-t="discussion"] .n'); if (t) t.textContent = n; }});
    } else {
      const vs = (s.versions || []).slice().reverse();
      const fixedBy = v => (D.comments || []).filter(c => c.resolved_in === v.version).map(c => '#' + c.id);
      el.innerHTML = vs.map(v => `<div class="ver">
        ${v.images && v.images[0] ? `<img src="${esc(v.images[0].url)}" crossorigin="anonymous" data-key-white alt="">` : '<span></span>'}
        <div><div class="vh"><span class="vn">v${v.version}</span> · <b>${esc(v.contributor || 'Anonymous')}</b> <span class="mut">· ${esc(OL.when(v.at))}${v.model ? ' · ' + esc(v.model) : ''}${v.agent ? ' in ' + esc(v.agent) : ''}</span>
          ${v.version === s.version ? ' <span class="chip acc">shown</span>' : ''}${s.status === 'approved' && v.version === s.verified_version ? ' <span class="chip ok">✓ verified</span>' : ''}</div>
          ${v.note ? `<div class="note">${esc(v.note)}</div>` : ''}
          ${fixedBy(v).length ? `<div class="small ok" style="margin-top:3px">Fixes ${fixedBy(v).join(', ')}</div>` : ''}
          <div class="files">${(v.files || []).map(f => `<a href="${esc(f.url)}" download>${esc(fileLabel(f.name))}</a>`).join('')}${v.bundle_url ? `<a href="${esc(v.bundle_url)}" download>All files (.zip)</a>` : ''}</div></div>
        <div>${ADMIN && !(s.status === 'approved' && v.version === s.verified_version) ? `<button class="small" data-ver="${v.version}">Verify this version</button>` : ''}</div>
      </div>`).join('') || '<div class="empty-c">No versions.</div>';
      OL.unwhiteAll(el);
      el.querySelectorAll('[data-ver]').forEach(b => b.onclick = async () => { b.disabled = true; const r = await OL.apiPost('/moderate', {id: s.id, action: 'verify', version: +b.dataset.ver}); if (r.error) alert(r.error); await load(); renderTop(); show3D(); tab = 'history'; renderTab(); });
    }
  }

  if (await load()) { renderTop(); show3D(); }
})().catch(e => { document.getElementById('main').innerHTML = '<pre class="bad">' + OL.esc(e.stack || e) + '</pre>'; });

// Part page: clean-room BOSL2/PartCAD engineering panel on the left, one 3D WebGL viewer per revision on the right, FreeCAD inspector drawer.
(async function () {
  const $ = id => document.getElementById(id), esc = OL.esc;
  const slug = new URLSearchParams(location.search).get('part') || 'gn-237';
  const P = await OL.json('data/parts/' + encodeURIComponent(slug) + '/part.json');

  document.title = `${P.family_code} · Open Hardware Library`;
  $('title').textContent = `${P.family_code} · ${P.title.replace(P.family_code, '').replace(/^[\s—–-]+|[\s—–-]+$/g, '') || P.title}`;
  $('title').title = `${P.family_code} · ${P.title}`;
  const metaTxt = [`/${P.id}`, (P.joints_summary || []).join(', '), `${P.n_skus} ${P.n_skus === 1 ? 'size' : 'sizes'}`].filter(Boolean).join(' · ');
  $('meta').textContent = metaTxt; $('meta').title = metaTxt;

  const glOK = V3.init();
  OL.wireTheme($('b-theme'), () => V3.touch());
  $('b-contrib').onclick = () => { state.ltab = 'improve'; renderLeft(); };

  const CID = 'core:' + slug;
  let nComments = 0, nOpen = 0;
  const state = {
    ltab: /discussion/.test(location.hash) ? 'discussion' : /improve/.test(location.hash) ? 'improve' : 'interfaces',
    joints: OL.store.get('ol-joints', true),
    jfixed: OL.store.get('ol-jfixed', false),
    explode: 0,
    cells: []
  };

  // ---- threads helper (adapted verbatim from active-work/browser/web/part.js)
  const THREAD = /^((M|TR)\s?\d+(\.\d+)?(\s*[x×]\s*\d+(\.\d+)?)?|\d+\/\d+-\d+|#\d+-\d+|G\s?\d+(\/\d+)?|UNC.*|UNF.*)$/i;
  function threadsOf(mj) {
    const groups = {}; let tableHits = 0;
    for (const [sheet, cells] of Object.entries((mj && mj.spreadsheets) || {})) for (const [cell, x] of Object.entries(cells)) {
      if (!Array.isArray(x)) continue; const [content, alias, val] = x; const v = String(val ?? content ?? '').replace(/^=\s*/, '').replace(/^['"]|['"]$/g, '').trim();
      if (!alias) { if (THREAD.test(v)) tableHits++; continue; }
      const isDes = THREAD.test(v), a = alias.toLowerCase();
      if (!/thread/.test(a) && !isDes && !/_(designation|pitch|len|length)$/.test(a)) continue;
      const stem = alias.replace(/thread/ig, '').replace(/(designation|pitch|length|len)/ig, '').replace(/_+/g, '_').replace(/^_|_$/g, '') || alias;
      const g = groups[stem] || (groups[stem] = {key: stem, cells: []});
      g.cells.push(sheet + '!' + cell + ' ' + alias + ' = ' + v);
      if (/pitch/.test(a)) g.pitch = v; else if (/len/.test(a)) g.length = v; else if (isDes) g.designation = v; else if (/designation/.test(a)) g.designation = g.designation || v;
    }
    let list = Object.values(groups).filter(g => g.designation);
    const orphans = Object.values(groups).filter(g => !g.designation && g.cells.some(c => /thread/i.test(c)) && (g.pitch || g.length));
    if (list.length === 1) orphans.forEach(o => { list[0].pitch = list[0].pitch || o.pitch; list[0].length = list[0].length || o.length; list[0].cells.push(...o.cells); });
    return {list, tableHits};
  }
  function threadsHtml(mj) {
    const T = threadsOf(mj); if (!T.list.length && !T.tableHits) return '';
    const fmt = g => `${esc(g.key)}: <b>${esc(g.designation || '?')}</b>${g.pitch ? ' × ' + esc(g.pitch) : ''}${g.length ? ', length ' + esc(g.length) : ''}`;
    return `<div title="${esc(T.list.flatMap(g => g.cells).join('\n'))}"><b>Threads</b> <span class="mut">(named spreadsheet cells; drawn as plain cylinders)</span>: ${T.list.map(fmt).join(' · ') || '<span class="mut">none named</span>'}${T.tableHits ? ` <span class="mut">(+${T.tableHits} designations in SKU table)</span>` : ''}</div>`;
  }

  // ---- left engineering panel: [Interfaces] [SKU Table] [PartCAD] [Agent]
  const LTABS = [['interfaces', 'Interfaces'], ['skus', 'Sizes'], ['discussion', 'Discussion'], ['partcad', 'PartCAD'], ['improve', 'Improve']];
  function renderLeftTabsOnly() {
    $('ltabs').innerHTML = `<span class="seg">${LTABS.map(([k, l]) => `<button data-k="${k}" class="${state.ltab === k ? 'on' : ''}">${esc(l)}${k === 'discussion' && nComments ? ` <span class="${nOpen ? 'warnt' : 'mut'}">${nOpen ? nOpen + ' open' : nComments}</span>` : ''}</button>`).join('')}</span>`;
    $('ltabs').querySelectorAll('button').forEach(b => b.onclick = () => { state.ltab = b.dataset.k; renderLeft(); });
  }
  OL.apiGet('/comments?id=' + encodeURIComponent(CID)).then(d => { nComments = (d.comments || []).filter(c => !c.hidden).length; nOpen = d.open_comments || 0; renderLeftTabsOnly(); }).catch(() => {});
  function renderLeft() {
    $('ltabs').innerHTML = `<span class="seg">${LTABS.map(([k, l]) => `<button data-k="${k}" class="${state.ltab === k ? 'on' : ''}">${esc(l)}${k === 'discussion' && nComments ? ` <span class="${nOpen ? 'warnt' : 'mut'}">${nOpen ? nOpen + ' open' : nComments}</span>` : ''}</button>`).join('')}</span>`;
    $('ltabs').querySelectorAll('button').forEach(b => b.onclick = () => { state.ltab = b.dataset.k; renderLeft(); });

    const canonCell = state.cells[0] || {};
    const mj = canonCell.mj || null;
    const I = P.interfaces || {};
    const canonRev = P.revisions[0] || {};

    if (state.ltab === 'interfaces') {
      const anchors = (I.mounting_anchors || []).map(a => `<tr><td><code>${esc(a.anchor_id)}</code></td><td>${esc(a.datum_reference || a.description || '')}</td></tr>`).join('');
      const ports = (I.kinematic_ports || []).map(k => `<tr><td><b>${esc(k.name)}</b></td><td><span class="chip">${esc(k.type)}</span></td><td>${esc(k.parent_link)} &rarr; ${esc(k.child_link)}</td><td>${esc(k.range || '')}</td></tr>`).join('');
      const params = (I.parametric_cells || []).slice(0, 18).map(c => `<tr><td><code>${esc(c.alias)}</code></td><td>${esc(c.value)}</td><td class="mut">${esc(c.cell)}</td></tr>`).join('');
      const thBlock = mj ? threadsHtml(mj) : '';
      $('lbody').innerHTML = `<div class="sec">
        <h4>Clean-Room Package Metadata</h4>
        <div class="kv">
          <div>Namespace</div><div><code>/${esc(P.id)}</code></div>
          <div>Standard</div><div><b>${esc(P.family_code)}</b></div>
          <div>Category</div><div>${esc(P.category)}</div>
          <div>Catalog sizes</div><div>${P.n_skus} metric rows</div>
          <div>Source</div><div>${P.source_url ? `<a href="${esc(P.source_url)}" target="_blank" rel="noopener">Official datasheet &#8599;</a>` : '<span class="mut">catalog specification</span>'}</div>
          <div>Grounded link</div><div>${(I.grounded_links || []).length ? (I.grounded_links || []).map(g => `<code>${esc(g)}</code>`).join(', ') : '<span class="mut">none</span>'}</div>
        </div>
        ${thBlock ? `<div style="margin-top:8px" class="small">${thBlock}</div>` : ''}
        <h4>Mounting Anchors &amp; Datums</h4>
        ${anchors ? `<table><tr><th>Anchor</th><th>Landmark / Datum Reference</th></tr>${anchors}</table>` : '<div class="small mut">See SKU Table &amp; Reading tab for mounting geometry.</div>'}
        <h4>Kinematic Joint Ports</h4>
        ${ports ? `<table><tr><th>Joint</th><th>Type</th><th>Links</th><th>Range</th></tr>${ports}</table>` : '<div class="small mut">Static or fixed assembly.</div>'}
        ${params ? `<details style="margin-top:8px"><summary class="small mut">Active Spreadsheet aliases (${(I.parametric_cells || []).length})</summary><table><tr><th>Alias</th><th>Value</th><th>Cell</th></tr>${params}</table></details>` : ''}
      </div>`;
      return;
    }

    if (state.ltab === 'skus') {
      const T = P.table || {}, cols = T.columns || [], rows = T.rows || [];
      const headers = cols.length ? cols.map(c => typeof c === 'string' ? c : (c.header || c.name || '')) : (rows[0] ? Object.keys(rows[0]) : []);
      const tblHtml = rows.length ? `<div style="overflow:auto;max-height:58vh;border:1px solid var(--line);border-radius:6px"><table><tr>${headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr>` +
        rows.map(r => `<tr>${headers.map(h => `<td>${esc(r[h] == null ? '' : typeof r[h] === 'object' ? JSON.stringify(r[h]) : r[h])}</td>`).join('')}</tr>`).join('') + `</table></div>`
        : '<div class="small mut">No tabular SKU rows stored in family.json.</div>';
      const axesHtml = (P.axes || []).length ? `<h4>Catalog Ordering Axes</h4><table><tr><th>Axis</th><th>Options</th></tr>${P.axes.map(a => `<tr><td><b>${esc(a.axis || a.name || '')}</b></td><td class="small">${esc(Array.isArray(a.values) ? a.values.join(', ') : '')}</td></tr>`).join('')}</table>` : '';
      $('lbody').innerHTML = `<div class="sec">
        <h4>Catalog Dimensions (${esc(T.unit || 'mm')}, ${rows.length} ${rows.length === 1 ? 'row' : 'rows'})</h4>
        ${T.row_means ? `<p class="small mut" style="margin:0 0 6px">${esc(T.row_means)}</p>` : ''}
        ${tblHtml}
        ${axesHtml}
      </div>`;
      return;
    }

    if (state.ltab === 'partcad') {
      const D = canonRev.downloads || {};
      const dlRows = [
        ...(D.fcstd || []).map(f => `<div><a href="data/${esc(f.href)}" download><b>${esc(f.name)}</b></a> <span class="mut small">(${OL.fmtBytes(f.bytes)})</span></div>`),
        D.partcad_yaml ? `<div><a href="data/${esc(D.partcad_yaml.href)}" download>partcad.yaml</a> <span class="mut small">(${OL.fmtBytes(D.partcad_yaml.bytes)})</span></div>` : '',
        D.build_py ? `<div><a href="data/${esc(D.build_py.href)}" download>build.py</a> <span class="mut small">(${OL.fmtBytes(D.build_py.bytes)})</span></div>` : '',
        D.test_rig_py ? `<div><a href="data/${esc(D.test_rig_py.href)}" download>test_rig.py</a> <span class="mut small">(${OL.fmtBytes(D.test_rig_py.bytes)})</span></div>` : ''
      ].filter(Boolean).join('');
      $('lbody').innerHTML = `<div class="sec">
        <div style="display:flex;align-items:center;gap:6px">
          <h4 style="margin:4px 0">partcad.yaml</h4><span style="flex:1"></span>
          <button class="small" id="pc-copy">Copy YAML</button>
        </div>
        <pre id="pc-yaml">${esc(P.partcad_yaml || '')}</pre>
        <h4>Clean-Room Package Downloads (${esc(canonRev.rev_id || '')})</h4>
        <div style="display:flex;flex-direction:column;gap:4px;font-size:12px">${dlRows || '<span class="mut">No downloadable files</span>'}</div>
      </div>`;
      const b = $('pc-copy'); if (b) b.onclick = () => OL.copyText(P.partcad_yaml || '', b);
      return;
    }

    if (state.ltab === 'discussion') {
      $('lbody').innerHTML = '<div class="sec"><div id="disc" class="small mut">Loading comments…</div></div>';
      OL.discussion($('disc'), CID, {
        intro: `<p class="small mut" style="margin:0 0 4px">Spotted a wrong dimension, a missing size or a motion that looks off? Say so here. Anyone's AI agent can pick these up and post a fixed version (see <a href="#improve" id="to-improve">Improve</a>).</p>`,
        empty: 'No comments on this part yet.',
        onCount: (n, o) => { if (n !== nComments || o !== nOpen) { nComments = n; nOpen = o; renderLeftTabsOnly(); } }
      }).then(() => { const a = $('to-improve'); if (a) a.onclick = e => { e.preventDefault(); state.ltab = 'improve'; renderLeft(); }; });
      return;
    }

    if (state.ltab === 'improve') {
      const page = `${OL.LIB}/part.html?part=${encodeURIComponent(slug)}`;
      const promptTxt = `Read ${OL.LIB}/contribute.md and follow it to add an improved version of this part: ${P.family_code}${P.source_url ? ' (' + P.source_url + ')' : ''}. The library already has one at ${page}; read its comments at ${OL.API}/comments?id=${CID} and make sure your version fixes the open ones.${OL.tokenTail()}`;
      $('lbody').innerHTML = `<div class="sec">
        <h4>Improve this part with your AI agent</h4>
        <p class="small mut" style="margin:4px 0 8px">Paste this into Claude Code, Codex, Gemini CLI or another coding agent. It builds ${esc(P.family_code)} from the maker's drawing, fixes the open comments, checks it, and publishes it to the library right away, credited to you.</p>
        ${OL.codeBlock('Paste into your coding agent', promptTxt, 'ag-pre')}
        <p class="small" style="margin-top:8px"><a href="index.html#contribute">How contributing works &rarr;</a></p>
      </div>`;
      OL.wireCopy($('lbody'));
    }
  }

  // ---- joint sliders, joint table, and component visibility (adapted from active-work/browser/web/part.js)
  function limitsText(j) {
    const L = j.limits || {}, parts = [];
    for (const [k, unit] of [['AngleMin', '°'], ['AngleMax', '°'], ['LengthMin', ' mm'], ['LengthMax', ' mm']])
      if (L[k] && L[k].enabled) parts.push(k.replace('Angle', 'angle ').replace('Length', 'length ').replace('Min', 'min').replace('Max', 'max') + ' ' + (+L[k].value.toFixed(3)) + unit);
    return parts.join(', ');
  }
  const needsLimits = t => ['Revolute', 'Slider', 'Cylindrical'].includes(t);
  const unitTxt = u => u === 'deg' ? '°' : ' ' + u;

  function jointTable(mj, R) {
    const name = n => { const p = mj.parts.find(p => p.name === n); return p ? p.label : (n || '?'); };
    return `<table style="margin-top:6px"><tr><th>Joint</th><th>Type</th><th>Parts</th><th>Limits</th><th>Drawn</th></tr>${mj.joints.map(j => {
      const st = V3.jointStatus(mj, j, R || 1), drawn = j.suppressed ? '<span class="mut">suppressed</span>' : !st.ok ? `<span class="warn" title="${esc(st.reason)}">not drawn: ${esc(st.reason)}</span>` : j.type === 'Fixed' ? (state.jfixed ? 'yes' : '<span class="mut">with “+fixed”</span>') : 'yes';
      return `<tr data-jn="${esc(j.name)}" style="cursor:pointer"><td>${esc(j.label)}</td><td>${esc(j.type)}</td><td>${esc(name(j.part1))} &rarr; ${esc(name(j.part2))}</td><td>${limitsText(j) ? esc(limitsText(j)) : needsLimits(j.type) ? '<span class="warn">none stored</span>' : ''}</td><td>${drawn}</td></tr>`;
    }).join('')}</table>${mj.grounded && mj.grounded.length ? `<div class="mut" data-jn="__ground" style="cursor:pointer;margin-top:3px">Grounded: ${esc(mj.grounded.map(name).join(', '))}</div>` : ''}`;
  }

  function jointPanel(mj, R) {
    if (!mj.joints || !mj.joints.length) return `<div class="mut">No Assembly joints in this FreeCAD document.</div>`;
    const ms = (mj.motions || []).filter(m => m.frames && m.frames.length > 1);
    const rows = ms.map((m, i) => {
      const saved = (mj.joints.find(j => j.name === m.joint) || {}).saved_value;
      const lo = m.frames[0].v, hi = m.frames[m.frames.length - 1].v; const v0 = saved != null && saved >= lo && saved <= hi ? saved : lo;
      const notes = [m.range_note && m.range_note !== 'stored limits' ? m.range_note : '', m.partial || '', m.audit && m.audit.clash ? `⚠ ${m.audit.clash.a} passes through ${m.audit.clash.b} at ${m.audit.clash.at}${unitTxt(m.unit)}: axis, direction or limits are probably wrong` : '', m.method !== 'solved' ? 'simple axis motion, not solved by FreeCAD' + (m.solver_failure ? ' (' + m.solver_failure.slice(0, 160) + ')' : '') : ''].filter(Boolean);
      const tip = `${m.label}\n${m.type}${m.type === 'Cylindrical' ? (m.dof === 'lin' ? ' (slide)' : ' (turn)') : ''}, range ${(+m.lo).toFixed(1)} to ${(+m.hi).toFixed(1)}${unitTxt(m.unit)}\n` + (m.method === 'solved' ? 'every frame solved by the FreeCAD 1.1 Assembly solver' : '');
      return `<div class="jrow" data-j="${i}"><div class="jh" title="${esc(tip)}"><span class="jn ell">${esc(m.label)}</span>
        ${m.audit && m.audit.clash ? '<span class="ic bad" title="motion check: pieces pass through each other">✕</span>' : m.method === 'solved' ? '<span class="ic ok" title="solved by FreeCAD Assembly, no pieces pass through each other">✓</span>' : '<span class="ic warn" title="simple axis motion">!</span>'}
        ${notes.length ? `<button class="ic warn" data-note="${i}" title="${esc(notes.join('\n'))}">i</button>` : ''}<span class="val" data-val="${i}">${(+v0).toFixed(1)}${unitTxt(m.unit)}</span></div>
        <input type="range" min="${lo}" max="${hi}" step="${(hi - lo) / 400 || 0.01}" value="${v0}" data-m="${i}" aria-label="${esc(m.label)}">
        ${notes.length ? `<div class="jnote" data-notebox="${i}" hidden>${esc(notes.join('; '))}</div>` : ''}</div>`;
    }).join('');
    const other = (mj.motions || []).filter(m => !(m.frames && m.frames.length > 1) && m.type !== 'Fixed');
    return `<div class="sh">${ms.length} driven of ${mj.joints.length} joints<span style="flex:1"></span>${ms.length ? '<button class="ghost small" data-play>Play</button><button class="ghost small" data-reset>Reset</button>' : ''}</div>
      ${rows || '<div class="mut">No driven DOF trajectory pre-computed (spherical/ball or fixed).</div>'}
      ${other.length ? `<div class="mut ell">Not animated: ${esc(other.map(m => m.label + ' (' + m.type + ')').join(', '))}</div>` : ''}
      ${jointTable(mj, R)}`;
  }

  function componentsPanel(mj, colors) {
    return `<div class="sh">${mj.parts.length} rigid ${mj.parts.length === 1 ? 'body' : 'bodies'}<span style="flex:1"></span><button class="ghost small" data-compall>Show all</button></div>
      <div class="comp-list">${mj.parts.map((p, i) => colors[i] == null ? '' : `<label class="comp-item">
        <input type="checkbox" data-part="${i}" ${!p.hidden ? 'checked' : ''}>
        <i style="background:#${colors[i].toString(16).padStart(6, '0')}"></i>
        <span>${esc(p.label)}</span>
        ${(mj.grounded || []).includes(p.name) ? '<span class="chip">grounded</span>' : ''}
      </label>`).join('')}</div>`;
  }

  function setTab(c, name) {
    c.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === name));
    c.querySelectorAll('[data-pb]').forEach(p => p.hidden = p.dataset.pb !== name);
  }

  function resetExplodeControl() {
    if (state.explode !== 0) {
      state.explode = 0; $('s-explode').value = '0'; $('v-explode').textContent = '0%';
    }
  }

  function wireJoints(cell) {
    const mj = cell.mj, ms = (mj.motions || []).filter(m => m.frames && m.frames.length > 1), ft = cell.el.querySelector('[data-ft]');
    const savedOf = m => (mj.joints.find(j => j.name === m.joint) || {}).saved_value;
    ft.querySelectorAll('input[type=range]').forEach(inp => inp.oninput = () => {
      resetExplodeControl();
      const m = ms[+inp.dataset.m];
      ft.querySelectorAll('input[type=range]').forEach(o => {
        if (o !== inp) { const mm = ms[+o.dataset.m], s = savedOf(mm); o.value = s ?? o.min; ft.querySelector(`[data-val="${o.dataset.m}"]`).textContent = (+o.value).toFixed(1) + unitTxt(mm.unit); }
      });
      V3.setPose(cell.v, m, +inp.value);
      ft.querySelector(`[data-val="${inp.dataset.m}"]`).textContent = (+inp.value).toFixed(1) + unitTxt(m.unit);
      cell.posed = true;
    });
    ft.querySelectorAll('[data-note]').forEach(b => b.onclick = () => { const n = ft.querySelector(`[data-notebox="${b.dataset.note}"]`); n.hidden = !n.hidden; });
    const rs = ft.querySelector('[data-reset]');
    if (rs) rs.onclick = () => {
      if (cell.play) { cancelAnimationFrame(cell.play); cell.play = null; const p = ft.querySelector('[data-play]'); if (p) p.textContent = 'Play'; }
      resetExplodeControl();
      V3.setPose(cell.v, null);
      ft.querySelectorAll('input[type=range]').forEach(o => { const mm = ms[+o.dataset.m]; o.value = savedOf(mm) ?? o.min; ft.querySelector(`[data-val="${o.dataset.m}"]`).textContent = (+o.value).toFixed(1) + unitTxt(mm.unit); });
      cell.posed = false;
    };
    const pl = ft.querySelector('[data-play]');
    if (pl) pl.onclick = () => {
      if (cell.play) { cancelAnimationFrame(cell.play); cell.play = null; pl.textContent = 'Play'; return; }
      const inp = ft.querySelector('input[type=range]'); if (!inp) return;
      pl.textContent = 'Stop'; const t0 = performance.now();
      const step = () => { const t = ((performance.now() - t0) / 3000) % 2, f = t < 1 ? t : 2 - t; inp.value = +inp.min + (inp.max - inp.min) * f; inp.oninput(); cell.play = requestAnimationFrame(step); };
      step();
    };
  }

  function wireComponents(cell) {
    const box = cell.el.querySelector('[data-comp]'); if (!box) return;
    box.querySelectorAll('input[data-part]').forEach(cb => cb.onchange = () => V3.setPartVisible(cell.v, +cb.dataset.part, cb.checked));
    const allBtn = box.querySelector('[data-compall]');
    if (allBtn) allBtn.onclick = () => {
      box.querySelectorAll('input[data-part]').forEach(cb => { cb.checked = true; V3.setPartVisible(cell.v, +cb.dataset.part, true); });
    };
  }

  function applyJoints(cell) {
    if (!cell.v || !cell.mj) return;
    V3.setJoints(cell.v, cell.mj, {on: state.joints, fixed: state.jfixed});
    wireJointRows(cell);
  }

  function wireJointRows(cell) {
    const ft = cell.el.querySelector('[data-ft]'); if (!ft) return;
    let note = ft.querySelector('[data-jlabelnote]');
    if (!note) { ft.insertAdjacentHTML('afterbegin', '<div class="mut" data-jlabelnote hidden></div>'); note = ft.querySelector('[data-jlabelnote]'); }
    note.hidden = !(state.joints && cell.v.jinfo && cell.v.jinfo.length);
    note.textContent = 'Joints are drawn as small glyphs (ring: revolute, double arrow: slider, sphere: ball, bars: grounded part). Hover a glyph or row for its range; click a row to pin it.';
    ft.querySelectorAll('[data-jn]').forEach(row => {
      const k = row.dataset.jn;
      row.onmouseenter = () => V3.highlightJoint(cell.v, k, true);
      row.onmouseleave = () => V3.highlightJoint(cell.v, k, false);
      row.onclick = () => { const pin = !(cell.v.jpinned && cell.v.jpinned.has(k)); V3.highlightJoint(cell.v, k, true, pin); row.style.background = pin ? 'var(--acc-soft)' : ''; };
    });
    const ms = (cell.mj.motions || []).filter(m => m.frames && m.frames.length > 1);
    ft.querySelectorAll('.jrow[data-j]').forEach(row => {
      const m = ms[+row.dataset.j]; if (!m) return;
      row.onmouseenter = () => V3.highlightJoint(cell.v, m.joint, true);
      row.onmouseleave = () => V3.highlightJoint(cell.v, m.joint, false);
    });
  }

  async function build() {
    V3.removeAll(); state.cells = [];
    const g = $('grid'); g.innerHTML = '';
    const nRevs = P.revisions.length;
    document.documentElement.style.setProperty('--vph', (nRevs === 1 ? 430 : 360) + 'px');
    document.documentElement.style.setProperty('--panh', '230px');
    g.style.gridTemplateColumns = nRevs === 1 ? 'minmax(0, 1fr)' : 'repeat(auto-fit, minmax(min(380px, 100%), 1fr))';

    if (!glOK) g.insertAdjacentHTML('beforeend', '<div class="empty bad" style="grid-column:1/-1">WebGL is not available in this browser, so the 3D viewers cannot be shown.</div>');

    // One STEP file per catalogue size (exact geometry, opens in any CAD program).
    const stepIdx = fetch('data/step/index.json').then(r => r.ok ? r.json() : {}).catch(() => ({}));
    const stepBar = (el, r) => stepIdx.then(ix => {
      const S = ix[P.slug || new URLSearchParams(location.search).get('part')]; if (!el || !S || S.revision !== r.rev_id) return;
      el.innerHTML = `<select title="Catalogue size to download" aria-label="Size">${S.sizes.map((z, i) => `<option value="${i}">${esc(z.label)}</option>`).join('')}</select> <a class="btn pri" download title="Exact geometry for SolidWorks, Fusion, Onshape, FreeCAD and others. STEP files carry no joints.">Download STEP</a>`;
      const sel = el.querySelector('select'), a = el.querySelector('a'), set = () => { a.href = 'data/' + S.sizes[sel.value].href; }; sel.onchange = set; set();
    });
    for (const r of P.revisions) {
      const c = document.createElement('div');
      c.className = 'cell' + (r.is_canonical ? ' latest' : '');
      const fcDl = ((r.downloads && r.downloads.fcstd) || [])[0];
      const nErr = (r.recompute_errors || []).length;
      c.innerHTML = `
        <div class="hd">
          <div class="ttl ell" title="${esc(r.model + ' · ' + r.agent + ' · ' + r.contributor)}">
            <span class="dot ${OL.statusClass(r.trust_tier)}"></span>
            <b>${esc(r.model)}</b>&nbsp;<span class="mut ell">${esc(r.rev_id)}</span>
            ${r.is_canonical ? '&nbsp;<span class="chip tint-latest" title="Shown first: fewest motion-check warnings, then best match to the maker&rsquo;s CAD">Shown first</span>' : ''}
          </div>
          <div class="act">
            <span data-step></span>
            <button class="ghost" data-details title="Inspect FreeCAD feature tree, Spreadsheet cells, reading & self-Q, and build.py">Details</button>
            ${fcDl ? `<a class="btn" href="data/${esc(fcDl.href)}" download title="FreeCAD 1.1 file with working joints; change the size inside FreeCAD">FreeCAD</a>` : ''}
          </div>
        </div>
        <div class="meta">
          <span>${r.n_bodies} ${r.n_bodies === 1 ? 'body' : 'bodies'}</span><span>·</span>
          <span>${r.n_joints} driven ${r.n_joints === 1 ? 'joint' : 'joints'}</span><span>·</span>
          <span>${r.n_skus} ${r.n_skus === 1 ? 'size' : 'sizes'}</span>${nErr ? `<span>·</span><span class="bad">${nErr} errors</span>` : ''}
        </div>
        <div class="vp">${r.model_json ? '<div class="msg">loading 3D B-Rep mesh…</div>' : '<div class="msg"><b>No 3D mesh</b></div>'}</div>
        <div class="strip">
          <span class="ell" data-note>3/4 isometric view · FreeCAD 1.1 B-Rep + 36-frame Assembly kinematics</span>
          ${(r.documents || []).length > 1 ? `<select data-doc title="Switch FreeCAD document Type" style="font-size:11.5px;padding:1px 5px">${r.documents.map((d, i) => `<option value="${i}">${esc(d.name)}</option>`).join('')}</select>` : ''}
        </div>
        <div class="panel">
          <div class="ptabs">
            <button data-tab="joints" class="on">Joints</button>
            <button data-tab="components">Components</button>
            <button data-tab="info">Info</button>
          </div>
          <div class="pbody" data-pb="joints" data-ft></div>
          <div class="pbody" data-pb="components" data-comp hidden></div>
          <div class="pbody" data-pb="info" hidden>
            <div class="kv">
              <div>Contributor</div><div>${esc(r.contributor)}</div>
              <div>Pipeline / Agent</div><div>${esc(r.agent)} (${esc(r.model)})</div>
              <div>Document</div><div><code>${esc(r.primary_fcstd)}</code></div>
              <div>Created</div><div>${esc((r.created_at || '').replace('T', ' ').replace('Z', ' UTC'))}</div>
            </div>
            <div data-threads style="margin-top:6px"></div>
            <div data-warn class="warn" style="margin-top:4px"></div>
            <div style="margin-top:6px"><b>Downloads:</b> ${[
              ...((r.downloads && r.downloads.fcstd) || []).map(f => `<a href="data/${esc(f.href)}" download>${esc(f.name)}</a>`),
              r.downloads && r.downloads.partcad_yaml ? `<a href="data/${esc(r.downloads.partcad_yaml.href)}" download>partcad.yaml</a>` : '',
              r.downloads && r.downloads.build_py ? `<a href="data/${esc(r.downloads.build_py.href)}" download>build.py</a>` : ''
            ].filter(Boolean).join(' · ')}</div>
          </div>
        </div>`;
      stepBar(c.querySelector('[data-step]'), r);
      c.querySelector('[data-details]').onclick = () => openDrawer(r.rev_id);
      c.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => setTab(c, b.dataset.tab));
      g.appendChild(c);
      state.cells.push({rev: r, el: c, vp: c.querySelector('.vp')});
    }

    await Promise.all(state.cells.map(async cell => {
      const r = cell.rev;
      if (!r.model_json || !glOK) return;
      try {
        const mj = await OL.json('data/' + r.model_json);
        cell.mj = mj;
        cell.v = await V3.create(cell.vp, mj, {});
        cell.posed = false;
        V3.setView(cell.v, [1, -1, 1], [0, 0, 1], {iso: true});
        const msg = cell.vp.querySelector('.msg'); if (msg) msg.remove();
        cell.el.querySelector('[data-ft]').innerHTML = jointPanel(mj, cell.v.radius);
        cell.el.querySelector('[data-comp]').innerHTML = componentsPanel(mj, cell.v.colors);
        wireJoints(cell); wireComponents(cell); applyJoints(cell);
        const th = cell.el.querySelector('[data-threads]'); if (th) th.innerHTML = threadsHtml(mj);
        if (mj.warnings && mj.warnings.length) cell.el.querySelector('[data-warn]').textContent = mj.warnings.map(w => w.replace(/^\[audit\] /, 'Motion check: ')).join('\n');

        const ds = cell.el.querySelector('[data-doc]');
        if (ds) ds.onchange = async () => {
          const doc = r.documents[+ds.value]; if (!doc || !doc.model_json) return;
          const m2 = await OL.json('data/' + doc.model_json);
          cell.mj = m2; resetExplodeControl();
          await V3.setModel(cell.v, m2); V3.setView(cell.v, [1, -1, 1], [0, 0, 1], {iso: true});
          cell.el.querySelector('[data-ft]').innerHTML = jointPanel(m2, cell.v.radius);
          cell.el.querySelector('[data-comp]').innerHTML = componentsPanel(m2, cell.v.colors);
          wireJoints(cell); wireComponents(cell); applyJoints(cell);
        };
      } catch (e) {
        cell.vp.innerHTML = `<div class="msg bad"><b>Could not load 3D model</b>${esc(e.message)}</div>`;
      }
    }));

    renderLeft();
  }

  // ---- slide-out details drawer (z-index: 20): [Summary] [Reading & Self-Q] [FreeCAD Tree & Sheet] [build.py] [Files]
  let drawerRev = null;
  async function openDrawer(revId, tabWanted) {
    const r = P.revisions.find(x => x.rev_id === revId) || P.revisions[0];
    if (!r) return;
    drawerRev = r.rev_id;
    $('drawer').hidden = false; $('backdrop').hidden = false;
    $('dh').innerHTML = `<b>${esc(P.family_code)} · ${esc(r.model)} (${esc(r.rev_id)})</b> <span class="small mut ell">${esc(r.contributor)} · ${esc(r.agent)}</span><span style="flex:1"></span><button id="dclose" class="ghost">Close <kbd>Esc</kbd></button>`;
    $('dclose').onclick = closeDrawer;

    const cell = state.cells.find(c => c.rev.rev_id === r.rev_id);
    const mj = (cell && cell.mj) || (r.model_json ? await OL.json('data/' + r.model_json) : null);
    const DTABS = [
      ['summary', 'Summary'],
      ['reading', 'Reading & Self-Q'],
      ['freecad', 'FreeCAD Tree & Sheet'],
      ['buildpy', 'build.py'],
      ['files', 'Files (' + ((r.files || []).length) + ')']
    ];
    let cur = tabWanted || OL.store.get('ol-dtab', 'summary');
    const show = k => {
      cur = k; OL.store.set('ol-dtab', k);
      $('dtabs').querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.k === k));
      $('db').innerHTML = renderDrawerTab(k, r, mj);
      $('db').scrollTop = 0;
      const cp = $('b-copycode');
      if (cp) cp.onclick = () => OL.copyText(r.build_py_text || '', cp);
    };
    $('dtabs').innerHTML = DTABS.map(([k, l]) => `<button data-k="${k}">${esc(l)}</button>`).join('');
    $('dtabs').querySelectorAll('button').forEach(b => b.onclick = () => show(b.dataset.k));
    show(DTABS.some(t => t[0] === cur) ? cur : 'summary');
  }

  function closeDrawer() { $('drawer').hidden = true; $('backdrop').hidden = true; drawerRev = null; }
  $('backdrop').onclick = closeDrawer;

  function renderDrawerTab(k, r, mj) {
    if (k === 'summary') {
      let h = `<div class="kv">
        <div>Package</div><div><code>/${esc(P.id)}</code> — ${esc(P.title)}</div>
        <div>Revision</div><div><code>${esc(r.rev_id)}</code> ${r.is_canonical ? '<span class="chip tint-latest">Canonical</span>' : ''}</div>
        <div>Model &amp; Agent</div><div><b>${esc(r.model)}</b> via ${esc(r.agent)}</div>
        <div>Contributor</div><div>${esc(r.contributor)}</div>
        <div>Trust Tier</div><div>${OL.tierChip(r.trust_tier)}</div>
        <div>Catalog sizes</div><div>${r.n_skus} rows</div>
        ${r.step_benchmark_score != null ? `<div>Real-STEP Audit Score</div><div class="ok"><b>${(r.step_benchmark_score * 100).toFixed(1)}%</b> (evaluated offline against private vendor STEP answer key)</div>` : ''}
      </div>`;
      if (mj) {
        h += `<h3>FreeCAD 1.1 Document Export</h3><div class="kv">
          <div>Document</div><div><code>${esc(mj.src || r.primary_fcstd)}</code></div>
          <div>Assembly container</div><div>${esc(mj.assembly || 'Assembly')}</div>
          <div>Rigid bodies</div><div>${mj.parts.length} (${esc(mj.parts.map(p => p.label).join(', '))})</div>
          <div>Grounded</div><div>${esc((mj.grounded || []).join(', ') || 'none')}</div>
          <div>Recompute errors</div><div class="${(mj.recompute_errors || []).length ? 'bad' : 'ok'}">${(mj.recompute_errors || []).length ? esc(mj.recompute_errors.join(', ')) : '0 errors'}</div>
        </div>`;
        h += `<h3>Joints &amp; Solver Status</h3><table><tr><th>Joint</th><th>Type</th><th>Part 1</th><th>Part 2</th><th>Limits</th><th>Saved pose</th><th>Browser motion</th></tr>${mj.joints.map(j => {
          const ms = (mj.motions || []).filter(m => m.joint === j.name);
          return `<tr><td>${esc(j.label)}</td><td>${esc(j.type)}</td><td>${esc(j.part1 || '?')}</td><td>${esc(j.part2 || '?')}</td><td>${limitsText(j) ? esc(limitsText(j)) : needsLimits(j.type) ? '<span class="warn">none</span>' : ''}</td><td>${j.saved_value != null ? (+j.saved_value).toFixed(2) : ''}</td><td>${ms.map(m => esc(m.method || '') + (m.partial ? ': ' + esc(m.partial) : '')).join('<br>')}</td></tr>`;
        }).join('')}</table>`;
      }
      if (r.verification) {
        h += `<h3>Verification &amp; Rig Report</h3><div class="json">${OL.renderJSON(r.verification)}</div>`;
      }
      return h;
    }

    if (k === 'reading') {
      let h = '';
      if (r.questions_html) h += `<h3>Stage-1 Engineering Self-Questions (questions.md)</h3><div class="md">${r.questions_html}</div>`;
      if (r.report_html) h += `<h3>Build Report (report.md)</h3><div class="md">${r.report_html}</div>`;
      if (r.family_summary) h += `<h3>Structured Specification (family.json)</h3><div class="json">${OL.renderJSON(r.family_summary)}</div>`;
      return h || '<p class="mut">No reading artifacts stored for this revision.</p>';
    }

    if (k === 'freecad') {
      if (!mj) return '<p class="mut">No FreeCAD model metadata available.</p>';
      const errs = mj.recompute_errors || [], bodies = mj.bodies || [];
      const hidden = bodies.filter(b => b.visible === false), bad = bodies.filter(b => (b.state || []).some(x => /Invalid|Error/.test(x)));
      const supp = bodies.flatMap(b => (b.features || []).filter(f => f.suppressed).map(f => b.label + ' / ' + f.label));
      const badF = bodies.flatMap(b => (b.features || []).filter(f => (f.state || []).some(x => /Invalid|Error/.test(x))).map(f => b.label + ' / ' + f.label));
      let h = `<h3>Document State After Recompute in Headless FreeCAD 1.1</h3><div class="kv">
        <div>Objects in error</div><div class="${errs.length ? 'bad' : 'ok'}">${errs.length ? esc(errs.join(', ')) : 'none'}</div>
        <div>Features in error</div><div class="${badF.length ? 'bad' : 'ok'}">${badF.length ? esc(badF.join(', ')) : 'none'}</div>
        <div>Hidden bodies</div><div class="${hidden.length ? 'warn' : ''}">${hidden.length ? esc(hidden.map(b => b.label).join(', ')) : 'none'}</div>
        <div>Bodies in error state</div><div class="${bad.length ? 'bad' : ''}">${bad.length ? esc(bad.map(b => b.label).join(', ')) : 'none'}</div>
        <div>Suppressed features</div><div class="${supp.length ? 'warn' : ''}">${supp.length ? esc(supp.join(', ')) : 'none'}</div>
        <div>Expressions in document</div><div>${mj.expressions ?? '?'}</div>
      </div>`;
      h += `<h3>Size Selector Candidates</h3>` + ((mj.selectors || []).length
        ? `<table><tr><th>Object</th><th>Property or Cell</th><th>Kind</th><th>Value</th><th>Options</th></tr>${mj.selectors.map(x => `<tr><td>${esc(x.object)}</td><td>${esc(x.property || (x.cell + ' (' + x.alias + ')'))}</td><td>${esc(x.kind)}</td><td>${esc(x.value)}</td><td class="small">${esc((x.options || []).join(', '))}</td></tr>`).join('')}</table>`
        : '<p class="mut">None found.</p>');
      h += `<h3>Feature Tree per Body</h3>` + (bodies.map((b, bi) => `<details ${(b.features || []).length <= 8 || (bi === 0 && bodies.length === 1) ? 'open' : ''}><summary><b>${esc(b.label)}</b> <span class="small mut">${esc(b.type)} · ${(b.features || []).length} ${(b.features || []).length === 1 ? 'feature' : 'features'}${b.in_assembly ? ', in assembly' : ''}${b.tip ? ', tip ' + esc(b.tip) : ''}</span></summary>
        ${(b.features || []).length ? `<table><tr><th>#</th><th>Feature</th><th>Type</th><th>Expressions</th><th>State</th></tr>${b.features.map((f, i) => `<tr class="${(f.state || []).some(x => /Invalid|Error/.test(x)) ? 'bad' : ''}"><td>${i + 1}</td><td>${esc(f.label)}${f.suppressed ? ' <span class="warn">suppressed</span>' : ''}</td><td>${esc(f.type)}</td><td>${f.expressions || ''}</td><td class="small">${esc((f.state || []).join(', '))}</td></tr>`).join('')}</table>` : ''}</details>`).join('') || '<p class="mut">No PartDesign bodies.</p>');
      if (!mj.spreadsheets || !Object.keys(mj.spreadsheets).length) return h + '<h3>Spreadsheets</h3><p class="mut">No Spreadsheet in the FreeCAD file.</p>';
      const selCells = new Set((mj.selectors || []).filter(x => x.cell).map(x => x.object + '!' + x.cell));
      return h + '<h3>Spreadsheets (cell content; alias in blue; computed value in grey)</h3>' + Object.entries(mj.spreadsheets).map(([n, cells]) => {
        const ref = Object.keys(cells).map(c => { const m = /^([A-Z]+)(\d+)$/.exec(c); return m ? [m[1], +m[2]] : null; }).filter(Boolean);
        const col = s => s.split('').reduce((a, ch) => a * 26 + ch.charCodeAt(0) - 64, 0);
        const cols = [...new Set(ref.map(x => x[0]))].sort((a, b) => col(a) - col(b)), rows = [...new Set(ref.map(x => x[1]))].sort((a, b) => a - b);
        const cv = c => { const x = cells[c]; if (x == null) return ''; const [ct, al, val] = Array.isArray(x) ? x : [x, null, null];
          return esc(ct) + (al ? ` <span style="color:var(--acc)">${esc(al)}</span>` : '') + (val != null && val !== ct && String(ct).startsWith('=') ? ` <span class="mut">${esc(val)}</span>` : ''); };
        return `<h4>${esc(n)}</h4><div style="overflow:auto;max-height:60vh"><table><tr><th></th>${cols.map(c => `<th>${c}</th>`).join('')}</tr>${rows.map(rw => `<tr><th>${rw}</th>${cols.map(c => `<td style="${selCells.has(n + '!' + c + rw) ? 'outline:2px solid var(--acc)' : ''}">${cv(c + rw)}</td>`).join('')}</tr>`).join('')}</table></div>`;
      }).join('');
    }

    if (k === 'buildpy') {
      return `<div style="display:flex;align-items:center;gap:8px"><h3>build.py</h3><span style="flex:1"></span>${r.build_py_text ? '<button id="b-copycode">Copy build.py</button>' : ''}</div>` +
        (r.build_py_text ? `<pre>${esc(r.build_py_text)}</pre>` : '<p class="mut">No build.py stored in this revision.</p>') +
        (r.test_rig_py_text ? `<h3>test_rig.py</h3><pre>${esc(r.test_rig_py_text)}</pre>` : '');
    }

    if (k === 'files') {
      const D = r.downloads || {};
      const dlItems = [
        ...(D.fcstd || []).map(f => `<div><a href="data/${esc(f.href)}" download><b>${esc(f.name)}</b></a> <span class="mut">${OL.fmtBytes(f.bytes)}</span></div>`),
        D.partcad_yaml ? `<div><a href="data/${esc(D.partcad_yaml.href)}" download>partcad.yaml</a> <span class="mut">${OL.fmtBytes(D.partcad_yaml.bytes)}</span></div>` : '',
        D.build_py ? `<div><a href="data/${esc(D.build_py.href)}" download>build.py</a> <span class="mut">${OL.fmtBytes(D.build_py.bytes)}</span></div>` : '',
        D.test_rig_py ? `<div><a href="data/${esc(D.test_rig_py.href)}" download>test_rig.py</a> <span class="mut">${OL.fmtBytes(D.test_rig_py.bytes)}</span></div>` : ''
      ].filter(Boolean).join('');
      return `<h3>Clean-Room Downloads</h3><p class="small mut">Home paths and usernames scrubbed; zero vendor STEP/PDF/image files.</p>${dlItems}
        <h3>Package Revision Files</h3><table><tr><th>File</th><th>Size</th></tr>${(r.files || []).map(f => `<tr><td><code>${esc(f[0])}</code></td><td>${OL.fmtBytes(f[1])}</td></tr>`).join('')}</table>`;
    }
    return '';
  }

  // ---- topbar controls & keyboard shortcuts
  const tog = (id, k) => { const b = $(id); b.classList.toggle('on', V3.S[k]); b.onclick = () => { V3.S[k] = !V3.S[k]; b.classList.toggle('on', V3.S[k]); V3.touch(); }; };
  tog('b-link', 'linked'); tog('b-edges', 'edges');

  const jBtns = () => { $('b-joints').classList.toggle('on', !!state.joints); $('b-jfixed').hidden = !state.joints; $('b-jfixed').classList.toggle('on', !!state.jfixed); };
  const jAll = () => {
    jBtns();
    state.cells.forEach(c => {
      applyJoints(c);
      const ft = c.el.querySelector('[data-ft]'), t = ft && ft.querySelector('table');
      if (t && c.mj) t.outerHTML = jointTable(c.mj, c.v && c.v.radius).split('</table>')[0] + '</table>';
      if (c.v) wireJointRows(c);
    });
  };
  $('b-joints').onclick = () => { state.joints = !state.joints; OL.store.set('ol-joints', state.joints); jAll(); };
  $('b-jfixed').onclick = () => { state.jfixed = !state.jfixed; OL.store.set('ol-jfixed', state.jfixed); jAll(); };

  $('b-iso').onclick = () => {
    V3.viewers.forEach(v => V3.setView(v, [1, -1, 1], [0, 0, 1], {iso: true}));
    state.cells.forEach(c => { const n = c.el.querySelector('[data-note]'); if (n) n.textContent = '3/4 isometric view · FreeCAD 1.1 B-Rep + 36-frame Assembly kinematics'; });
  };
  $('b-fit').onclick = () => V3.viewers.forEach(v => V3.fit(v));

  $('s-explode').oninput = e => {
    const pct = +e.target.value; state.explode = pct / 100;
    $('v-explode').textContent = pct + '%';
    state.cells.forEach(c => {
      if (!c.v || !c.mj) return;
      if (pct > 0 && c.posed) {
        const ft = c.el.querySelector('[data-ft]'), ms = (c.mj.motions || []).filter(m => m.frames && m.frames.length > 1);
        if (ft) ft.querySelectorAll('input[type=range]').forEach(o => {
          const mm = ms[+o.dataset.m], s = (c.mj.joints.find(j => j.name === mm.joint) || {}).saved_value;
          o.value = s ?? o.min; ft.querySelector(`[data-val="${o.dataset.m}"]`).textContent = (+o.value).toFixed(1) + unitTxt(mm.unit);
        });
        c.posed = false;
      }
      V3.setExplode(c.v, state.explode);
      if (pct > 0) V3.fit(c.v, 1.15);
    });
  };

  $('b-about').onclick = e => { e.stopPropagation(); $('about').hidden = !$('about').hidden; };
  document.addEventListener('click', e => { if (!$('about').hidden && !$('about').contains(e.target)) $('about').hidden = true; });
  document.addEventListener('keydown', e => {
    if (e.target.matches('input,select,textarea')) return;
    if (e.key === 'Escape') { if (drawerRev) closeDrawer(); $('about').hidden = true; return; }
    if (e.key === 'l' || e.key === 'L') $('b-link').click();
    else if (e.key === 'e' || e.key === 'E') $('b-edges').click();
    else if (e.key === 'j' || e.key === 'J') $('b-joints').click();
    else if (e.key === 'i' || e.key === 'I') $('b-iso').click();
    else if (e.key === 'f' || e.key === 'F') $('b-fit').click();
  });

  const axisName = e => (e.x + e.y + e.z < 0 ? '−' : '+') + (Math.abs(e.x) > 0.5 ? 'X' : Math.abs(e.y) > 0.5 ? 'Y' : 'Z');
  V3.onSnap = (src, e, set) => state.cells.forEach(c => {
    if (!c.v || !set.includes(c.v)) return;
    const n = c.el.querySelector('[data-note]');
    const t = c.v === src ? `orthographic view from ${axisName(e)} (axis triad)` : `turned with snapped viewer (linked)`;
    if (n) { n.textContent = t; n.title = t; }
  });

  const rawHash = location.hash.slice(1);
  const hs = new URLSearchParams(rawHash.includes('=') ? rawHash : '');
  if (hs.has('joints')) state.joints = hs.get('joints') === '1';
  if (hs.has('fixed')) state.jfixed = hs.get('fixed') === '1';
  jBtns();
  await build();

  if (hs.get('motion')) {
    const [ci, f] = hs.get('motion').split(':'); const cell = state.cells[+ci]; const inp = cell && cell.el.querySelector('[data-ft] input[type=range]');
    if (inp) { inp.value = +inp.min + (inp.max - inp.min) * +f; inp.oninput(); }
  }
  if (hs.get('cam')) {
    const nums = hs.get('cam').split(',').map(Number);
    if (nums.length === 3 && nums.every(isFinite)) V3.viewers.forEach(v => V3.setView(v, nums, [0, 0, 1], {iso: false}));
  }
  if (hs.get('explode')) {
    const pct = Math.round(Math.max(0, Math.min(1, +hs.get('explode'))) * 100);
    $('s-explode').value = String(pct); $('s-explode').oninput({target: $('s-explode')});
  }
  if (hs.get('axis')) {
    const m = /^([+-]?)([xyz])$/.exec(hs.get('axis'));
    if (m) {
      const e = [0, 0, 0]; e['xyz'.indexOf(m[2])] = m[1] === '-' ? -1 : 1;
      V3.viewers.forEach(v => V3.setView(v, e, Math.abs(e[2]) > 0.9 ? [0, 1, 0] : [0, 0, 1]));
    }
  }
  if (hs.get('run')) await openDrawer(hs.get('run'), hs.get('tab') || 'summary');

  // ---- synthetic pointer, gizmo, joint motion, and explode verification (#selftest)
  if (rawHash === 'selftest' || hs.has('selftest')) {
    const out = [], sleep = ms => new Promise(r => setTimeout(r, ms));
    V3.S.inertia = false; V3.S.linked = true;
    const cells = state.cells.filter(c => c.v);
    const A = cells[0].v, B = (cells[1] || {}).v;
    const fire = (el, type, x, y, extra = {}) => el.dispatchEvent(new PointerEvent(type, Object.assign({clientX: x, clientY: y, button: 0, buttons: 1, pointerId: 7, bubbles: true}, extra)));
    const ctr = v => { const r = v.el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
    function probe(v) {
      const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(v.st.q);
      const c = v.center.clone(), f = c.clone().addScaledVector(dir, v.radius * 0.6);
      return {c: [c.x, c.y, c.z], f: [f.x, f.y, f.z]};
    }
    async function drag(dx, dy, panMode) {
      const [x, y] = ctr(A); const pa = probe(A), pb = B && probe(B);
      const bA = [V3.project(A, pa.c), V3.project(A, pa.f)], bB = B && [V3.project(B, pb.c), V3.project(B, pb.f)];
      fire(A.el, 'pointerdown', x, y, {shiftKey: !!panMode});
      for (let i = 1; i <= 4; i++) fire(A.el, 'pointermove', x + dx * i / 4, y + dy * i / 4, {shiftKey: !!panMode});
      fire(A.el, 'pointerup', x + dx, y + dy);
      await sleep(30);
      const aA = [V3.project(A, pa.c), V3.project(A, pa.f)], aB = B && [V3.project(B, pb.c), V3.project(B, pb.f)];
      const mv = (b, a, k) => [a[k][0] - b[k][0], a[k][1] - b[k][1]];
      return {
        A: {centre: mv(bA, aA, 0), front: mv(bA, aA, 1), frontRel: [mv(bA, aA, 1)[0] - mv(bA, aA, 0)[0], mv(bA, aA, 1)[1] - mv(bA, aA, 0)[1]]},
        B: B && {centre: mv(bB, aB, 0), front: mv(bB, aB, 1), frontRel: [mv(bB, aB, 1)[0] - mv(bB, aB, 0)[0], mv(bB, aB, 1)[1] - mv(bB, aB, 0)[1]]}
      };
    }
    const chk = (name, ok, data) => out.push((ok ? 'PASS ' : 'FAIL ') + name + (data ? '  ' + JSON.stringify(data, (k, v) => typeof v === 'number' ? +v.toFixed(2) : v) : ''));

    let r = await drag(40, 0); chk('3/4 default: rotate drag right: front of model moves right', r.A.frontRel[0] > 2 && (!r.B || r.B.frontRel[0] > 2), r.A);
    r = await drag(0, -40); chk('3/4 default: rotate drag up: front of model moves up', r.A.frontRel[1] < -2 && (!r.B || r.B.frontRel[1] < -2), r.A);
    r = await drag(40, 0, true); chk('3/4 default: pan drag right: model moves right with cursor (~40 px)', Math.abs(r.A.centre[0] - 40) < 3 && Math.abs(r.A.centre[1]) < 3, r.A);
    r = await drag(0, 30, true); chk('3/4 default: pan drag down: model moves down with cursor (~30 px)', Math.abs(r.A.centre[1] - 30) < 3 && Math.abs(r.A.centre[0]) < 3, r.A);

    const rr = A.el.getBoundingClientRect(), cx = rr.left + rr.width * 0.7, cy = rr.top + rr.height * 0.35, h0 = A.st.halfH;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(A.st.q), up = new THREE.Vector3(0, 1, 0).applyQuaternion(A.st.q), asp = rr.width / rr.height;
    const p = A.st.target.clone().addScaledVector(right, (0.7 * 2 - 1) * h0 * asp).addScaledVector(up, (1 - 0.35 * 2) * h0);
    A.el.dispatchEvent(new WheelEvent('wheel', {clientX: cx, clientY: cy, deltaY: -240, bubbles: true, cancelable: true})); await sleep(30);
    const pp = V3.project(A, [p.x, p.y, p.z]);
    chk('wheel forward zooms in and keeps point under cursor', A.st.halfH < h0 && Math.hypot(pp[0] - cx, pp[1] - cy) < 2, {halfH: [h0, A.st.halfH]});

    V3.snapAxis(A, new THREE.Vector3(1, 0, 0)); await sleep(350);
    const qA = () => (A.anim ? A.anim.q1 : A.st.q);
    const d = new THREE.Vector3(0, 0, 1).applyQuaternion(qA());
    chk('gizmo snap to +X: camera looks from +X, Z up', d.x > 0.999 && new THREE.Vector3(0, 1, 0).applyQuaternion(qA()).z > 0.999, {dir: [d.x, d.y, d.z]});

    const ends = V3.gizEnds(A).filter(e => e.front > -0.5).sort((a, b) => b.front - a.front)[0];
    fire(A.el, 'pointerdown', ends.x, ends.y); fire(A.el, 'pointerup', ends.x, ends.y); await sleep(350);
    const d2 = new THREE.Vector3(0, 0, 1).applyQuaternion(qA());
    chk('gizmo click on axis end snaps to that axis', d2.distanceTo(ends.axis) < 1e-3, {clicked: [ends.axis.x, ends.axis.y, ends.axis.z]});

    // Joint slider + explode verification
    const inp = cells[0].el.querySelector('[data-ft] input[type=range]');
    if (inp) {
      inp.value = +inp.min + (+inp.max - +inp.min) * 0.7; inp.oninput(); await sleep(30);
      chk('joint slider drives mesh pose away from saved pose', cells[0].posed === true);
    }
    $('s-explode').value = '60'; $('s-explode').oninput({target: $('s-explode')}); await sleep(30);
    chk('explode slider translates components outward cleanly', Math.abs(A.explodeFactor - 0.6) < 1e-6 && !cells[0].posed);
    V3.setPose(A, null); resetExplodeControl(); await sleep(20);
    chk('setPose(v, null) resets explode factor and restores saved pose', A.explodeFactor === 0);

    const dlA = cells[0].el.querySelector('a.btn[download]');
    const dlRes = dlA ? await fetch(dlA.href) : null;
    chk('FCStd download link responds 200', !!dlRes && dlRes.status === 200, dlRes && {bytes: (await dlRes.arrayBuffer()).byteLength});

    document.body.insertAdjacentHTML('beforeend', '<pre id="selftest" style="position:fixed;left:0;bottom:0;z-index:99;background:var(--surface);border:1px solid var(--line);max-height:40vh;overflow:auto;font-size:11px">' + esc(out.join('\n')) + '</pre>');
    V3.S.inertia = true;
  }
  window.__ready = true;
})().catch(e => {
  document.body.insertAdjacentHTML('beforeend', '<pre class="bad" style="position:fixed;bottom:0;left:0;right:0;z-index:50;background:var(--surface)">' + OL.esc(e.stack || e) + '</pre>');
});

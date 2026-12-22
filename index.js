// Index page: one grid of library + community parts, dense Table, and Contribute (copy a prompt for your AI agent).
(async function () {
  const man = await OL.json('data/manifest.json');
  const $ = id => document.getElementById(id), esc = OL.esc;
  OL.wireTheme($('b-theme'));

  const S = man.stats || {};
  $('built').textContent = `open source · anyone can add a part`;

  const qs = new URLSearchParams(location.search), hs = new URLSearchParams(location.hash.slice(1));
  const rawHash = location.hash.replace(/^#/, '').split('&')[0];
  const saved = OL.store.get('ol-index', {}) || {};
  // Old links: #view=community&id=X now has its own page; the Wanted and In review tabs are gone.
  if ((hs.get('view') === 'community' || qs.get('view') === 'community') && (hs.get('id') || qs.get('id'))) { location.replace('c.html?id=' + encodeURIComponent(hs.get('id') || qs.get('id'))); return; }
  const initMode = ['parts', 'table', 'contribute'].find(m => m === qs.get('view') || m === hs.get('view') || m === rawHash) || (['parts', 'table', 'contribute'].includes(saved.mode) ? saved.mode : 'parts');
  const state = {
    mode: initMode,
    q: qs.get('q') || '',
    cat: '',
    joint: '',
    status: '',
    vendor: '',
    sort: saved.sort || 'family',
    view: ['grid', 'list', 'tiles'].includes(qs.get('layout')) ? qs.get('layout') : saved.view || 'grid',
    size: +qs.get('size') || saved.size || 300,
    tsort: saved.tsort || ['family', 1],
    cUrl: qs.get('url') || hs.get('url') || '',
    cFam: qs.get('family') || hs.get('family') || '',
    cWho: saved.cWho || 'Anonymous',
    serverLive: false
  };

  // Populate filter dropdowns
  const allCats = [...new Set(man.packages.map(p => p.category).filter(Boolean))].sort();
  const cap = x => x ? x[0].toUpperCase() + x.slice(1) : x;
  allCats.forEach(c => $('f-cat').insertAdjacentHTML('beforeend', `<option value="${esc(c)}">${esc(cap(c))}</option>`));
  const allJoints = [...new Set(man.packages.flatMap(p => [...(p.joints_summary || []), ...(p.model_joint_types || []).map(x => x.toLowerCase())]).filter(Boolean))].sort();
  allJoints.forEach(j => $('f-joint').insertAdjacentHTML('beforeend', `<option value="${esc(j)}">${esc(cap(j))}</option>`));

  $('q').value = state.q; $('sort').value = state.sort;
  const markSet = () => ['f-cat', 'f-joint', 'f-status', 'f-vendor'].forEach(id => $(id).classList.toggle('set', !!$(id).value));
  ['f-cat', 'f-joint', 'f-status', 'f-vendor'].forEach(id => $(id).addEventListener('change', markSet));
  $('q').oninput = e => { state.q = e.target.value; if (state.mode !== 'parts' && state.mode !== 'table') state.mode = 'parts'; render(); };
  $('q').onkeydown = e => { if (e.key === 'Escape') { e.target.value = ''; state.q = ''; render(); } if (e.key === 'Enter') { const a = document.querySelector('#cards a.card'); if (a) location.href = a.href; } };
  $('f-cat').onchange = e => { state.cat = e.target.value; render(); };
  $('f-joint').onchange = e => { state.joint = e.target.value; render(); };
  $('f-status').onchange = e => { state.status = e.target.value; render(); };
  $('f-vendor').onchange = e => { state.vendor = e.target.value; render(); };
  $('sort').onchange = e => { state.sort = e.target.value; render(); };
  document.addEventListener('keydown', e => { if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName) && !$('toolbar').hidden) { e.preventDefault(); $('q').focus(); } });

  let community = null;
  const saveState = () => OL.store.set('ol-index', {mode: state.mode, sort: state.sort, tsort: state.tsort, cWho: state.cWho, view: state.view, size: state.size});
  // View controls: grid / list / tiles + card size. The add-a-part card spans enough columns to keep its prompt readable.
  const applyView = () => {
    const c = $('cards');
    c.classList.remove('v-grid', 'v-list', 'v-tiles'); c.classList.add('v-' + state.view);
    const px = state.view === 'tiles' ? Math.round(state.size * 1.05) : state.size;
    c.style.setProperty('--cmin', px + 'px');
    c.classList.toggle('compact', state.view === 'grid' && px < 250);
    document.querySelectorAll('#viewseg button').forEach(b => b.classList.toggle('on', state.mode === 'table' ? b.dataset.v === 'table' : b.dataset.v === state.view));
    $('csize').value = state.size; paintRange();
    const add = c.querySelector('.addcard:not(.big)');
    if (add) {
      if (state.view === 'list') { add.style.gridColumn = '1 / -1'; add.style.gridRow = ''; }
      else {
        const cols = Math.max(1, Math.floor((c.clientWidth - 28 + 12) / (px + 12)));
        const want = Math.ceil(600 / (px + 12));
        add.style.gridColumn = `span ${Math.min(cols, Math.max(1, state.view === 'tiles' ? Math.ceil(want / 2) : want))}`;
        add.style.gridRow = '';
        if (state.view === 'tiles') { add.style.gridRow = 'span ' + Math.max(2, Math.ceil(add.scrollHeight / 82)); }
      }
    }
  };
  document.querySelectorAll('#viewseg button').forEach(b => b.onclick = () => { if (b.dataset.v === 'table') { setMode('table'); applyView(); return; } state.view = b.dataset.v; saveState(); if (state.mode === 'table') setMode('parts'); applyView(); });
  const paintRange = () => { const r = $('csize'); r.style.setProperty('--pct', ((r.value - r.min) / (r.max - r.min) * 100) + '%'); };
  $('csize').oninput = e => { state.size = +e.target.value; saveState(); applyView(); paintRange(); };
  window.addEventListener('resize', () => applyView());
  const setMode = m => {
    state.mode = m;
    saveState();
    try { history.replaceState(null, '', location.pathname + (m === 'parts' ? '' : '#' + m)); } catch (e) {}
    render();
  };
  $('mode-parts').onclick = () => setMode('parts');
  $('home').onclick = e => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault();
    try { localStorage.removeItem('ol-ai-mode'); } catch (x) {}
    const ab = document.querySelector('.modeseg button[data-m=ai]'); if (ab && !document.body.classList.contains('ai-on')) ab.click();   // home = Ask AI, the default
    state.q = ''; $('q').value = ''; setMode('parts'); window.scrollTo({top: 0, behavior: 'smooth'}); };
  $('mode-table').onclick = () => setMode('table');
  $('mode-contribute').onclick = () => setMode('contribute');
  setTimeout(() => loadCommunity().then(() => { if (state.mode === 'parts' || state.mode === 'table') render(); }), 0);

  // Fallback live WebGL thumbnail renderer (local vendor/three.min.js) if any thumb3d PNG is missing
  const snapCache = {}, queue = []; let busy = false, libs = null;
  const loadScript = src => new Promise((ok, bad) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = bad; document.head.appendChild(s); });
  async function renderFallbackSnap(slug, modelPath) {
    if (snapCache[slug]) return snapCache[slug];
    await (libs || (libs = loadScript('vendor/three.min.js').then(() => loadScript('viewer.js'))));
    const mj = await OL.json('data/' + modelPath);
    return (snapCache[slug] = await V3.snapshot(mj, {w: 360, h: 240, bg: 'transparent', d: [1, -1, 1], u: [0, 0, 1], iso: true}));
  }
  async function pumpSnaps() {
    if (busy) return; busy = true;
    while (queue.length) {
      const el = queue.shift(); if (!el.isConnected) continue;
      try {
        const url = await renderFallbackSnap(el.dataset.slug, el.dataset.model);
        if (url) el.innerHTML = `<img src="${url}" alt="">` + el.dataset.overlay;
      } catch (e) {}
    }
    busy = false;
  }


  // "Add a part" card: first entry in the grid, two cards wide, with the copy-paste prompt.
  let pickMode = false;
  const whyTail = () => (state.cWhy || '').trim() ? ` What it's for: ${state.cWhy.trim().replace(/\s+/g, ' ')}` : '';
  const promptFor = url => (pickMode ? OL.pickPrompt() : OL.addPrompt(url || state.q.trim())) + whyTail();
  // where: 'top' (no search), 'end' (search with results), 'empty' (search with no results)
  function addPartCard(where = 'top') {
    const q = state.q.trim();
    const head = where === 'empty' ? `<h3><span>No “${esc(q)}” in the library yet</span><span class="ell">add it with your own AI agent</span></h3>`
      : where === 'end' ? `<h3><span>+ Can't find what you need?</span><span class="ell">add it with your own AI agent</span></h3>`
      : `<h3><span>+ Add a part</span><span class="ell">with your own AI agent, no CAD skills needed</span></h3>`;
    return `<div class="card addcard${where === 'empty' ? ' big' : ''}">
      <div class="body">
        ${head}
        ${pickMode ? '<p class="small" style="margin:6px 0 0">Your agent picks a moving part the library still needs (parts people searched for and didn\'t find come first) and adds it. <a href="#" class="acmode" data-pm="0">I have a part in mind</a></p>'
          : `<input type="text" id="ac-url" placeholder="Part name, number or link, e.g. “GN 237 hinge” or a product page" value="${esc(state.cUrl)}">
             <input type="text" id="ac-why" maxlength="300" style="margin-top:6px" placeholder="What do you need it for? (optional, shown on the part's page)" value="${esc(state.cWhy || '')}">
             <div class="small" style="margin-top:5px"><a href="#" class="acmode" data-pm="1">No part in mind? Let your agent pick one the library needs →</a></div>`}
        ${OL.codeBlock('Paste into Claude Code, Codex, Gemini CLI or another coding agent', promptFor(state.cUrl), 'ac-prompt')}
        <div class="acrow small mut"><span>It builds the part from the maker's drawing, checks it and publishes it here, credited to you.</span><span style="flex:1"></span><a href="#contribute" id="ac-more">How it works</a></div>
      </div>
    </div>`;
  }
  function wireAddCard() {
    document.querySelectorAll('a.acmode, .acmode button').forEach(b => b.onclick = e => { e.preventDefault(); pickMode = b.dataset.pm === '1'; render(); });
    OL.wireCopy($('cards'));
    const u = $('ac-url');
    if (u) u.oninput = () => { state.cUrl = u.value.trim(); $('ac-prompt').textContent = promptFor(state.cUrl); };
    const y = $('ac-why'); if (y) y.oninput = () => { state.cWhy = y.value; $('ac-prompt').textContent = promptFor(state.cUrl); };
    const more = $('ac-more'); if (more) more.onclick = e => { e.preventDefault(); setMode('contribute'); };
  }

  const pkgIx = new Map(man.packages.map(p => [p.slug, OL.index([p.family_code, p.family_code.replace(/\s+/g, ''), p.title, p.category, p.id, ...(p.joints_summary || []), ...(p.model_joint_types || []), ...p.revisions.flatMap(r => [r.model, r.agent, r.contributor]), ...(p.revisions.map(r => OL.tierName(r.trust_tier)))])]));
  function pkgScore(p) {
    const sc = OL.fuzzyScore(state.q, pkgIx.get(p.slug));
    if (!sc) return 0;
    if (state.cat && p.category !== state.cat) return 0;
    if (state.joint) {
      const js = [...(p.joints_summary || []), ...(p.model_joint_types || []).map(x => x.toLowerCase())];
      if (!js.includes(state.joint)) return 0;
    }
    if (state.status && state.status !== (p.motion_flagged ? 'draft' : 'library')) return 0;
    return sc;
  }
  const pkgMatches = p => pkgScore(p) > 0;

  // Community parts in the same grid: searchable and filterable like library parts.
  const motionWord = m => m.unit === 'mm' || /slid|prism/.test(m.type || '') ? 'prismatic' : 'revolute';
  const comIx = s => OL.index([s.family, s.family.replace(/\s+/g, ''), s.title, s.vendor, s.category, s.contributor, s.model, s.agent, 'community', ...(s.contributors || []), ...(s.motions || []).map(m => m.name + ' ' + motionWord(m))]);
  function comScore(s) {
    if (s.status === 'hidden') return 0;
    if (state.status && state.status !== 'community' && !(state.status === 'verified' && s.status === 'approved')) return 0;
    if (state.cat && s.category !== state.cat) return 0;
    if (state.joint && !(s.motions || []).some(m => motionWord(m) === state.joint)) return 0;
    return OL.fuzzyScore(state.q, comIx(s));
  }
  function comCard(s) {
    const img = (s.images || [])[0];
    const mo = s.motions || [];
    const chips = [...new Set(mo.map(motionWord))];
    const verified = s.status === 'approved';
    return `<a class="card com" href="c.html?id=${encodeURIComponent(s.id)}">
      <div class="preview">${img ? `<img src="${esc(img.url)}" crossorigin="anonymous" data-key-white alt="${esc(s.family)}" loading="lazy">` : '<span class="mut small">no picture</span>'}
        ${s.category ? `<span class="ns">${esc(s.category)}</span>` : ""}<span class="badge">${verified ? '<span class="chip ok" title="Checked by the maintainers">Verified</span>' : '<span class="chip acc" title="Added by a contributor with their AI agent. Anyone can comment or post an improved version.">Community</span>'}</span></div>
      <div class="body">
        <h3><span>${esc(s.family)}</span><span class="ell">${esc(s.title || '')}</span></h3>
        <div>${chips.map(j => `<span class="chip">${esc(j)}</span>`).join(' ')}</div>
        <div class="small mut">${[s.n_pieces ? `${s.n_pieces} ${s.n_pieces === 1 ? 'part' : 'parts'}` : '', mo.length ? `${mo.length} ${mo.length === 1 ? 'motion' : 'motions'}` : '', s.n_sizes ? `${s.n_sizes} catalog ${s.n_sizes === 1 ? 'size' : 'sizes'}` : ''].filter(Boolean).join(' · ')}</div>
        <div class="revlist"><div class="revrow"><span class="dot ${verified ? 'st-complete' : 'st-none'}"></span><span class="rmdl ell">${esc(s.contributor || 'Anonymous')}</span><span class="mut small ell">${esc(s.model || '')}</span><span class="rscore mut">v${s.version || 1}${s.open_comments ? ` · <span class="warnt">${s.open_comments} open</span>` : s.n_comments ? ` · ${s.n_comments} ${s.n_comments === 1 ? "comment" : "comments"}` : ''}</span></div></div>
      </div></a>`;
  }

  function render() {
    for (const m of ['parts', 'table', 'contribute']) $('mode-' + m).classList.toggle('on', state.mode === m || (m === 'parts' && state.mode === 'table'));
    $('cards').hidden = state.mode !== 'parts';
    $('table').hidden = state.mode !== 'table';
    $('contribute').hidden = state.mode !== 'contribute';
    $('toolbar').hidden = state.mode === 'contribute';
    $('viewseg').hidden = state.mode !== 'parts' && state.mode !== 'table'; $('lbl-size').hidden = state.mode !== 'parts';
    document.querySelectorAll('#viewseg button').forEach(b => b.classList.toggle('on', state.mode === 'table' ? b.dataset.v === 'table' : b.dataset.v === state.view));

    if (state.mode === 'contribute') { renderContribute(); return; }

    const libOnly = state.status && state.status !== 'community' && state.status !== 'verified';
    const ps = state.status === 'community' ? [] : man.packages.filter(pkgMatches);
    const cs = libOnly ? [] : (community && community.submissions || []).map(s => ({s, sc: comScore(s)})).filter(x => x.sc);
    const sorters = {
      family: p => p.family_code,
      category: p => p.category + '/' + p.family_code,
      skus: p => -(p.n_skus || 0),
      score: p => -(p.step_benchmark_score ?? -1),
      revisions: p => -p.revisions.length
    };
    const sk = sorters[state.sort] || sorters.family;
    const qOn = !!state.q.trim();
    const scores = new Map(ps.map(p => [p.slug, qOn ? pkgScore(p) : 0]));
    ps.sort((a, b) => { if (qOn && scores.get(b.slug) !== scores.get(a.slug)) return scores.get(b.slug) - scores.get(a.slug); const x = sk(a), y = sk(b); return x < y ? -1 : x > y ? 1 : a.family_code.localeCompare(b.family_code); });
    cs.sort((a, b) => qOn && b.sc !== a.sc ? b.sc - a.sc : String(b.s.updated_at || b.s.submitted_at).localeCompare(String(a.s.updated_at || a.s.submitted_at)));
    const nCom = (community && community.submissions || []).filter(s => s.status !== 'hidden').length;
    const total = man.packages.length + nCom;
    $('count').innerHTML = qOn || state.cat || state.joint || state.status ? `${ps.length + cs.length} of ${total} parts match` : `${total} parts · ${man.packages.length} in the core library, ${nCom} added by the community`;

    if (state.mode === 'parts') {
      const last = p => p.motion_flagged && !qOn ? '~~' : '';
      $('cards').innerHTML = (!qOn ? addPartCard('top') : ps.length || cs.length ? '' : addPartCard('empty')) + [...ps.map((p, i) => ({key: qOn ? -scores.get(p.slug) : last(p) ? last(p) + p.family_code : state.sort === 'family' || state.sort === 'category' ? String(sk(p)) : String(i).padStart(5, '0'), html: libCard(p)})), ...cs.map(x => ({key: qOn ? -x.sc : state.sort === 'family' ? x.s.family : state.sort === 'category' ? (x.s.category || 'zz') + '/' + x.s.family : '~', html: comCard(x.s)}))]
        .sort((a, b) => a.key < b.key ? -1 : a.key > b.key ? 1 : 0).map(x => x.html).join('') + (qOn && (ps.length || cs.length) ? addPartCard('end') : '');
      function cmt(slug) {
        const c = community && community.core_comments && community.core_comments[slug];
        return c && c.n ? ` · <span class="${c.open ? 'warnt' : ''}" title="${c.n} ${c.n === 1 ? 'comment' : 'comments'} on this part, ${c.open} not fixed yet">${c.open ? c.open + ' open' : c.n + (c.n === 1 ? ' comment' : ' comments')}</span>` : '';
      }
      function libCard(p) {
        const href = `part.html?part=${encodeURIComponent(p.slug)}`;
        const overlay = `<span class="ns">${esc(p.category)}</span><span class="badge">${p.motion_flagged ? '<span class="chip" title="An early version: its motion still needs work. Anyone can post an improved version.">Draft</span>' : '<span class="chip ok" title="From the starting set built by the library team">Library</span>'}</span>`;
        const thumb = p.thumb3d ? `data/${p.thumb3d}` : snapCache[p.slug];
        const canonModel = (p.revisions[0] || {}).model_json || '';
        const jchips = [...new Set((p.joints_summary && p.joints_summary.length ? p.joints_summary : (p.model_joint_types || []).map(x => x.toLowerCase())))];
        const nDriven = p.n_joints || p.n_motions_solved || 0;
        const revsHtml = p.revisions.slice(0, 1).map(r => {
          return `<div class="revrow"><span class="dot ${p.motion_flagged ? 'st-none' : 'st-complete'}"></span><span class="rmdl ell">Library team</span><span class="mut small ell">${esc(r.model)}</span><span class="rscore mut">v${p.revisions.length}</span></div>`;
        }).join('');
        return `<a class="card" href="${href}">
          <div class="preview" ${thumb ? '' : `data-slug="${esc(p.slug)}" data-model="${esc(canonModel)}"`}>
            ${thumb ? `<img src="${esc(thumb)}" alt="${esc(p.family_code)}" loading="lazy">` : '<span class="mut small">rendering…</span>'}
            ${overlay}
          </div>
          <div class="body">
            <h3><span>${esc(p.family_code)}</span><span class="ell">${esc(p.title.replace(p.family_code, '').replace(/^[\s—–-]+|[\s—–-]+$/g, '') || p.title)}</span></h3>
            <div>${jchips.map(j => `<span class="chip">${esc(j)}</span>`).join(' ')}</div>
            <div class="small mut">${p.n_bodies} ${p.n_bodies === 1 ? 'part' : 'parts'} · ${nDriven} moving ${nDriven === 1 ? 'joint' : 'joints'} · ${p.n_skus} catalog ${p.n_skus === 1 ? 'size' : 'sizes'}${cmt(p.slug)}</div>
            <div class="revlist">${revsHtml}</div>
          </div>
        </a>`;
      }
      OL.unwhiteAll($('cards'));

      wireAddCard();
      applyView();
      document.querySelectorAll('.preview[data-slug]').forEach(el => {
        el.dataset.overlay = `<span class="ns">${el.querySelector('.ns').outerHTML}</span>`;
        queue.push(el);
      });
      if (queue.length) pumpSnaps();
    } else {
      const rows = ps.flatMap(p => p.revisions.map(r => ({p, r})));
      const cols = [
        ['family', 'Family', x => x.p.family_code],
        ['title', 'Mechanism', x => x.p.title],
        ['ns', 'Namespace', x => x.p.id],
        ['model', 'Model', x => x.r.model],
        ['status', 'Status', x => x.r.trust_tier],
        ['bodies', 'Bodies', x => x.r.n_bodies],
        ['joints', 'Driven joints', x => x.r.n_joints],
        ['skus', 'SKUs', x => x.r.n_skus],
        ['score', 'STEP score', x => x.r.step_benchmark_score ?? -1]
      ];
      const [sk2, dir] = state.tsort;
      const col = cols.find(c => c[0] === sk2) || cols[0];
      rows.sort((a, b) => { const x = col[2](a), y = col[2](b); return (x < y ? -1 : x > y ? 1 : 0) * dir; });
      $('table').innerHTML = rows.length ? `<table><tr>${cols.map(c => `<th data-k="${c[0]}">${c[1]}${c[0] === sk2 ? (dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}<th class="nosort">Download</th><th class="nosort">3D</th></tr>` +
        rows.map(({p, r}) => `<tr>
          <td><a href="part.html?part=${encodeURIComponent(p.slug)}"><b>${esc(p.family_code)}</b></a></td>
          <td class="ell" style="max-width:260px" title="${esc(p.title)}">${esc(p.title)}</td>
          <td><code>/${esc(p.id)}</code></td>
          <td>${esc(r.model)} <span class="mut small">(${esc(r.rev_id)})</span></td>
          <td title="${esc(OL.tierHelp(r.trust_tier))}"><span class="dot ${OL.statusClass(r.trust_tier)}"></span>${esc(OL.tierName(r.trust_tier))}</td>
          <td>${r.n_bodies}</td>
          <td>${r.n_joints}${p.joints_summary && p.joints_summary.length ? ` <span class="mut">(${esc(p.joints_summary.join(', '))})</span>` : ''}</td>
          <td>${r.n_skus}</td>
          <td>${r.step_benchmark_score != null ? `<span class="ok">${Math.round(r.step_benchmark_score * 100)}%</span>` : '<span class="mut">–</span>'}</td>
          <td>${r.fcstd_href ? `<a href="data/${esc(r.fcstd_href)}" download>.FCStd</a>` : ''}</td>
          <td><a href="part.html?part=${encodeURIComponent(p.slug)}">Open &rarr;</a></td>
        </tr>`).join('') + '</table>' : `<div class="empty">No revisions match the current filter.</div>`;
      $('table').querySelectorAll('th[data-k]').forEach(th => th.onclick = () => {
        state.tsort = [th.dataset.k, state.tsort[0] === th.dataset.k ? -state.tsort[1] : 1];
        OL.store.set('ol-index', {mode: state.mode, sort: state.sort, tsort: state.tsort, cWho: state.cWho});
        render();
      });
    }
  }

  function renderContribute() {
    const pick = pickMode;
    $('contribute').innerHTML = `
      <div class="box">
        <h2>Add a part with your own AI agent</h2>
        <p class="small mut" style="margin:4px 0 10px">No CAD skills needed. Your AI agent finds the manufacturer's drawing and size table, builds the part with every size and its motion, checks it and publishes it here.</p>
        <ol class="steps">
          <li><b>Choose a part, or let your agent choose.</b> A name, part number, manufacturer or link is enough (hinges, latches, plungers, clamps, slides, levers…).</li>
          <li><b>Paste the prompt into an AI that can run code.</b>
            <div class="where"><span class="best">Best</span> a coding agent on your computer: Claude Code (or the Code tab in the Claude desktop app), Codex, Gemini CLI, Antigravity or Cursor.</div>
            <div class="where"><span>Also works</span> cloud coding agents: Claude Code on the web, Codex cloud, Google Jules.</div>
            <div class="where"><span class="meh">Last resort</span> plain chat apps (Claude.ai, ChatGPT, Gemini). Their sandboxes often can't install the tools, so you'd paste a script into a web page yourself.</div></li>
          <li><b>That's it.</b> It's live on the homepage as soon as the agent finishes (usually 15–40 minutes, mostly unattended), credited to the name you give.</li>
        </ol>
        <div style="margin-top:12px"><span class="seg acmode"><button data-pm="0" class="${pick ? '' : 'on'}">A part I need</button><button data-pm="1" class="${pick ? 'on' : ''}">Pick one for me</button></span></div>
        ${pick ? '' : `<div class="formgrid" style="margin-top:10px"><label for="c-url">Which part?</label><input type="text" id="c-url" placeholder="name, part number, manufacturer or link" value="${esc(state.cUrl)}">
          <label for="c-why">What's it for?</label><input type="text" id="c-why" maxlength="300" placeholder="optional: what are you making? Shown on the part's page" value="${esc(state.cWhy || '')}"></div>`}
        ${OL.codeBlock('Prompt for your AI agent', promptFor(state.cUrl), 'c-prompt')}
        <p class="small mut" style="margin:8px 0 0">Part of a university research study. What your agent submits (the part, its notes and what it's for) is public. Your chat with your own agent stays with you. No account needed: the prompt carries a private token, so if you <a href="me.html">sign up</a> later, your parts are linked to you.</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">
          <a class="btn" href="contribute.md" target="_blank">What the agent reads</a>
          <a class="btn" href="upload.html">Upload a zip from your chat</a>
          <a class="btn" href="me.html">Your contributions and token</a>
        </div>
      </div>
      <div class="box">
        <h2>How the library works</h2>
        <ul class="small" style="margin:6px 0 0;padding-left:18px;line-height:1.65">
          <li><b>Published right away.</b> Your part appears on the homepage as soon as your agent submits it, marked <span class="chip acc">Community</span>.</li>
          <li><b>Anyone can improve it, like a wiki.</b> Spot a wrong hole or a missing size? Leave a comment on the part, or click <i>Improve this part</i> and let your agent fix it. Each fix is a new version; older versions stay in the part's history.</li>
          <li><b>Comments drive the fixes.</b> Agents read the open comments and say which ones their new version fixes, so the discussion shows what's still open.</li>
          <li><b>Maintainers verify.</b> We check parts against the manufacturer's drawing and mark good versions <span class="chip ok">Verified</span>.</li>
          <li><b>What's uploaded:</b> the part's script, STEP/STL files, pictures and the AI's notes. Never the manufacturer's PDFs, drawings or CAD files.</li>
          <li><b>Every part moves.</b> Each part describes its motion (how far each piece turns or slides), and an automatic check makes sure no pieces pass through each other anywhere along it.</li>
        </ul>
      </div>`;
    document.querySelectorAll('#contribute .acmode button').forEach(b => b.onclick = () => { pickMode = b.dataset.pm === '1'; renderContribute(); });
    const u = $('c-url'); if (u) u.oninput = () => { state.cUrl = u.value.trim(); $('c-prompt').textContent = promptFor(state.cUrl); };
    const y = $('c-why'); if (y) y.oninput = () => { state.cWhy = y.value; $('c-prompt').textContent = promptFor(state.cUrl); };
    OL.wireCopy($('contribute'));
  }

  const ADMIN = OL.adminKey();
  if (ADMIN) { const t = document.querySelector('.topbar .tools'), a = document.createElement('a'); a.href = 'review.html'; a.className = 'btn small'; a.textContent = 'Activity'; a.title = 'Maintainer view: recent parts, versions and comments'; t.insertBefore(a, document.getElementById('b-theme')); }
  async function loadCommunity(force) {
    if (community && !force) return community;
    try { community = await OL.apiGet('/submissions'); } catch (e) { community = {configured: false, submissions: []}; }
    if (!community || !Array.isArray(community.submissions)) community = {submissions: []};
    community.submissions = community.submissions.filter(s => s.kind !== 'assembly');   // assemblies live on assemblies.html
    return community;
  }

  render();
})().catch(e => {
  document.body.insertAdjacentHTML('beforeend', '<pre class="bad" style="margin:14px">' + OL.esc(e.stack || e) + '</pre>');
});

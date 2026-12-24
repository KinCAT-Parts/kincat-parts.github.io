// AI mode for the hero search: a parts-finding chat (Cloudflare Worker /assist -> Gemini). It knows the library,
// the community submissions and the wanted list, and suggests manufacturer parts that are not in the library yet,
// each with a one-click prompt for the user's own AI agent to add it.
(function () {
  const $ = (id) => document.getElementById(id), esc = OL.esc;
  const wrap = document.querySelector('.searchwrap'), q = $('q'), hero = $('toolbar');
  if (!wrap || !q) return;
  const PH = q.placeholder;
  const AI_PH = 'Describe what you need, e.g. “a hinge I can lift off for a thin steel door”';
  const ICON = {
    search: '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M13 13l4.5 4.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    spark: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 1.8l1.7 4.6a3 3 0 0 0 1.8 1.8l4.6 1.7-4.6 1.7a3 3 0 0 0-1.8 1.8L10 18.2l-1.7-4.6a3 3 0 0 0-1.8-1.8L1.9 9.9l4.6-1.7a3 3 0 0 0 1.8-1.8z" fill="currentColor"/><path d="M16.3 1.6l.5 1.4 1.4.5-1.4.5-.5 1.4-.5-1.4-1.4-.5 1.4-.5z" fill="currentColor" opacity=".7"/></svg>',
    send: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 16V4M5 9l5-5 5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    stop: '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="5.5" y="5.5" width="9" height="9" rx="2" fill="currentColor"/></svg>',
    ext: '<svg viewBox="0 0 12 12" width="10" height="10" aria-hidden="true"><path d="M4.5 2.5h5v5M9.5 2.5L3 9" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>',
    check: '<svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M2.5 6.2l2.3 2.3 4.7-5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    globe: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M3 12h18M12 3c2.6 2.5 3.9 5.5 3.9 9s-1.3 6.5-3.9 9c-2.6-2.5-3.9-5.5-3.9-9S9.4 5.5 12 3z" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M4.6 7.5h14.8M4.6 16.5h14.8" fill="none" stroke="currentColor" stroke-width="1.1" opacity=".55"/></svg>',
    copy: '<svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M10.5 3.5v-.4A1.6 1.6 0 0 0 8.9 1.5H3.1A1.6 1.6 0 0 0 1.5 3.1v5.8a1.6 1.6 0 0 0 1.6 1.6h.4" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
    up: '<svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><path d="M5 7l2.6-5c1 0 1.7.8 1.5 1.8L8.7 6.5h3.6c.9 0 1.5.8 1.3 1.7l-1 4.6c-.2.7-.8 1.2-1.5 1.2H5zM2 7h3v7H2z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>',
    down: '<svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" style="transform:scaleY(-1)"><path d="M5 7l2.6-5c1 0 1.7.8 1.5 1.8L8.7 6.5h3.6c.9 0 1.5.8 1.3 1.7l-1 4.6c-.2.7-.8 1.2-1.5 1.2H5zM2 7h3v7H2z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>',
    code: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    plus: '<svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M6 2v8M2 6h8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  };

  // ---- Search / Ask AI toggle inside the hero search box
  const kbd = wrap.querySelector('kbd'); if (kbd) kbd.remove();
  const lead = wrap.querySelector('svg'); lead.classList.add('lead');
  const seg = document.createElement('div');
  seg.className = 'modeseg'; seg.setAttribute('role', 'tablist');
  seg.innerHTML = `<button type="button" data-m="search" role="tab" title="Search the library (/)">${ICON.search}<span>Search</span></button><button type="button" data-m="ai" role="tab" title="Ask the AI parts finder (⌘I)">${ICON.spark}<span>Ask AI</span></button><i class="thumb"></i>`;
  wrap.appendChild(seg);
  const heroSend = document.createElement('button');
  heroSend.type = 'button'; heroSend.className = 'aisend'; heroSend.title = 'Ask (Enter)'; heroSend.innerHTML = ICON.send;
  wrap.appendChild(heroSend);
  // Once a conversation exists, the hero box becomes a "continue" bar; the bottom composer is the only input.
  const cont = document.createElement('div');
  cont.className = 'aicont';
  cont.innerHTML = `<button type="button" class="aicont-go">${ICON.spark}<span>Continue your conversation</span><b>↓</b></button><button type="button" class="aicont-new" title="Start over">New chat</button>`;
  wrap.appendChild(cont);
  cont.querySelector('.aicont-go').onclick = () => { toBottom(); box.focus({preventScroll: true}); };
  cont.querySelector('.aicont-new').onclick = () => { stop(); msgs = []; newSid(); save(); render(); q.focus(); };

  // ---- chat panel + pinned composer
  const panel = document.createElement('section');
  panel.className = 'assist'; panel.id = 'assist'; panel.hidden = true;
  panel.innerHTML = `<div class="ainner" id="ai-log"></div>
    <div class="acompose" id="ai-compose" hidden><div class="abox">
      <textarea id="ai-in" rows="1" placeholder="Ask a follow-up, or describe another part…"></textarea>
      <button type="button" id="ai-go" class="ago" title="Send (Enter)">${ICON.send}</button></div>
      <div class="small mut ahint">Enter to send · Shift+Enter for a new line · AI suggestions can be wrong: check the manufacturer's drawing · <a href="#" class="rnote">Research study</a></div></div>`;
  hero.after(panel);
  const log = $('ai-log'), compose = $('ai-compose'), box = $('ai-in'), go = $('ai-go');

  let ai = false, busy = null; // busy = AbortController while waiting
  let msgs = [], sid = '';
  try { sid = sessionStorage.getItem('ol-ai-sid') || ''; } catch (e) {}
  const newSid = () => { sid = Math.random().toString(36).slice(2, 12); try { sessionStorage.setItem('ol-ai-sid', sid); } catch (e) {} };
  if (!sid) newSid();
  const event = (id, type, extra) => { if (id) OL.apiPost('/ai/event', {id, type, ...extra}).catch(() => {}); };
  try { msgs = JSON.parse(sessionStorage.getItem('ol-ai-chat') || '[]'); } catch (e) { msgs = []; }
  const save = () => { try { sessionStorage.setItem('ol-ai-chat', JSON.stringify(msgs.slice(-30))); } catch (e) {} };

  function setMode(on, focus = true, remember = false) {
    ai = on;
    document.body.classList.toggle('ai-on', on);
    seg.querySelectorAll('button').forEach((b) => b.classList.toggle('on', (b.dataset.m === 'ai') === on));
    wrap.querySelector('svg.lead').innerHTML = (on ? ICON.spark : ICON.search).replace(/^<svg[^>]*>|<\/svg>$/g, '');
    q.placeholder = on ? AI_PH : PH;
    panel.hidden = !on;
    if (on) render(); else q.dispatchEvent(new Event('input'));
    if (remember) try { localStorage.setItem('ol-ai-mode', on ? '1' : '0'); } catch (e) {}
    if (!on) document.body.classList.remove('ai-chatting');
    if (focus) (on && msgs.length ? box : q).focus();
  }
  seg.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) setMode(b.dataset.m === 'ai', true, true); });
  // In AI mode the hero box starts a chat; keep typing from filtering the grid.
  wrap.addEventListener('input', (e) => { if (ai && e.target === q) e.stopPropagation(); }, true);
  wrap.addEventListener('keydown', (e) => {
    if (e.target !== q) return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'i') { e.preventDefault(); e.stopPropagation(); setMode(!ai); return; }
    if (!ai) return;
    e.stopPropagation();
    if (e.key === 'Enter') { e.preventDefault(); ask(q.value); }
    if (e.key === 'Escape') { if (q.value) q.value = ''; else setMode(false); }
  }, true);
  heroSend.onclick = () => ask(q.value);
  document.addEventListener('keydown', (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'i' && e.target !== q) { e.preventDefault(); setMode(!ai); } });
  document.querySelectorAll('.topbar .seg button').forEach((b) => b.addEventListener('click', () => { if (ai) setMode(false, false); }));

  // composer
  const grow = () => { box.style.height = '33px'; if (box.value) box.style.height = Math.min(Math.max(box.scrollHeight, 33), 180) + 'px'; };
  box.addEventListener('input', grow);
  box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) ask(box.value); } });
  go.onclick = () => { if (busy) stop(); else ask(box.value); };
  function stop() { if (busy) busy.abort(); }
  function setBusy(ctrl) {
    busy = ctrl;
    go.classList.toggle('stop', !!ctrl); go.innerHTML = ctrl ? ICON.stop : ICON.send; go.title = ctrl ? 'Stop' : 'Send (Enter)';
    heroSend.disabled = !!ctrl;
  }

  const EXAMPLES = [
    'A hinge I can lift off for a thin steel door',
    'Lock a sliding drawer with a spring pin',
    'Quick clamp to hold parts on a welding jig',
    'Fold-down shelf that locks up and down',
  ];

  function promptFor(w) {
    const what = [w.vendor, w.part, w.name].filter(Boolean).join(' ') + (w.url ? ' (' + w.url + ')' : '');
    return OL.addPrompt(what);
  }

  // One result = one horizontal card with an unmistakable status badge.
  function card(kind, x, i, k, project) {
    if (kind === 'lib') return `
      <a class="rcard lib" data-ev="${i}" data-what="${esc(x.code)}" href="part.html?part=${encodeURIComponent(x.slug)}"><span class="rspine" title="In the library, ready to download"><span>Library</span></span>
        <div class="rthumb">${x.thumb ? `<img src="data/${esc(x.thumb)}" alt="" loading="lazy">` : ''}</div>
        <div class="rbody">
          <div class="rtitle"><b>${esc(x.code)}</b> <span class="mut">${esc(x.title)}</span>${x.fit === 'partial' ? ' <span class="rfit" title="Close, but not an exact match for what you described">partial fit</span>' : ''}</div>
          <p>${esc(x.why)}</p>
          <div class="rmeta">${x.joints ? `<span class="chip">${esc(x.joints)}</span>` : ''}${x.sizes ? `<span class="chip">${esc(x.sizes)} sizes</span>` : ''}<span class="rgo">Open 3D model →</span></div></div></a>`;
    if (kind === 'com') return `
      <a class="rcard com" data-ev="${i}" data-what="${esc(x.family)}" href="c.html?id=${encodeURIComponent(x.id)}"><span class="rspine" title="Community: added by a contributor with their AI agent, usable now; anyone can comment or improve it"><span>Community</span></span>
        <div class="rthumb">${x.img ? `<img src="${esc(x.img)}" crossorigin="anonymous" data-key-white alt="">` : ''}</div>
        <div class="rbody">
          <div class="rtitle"><b>${esc(x.family)}</b></div>
          <p>${esc(x.why)}</p>
          <div class="rmeta"><span class="chip">${esc(x.review)}</span><span class="rgo">Open 3D model →</span></div></div></a>`;
    if (kind === 'open') return `
      <a class="rcard open" data-ev="${i}" data-what="${esc(x.lib + ' ' + x.module)}" href="${esc(x.url)}" target="_blank" rel="noopener"><span class="rspine" title="Open source: generate it yourself with a free parametric CAD library"><span>Open source</span></span>
        <div class="rthumb web"><i>${ICON.code}</i><span>${esc(x.tool)}</span></div>
        <div class="rbody">
          <div class="rtitle"><b>${esc(x.module)}</b> <span class="mut">${esc(x.lib)}</span></div>
          <p>${esc(x.why)}</p>
          <div class="rmeta"><span class="chip">free · parametric</span><span class="rgo">Read the docs ${ICON.ext}</span></div></div></a>`;
    return `
      <div class="rcard web"><span class="rspine" title="Not modelled yet: a real manufacturer part nobody has added"><span>Not modelled</span></span>
        <div class="rthumb web" title="A manufacturer part on the web, not in the library yet"><i>${ICON.globe}</i><span>${esc(x.vendor || 'Web')}</span></div>
        <div class="rbody">
          <div class="rtitle"><b>${esc(x.part)}</b> <span class="mut">${esc(x.name)} · ${esc(x.vendor)}</span></div>
          <p>${esc(x.why)}</p>
          <div class="rmeta">
            ${project ? `<button class="btn ghost addp plain" data-i="${i}" data-k="${k}">Add only this part</button>` : `<button class="btn addp" data-i="${i}" data-k="${k}">${ICON.spark} Contribute this part</button>`}
            ${x.url ? `<a class="rlink" data-ev="${i}" data-what="${esc(x.vendor + ' ' + x.part)}" href="${esc(x.url)}" target="_blank" rel="noopener" title="${x.link === 'ok' ? 'Link checked just now' : 'Manufacturer page'}">Product page ${ICON.ext}</a>` : `<a class="rlink" data-ev="${i}" data-what="${esc(x.vendor + ' ' + x.part)}" href="${esc(x.search)}" target="_blank" rel="noopener" title="The AI couldn't confirm the exact page, so this searches the maker's site">Find it on the maker's site ${ICON.ext}</a>`}
          </div></div></div>`;
  }
  function contributeHTML(m, old) {
    const w = m.w || {};
    return `<div class="amsg bot${old ? ' old' : ''}"><div class="av">${ICON.spark}</div><div class="bcol"><div class="btext">Nice, let's get <b>${esc([w.vendor, w.part].filter(Boolean).join(' '))}</b> into the library. Paste this into a coding agent, ideally on your computer: Claude Code (or the Code tab in the Claude desktop app), Codex or Gemini CLI. It finds the manufacturer's drawing, builds the part with every size and its motion, checks it, and publishes it here, credited to you. Plain chat apps like Claude.ai or ChatGPT often can't install the CAD tools, so they work less reliably.</div>
      <div class="cblock"><div class="chead"><span>Prompt</span><button class="cpy" title="Copy">${ICON.copy}<span>Copy</span></button></div><pre><code>${esc(m.prompt || '')}</code></pre></div>
      <div class="small mut" style="margin-top:6px">${'Includes a private token that links the part to you. <a href="me.html">Sign up</a> any time, before or after, to see your parts and their comments in one place.'}</div></div></div>`;
  }
  function resultsHTML(d, i) {
    const all = [...(d.library || []).map((x) => card('lib', x, i)), ...(d.community || []).map((x) => card('com', x, i)), ...(d.web || []).map((x, k) => card('web', x, i, k, !!d.plan)), ...(d.open || []).map((x) => card('open', x, i))];
    if (!all.length) return d.plan ? planHTML(d.plan, i) : '';
    const nl = (d.library || []).length, nw = (d.web || []).length;
    const nc = (d.community || []).length, no = (d.open || []).length;
    return `<div class="rsum small">${nl ? `<span class="k lib">${nl} in the library</span>` : ''}${nc ? `<span class="k com">${nc} community</span>` : ''}${nw ? `<span class="k web">${nw} not modelled yet</span>` : ''}${no ? `<span class="k open">${no} open source</span>` : ''}</div><div class="rgrid">${all.join('')}</div>${d.plan ? planHTML(d.plan, i) : ''}`;
  }
  // A whole project: bill of materials + steps, a CSV download and a prompt to build the assembly with the person's own agent.
  const SRC = {library: 'Library', community: 'Community', manufacturer: 'Buy', 'open-source': 'Open source', stock: 'Stock'};
  function planHTML(p, i) {
    const ref = (r) => r.slug ? `<a href="part.html?part=${encodeURIComponent(r.slug)}">${esc(r.ref)}</a>` : r.id ? `<a href="c.html?id=${encodeURIComponent(r.id)}">${esc(r.ref || 'open')}</a>` : esc(r.ref || '');
    return `<div class="aplan"><div class="aph"><b>${esc(p.title)}</b><span class="small mut">Beta · Rough first list</span></div>
      <p class="small mut apn">A quick starting point, not checked. Your AI agent picks the final parts and sizes, tests that they fit and move, and adds any missing part to the library.</p>
      <table class="bom"><thead><tr><th>Qty</th><th>Item</th><th>Source</th><th>Part no.</th><th>Note</th></tr></thead><tbody>
      ${p.bom.map((r) => `<tr><td class="n">${esc(r.qty)}</td><td>${esc(r.item)}</td><td><span class="src s-${esc(r.source.replace(/\W/g, ''))}">${esc(SRC[r.source] || r.source)}</span></td><td>${ref(r)}</td><td class="mut">${esc(r.note || '')}</td></tr>`).join('')}</tbody></table>
      ${p.steps && p.steps.length ? `<ol class="steps">${p.steps.map((x) => `<li>${esc(x)}</li>`).join('')}</ol>` : ''}
      <div class="apact"><button class="btn pri" data-build="${i}">${ICON.spark} Design and build this with your AI agent</button><button class="btn ghost" data-csv="${i}">Download list (CSV)</button></div></div>`;
  }
  function csvOf(p) {
    const q = (x) => '"' + String(x == null ? '' : x).replace(/"/g, '""') + '"';
    return [['Qty', 'Item', 'Source', 'Part number', 'Note'], ...p.bom.map((r) => [r.qty, r.item, SRC[r.source] || r.source, r.ref, r.note])].map((r) => r.map(q).join(',')).join('\r\n');
  }
  function buildHTML(m, old) {
    return `<div class="amsg bot${old ? ' old' : ''}"><div class="av">${ICON.spark}</div><div class="bcol"><div class="btext">Here's a prompt for your coding agent (Claude Code, Codex or Gemini CLI). It starts from what you asked for, designs the whole thing, picks the parts, adds any that are missing from the library, and gives you a 3D model that moves, a parts list and a picture. Add anything it should know first, like the size or the load. When it's done, it can share the result on <a href="assemblies.html">Assemblies</a>.</div>
      <div class="cblock"><div class="chead"><span>Prompt</span><button class="cpy" title="Copy">${ICON.copy}<span>Copy</span></button></div><pre><code>${esc(m.prompt || '')}</code></pre></div></div></div>`;
  }
  function feedbackHTML(m, i) {
    if (!m.data || !m.data.id) return '';
    const v = m.vote || 0;
    return `<div class="afb" data-i="${i}"><button class="ghost${v === 1 ? ' on' : ''}" data-vote="1" title="Helpful">${ICON.up}</button><button class="ghost${v === -1 ? ' on' : ''}" data-vote="-1" title="Not helpful">${ICON.down}</button>${v === -1 && !m.noted ? `<input type="text" class="afnote" placeholder="What was wrong? (optional, Enter to send)">` : v ? '<span class="small mut">Thanks, this helps us improve it.</span>' : ''}</div>`;
  }

  let shown = 0, busyShown = false;   // messages already on screen don't replay their entrance animation
  function render() {
    document.body.classList.toggle('ai-chatting', msgs.length > 0 || !!busy);
    if (!msgs.length && !busy) { shown = 0; busyShown = false;
      compose.hidden = true;
      log.innerHTML = `<div class="ahello">
        <div class="aorb">${ICON.spark}</div>
        <h3>What are you building?</h3>
        <p class="mut">Describe the motion, size, material or where it goes. I'll show what's already in the library, what the community is adding, and manufacturer parts we don't have yet.</p>
        <div class="achips">${EXAMPLES.map((x) => `<button class="achip">${esc(x)}</button>`).join('')}</div>
        <p class="small mut rnotice">This is part of a research study on how people use AI to find and make parts. Your messages and the answers are stored without your name, for the research team only. Please don't enter personal details. <a href="#" class="rnote">More</a></p></div>`;
      log.querySelectorAll('.achip').forEach((b) => b.onclick = () => ask(b.textContent));
      return;
    }
    compose.hidden = false;
    const last = msgs.length - 1;
    log.innerHTML = `<div class="atop"><span class="small mut">${ICON.spark} Parts finder</span><button class="ghost small" id="ai-new">New chat</button></div>
      <div class="small mut rbar">Research study: your messages and the answers are stored without your name, for the research team only. Please don't enter personal details. <a href="#" class="rnote">More</a></div>
      ${msgs.map((m, i) => m.role === 'user'
        ? `<div class="amsg user${i < shown ? ' old' : ''}"><div class="bubble">${esc(m.text)}</div></div>`
        : m.kind === 'contribute' ? contributeHTML(m, i < shown)
        : m.kind === 'build' ? buildHTML(m, i < shown)
        : `<div class="amsg bot${m.error ? ' err' : ''}${i < shown ? ' old' : ''}"><div class="av">${ICON.spark}</div><div class="bcol"><div class="btext">${esc(m.text)}</div>${m.data ? resultsHTML(m.data, i) + feedbackHTML(m, i) : ''}
            ${i === last && m.data && m.data.follow_up && m.data.follow_up.length && !busy ? `<div class="achips fu">${m.data.follow_up.map((x) => `<button class="achip">${esc(x)}</button>`).join('')}</div>` : ''}
            ${m.error && i === last ? '<button class="achip" id="ai-retry">Try again</button>' : ''}</div></div>`).join('')}
      ${busy ? `<div class="amsg bot${busyShown ? ' old' : ''}"><div class="av pulse">${ICON.spark}</div><div class="bcol"><div class="typing"><i></i><i></i><i></i><span class="mut small" id="ai-status">Looking through the library…</span></div></div></div>` : ''}`;
    shown = msgs.length; busyShown = !!busy;
    log.querySelectorAll('.fu .achip').forEach((b) => b.onclick = () => ask(b.textContent));
    const rt = $('ai-retry'); if (rt) rt.onclick = () => { msgs.pop(); const u = msgs.pop(); ask(u ? u.text : ''); };
    $('ai-new').onclick = () => { stop(); msgs = []; shown = 0; newSid(); save(); render(); window.scrollTo({top: 0, behavior: 'smooth'}); q.focus(); };
    log.querySelectorAll('[data-ev]').forEach((a) => a.addEventListener('click', () => { const m = msgs[+a.dataset.ev]; event(m && m.data && m.data.id, 'open', {item: {part: a.dataset.what}}); }));
    log.querySelectorAll('[data-vote]').forEach((b) => b.onclick = () => {
      const i = +b.closest('.afb').dataset.i, m = msgs[i], v = +b.dataset.vote;
      m.vote = m.vote === v ? 0 : v; m.noted = false; save(); render();
      event(m.data.id, 'vote', {vote: m.vote || null});
      const n = log.querySelector(`.afb[data-i="${i}"] .afnote`); if (n) n.focus();
    });
    log.querySelectorAll('.afnote').forEach((n) => n.onkeydown = (e) => { if (e.key === 'Enter' && n.value.trim()) { const m = msgs[+n.closest('.afb').dataset.i]; m.noted = true; save(); event(m.data.id, 'vote', {vote: -1, note: n.value.trim()}); render(); } });
    log.querySelectorAll('[data-csv]').forEach((b) => b.onclick = () => {
      const p = msgs[+b.dataset.csv].data.plan, a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csvOf(p)], {type: 'text/csv'})); a.download = (p.title || 'bom').replace(/[^\w-]+/g, '-').toLowerCase() + '-bom.csv'; a.click();
      event(msgs[+b.dataset.csv].data.id, 'csv');
    });
    log.querySelectorAll('[data-build]').forEach((b) => b.onclick = () => {
      const m0 = msgs[+b.dataset.build];
      msgs.push({role: 'assistant', local: true, kind: 'build', prompt: OL.assemblePrompt(m0.data.plan, msgs.slice(0, +b.dataset.build).filter((m) => m.role === 'user').map((m) => m.text))}); save(); render();
      event(m0.data.id, 'build');
      requestAnimationFrame(() => { const bots = log.querySelectorAll('.amsg.bot'), lb = bots[bots.length - 1]; if (lb) lb.scrollIntoView({behavior: 'smooth', block: 'start'}); });
    });
    log.querySelectorAll('.addp').forEach((b) => b.onclick = () => {
      const w = msgs[+b.dataset.i].data.web[+b.dataset.k];
      event(msgs[+b.dataset.i].data.id, 'want', {item: w});
      msgs.push({role: 'assistant', local: true, kind: 'contribute', w, prompt: promptFor(w)}); save(); render();
      requestAnimationFrame(() => { const bots = log.querySelectorAll('.amsg.bot'), lb = bots[bots.length - 1]; if (lb) lb.scrollIntoView({behavior: 'smooth', block: 'start'}); });
    });
    log.querySelectorAll('.cblock .cpy').forEach((b) => b.onclick = () => OL.copyText(b.closest('.cblock').querySelector('code').textContent, b.querySelector('span') || b));
  }

  // Put the chat in "chat window" position: the hero scrolls just out of view above it.
  function toChatView(smooth = true) {
    const top = panel.getBoundingClientRect().top + window.scrollY - 8;
    window.scrollTo({top, behavior: smooth ? 'smooth' : 'auto'});
  }
  function toBottom() { window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'smooth'}); }

  async function ask(text) {
    text = String(text || '').trim();
    if (!text || busy) return;
    if (!ai) setMode(true, false);
    const first = !msgs.length;
    msgs.push({role: 'user', text}); q.value = ''; box.value = ''; grow();
    const ctrl = new AbortController(); setBusy(ctrl); render(); save();
    requestAnimationFrame(() => { if (first) toChatView(); else toBottom(); box.focus(); });
    const steps = ['Looking through the library…', 'Checking community parts…', 'Thinking about manufacturer parts…', 'Checking links…'];
    let si = 0; const tick = setInterval(() => { const s = $('ai-status'); if (s) s.textContent = steps[Math.min(++si, steps.length - 1)]; }, 1400);
    try {
      const r = await fetch(OL.API + '/assist', {method: 'POST', signal: ctrl.signal, headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({sid, messages: msgs.filter((m) => !m.error && !m.stopped && !m.local).map((m) => ({role: m.role, text: m.role === 'assistant' ? summarize(m) : m.text}))})});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || 'HTTP ' + r.status);
      msgs.push({role: 'assistant', text: d.reply || 'Here is what I found.', data: d});
    } catch (e) {
      if (e.name === 'AbortError') msgs.push({role: 'assistant', text: 'Stopped.', stopped: true});
      else msgs.push({role: 'assistant', text: e.message || 'Something went wrong.', error: true});
    } finally {
      clearInterval(tick); setBusy(null); save(); render();
      requestAnimationFrame(() => {
        const bots = log.querySelectorAll('.amsg.bot'), lb = bots[bots.length - 1];
        if (lb) { const y = lb.getBoundingClientRect().top + window.scrollY - 90; if (y > window.scrollY) window.scrollTo({top: y, behavior: 'smooth'}); }
        box.focus();
      });
    }
  }
  // what the model sees of its own earlier answers
  function summarize(m) {
    const d = m.data || {}, parts = [m.text];
    if (d.library && d.library.length) parts.push('Library picks: ' + d.library.map((p) => p.code).join(', '));
    if (d.web && d.web.length) parts.push('Manufacturer picks: ' + d.web.map((w) => `${w.vendor} ${w.part}`).join(', '));
    if (d.open && d.open.length) parts.push('Open-source picks: ' + d.open.map((o) => `${o.lib} ${o.module}`).join(', '));
    if (d.plan) parts.push('Plan "' + d.plan.title + '" BOM: ' + d.plan.bom.map((r) => `${r.qty} x ${r.item}${r.ref ? ' (' + r.ref + ')' : ''}`).join('; '));
    return parts.join('\n');
  }

  document.addEventListener('click', (e) => { const a = e.target.closest('.rnote'); if (!a) return; e.preventDefault();
    alert('Research study\n\nThis library is part of a university research project on how people use AI to find, design and share mechanical parts.\n\nWhen you use Ask AI we store your messages, the answers, and which suggestions you click or rate, so the research team can study how it is used and improve it. They are stored without your name or IP address, under a random chat number and a scrambled code that only lets us count visitors. If you type something personal in a message, it is stored as you typed it, so please leave personal details out. The raw data is only for the research team. Publications may describe overall patterns or quote short examples with identifying details removed.\n\nIf you do not want your questions recorded, use Search instead.\n\nWe also keep daily totals of visits, the site people came from, pages opened, downloads, copied prompts and errors. These totals use no cookies and do not store your IP address or anything that identifies you.'); });
  let start = true;   // Ask AI is the default; people who switch to Search keep it
  try { start = localStorage.getItem('ol-ai-mode') !== '0'; } catch (e) {}
  const sp = new URLSearchParams(location.search);
  if (sp.get('ai') === '1' || location.hash === '#ai') start = true;
  if (sp.get('ai') === '0' || sp.get('q') || /^#(contribute|table|parts)$/.test(location.hash)) start = false;
  setMode(start, false);
  if (sp.get('ask')) ask(sp.get('ask'));
})();

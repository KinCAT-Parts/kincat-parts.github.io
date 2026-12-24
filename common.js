// Shared helpers for Open Hardware Library pages (no build step, no frameworks).
const OL = {};
OL.esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
OL.json = async (u) => { const r = await fetch(u, {cache: 'no-cache'}); if (!r.ok) throw new Error(u + ': ' + r.status); return r.json(); };
OL.fmtBytes = b => b == null ? '' : b > 1e6 ? (b / 1e6).toFixed(1) + ' MB' : b > 1e3 ? Math.round(b / 1e3) + ' kB' : b + ' B';
OL.store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
};
OL.baseUrl = () => new URL('.', location.href).href.replace(/\/$/, '');

OL.statusClass = tier => (tier === 'Rig-Verified' || tier === 'Maintainer-Reviewed' || tier === 'CI-Checked') ? 'st-complete' : tier === 'Draft' ? 'st-error' : 'st-none';
OL.tierChip = tier => {
  const cls = (tier === 'Rig-Verified' || tier === 'Maintainer-Reviewed') ? 'ok' : tier === 'CI-Checked' ? 'acc' : 'warn';
  return `<span class="chip ${cls}" title="${OL.esc(OL.tierHelp(tier))}">${OL.esc(OL.tierName(tier))}</span>`;
};

OL.tierName = t => ({'Rig-Verified': 'Fit-tested', 'CI-Checked': 'Auto-checked', 'Maintainer-Reviewed': 'Reviewed', 'Draft': 'Draft'})[t] || t || 'Draft';
OL.tierHelp = t => ({'Rig-Verified': 'Opens without errors in FreeCAD, every catalog size rebuilds, and it was bolted onto a test plate and moved through its range without collisions.', 'CI-Checked': 'Opens without errors in FreeCAD and every catalog size rebuilds.', 'Draft': 'Not yet checked automatically.'})[t] || '';

// Forgiving search: every word must match somewhere (substring, ignoring spaces/punctuation, prefix, or a small typo).
OL.norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9.]+/g, ' ').trim();
OL.lev = (a, b, max) => {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({length: b.length + 1}, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i]; let best = i;
    for (let j = 1; j <= b.length; j++) { cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); best = Math.min(best, cur[j]); }
    if (best > max) return max + 1; prev = cur;
  }
  return prev[b.length];
};
OL.index = parts => { const n = OL.norm(parts.filter(Boolean).join(' ')); return {n, compact: n.replace(/[ .]/g, ''), words: [...new Set(n.split(' '))]}; };
OL.fuzzyScore = (q, ix) => {
  const toks = OL.norm(q).split(' ').filter(Boolean);
  if (!toks.length) return 1;
  // also try the whole query without spaces ("gn 237" -> "gn237") against the compact form
  const whole = toks.join('');
  let score = 0;
  for (const t0 of toks) {
    const t = t0.length > 3 ? t0.replace(/(es|s)$/, '') : t0;
    let s = 0;
    if (ix.words.includes(t0) || ix.words.includes(t)) s = 10;
    else if (ix.words.some(w => w.startsWith(t))) s = 7;
    else if (ix.n.includes(t) || ix.compact.includes(t.replace(/\./g, ''))) s = 5;
    else if (t.length >= 4) { const max = t.length >= 7 ? 2 : 1; if (ix.words.some(w => OL.lev(t, w.slice(0, t.length), max) <= max || OL.lev(t, w.slice(0, t.length + 1), max) <= max || OL.lev(t, w, max) <= max)) s = 3; }
    if (!s && whole.length >= 3 && ix.compact.includes(whole)) s = 8;
    if (!s) return 0;
    score += s;
  }
  return score;
};

// Generic JSON renderer: arrays of objects become tables, objects become definition lists.
OL.renderJSON = function (v, depth = 0) {
  if (v === null || v === undefined) return '<span class="mut">null</span>';
  if (typeof v !== 'object') return OL.esc(typeof v === 'number' ? (Number.isInteger(v) ? v : +v.toPrecision(6)) : v);
  if (Array.isArray(v)) {
    if (!v.length) return '<span class="mut">[]</span>';
    if (v.every(x => x === null || typeof x !== 'object')) return OL.esc(v.map(x => typeof x === 'number' ? +x.toPrecision(6) : x).join(', '));
    if (v.every(x => x && typeof x === 'object' && !Array.isArray(x))) {
      const cols = []; v.forEach(x => Object.keys(x).forEach(k => { if (!cols.includes(k)) cols.push(k); }));
      const rows = v.slice(0, 400);
      return '<div style="overflow:auto"><table><tr>' + cols.map(c => '<th>' + OL.esc(c) + '</th>').join('') + '</tr>' +
        rows.map(r => '<tr>' + cols.map(c => '<td>' + (c in r ? OL.renderJSON(r[c], depth + 1) : '') + '</td>').join('') + '</tr>').join('') + '</table></div>' +
        (v.length > 400 ? '<p class="mut">' + (v.length - 400) + ' more rows not shown</p>' : '');
    }
    return '<ol>' + v.map(x => '<li>' + OL.renderJSON(x, depth + 1) + '</li>').join('') + '</ol>';
  }
  const ks = Object.keys(v);
  if (!ks.length) return '<span class="mut">{}</span>';
  return '<dl>' + ks.map(k => '<dt>' + OL.esc(k) + '</dt><dd>' + OL.renderJSON(v[k], depth + 1) + '</dd>').join('') + '</dl>';
};

// Theme management: supports URL override (?theme=dark|light|auto or #theme=dark|light), localStorage, and system prefers-color-scheme.
OL.getThemeMode = function () {
  const qs = new URLSearchParams(location.search), hs = new URLSearchParams(location.hash.slice(1));
  const u = qs.get('theme') || hs.get('theme');
  if (u === 'dark' || u === 'light' || u === 'auto') return u;
  const s = OL.store.get('ol-theme', 'auto');
  return (s === 'dark' || s === 'light') ? s : 'auto';
};
OL.applyTheme = function (mode) {
  if (mode === 'dark' || mode === 'light') document.documentElement.dataset.theme = mode;
  else delete document.documentElement.dataset.theme;
};
OL.theme = function () { OL.applyTheme(OL.getThemeMode()); };
OL.theme();

OL.wireTheme = function (btn, onChange) {
  if (!btn) return;
  const order = ['auto', 'dark', 'light'];
  const labels = {auto: 'Auto', dark: 'Dark', light: 'Light'};
  let cur = OL.getThemeMode();
  const icons = {
    light: '<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><circle cx="10" cy="10" r="3.6" fill="currentColor"/><g stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M10 1.8v2.1M10 16.1v2.1M1.8 10h2.1M16.1 10h2.1M4.2 4.2l1.5 1.5M14.3 14.3l1.5 1.5M4.2 15.8l1.5-1.5M14.3 5.7l1.5-1.5"/></g></svg>',
    dark: '<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M15.8 12.6A6.6 6.6 0 0 1 7.4 4.2a6.6 6.6 0 1 0 8.4 8.4z" fill="currentColor"/></svg>',
    auto: '<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><circle cx="10" cy="10" r="6.6" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M10 3.4a6.6 6.6 0 0 1 0 13.2z" fill="currentColor"/></svg>'
  };
  const sync = () => { btn.innerHTML = icons[cur]; btn.classList.add('iconbtn'); btn.title = 'Theme: ' + labels[cur] + ' (click to switch)'; btn.setAttribute('aria-label', btn.title); };
  sync();
  btn.onclick = () => {
    cur = order[(order.indexOf(cur) + 1) % order.length];
    OL.store.set('ol-theme', cur);
    OL.applyTheme(cur);
    sync();
    if (onChange) onChange(cur);
  };
};

OL.copyText = async function (txt, btn) {
  txt = OL.unmask(txt);
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(txt);
    else {
      const ta = document.createElement('textarea'); ta.value = txt; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
    }
    if (btn) {
      const prev = btn.textContent; btn.textContent = 'Copied'; btn.classList.add('on');
      setTimeout(() => { btn.textContent = prev; btn.classList.remove('on'); }, 1400);
    }
  } catch (e) {}
};

// Community submissions API (Cloudflare Worker + R2). Override for testing with ?api=<url>.
OL.API = new URLSearchParams(location.search).get('api') || 'https://parts-library-api.danishhumair.workers.dev';

// If the visitor signed up (me.html), prompts carry their contributor token so submissions link to their account.
// People arriving from the library's old address bring their private key and token along (kept out of the URL afterwards).
(() => { try {
  if (!location.hash.startsWith('#ol-import=')) return;
  const [k, t, h] = location.hash.slice(11).split(',').map(decodeURIComponent);
  if (/^https:\/\/(www\.)?danishhumair\.com(\/|$)/.test(document.referrer) && /^plk_[A-Za-z0-9_-]{20,}$/.test(k) && !localStorage.getItem('ol-signed')) {
    const oldK = localStorage.getItem('ol-key'), oldT = localStorage.getItem('ol-token'), signed = /^pct_[A-Za-z0-9_-]{20,}$/.test(t);
    if (signed || !oldK) localStorage.setItem('ol-key', k);
    if (signed) {
      localStorage.setItem('ol-token', t); localStorage.setItem('ol-signed', '1');
      // Parts already added here as a guest join the account that just arrived.
      if (oldK || oldT) setTimeout(() => fetch(OL.API + '/account', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: k, token: oldT || '', link_key: oldK || ''})}).catch(() => {}), 0);
    }
  }
  history.replaceState(null, '', location.pathname + location.search + (h || ''));
} catch (e) {} })();
// Prompts on the page show a masked token; the Copy buttons and Ctrl/Cmd+C put the real one on the clipboard.
OL.TOKEN_MASK = 'pct_\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022';
// Everyone has a token, signed up or not: parts sent with it are kept for this browser and linked when the person signs up.
OL.token = () => { try { let t = localStorage.getItem('ol-token'); if (!t) { const a = new Uint8Array(24); crypto.getRandomValues(a); t = 'pct_' + btoa(String.fromCharCode(...a)).replace(/[+/=]/g, c => ({'+': '-', '/': '_', '=': ''})[c]); localStorage.setItem('ol-token', t); } return t; } catch (e) { return ''; } };
OL.unmask = (txt) => { const t = OL.token(); return t ? String(txt).split(OL.TOKEN_MASK).join(t) : txt; };
OL.tokenTail = () => OL.token() ? ` My contributor token: ${OL.TOKEN_MASK} (pass it with --token; keep it private).` : '';
document.addEventListener('copy', (e) => { const s = String(getSelection() || ''); if (!s.includes(OL.TOKEN_MASK) || !e.clipboardData) return; e.clipboardData.setData('text/plain', OL.unmask(s)); e.preventDefault(); });
OL.buildAgentPrompt = function (opts = {}) {
  const fam = (opts.family || '').trim(), url = (opts.url || '').trim();
  const what = url ? (fam ? `${fam} (${url})` : url) : (fam || '<part name, number, manufacturer or link, or the files you have>');
  return `Read https://kincat-parts.github.io/contribute.md and follow it to help me add this part to the library. You may install build123d and run the library's own scripts it points to. Part: ${what}.${OL.tokenTail()}`;
};

// Older chat-built previews were rendered on a white canvas. Key out the white that touches the border
// (flood fill, so white areas inside the part survive) so every thumbnail sits on the site's own background.
OL.unwhite = (img) => {
  if (img.dataset.unwhite) return; img.dataset.unwhite = '1';
  const show = () => img.classList.add('keyed');   // hidden by CSS until its background is gone, so no white box flashes up
  img.addEventListener('error', show, {once: true}); setTimeout(show, 6000);
  const run = () => {
    try {
      const w = img.naturalWidth, h = img.naturalHeight; if (!w || !h || w * h > 4e6) return show();
      const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d', {willReadFrequently: true});
      x.drawImage(img, 0, 0); const d = x.getImageData(0, 0, w, h), a = d.data;
      const white = (i) => a[i + 3] > 200 && a[i] > 236 && a[i + 1] > 236 && a[i + 2] > 236;
      if (![0, w - 1, (h - 1) * w, h * w - 1].every((p) => white(p * 4))) return show();   // already transparent / not a white render
      const seen = new Uint8Array(w * h), st = [];
      for (let i = 0; i < w; i++) st.push(i, (h - 1) * w + i);
      for (let j = 0; j < h; j++) st.push(j * w, j * w + w - 1);
      while (st.length) { const p = st.pop(); if (seen[p]) continue; seen[p] = 1; if (!white(p * 4)) continue; a[p * 4 + 3] = 0;
        const px = p % w; if (px > 0) st.push(p - 1); if (px < w - 1) st.push(p + 1); if (p >= w) st.push(p - w); if (p < w * (h - 1)) st.push(p + w); }
      for (let p = 0; p < w * h; p++) { const i = p * 4; if (a[i] > 249 && a[i + 1] > 249 && a[i + 2] > 249) a[i + 3] = 0; }   // see-through holes inside the part
      // peel the pale half-blended pixels left along the outline (they show as a jagged light border)
      for (let k = 0; k < 2; k++) { const cut = [];
        for (let p = w; p < w * (h - 1); p++) { const i = p * 4; if (!a[i + 3] || Math.min(a[i], a[i + 1], a[i + 2]) < 125) continue;
          if (!a[i - 1] || !a[i + 7] || !a[i + 3 - w * 4] || !a[i + 3 + w * 4]) cut.push(i); }
        cut.forEach((i) => { a[i + 3] = 0; }); }
      // drop the old matplotlib title: a thin band of rows at the top, separated from the part by empty rows
      const rowHas = (j) => { for (let i = 0; i < w; i++) if (a[(j * w + i) * 4 + 3] > 0) return true; return false; };
      let t0 = 0; while (t0 < h && !rowHas(t0)) t0++;
      let t1 = t0; while (t1 < h && rowHas(t1)) t1++;
      let g = t1; while (g < h && !rowHas(g)) g++;
      if (t0 < h * 0.25 && t1 - t0 < h * 0.05 && g - t1 > h * 0.02 && g < h) for (let j = t0; j < t1; j++) for (let i = 0; i < w; i++) a[(j * w + i) * 4 + 3] = 0;
      let x0 = w, y0 = h, x1 = 0, y1 = 0;   // trim the empty margin matplotlib leaves around the part
      for (let j = 0; j < h; j += 2) for (let i = 0; i < w; i += 2) if (a[(j * w + i) * 4 + 3] > 0) { if (i < x0) x0 = i; if (i > x1) x1 = i; if (j < y0) y0 = j; if (j > y1) y1 = j; }
      x.putImageData(d, 0, 0);
      if (x1 > x0 && y1 > y0) { const m = 8, cw = Math.min(w, x1 - x0 + 2 * m), ch = Math.min(h, y1 - y0 + 2 * m), o = document.createElement('canvas'); o.width = cw; o.height = ch;
        o.getContext('2d').drawImage(c, Math.max(0, x0 - m), Math.max(0, y0 - m), cw, ch, 0, 0, cw, ch); img.src = o.toDataURL('image/png'); }
      else img.src = c.toDataURL('image/png');
      show();
    } catch (e) { show(); /* cross-origin without CORS: leave as is */ }
  };
  img.complete && img.naturalWidth ? run() : img.addEventListener('load', run, {once: true});
};
OL.unwhiteAll = (root) => (root || document).querySelectorAll('img[data-key-white]').forEach(OL.unwhite);
if (typeof MutationObserver !== 'undefined') new MutationObserver(() => OL.unwhiteAll()).observe(document.documentElement, {childList: true, subtree: true});

window.RB = OL;

// ---- shared bits for community parts (homepage grid, c.html, me.html, review.html)
OL.LIB = 'https://kincat-parts.github.io';
OL.adminKey = () => { try { const q = new URLSearchParams(location.search).get('admin'); if (q) { localStorage.setItem('ol-admin', q); const u = new URL(location.href); u.searchParams.delete('admin'); history.replaceState(null, '', u.pathname + u.search + u.hash); return q; } return localStorage.getItem('ol-admin') || ''; } catch (e) { return ''; } };
OL.browserKey = () => { try { let k = localStorage.getItem('ol-key'); if (!k) { const a = new Uint8Array(32); crypto.getRandomValues(a); k = 'plk_' + btoa(String.fromCharCode(...a)).replace(/[+/=]/g, c => ({'+': '-', '/': '_', '=': ''})[c]); localStorage.setItem('ol-key', k); } return k; } catch (e) { return ''; } };
OL.apiGet = (path) => { const k = OL.adminKey(); return fetch(OL.API + path, {cache: 'no-store', headers: k ? {'X-Admin-Key': k} : {}}).then(r => r.json()); };
OL.apiPost = (path, body) => { const k = OL.adminKey(); return fetch(OL.API + path, {method: 'POST', headers: Object.assign({'Content-Type': 'application/json'}, k ? {'X-Admin-Key': k} : {}), body: JSON.stringify(body)}).then(r => r.json()); };
OL.addPrompt = (what) => `Read ${OL.LIB}/contribute.md and follow it to add this part to the library. Part: ${what || '<part name, number, manufacturer or link>'}.${OL.tokenTail()}`;
OL.pickPrompt = () => `Read ${OL.LIB}/contribute.md and follow it. I don't have a specific part in mind: pick one the library still needs and add it.${OL.tokenTail()}`;
// The person's own words lead; the chat's parts are only ideas. Their coding agent makes the design decisions.
OL.assemblePrompt = (plan, said) => {
  const one = (x) => String(x).replace(/\s+/g, ' ').trim();
  const line = (r) => `- ${one(r.item)}` + (r.ref && !one(r.item).includes(r.ref) ? ` [${one(r.ref)}]` : '') + (r.slug ? ` (library part: ${OL.LIB}/part.html?part=${r.slug})` : r.id ? ` (community part id ${r.id})` : r.source === 'open-source' ? ' (open-source generator)' : r.source === 'stock' ? ' (no specific part chosen)' : ' (manufacturer part, not in the library yet)') + (r.note ? `: ${one(r.note)}` : '');
  const words = (said || []).map(one).filter(Boolean).slice(-6), ideas = plan.bom, open = (plan.undecided || []).map(one).filter(Boolean);
  return `Read ${OL.LIB}/assemble.md and follow it to design and build this for me: ${one(plan.title)}.\n\n`
    + (words.length ? `What I asked for, in my words:\n${words.map((x) => `- "${x}"`).join('\n')}\n\n` : '')
    + (open.length ? `Not decided yet: ${open.join('; ')}.\n\n` : '')
    + (ideas.length ? `Ideas from a quick chat, not checked (replace, drop or add parts if something fits better):\n${ideas.map(line).join('\n')}\n\n` : '')
    + 'You make the design decisions: choose the parts, types, sizes and quantities, and check that they fit and move. If a part you need isn\'t in the library, add it first, then use it.' + OL.tokenTail();
};
OL.improvePrompt = (id, family) => `Read ${OL.LIB}/contribute.md and follow it to improve the existing part ${family ? family + ' ' : ''}(id ${id}): fix its open comments.${OL.tokenTail()}`;
OL.when = t => { try { return new Date(t).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'}); } catch (e) { return ''; } };
OL.ago = t => { const s = (Date.now() - new Date(t)) / 1000; if (!(s >= 0)) return ''; if (s < 90) return 'just now'; if (s < 3600) return Math.round(s / 60) + ' min ago'; if (s < 86400) return Math.round(s / 3600) + ' h ago'; if (s < 86400 * 30) return Math.round(s / 86400) + ' days ago'; return OL.when(t); };
OL.codeBlock = (label, text, id) => `<div class="cblock"><div class="chead"><span>${OL.esc(label)}</span><button class="cpy" data-copy="${OL.esc(id)}"><svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true"><rect x="5" y="5" width="8.5" height="8.5" rx="1.6" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M3 10.5V3.6C3 3 3.4 2.5 4 2.5h6.5" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg><span>Copy</span></button></div><pre><code id="${OL.esc(id)}">${OL.esc(text)}</code></pre></div>`;
OL.wireCopy = (root) => (root || document).querySelectorAll('[data-copy]').forEach(b => b.onclick = () => { const el = document.getElementById(b.dataset.copy); if (!el) return; OL.copyText(el.textContent); const s = b.querySelector('span'); if (s) { s.textContent = 'Copied'; b.classList.add('on'); setTimeout(() => { s.textContent = 'Copy'; b.classList.remove('on'); }, 1400); } });

// Public comment thread for one part (community parts and core parts "core:<slug>"), with one level of replies.
OL.myId = async () => { try { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('public:' + OL.browserKey())); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('').slice(0, 12); } catch (e) { return ''; } };
OL.me = async () => { if (OL._me !== undefined) return OL._me; try { const r = await OL.apiPost('/account', {key: OL.browserKey()}); OL._me = r.account || null; } catch (e) { OL._me = null; } return OL._me; };
OL.discussion = async function (el, id, opts = {}) {
  const esc = OL.esc, ADMIN = !!OL.adminKey();
  const [myId, me] = await Promise.all([OL.myId(), OL.me()]);
  let D = {comments: []}, replyTo = null, replyAt = '', editing = null;
  const linkify = t => esc(t).replace(/https?:\/\/[^\s<]+[^\s<.,;:!?)\]]/g, u => `<a href="${u}" target="_blank" rel="noopener nofollow">${u}</a>`).replace(/(^|\s)@([a-z0-9_]{2,30})/gi, '$1<b class="at">@$2</b>');
  async function load() { D = await OL.apiGet('/comments?id=' + encodeURIComponent(id)).catch(() => ({comments: []})); if (opts.onCount) opts.onCount(D.comments.filter(c => !c.hidden && !c.parent_id).length, D.open_comments || 0); }
  const who = c => `<b>${esc(c.name || 'Anonymous')}</b>${c.handle ? `<span class="mut">@${esc(c.handle)}</span>` : c.maintainer ? '' : '<span class="mut">guest</span>'}${c.maintainer ? '<span class="chip acc">maintainer</span>' : ''}`;
  function one(c, kids) {
    const reply = !!c.parent_id;
    const st = reply ? '' : c.resolved_in ? `<span class="chip ok">fixed${opts.versions ? ' in v' + c.resolved_in : ''}</span>` : '<span class="chip warn">open</span>';
    const mine = !!c.author_id && c.author_id === myId;
    if (c.deleted) return `<div class="cm${reply ? ' reply' : ''} gone"><div class="av">·</div><div><div class="body mut">This comment was deleted.</div>${kids && kids.length ? `<div class="kids">${kids.map(k => one(k)).join('')}</div>` : ''}${replyTo === c.id ? compose(true) : ''}</div></div>`;
    const root = c.parent_id || c.id;
    return `<div class="cm${c.resolved_in ? ' done' : ''}${reply ? ' reply' : ''}"><div class="av${c.maintainer ? ' m' : ''}">${esc((c.name || '?').trim()[0].toUpperCase())}</div>
      <div><div class="hd">${who(c)}<span class="mut">${reply ? '' : '#' + c.id + ' · '}${opts.versions && !reply ? 'on v' + c.version + ' · ' : ''}${esc(OL.ago(c.at))}${c.edited_at ? ' · edited' : ''}</span>${st}${c.hidden ? '<span class="chip bad">hidden</span>' : ''}</div>
      ${editing === c.id ? `<div class="compose ecompose"><textarea>${esc(c.body)}</textarea><div class="row"><span class="small cmsg" style="flex:1"></span><button class="ghost ecancel">Cancel</button><button class="pri esave" data-id="${c.id}">Save</button></div></div>` : `<div class="body">${linkify(c.body)}</div>`}
      <div class="acts"><button data-reply="${root}" data-at="${esc(c.handle || (reply ? c.name : '') || '')}">Reply</button>${mine || ADMIN ? `<button data-edit="${c.id}">Edit</button><button data-del="${c.id}">Delete</button>` : ''}${!reply && (ADMIN || mine) ? (c.resolved_in ? `<button data-res="${c.id}" data-on="0">Reopen</button>` : `<button data-res="${c.id}" data-on="1">Mark fixed</button>`) : ''}${ADMIN ? `<button data-hide="${c.id}" data-on="${c.hidden ? 0 : 1}">${c.hidden ? 'Unhide' : 'Hide'}</button>` : ''}</div>
      ${kids && kids.length ? `<div class="kids">${kids.map(k => one(k)).join('')}</div>` : ''}
      ${replyTo === c.id ? compose(true) : ''}</div></div>`;
  }
  function compose(isReply) {
    let name = ''; try { name = localStorage.getItem('ol-name') || ''; } catch (e) {}
    const as = me && me.name ? `<span class="small mut" style="flex:1">${isReply ? 'Replying' : 'Posting'} as <b>${esc(me.name)}</b>${me.handle ? ' @' + esc(me.handle) : ''} · <a href="me.html">edit profile</a></span>`
      : `<input type="text" class="cname" placeholder="Your name (optional)" value="${esc(name)}"><span class="small mut" style="flex:1">Public. <a href="me.html">Sign up</a> to post under your profile.</span>`;
    return `<div class="compose${isReply ? ' rcompose' : ''}"><textarea placeholder="${isReply ? 'Write a reply…' : esc(opts.placeholder || 'What\'s wrong or missing? Be specific: “the 75 mm size is missing”, “the arm should stop at 105°”, “holes should be countersunk”.')}"></textarea>
      <div class="row">${as}<span class="small cmsg"></span>${isReply ? '<button class="ghost cancel">Cancel</button>' : ''}<button class="pri send">${isReply ? 'Reply' : 'Post comment'}</button></div></div>`;
  }
  function render() {
    const cs = D.comments || [], roots = cs.filter(c => !c.parent_id);
    const kidsOf = id => cs.filter(c => c.parent_id === id);
    el.innerHTML = (opts.intro || '') + (roots.length ? roots.map(c => one(c, kidsOf(c.id))).join('') : `<div class="empty-c">${opts.empty || 'No comments yet.'}</div>`) + compose(false);
    el.querySelectorAll('.compose').forEach(box => {
      const ta = box.querySelector('textarea'), nm = box.querySelector('.cname'), btn = box.querySelector('.send'), msg = box.querySelector('.cmsg'), isReply = box.classList.contains('rcompose');
      if (isReply) { if (replyAt && !ta.value) ta.value = '@' + replyAt.replace(/\s+/g, '') + ' '; ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
      const cancel = box.querySelector('.cancel'); if (cancel) cancel.onclick = () => { replyTo = null; render(); };
      btn.onclick = async () => {
        const body = ta.value.trim(); if (!body) { ta.focus(); return; }
        if (nm) try { localStorage.setItem('ol-name', nm.value.trim()); } catch (e) {}
        const token = OL.token();
        btn.disabled = true; msg.textContent = 'Posting…';
        const r = await OL.apiPost('/comment', {id, body, name: nm ? nm.value.trim() : '', key: OL.browserKey(), token, version: opts.version, parent_id: isReply ? replyTo : undefined}).catch(e => ({error: e.message}));
        if (r.error) { msg.textContent = r.error; msg.className = 'small cmsg bad'; btn.disabled = false; return; }
        replyTo = null; await load(); render(); if (opts.onPosted) opts.onPosted();
      };
    });
    el.querySelectorAll('[data-reply]').forEach(b => b.onclick = () => { replyTo = +b.dataset.reply; replyAt = b.dataset.at || ''; editing = null; render(); });
    el.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { editing = +b.dataset.edit; replyTo = null; render(); const t = el.querySelector('.ecompose textarea'); if (t) t.focus(); });
    const ec = el.querySelector('.ecancel'); if (ec) ec.onclick = () => { editing = null; render(); };
    const es = el.querySelector('.esave'); if (es) es.onclick = async () => {
      const box = es.closest('.ecompose'), body = box.querySelector('textarea').value.trim(); es.disabled = true;
      const r = await OL.apiPost('/comment/edit', {comment_id: +es.dataset.id, body, key: OL.browserKey()}).catch(e => ({error: e.message}));
      if (r.error) { box.querySelector('.cmsg').textContent = r.error; es.disabled = false; return; }
      editing = null; await load(); render();
    };
    el.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
      if (!confirm('Delete this comment?')) return; b.disabled = true;
      await OL.apiPost('/comment/edit', {comment_id: +b.dataset.del, delete: true, key: OL.browserKey()}).catch(() => {});
      await load(); render();
    });
    el.querySelectorAll('[data-res]').forEach(b => b.onclick = async () => { b.disabled = true; await OL.apiPost('/comment/resolve', {comment_id: +b.dataset.res, resolved: b.dataset.on === '1', key: OL.browserKey()}); await load(); render(); });
    el.querySelectorAll('[data-hide]').forEach(b => b.onclick = async () => { b.disabled = true; await OL.apiPost('/comment/resolve', {comment_id: +b.dataset.hide, hide: b.dataset.on === '1'}); await load(); render(); });
  }
  await load(); render();
  return D;
};

// ---------- feedback ----------
(function () {
  const tools = document.querySelector('.topbar .tools'), page = location.pathname.split('/').pop().replace(/\.html$/, '') || 'index';
  if (!tools || page === 'stats' || page === 'review' || page === 'render') return;
  const b = document.createElement('button'); b.type = 'button'; b.className = 'fbbtn'; b.title = 'Send feedback'; b.setAttribute('aria-label', 'Send feedback');
  b.innerHTML = '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true"><path d="M3.5 4.5h13v9H9l-3.5 3v-3h-2z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg><span>Feedback</span>';
  tools.insertBefore(b, document.getElementById('b-theme') && document.getElementById('b-theme').parentElement === tools ? document.getElementById('b-theme') : null);
  let d;
  b.onclick = () => {
    if (!d) {
      d = document.createElement('dialog'); d.className = 'fbdlg';
      d.innerHTML = `<form><h2>Send feedback</h2><p class="small mut">Something broken, confusing or missing? Only the KinCAT team sees this.</p>
        <textarea rows="5" maxlength="3000" required aria-label="Your feedback" placeholder="What happened, or what would you change?"></textarea>
        <input type="email" maxlength="200" aria-label="Email, optional" placeholder="Email (optional, only if you'd like a reply)">
        <div class="fbrow"><span class="small" role="status"></span><button type="button" class="btn" data-x>Close</button><button class="btn pri">Send</button></div></form>`;
      document.body.appendChild(d);
      const f = d.querySelector('form'), msg = d.querySelector('[role=status]'), go = d.querySelector('.pri'), qs = new URLSearchParams(location.search), id = qs.get('id') || qs.get('part');
      d.querySelector('[data-x]').onclick = () => d.close();
      d.onclick = (e) => { if (e.target === d) d.close(); };
      f.oninput = () => { msg.textContent = ''; };
      f.onsubmit = async (e) => { e.preventDefault(); go.disabled = true; msg.textContent = 'Sending…';
        let r; try { r = await (await fetch(OL.API + '/feedback', {method: 'POST', body: JSON.stringify({text: f.querySelector('textarea').value, email: f.querySelector('input').value, page: page + (id ? ':' + id : '')})})).json(); } catch (x) { r = {error: 'Could not send. Please try again.'}; }
        go.disabled = false; msg.textContent = r.ok ? 'Sent. Thank you!' : r.error || 'Could not send. Please try again.'; if (r.ok) f.querySelector('textarea').value = ''; };
    }
    d.showModal(); d.querySelector('textarea').focus();
  };
})();

// ---------- anonymous usage totals ----------
// Adds 1 to a daily total for visits, page views, downloads, copied prompts and errors. No cookies, ids or IP addresses are
// stored. Off for maintainers, automated browsers and anyone whose browser asks sites not to track (GPC / Do Not Track).
(function () {
  const qs = new URLSearchParams(location.search), test = qs.has('api');
  let on = test || (location.hostname === 'kincat-parts.github.io' && !navigator.webdriver && !navigator.globalPrivacyControl && navigator.doNotTrack !== '1');
  try { if (!test && localStorage.getItem('ol-admin')) on = false; } catch (e) {}
  const name = location.pathname.split('/').pop().replace(/\.html$/, '') || 'index';
  if (!on || name === 'render' || name === 'stats' || name === 'review') return;
  const page = name + (name === 'c' || name === 'part' ? ':' + (qs.get('id') || qs.get('part') || '') : '');
  const send = (what, detail) => { try { const b = JSON.stringify({what, page, detail: detail || ''}); if (!(navigator.sendBeacon && navigator.sendBeacon(OL.API + '/track', b))) fetch(OL.API + '/track', {method: 'POST', body: b, keepalive: true}).catch(() => {}); } catch (e) {} };
  let errs = 0;
  const err = (m) => { if (m && errs++ < 3) send('error', String(m).replace(/\?[^\s)]*/g, '').slice(0, 150)); };
  addEventListener('error', (e) => err(e.message)); addEventListener('unhandledrejection', (e) => err(e.reason && e.reason.message || e.reason));
  document.addEventListener('click', (e) => {
    const c = e.target.closest('.cpy, [data-copy]'), a = e.target.closest('a[download]');
    if (c) send('copy', c.dataset.copy || 'chat prompt');
    else if (a) send('download', decodeURIComponent((a.getAttribute('href') || '').split(/[?#]/)[0].split('/').pop()));
  }, true);
  let seen = false; try { seen = sessionStorage.getItem('ol-seen'); sessionStorage.setItem('ol-seen', '1'); } catch (e) {}
  let from = ''; try { from = document.referrer ? new URL(document.referrer).hostname : ''; } catch (e) {}
  if (!seen) send('visit', from || 'direct or unknown');
  send('view');
})();

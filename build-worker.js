// Runs a pasted part script with the OpenCASCADE kernel (replicad, WebAssembly) inside a Web Worker,
// so the script cannot touch the page, its storage or the DOM. Messages:
//   in : {type:'build', code, size}          out: {type:'result', parts:[{name,color,mesh,edges}], spec, step, stl, log}
//                                            out: {type:'error', message, log}
const V = '1.2.1';
const CDNS = ['https://cdn.jsdelivr.net/npm', 'https://unpkg.com'];
let ready = null, R = null;

async function boot() {
  let lastErr;
  for (const cdn of CDNS) {
    try {
      const oc = await import(`${cdn}/replicad-opencascadejs@${V}/dist/replicad_single.js`);
      R = await import(`${cdn}/replicad@${V}/dist/replicad.js`);
      const OC = await oc.default({ locateFile: () => `${cdn}/replicad-opencascadejs@${V}/dist/replicad_single.wasm` });
      R.setOC(OC);
      return;
    } catch (e) { lastErr = e; }
  }
  throw new Error('Could not load the CAD kernel: ' + (lastErr && lastErr.message));
}

function toMesh(shape) {
  const m = shape.mesh({ tolerance: 0.05, angularTolerance: 15 });
  let edges = null;
  try { edges = shape.meshEdges({ tolerance: 0.05, angularTolerance: 15 }).lines; } catch (e) { /* edges are optional */ }
  return { vertices: Float32Array.from(m.vertices), normals: Float32Array.from(m.normals), triangles: Uint32Array.from(m.triangles), edges: edges ? Float32Array.from(edges) : null };
}

self.onmessage = async (ev) => {
  const { type, code, size } = ev.data || {};
  if (type !== 'build') return;
  const log = [];
  const con = { log: (...a) => log.push(a.map(String).join(' ')), warn: (...a) => log.push('warning: ' + a.map(String).join(' ')) };
  try {
    if (!ready) ready = boot();
    await ready;
    self.postMessage({ type: 'status', message: 'Building…' });
    // The script defines `part` (metadata, sizes, joints, checks) and `function build(r, p)`.
    const fn = new Function('console', `"use strict";\n${code}\n;return { part: (typeof part !== 'undefined') ? part : null, build: (typeof build !== 'undefined') ? build : null };`);
    const got = fn(con);
    if (!got.build) throw new Error('The script has no build(r, p) function.');
    const spec = got.part || {};
    const sizes = Array.isArray(spec.sizes) && spec.sizes.length ? spec.sizes : [{}];
    const idx = Math.max(0, Math.min(sizes.length - 1, size | 0));
    const p = Object.assign({}, spec.defaults || {}, sizes[idx]);
    let out = await got.build(R, p);
    if (!Array.isArray(out)) out = [{ name: 'part', shape: out }];
    const parts = [], cfg = [];
    for (const [i, o] of out.entries()) {
      if (!o || !o.shape) throw new Error(`build() item ${i + 1} has no shape.`);
      parts.push({ name: String(o.name || `part${i + 1}`), color: o.color || null, mesh: toMesh(o.shape) });
      cfg.push({ shape: o.shape, name: String(o.name || `part${i + 1}`) });
    }
    let step = null, stl = null;
    try { step = await R.exportSTEP(cfg).arrayBuffer(); } catch (e) { log.push('STEP export failed: ' + e.message); }
    try { const c = R.makeCompound(cfg.map((x) => x.shape)); stl = await c.blobSTL({ binary: true }).arrayBuffer(); } catch (e) { log.push('STL export failed: ' + e.message); }
    // structured-clone-safe copy of the spec (drop functions)
    const safeSpec = JSON.parse(JSON.stringify(spec));
    self.postMessage({ type: 'result', parts, spec: safeSpec, sizeIndex: idx, params: p, step, stl, log });
  } catch (e) {
    let msg = (e && e.message) || String(e);
    if (typeof e === 'number') msg = `OpenCASCADE error ${e} (often a boolean or fillet that failed; try simpler geometry or smaller fillets)`;
    self.postMessage({ type: 'error', message: msg, stack: e && e.stack ? String(e.stack).split('\n').slice(0, 4).join('\n') : '', log });
  }
};

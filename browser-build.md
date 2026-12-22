# Add a part to KinCAT: no-sandbox fallback

> Prefer https://kincat-parts.github.io/contribute.md if you have a code sandbox that can `pip install`: then the
> person doesn't have to paste anything and the part gets a full 3D view with its motion. Use this page only when you have no sandbox.

You are helping a person add a mechanical part (hinge, latch, plunger, clamp, slide…) to the library at
https://kincat-parts.github.io/. This version is for **chat apps that cannot run programs** (ChatGPT,
Claude.ai, Gemini…). You do the reading and write one script; the person pastes it into a web page that
builds the 3D model in their browser: **https://kincat-parts.github.io/build.html**

(If you *can* run programs, e.g. Claude Code, Codex or Antigravity, use
https://kincat-parts.github.io/contribute.md instead.)

Work in this order. Keep messages short and plain; the person may not know CAD.

## 1. Find the manufacturer's documents

The person may give a part number, a name, a manufacturer, a shop listing or a link. Find the official product
page and its **dimensioned drawing and size table** (usually a PDF or image on the product page).

- Be realistic: some pages are built by scripts, behind a bot check or a login, or the drawing is an image you
  can't read. If you can't read the drawing, say so and ask the person to upload it (a screenshot or the PDF
  works) or to pick another product. Don't pretend.
- Only use what the documents say. **Never invent a dimension.** If a value is missing and you must estimate it
  for the shape to make sense, list it in `doubts` and say "estimated" in the chat.
- Don't copy vendor CAD files (STEP etc.); we build our own model from the drawing.

Then tell the person in 5–10 lines: what the part is, its pieces, what moves and how far, how many sizes the
table has, and which values you could not find.

## 2. Write the script

Reply with **one** JavaScript code block in exactly this shape. Units are millimetres and degrees.

```js
const part = {
  family: "GN 131.3",                       // manufacturer's part / series number
  title: "Stainless steel hinge, ...",      // short plain name
  vendor: "Ganter",
  source_url: "https://...",               // the product page you used
  model: "ChatGPT (GPT-5)",                 // which AI you are
  units: "mm",
  // Every row of the size table you could read (at least 1). Each row: a label plus the numbers build() uses.
  sizes: [
    { label: "GN 131.3-40-40", L: 40, W: 40, t: 2, d: 6, hole: 4.5 },
    { label: "GN 131.3-50-50", L: 50, W: 50, t: 2.5, d: 8, hole: 5.5 },
  ],
  // Optional: values shared by all sizes.
  defaults: { knuckles: 5 },
  // What moves. type "revolute" (angle in degrees around axis through origin) or "slider" (mm along axis).
  // `moving` lists the names of the parts (from build()) that move together.
  joints: [
    { name: "hinge", type: "revolute", moving: ["leaf_b"], origin: [0, 0, 0], axis: [0, 0, 1], min: 0, max: 180 },
  ],
  facts: { components: "two leaves, one pin", motion: "leaf B turns 0–180° about the pin", mounting: "2 countersunk holes per leaf" },
  doubts: ["Hole spacing is not dimensioned; estimated from the drawing proportions"],
  // 3–6 yes/no questions a non-expert can answer by LOOKING at the drawing and the 3D model.
  checks: [
    { id: "c1", question: "Does the hinge have 5 knuckles in total?", model_says: "yes, 5" },
    { id: "c2", question: "Are the mounting holes countersunk on the same side on both leaves?", model_says: "yes" },
  ],
};

function build(r, p) {
  // r = the replicad CAD library, p = the selected size row merged over `defaults`.
  // Use ONLY values from p (so every size works). Return one entry per separate physical piece.
  const leafA = r.makeBox([0, -p.t / 2, 0], [p.W / 2, p.t / 2, p.L]);
  // ...
  return [
    { name: "leaf_a", shape: leafA },
    { name: "leaf_b", shape: leafB, color: "#c99a62" },   // color is optional
  ];
}
```

Put the part in its natural closed / rest position, with the main moving axis on a coordinate axis through the
origin if you can (it makes `joints` easy). Z is up.

### CAD cheat sheet (replicad; all of these are tested on the build page)

```js
r.makeBox([x1, y1, z1], [x2, y2, z2])                 // box between two corners
r.makeCylinder(radius, height, [x, y, z], [dx, dy, dz]) // starts at the point, goes along the direction
r.makeSphere(radius)
r.drawRectangle(w, h)  r.drawRoundedRectangle(w, h, radius)  r.drawCircle(radius)   // 2D, centred on 0,0
r.draw([x, y]).lineTo([x, y]).hLine(dx).vLine(dy).close()                           // 2D polygon
  // 2D -> 3D:
  .sketchOnPlane("XY", z).extrude(h)     // XY sketch at height z, extrudes toward +Z
  .sketchOnPlane("XZ").extrude(h)        // sketch x -> X, sketch y -> Z, extrudes toward -Y
  .sketchOnPlane("YZ").extrude(h)        // sketch x -> Y, sketch y -> Z, extrudes toward +X
  .sketchOnPlane("XZ").revolve([0, 0, 1])  // turn a profile (drawn at x >= 0) around Z: pins, knobs, countersinks
a.fuse(b)   a.cut(b)   a.intersect(b)                 // booleans (return a new shape)
s.translate(dx, dy, dz)   s.rotate(angleDeg, [px, py, pz], [ax, ay, az])   s.mirror("YZ")   s.clone()
s.fillet(radius, (e) => e.inDirection("Z"))          // round edges parallel to Z
s.chamfer(size, (e) => e.inPlane("XY", z))            // bevel edges lying in the plane z
```

Example countersunk hole through a plate whose top is at z = top:
```js
const hole = r.makeCylinder(d / 2, 100, [x, y, -50], [0, 0, 1]);
const sink = r.draw([0, 0]).lineTo([D / 2, 0]).lineTo([d / 2, -(D - d) / 2]).lineTo([0, -(D - d) / 2]).close()
  .sketchOnPlane("XZ").revolve([0, 0, 1]).translate(x, y, top);
plate = plate.cut(hole).cut(sink);
```

Rules that avoid most build errors:
- Plain JavaScript only: no `import`, no `fetch`, no other libraries.
- Overlap pieces you `fuse` by a little (0.01 mm) instead of letting faces just touch.
- Fillets and chamfers last, and keep them small; drop them if a build fails.
- Leave a small gap (0.1–0.3 mm) between parts that move against each other.
- Separate physical pieces stay separate entries in the returned list; don't fuse a pin into a leaf.

## 3. Hand over to the person

Tell them:
1. Open **https://kincat-parts.github.io/build.html**, paste the script, press **Build**.
2. If it shows an error, press **Copy error for the chat** and paste it here. Then you send back the **whole**
   corrected script (never just a fragment).
3. Move the joint slider and switch sizes to see it work.
4. If something looks wrong next to the manufacturer's drawing, tell you; fix it and send the whole script again.
   (The yes/no checks on the page are optional.)
5. Press **Submit to the library**. It's published right away; anyone can comment on it or post an improved version.

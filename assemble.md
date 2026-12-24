# Build an assembly from the parts library

You are an AI agent helping someone design and build a **whole object** (a drawer, a gate, a lid, a jig…) with real
parts. The prompt has what they asked for, in their own words. It may also list part ideas from the library's Ask AI, a
quick chat that checks nothing. **What the person asked for is the brief; the parts are only ideas. You are the
designer.** The person may not know CAD or programming: do the technical work yourself, keep messages short and plain,
and don't ask them how to work. Don't ask for computer, screen or browser control; fetch documents with your own tools.

What you deliver is one script, `assembly.py`, in the same format as a library part (`partkit example` shows it),
with `"kind": "assembly"`. `partkit check assembly.py` checks it and exports the STEP, pictures and 3D view;
`partkit submit assembly.py` shares it on https://kincat-parts.github.io/assemblies.html (only if the person
agrees). To change an existing assembly instead, `partkit get <id> --out assembly.py`, edit it and submit it: that
adds a new version.

## 1. Set up (don't involve the person)

```bash
pip install "partkit @ git+https://github.com/KinCAT-Parts/partkit"   # pulls build123d
```

If GitHub is blocked: `pip install build123d matplotlib pillow`. You need a code sandbox; if you have none, tell
the person in one sentence and instead write them a short, numbered build guide.

## 2. Design it before modelling

1. **List every requirement** in the person's words (e.g. "stack of drawers", "on wheels", "top drawer locks with a
   key", "a table folds out of it"). Each one must be met by something in the finished model.
2. **Work out how each one is done**: what moves, what guides it, what holds it in each position, what locks it, how it
   is fastened, and what carries the load. A fold-out surface needs hinges and something to hold it up; slides and
   hinges usually come in pairs; a cabinet with a drawer pulled out mustn't tip over.
3. **Choose the parts yourself.** Look at the whole library first: `partkit core`, and
   https://parts-library-api.danishhumair.workers.dev/submissions for community parts. Keep a suggested part only if it
   really suits the job; otherwise replace it. Use the maker's documents for load ratings and strokes; don't guess them.
4. **Choose sizes that fit each other** (hinge leaf on the board thickness, slide length vs drawer depth, wheel load vs
   total weight).
5. Ask the person **one** short message with at most three questions, only if the answers change the design (overall
   size, load). If they don't answer or can't, assume typical values and say what you assumed.
6. Write the final parts list to `bom.csv`, with a short reason for each part, including any idea you replaced and why.

## 3. Get each part's geometry

Go through your parts list by source:

- **Library part** (a `part.html?part=<slug>` link): **use the real part, don't re-model it.** `partkit core` lists
  the core parts and their catalogue sizes; `partkit core <slug> --size <s> --holes` shows its pieces, joints (origin,
  axis, range) and mounting holes. In `assembly.py`:
  ```python
  from partkit.core import part
  HL = lambda p: part("gn-237", "40", at=Pos(...) * Rot(...), prefix="hinge_l_")   # place it where it mounts
  # build():  pieces += HL(p).pieces
  # pose():   out.update(HL(p).pose("HingeRevolute", angle))    # moves its pieces exactly as the real part moves
  ```
  Line the part up with `h.joints` (put the hinge axis on your hinge line) and `h.holes()` (cut matching holes and put
  screws in them). Don't copy meshes from the website's 3D viewer. Only if a part or size isn't there, model it from
  the catalog dimensions and mark it `simplified` in `bom.csv`.
  **If a library part is wrong** (a size doesn't match its catalog, its own motion jams or stops short, its mounting
  side isn't clear), work around it, then report it so the next version fixes it:
  `partkit comment <slug or id> "<size>: what is wrong, how you found it, what you expected"`. One comment per problem.
- **Community part** (an id like `20261218T114153-gn-237-ab12`): `partkit get <id> --out parts/<name>.py`. That
  script has `part["sizes"]`, `build(p)` (returns named pieces) and `pose(p, motion, v)` (where the moving pieces
  go). Import it and use it directly: this gives you the real geometry and its motion.
- **Open-source generator** (BOSL2, NopSCADlib, bd_warehouse, cq_warehouse, FreeCAD Fasteners): use it if you can
  run it (bd_warehouse and cq_warehouse are Python and pip-installable); for OpenSCAD libraries, export an STL/STEP
  if OpenSCAD is available, otherwise model an equivalent simplified shape.
- **Manufacturer part** (not in the library yet): **add it to the library first, then use it.** Follow
  https://kincat-parts.github.io/contribute.md for that part (its drawing and size table, every catalogue size,
  its pieces and joints, `partkit check`), submit it with the same contributor name, then `partkit get <id> --out
  parts/<name>.py` and use it like a community part. This is how the library grows: the next person's agent finds
  it ready. If the person said not to share anything, or submitting is blocked, model it inside the assembly
  instead (outer shape, mounting holes, moving pieces at the chosen size), mark it `simplified`, and offer to add
  it properly at the end. A plain fastener or stock item doesn't need this.
- **Stock material** (boards, sheet, tube, profile): model it yourself as plain solids with the given sizes.
- **Fasteners**: bd_warehouse has ISO screws and nuts; otherwise simple cylinders of the right size are fine.

## 4. Put it together in `assembly.py`

```python
part = {
    "kind": "assembly",
    "family": "Locking drawer 420",                      # short name
    "title": "Locking drawer, 420 × 450 × 200 mm",
    "why": "What it's for, in the person's words (one or two sentences)",
    "sizes": [{"label": "420 wide", "W": 420, ...}],      # the overall parameters (one row is fine)
    "bom": [{"qty": "1 pair", "item": "...", "source": "library|community|manufacturer|open-source|stock", "ref": "GN 617", "note": "simplified"}],
    "motions": [{"name": "open", "min": 0, "max": 300, "unit": "mm", "states": {"closed": 0, "open": 300}}],
}
def build(p):   return [{"name": "drawer_front", "shape": ..., "color": "#c99a62"}, ...]   # every solid, named, at rest
def pose(p, motion, v):   return {"drawer_front": Pos(0, -v, 0), ...}                 # moving pieces only
def explode(p): return [ {"title": "Screw the sides onto the bottom", "parts": ["side_l", "side_r"], "dir": (0, 0, 1), "dist": 250}, ... ]
```

- Millimetres, Z up, the object's natural base on Z = 0. Place each part where it really goes, touching its mating
  faces, using its mounting holes. Give every motion of the object (door swing, drawer travel, lid lift) an entry in
  `motions` and move all connected pieces in `pose()`, reusing the parts' own `pose()` where you have it.
- `explode(p)` lists the **building steps in order** (step 1 goes on first). Pieces in no step stay put (the base).
  Each step's pieces slide out along `dir` by `dist` mm. The website uses it twice: as an exploded view (the last step
  comes off first) and as IKEA-style instructions, so write each title as an instruction a person can follow.
  A later step moving the same way as an earlier one needs a larger `dist`, so nothing ends up inside something else.
- Model the **fasteners** too (screws, bolts, pins) as their own pieces, with holes cut for them, and give each group
  its own step ("Screw the sides on from underneath (6 × 4×40)"). Add `"on": n` to a step to make it ride on step n in
  the exploded view, so screws stay with the rail or panel they hold instead of floating where it used to be.
- Run `partkit check assembly.py`. It fails if pieces overlap at rest or along a motion, or if a step's pieces would
  pass through pieces already in place on their way out (then change `dir`, `dist` or the order). Fix and re-check.
  Look at `out/<name>/views.png` before you show anything.
- Write `bom.csv` from `part["bom"]` for the person.

## 5. Report back

Show the picture and give them `assembly.py`, `out/<name>/model.step` and `bom.csv`. In a few plain sentences: what you built, the overall size, which parts you added to the library on the way (with their links), anything you assumed or simplified, and anything the
person should check before buying (sizes, load ratings, screw lengths). Show the picture. If any part was
simplified because it isn't in the library yet, offer to add it properly.

Then ask once: "Want to share it on the library's Assemblies page?" If yes, run
`partkit submit assembly.py --contributor "<their name or Anonymous>" --model "<your model name>" --note "<one line>"`
(add `--token pct_…` if their prompt had a contributor token) and give them the link it prints. If the upload is
blocked, give them `out/<name>/submission.zip` to drop on https://kincat-parts.github.io/upload.html.

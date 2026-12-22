// Example part script (format: browser-build.md). A simple two-leaf butt hinge with a pin.
// Dimensions are illustrative, not from a manufacturer drawing.
const part = {
  family: "EXAMPLE-HINGE",
  title: "Example: two-leaf butt hinge (illustrative dimensions)",
  vendor: "example",
  source_url: "",
  model: "hand-written example",
  units: "mm",
  sizes: [
    { label: "40 x 40", L: 40, W: 40, t: 2.0, d: 6, knuckles: 5, hole: 4.5 },
    { label: "50 x 50", L: 50, W: 50, t: 2.5, d: 8, knuckles: 5, hole: 5.5 },
    { label: "60 x 60", L: 60, W: 60, t: 3.0, d: 10, knuckles: 5, hole: 6.6 },
  ],
  joints: [
    { name: "hinge", type: "revolute", moving: ["leaf_b"], origin: [0, 0, 0], axis: [0, 0, 1], min: -90, max: 180, unit: "deg" },
  ],
  facts: {
    components: "Two leaves and one pin",
    motion: "Leaf B turns around the pin axis",
    mounting: "Two countersunk holes per leaf",
  },
  doubts: ["Hole positions are guesses for this example"],
  checks: [
    { id: "c1", question: "Does the hinge have 5 knuckles in total?", model_says: "yes, 5 (3 on leaf A, 2 on leaf B)" },
    { id: "c2", question: "Does each leaf have 2 mounting holes?", model_says: "yes, 2 per leaf" },
    { id: "c3", question: "Does leaf B swing around the pin?", model_says: "yes, -90 to 180 degrees" },
  ],
};

function build(r, p) {
  const { L, W, t, d, knuckles, hole } = p;
  const kh = L / knuckles;               // knuckle height along the pin (Z)
  const gap = 0.3;
  const leaf = (side) => {
    // plate in the XZ plane, extending to +X (side=1) or -X (side=-1) from the pin axis
    let plate = r.makeBox([0, -t / 2, 0], [side * W / 2, t / 2, L]);
    for (const z of [L * 0.25, L * 0.75]) {
      plate = plate.cut(r.makeCylinder(hole / 2, t * 3, [side * W / 4, -t * 1.5, z], [0, 1, 0]));
    }
    return plate;
  };
  const knuckle = (i) => r.makeCylinder(d / 2, kh - gap, [0, 0, i * kh + gap / 2], [0, 0, 1]);
  let a = leaf(1), b = leaf(-1);
  for (let i = 0; i < knuckles; i++) {
    if (i % 2 === 0) a = a.fuse(knuckle(i)); else b = b.fuse(knuckle(i));
  }
  const pinHole = r.makeCylinder(d / 4, L + 2, [0, 0, -1], [0, 0, 1]);
  a = a.cut(pinHole); b = b.cut(pinHole);
  const pin = r.makeCylinder(d / 4 - 0.05, L, [0, 0, 0], [0, 0, 1]);
  return [
    { name: "leaf_a", shape: a, color: "#7d93ad" },
    { name: "leaf_b", shape: b, color: "#c99a62" },
    { name: "pin", shape: pin, color: "#9aa0a6" },
  ];
}

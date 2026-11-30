/** Stone arch bridges over the river and slab bridges over the canal. */
import { BoxGeometry, ExtrudeGeometry, Group, Mesh, Shape } from "three";
import { Builder } from "./builder";
import { MapGrid } from "./map";
import { materials } from "./materials";
import { BED, WATER_LEVEL } from "./terrain";

export function buildBridges(grid: MapGrid): Group {
  const group = new Group();
  const mats = materials();
  for (const b of grid.map.bridges) {
    const xs = b.tiles.map((t) => t[0]);
    const zs = b.tiles.map((t) => t[1]);
    if (b.axis === "x") {
      const a = Math.min(...xs) - 0.25;
      const c = Math.max(...xs) + 1.25;
      const z0 = Math.min(...zs);
      const width = Math.max(...zs) - z0 + 1;
      group.add(arch(a, c, width, c - a > 4 ? 1.0 : 0.6, "x", z0, mats));
    } else {
      const a = Math.min(...zs) - 0.3;
      const c = Math.max(...zs) + 1.3;
      group.add(arch(a, c, 1, 0.32, "z", xs[0], mats));
    }
  }
  return group;
}

function deck(t: number, rise: number): number {
  return 0.06 + rise * Math.sin(Math.PI * Math.min(1, Math.max(0, t)));
}

function arch(
  a: number,
  b: number,
  width: number,
  rise: number,
  axis: "x" | "z",
  cross: number,
  mats: ReturnType<typeof materials>,
): Group {
  const g = new Group();
  const span = b - a;
  const shape = new Shape();
  shape.moveTo(0, BED);
  shape.lineTo(0, deck(0, rise));
  const steps = 24;
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    shape.lineTo(span * t, deck(t, rise));
  }
  shape.lineTo(span, BED);
  const inset = Math.min(0.7, span * 0.18);
  const openTop = WATER_LEVEL + rise * 0.72 + 0.25;
  shape.lineTo(span - inset, BED);
  for (let i = steps; i >= 0; i--) {
    const t = i / steps;
    const u = inset + (span - 2 * inset) * t;
    const y = BED + (openTop - BED) * Math.sqrt(Math.max(0, Math.sin(Math.PI * t)));
    shape.lineTo(u, y);
  }
  shape.lineTo(0, BED);
  const geo = new ExtrudeGeometry(shape, { depth: width, bevelEnabled: false, steps: 1 });
  geo.scale(1, 1, 1);
  const body = new Mesh(geo, mats.stone);
  body.castShadow = true;
  body.receiveShadow = true;
  // Railings follow the deck curve on both sides.
  const rails = new Builder(mats);
  const n = Math.ceil(span / 0.3);
  for (let i = 0; i < n; i++) {
    const t0 = i / n;
    const t1 = (i + 1) / n;
    const y0 = deck(t0, rise);
    const y1 = deck(t1, rise);
    const len = Math.hypot((t1 - t0) * span, y1 - y0);
    const angle = Math.atan2(y1 - y0, (t1 - t0) * span);
    const cu = ((t0 + t1) / 2) * span;
    const cy = (y0 + y1) / 2 + 0.16;
    if (i % 2 === 0)
      rails.add(
        "stoneDark",
        new BoxGeometry(0.025, 0.015, width - 0.16),
        cu,
        (y0 + y1) / 2 + 0.012,
        width / 2,
        0,
        0,
        angle,
      );
    for (const side of [0.06, width - 0.06]) {
      rails.add("stoneDark", new BoxGeometry(len + 0.02, 0.22, 0.09), cu, cy, side, 0, 0, angle);
      if (i % 3 === 0) rails.add("stone", new BoxGeometry(0.12, 0.34, 0.12), t0 * span, deck(t0, rise) + 0.17, side);
    }
  }
  const railGroup = new Group();
  rails.build(railGroup);
  g.add(body, railGroup);
  if (axis === "x") {
    g.position.set(a, 0, cross);
  } else {
    // Profile runs along z: rotate so local x points along +z.
    g.rotation.y = -Math.PI / 2;
    g.position.set(cross + width, 0, a);
  }
  g.userData.pick = { type: "bridge" };
  return g;
}

/** Fields, camp, plaza furniture, piers, boats and street lanterns. */
import {
  BoxGeometry,
  Color,
  ConeGeometry,
  CylinderGeometry,
  Group,
  IcosahedronGeometry,
  InstancedMesh,
  MeshStandardMaterial,
  Object3D,
  Vector3,
  TorusGeometry,
} from "three";
import { Builder } from "./builder";
import { MapGrid } from "./map";
import { materials } from "./materials";
import { hash2, rng } from "./noise";
import { Season } from "./palette";
import { Terrain, WATER_LEVEL } from "./terrain";

type Crop = "wheat" | "veg" | "flower" | "flax" | "herb";
const CROP_PLACES: Record<string, Crop> = {
  farm: "wheat",
  garden: "veg",
  apiary: "flower",
  flax_field: "flax",
  herb_garden: "herb",
};

const CROP_COLORS: Record<Crop, Record<Season, string[]>> = {
  wheat: {
    spring: ["#8fbf5a", "#7fb04f"],
    summer: ["#c9c25a", "#b8b04c"],
    autumn: ["#e0b84a", "#d4a63c"],
    winter: ["#b8a27a"],
  },
  veg: {
    spring: ["#6fae4f", "#86c15a", "#8a5aa0"],
    summer: ["#4f9a3f", "#6fb44f", "#e07a3a"],
    autumn: ["#6f9a3f", "#c9873a"],
    winter: ["#8a8f7a"],
  },
  flower: {
    spring: ["#f4d35e", "#f28aa0", "#ffffff", "#e86f5a"],
    summer: ["#f4d35e", "#e86f5a", "#c39bd3"],
    autumn: ["#d99a4e", "#b5653a"],
    winter: ["#9a8f7a"],
  },
  flax: { spring: ["#5b8bd0", "#7aa3e0"], summer: ["#4c7cc4", "#6f9be0"], autumn: ["#b8a46a"], winter: ["#9a8f7a"] },
  herb: { spring: ["#5f9a5a", "#7fb06a"], summer: ["#4f8a4f", "#6fa45f"], autumn: ["#8a8f4f"], winter: ["#7a8070"] },
};

export class Fields {
  readonly group = new Group();
  private crops = new Map<Crop, InstancedMesh>();
  private props = new Group();
  readonly lanterns: Vector3[] = [];
  readonly smokeSpots: Vector3[] = [];
  readonly boats: Group[] = [];
  private streetLanterns = new Group();
  private dockGroup = new Group();

  constructor(
    private grid: MapGrid,
    private terrain: Terrain,
  ) {
    this.buildCrops();
    this.buildProps();
    this.group.add(this.props, this.streetLanterns, this.dockGroup);
    this.setSeason("spring");
  }

  private cropOf(x: number, z: number): Crop {
    let best: Crop = "wheat";
    let bestD = Infinity;
    for (const [pid, crop] of Object.entries(CROP_PLACES)) {
      const p = this.grid.map.places[pid];
      const d = Math.hypot(p.x - x, p.z - z);
      if (d < bestD) {
        bestD = d;
        best = crop;
      }
    }
    return best;
  }

  private buildCrops(): void {
    const spots = new Map<Crop, [number, number, number][]>();
    for (let z = 0; z < this.grid.h; z++)
      for (let x = 0; x < this.grid.w; x++) {
        if (this.grid.t(x, z) !== "f") continue;
        const crop = this.cropOf(x, z);
        const list = spots.get(crop) ?? [];
        const n = crop === "wheat" ? 4 : 3;
        for (let i = 0; i < n; i++)
          for (let j = 0; j < n; j++) {
            const px = x + (i + 0.5) / n + (hash2(x * 7 + i, z * 7 + j, 1) - 0.5) * 0.12;
            const pz = z + (j + 0.5) / n + (hash2(x * 7 + i, z * 7 + j, 2) - 0.5) * 0.12;
            list.push([px, pz, hash2(x * 7 + i, z * 7 + j, 3)]);
          }
        spots.set(crop, list);
      }
    const geos: Record<Crop, () => import("three").BufferGeometry> = {
      wheat: () => new ConeGeometry(0.07, 0.55, 4).translate(0, 0.27, 0),
      veg: () => new IcosahedronGeometry(0.13, 0).scale(1, 0.6, 1).translate(0, 0.08, 0),
      flower: () => new IcosahedronGeometry(0.09, 0).translate(0, 0.25, 0),
      flax: () => new ConeGeometry(0.06, 0.45, 4).translate(0, 0.22, 0),
      herb: () => new IcosahedronGeometry(0.16, 0).scale(1, 0.8, 1).translate(0, 0.12, 0),
    };
    const dummy = new Object3D();
    for (const [crop, list] of spots) {
      const mesh = new InstancedMesh(
        geos[crop](),
        new MeshStandardMaterial({ roughness: 0.9, flatShading: true }),
        list.length,
      );
      list.forEach(([x, z, r], i) => {
        dummy.position.set(x, 0, z);
        dummy.rotation.set((r - 0.5) * 0.3, r * 6, 0);
        dummy.scale.setScalar(0.8 + r * 0.45);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      });
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData.seeds = list.map((l) => l[2]);
      this.crops.set(crop, mesh);
      this.group.add(mesh);
    }
  }

  setSeason(season: Season): void {
    for (const [crop, mesh] of this.crops) {
      const colors = CROP_COLORS[crop][season].map((c) => new Color(c));
      const seeds = mesh.userData.seeds as number[];
      seeds.forEach((s, i) => mesh.setColorAt(i, colors[Math.floor(s * colors.length) % colors.length]));
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      mesh.visible = season !== "winter" || crop === "herb";
    }
  }

  private buildProps(): void {
    const mats = materials();
    const B = new Builder(mats);
    const P = this.grid.map.places;
    // Beehives at the apiary.
    for (let i = 0; i < 5; i++) {
      const x = P.apiary.x - 2 + i;
      const z = P.apiary.z - 1.6;
      B.box("wood", x + 0.25, 0, z, 0.45, 0.42, 0.45);
      B.box("straw", x + 0.2, 0.42, z - 0.05, 0.55, 0.08, 0.55);
    }
    // Camp on the south meadow.
    const m = P.meadow;
    for (const [dx, dz, c] of [
      [-2.5, -1.2, "clothWhite"],
      [2.2, -1.5, "clothOchre"],
      [-1.6, 1.8, "clothGreen"],
    ] as [number, number, string][]) {
      B.add(c, new ConeGeometry(0.75, 1.1, 6), m.x + 0.5 + dx, 0.55, m.z + 0.5 + dz);
    }
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * Math.PI * 2;
      B.add(
        "wood",
        new CylinderGeometry(0.06, 0.06, 0.6, 5),
        m.x + 0.5 + Math.cos(a) * 0.15,
        0.1,
        m.z + 0.5 + Math.sin(a) * 0.15,
        Math.PI / 2,
        a,
        0,
      );
    }
    B.sphere("ember", m.x + 0.5, 0.15, m.z + 0.5, 0.14, 6);
    this.smokeSpots.push(new Vector3(m.x + 0.5, 0.3, m.z + 0.5));
    for (const [dx, dz] of [
      [1.4, 0.9],
      [-1.2, -0.2],
    ])
      B.box("wood", m.x + dx, 0, m.z + dz, 0.9, 0.25, 0.28);
    // Plaza benches.
    const pz = P.plaza;
    for (const [dx, dz] of [
      [-3.5, -2.5],
      [2.5, -2.5],
      [-3.5, 1.8],
      [2.5, 1.8],
    ]) {
      B.box("wood", pz.x + dx, 0.28, pz.z + dz, 1.1, 0.07, 0.35);
      B.box("stoneDark", pz.x + dx + 0.05, 0, pz.z + dz + 0.05, 0.12, 0.28, 0.25);
      B.box("stoneDark", pz.x + dx + 0.93, 0, pz.z + dz + 0.05, 0.12, 0.28, 0.25);
    }
    // Well at the plaza corner.
    B.cyl("stone", pz.x - 4, 0, pz.z - 4, 0.42, 0.5, 10);
    B.cyl("water", pz.x - 4, 0.42, pz.z - 4, 0.32, 0.06, 10);
    // Wooden platforms over water (fishing platform, dock pier).
    for (let z = 0; z < this.grid.h; z++)
      for (let x = 0; x < this.grid.w; x++) {
        if (this.grid.t(x, z) !== "d") continue;
        const dock = Math.abs(x - P.dock.x) <= 2 && z === P.dock.z;
        const target = dock ? this.dockGroupBuilder : B;
        for (let i = 0; i < 5; i++) target.box("wood", x + 0.02 + i * 0.196, 0.02, z + 0.05, 0.18, 0.07, 0.9);
        for (const [px, pz2] of [
          [x + 0.1, z + 0.1],
          [x + 0.9, z + 0.1],
          [x + 0.1, z + 0.9],
          [x + 0.9, z + 0.9],
        ])
          target.cyl("woodDark", px, WATER_LEVEL - 0.7, pz2, 0.05, 0.8, 5);
      }
    // Mooring rings and practical cargo only beside existing piers.
    for (const pid of ["fishery", "dock"]) {
      const p = P[pid];
      if (!p) continue;
      const x = p.x + 0.15,
        z = p.z + 0.15;
      const y = this.terrain.heightAt(x, z);
      B.cyl("woodDark", x, y, z, 0.1, 0.42, 7);
      B.add("straw", new TorusGeometry(0.115, 0.018, 4, 10), x, y + 0.25, z, Math.PI / 2);
      B.cyl("crate", x + 0.55, y, z, 0.19, 0.23, 8, 0.22);
      B.cbox("wood", x + 0.55, y + 0.25, z, 0.48, 0.04, 0.08);
    }
    // A fishing rod at the fishing platform.
    B.add("bamboo", new CylinderGeometry(0.015, 0.025, 2.2, 4), P.fishery.x + 0.3, 0.9, P.fishery.z + 0.5, 0, 0, -1.0);
    B.build(this.props);
    this.dockGroupBuilder.build(this.dockGroup);
    // Boats.
    for (const boat of this.grid.map.props.boats) {
      const g = makeBoat();
      g.position.set(boat.x + 0.5, WATER_LEVEL + 0.02, boat.z);
      g.rotation.y = (boat.heading * Math.PI) / 180;
      g.userData.phase = hash2(Math.round(boat.x * 10), Math.round(boat.z * 10), 5) * 6;
      this.boats.push(g);
      this.group.add(g);
    }
    // Street lanterns: posts with a red lantern; the lantern street only once built.
    const LB = new Builder(mats);
    const SB = new Builder(mats);
    for (const l of this.grid.map.props.lanterns) {
      const target = l.street ? SB : LB;
      const x = l.x + 0.5 + (l.street ? 0 : 0.42);
      const z = l.z + (l.street ? 0.9 : 0.5);
      const y = this.terrain.heightAt(x, z);
      target.cyl("woodDark", x, y, z, 0.04, 1.55, 5);
      target.cbox("woodDark", x + 0.16, y + 1.52, z, 0.36, 0.04, 0.04);
      target.sphere("lantern", x + 0.3, y + 1.32, z, 0.13, 8, 1.3);
      target.cbox("woodDark", x + 0.3, y + 1.49, z, 0.1, 0.03, 0.1);
      if (!l.street) this.lanterns.push(new Vector3(x + 0.3, y + 1.32, z));
    }
    // Strings of small lanterns across the lantern street.
    const street = this.grid.map.props.lanterns.filter((l) => l.street);
    for (let i = 0; i + 1 < street.length; i++) {
      const a = street[i];
      const b = street[i + 1];
      const sag = (t: number) => 1.6 - Math.sin(t * Math.PI) * 0.28;
      for (let k = 0; k < 4; k++) {
        const t0 = k / 4;
        const t1 = (k + 1) / 4;
        const x0 = a.x + 0.8 + (b.x - a.x) * t0;
        const x1 = a.x + 0.8 + (b.x - a.x) * t1;
        const len = Math.hypot(x1 - x0, sag(t1) - sag(t0));
        SB.add(
          "woodDark",
          new BoxGeometry(len, 0.02, 0.02),
          (x0 + x1) / 2,
          (sag(t0) + sag(t1)) / 2,
          a.z + 1.3,
          0,
          0,
          Math.atan2(sag(t1) - sag(t0), x1 - x0),
        );
      }
      for (let k = 1; k < 4; k++) {
        const t = k / 4;
        const x = a.x + 0.8 + (b.x - a.x) * t;
        SB.sphere("lantern", x, 1.48 - Math.sin(t * Math.PI) * 0.28, a.z + 1.3, 0.08, 6, 1.3);
      }
    }
    LB.build(this.props);
    SB.build(this.streetLanterns);
    for (const l of street) this.streetLanternPoints.push(new Vector3(l.x + 0.8, 1.3, l.z + 0.9));
    for (const b of this.grid.map.buildings) {
      if (b.kind === "bakery" || b.kind === "kitchen") {
        const r = { x0: b.x + 0.12, z0: b.z + 0.12, x1: b.x + b.w - 0.12, z1: b.z + b.d - 0.12 };
        this.smokeSpots.push(new Vector3(r.x0 + (r.x1 - r.x0) * 0.75, 2.6, r.z0 + (r.z1 - r.z0) * 0.3));
      }
    }
  }

  private dockGroupBuilder = new Builder(materials());
  readonly streetLanternPoints: Vector3[] = [];

  setProjects(done: Record<string, boolean>): void {
    this.streetLanterns.visible = !!done.lantern_street;
    this.dockGroup.visible = !!done.dock;
  }

  update(time: number): void {
    for (const b of this.boats) {
      b.position.y = WATER_LEVEL + 0.02 + Math.sin(time * 1.2 + b.userData.phase) * 0.03;
      b.rotation.z = Math.sin(time * 0.9 + b.userData.phase) * 0.03;
    }
  }
}

/** Wupeng boat: dark hull with a black woven awning. */
function makeBoat(): Group {
  const g = new Group();
  const mats = materials();
  const B = new Builder(mats);
  const R = rng(3);
  B.add("woodDark", new BoxGeometry(0.55, 0.18, 2.2), 0, 0.08, 0);
  B.add("woodDark", new ConeGeometry(0.28, 0.5, 4), 0, 0.12, 1.3, Math.PI / 2, Math.PI / 4, 0);
  B.add("woodDark", new ConeGeometry(0.28, 0.5, 4), 0, 0.12, -1.3, -Math.PI / 2, Math.PI / 4, 0);
  B.add(
    "roofEdge",
    new CylinderGeometry(0.34, 0.34, 0.9, 10, 1, true, 0, Math.PI),
    0,
    0.2,
    0.1,
    Math.PI / 2,
    0,
    Math.PI / 2,
  );
  for (const z of [-0.78, -0.5, 0.72, 0.96]) B.cbox("wood", 0, 0.19, z, 0.49, 0.04, 0.18);
  for (const x of [-0.26, 0.26]) B.cbox("wood", x, 0.22, 0, 0.045, 0.12, 2.1);
  for (const z of [-0.34, 0.1, 0.54]) B.add("bamboo", new TorusGeometry(0.345, 0.015, 4, 10, Math.PI), 0, 0.2, z);
  B.add("bamboo", new CylinderGeometry(0.02, 0.02, 1.6, 4), 0.25, 0.5, -0.9 + R() * 0.1, 0.6, 0, 0);
  B.build(g, { cast: true, receive: true });
  g.userData.pick = { type: "boat" };
  return g;
}

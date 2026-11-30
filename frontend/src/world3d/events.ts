/**
 * Town-wide happenings drawn on the map: high water and closed bridges, the levee
 * growing sandbag by sandbag while people donate wood, a merchant caravan at the
 * market, swarming bees at the apiary and a fire that smokes and sparks.
 */
import { Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, SphereGeometry, Vector3 } from "three";
import { Builder } from "./builder";
import { MapGrid } from "./map";
import { materials } from "./materials";
import { Terrain } from "./terrain";
import { Particles } from "./work";

export interface TownEventState {
  /** River over its banks (storm warning or bridges closed). */
  highWater: boolean;
  bridgesClosed: boolean;
  /** Levee progress 0-1 while a flood defence is running, otherwise -1. */
  levee: number;
  caravan: boolean;
  bees: boolean;
  /** Top of the burning building, if any. */
  fireAt: Vector3 | null;
}

const LEVEE_STACKS = 16;

export class TownEvents {
  readonly group = new Group();
  private barriers = new Group();
  private levee = new Group();
  private caravan = new Group();
  private ember: Mesh;
  private state: TownEventState = {
    highWater: false,
    bridgesClosed: false,
    levee: -1,
    caravan: false,
    bees: false,
    fireAt: null,
  };
  private waterRise = 0;
  private smokeT = 0;
  private sparkT = 0;
  private beeT = 0;
  private apiary: Vector3 | null;

  constructor(
    private grid: MapGrid,
    private terrain: Terrain,
  ) {
    this.buildBarriers();
    this.buildLevee();
    this.buildCaravan();
    this.ember = new Mesh(
      new SphereGeometry(0.45, 10, 8),
      new MeshBasicMaterial({ color: "#ff7a2a", transparent: true, opacity: 0.7, depthWrite: false }),
    );
    this.ember.visible = false;
    const ap = grid.map.places.apiary;
    this.apiary = ap ? new Vector3(ap.x + 0.5, terrain.walkHeightAt(ap.x + 0.5, ap.z + 0.5) + 0.6, ap.z + 0.5) : null;
    this.barriers.visible = false;
    this.caravan.visible = false;
    this.group.add(this.barriers, this.levee, this.caravan, this.ember);
  }

  private ground(x: number, z: number): number {
    return this.terrain.walkHeightAt(x, z);
  }

  /** Red-and-white trestles at both ends of every river bridge. */
  private buildBarriers(): void {
    const B = new Builder(materials());
    for (const bridge of this.grid.map.bridges) {
      if (!bridge.river) continue;
      const along = bridge.axis === "x" ? 0 : 1;
      const sorted = [...bridge.tiles].sort((a, b) => a[along] - b[along]);
      for (const [end, dir] of [
        [sorted[0], -1],
        [sorted[sorted.length - 1], 1],
      ] as const) {
        const x = end[0] + 0.5 + (along === 0 ? dir * 0.9 : 0);
        const z = end[1] + 0.5 + (along === 1 ? dir * 0.9 : 0);
        const y = this.ground(x, z);
        const ry = along === 0 ? Math.PI / 2 : 0;
        for (const s of [-0.35, 0.35]) {
          const lx = along === 0 ? x : x + s;
          const lz = along === 0 ? z + s : z;
          B.cbox("woodDark", lx, y + 0.25, lz, 0.06, 0.5, 0.06);
        }
        // Striped bar: alternating red and white blocks.
        for (let i = 0; i < 4; i++) {
          const o = -0.39 + i * 0.26;
          B.cbox(
            i % 2 ? "clothWhite" : "clothRed",
            along === 0 ? x : x + o,
            y + 0.45,
            along === 0 ? z + o : z,
            0.26,
            0.1,
            0.05,
            ry,
          );
        }
      }
    }
    B.build(this.barriers, { cast: false });
  }

  /** Sandbag stacks on the land next to the river; shown one by one as wood is donated. */
  private buildLevee(): void {
    const path = this.grid.map.river.path;
    const spots: [number, number][] = [];
    const step = Math.max(1, Math.floor(path.length / LEVEE_STACKS));
    for (let i = Math.floor(step / 2); i < path.length && spots.length < LEVEE_STACKS; i += step) {
      const px = Math.floor(path[i][0]),
        pz = Math.floor(path[i][1]);
      // First land tile beside the river at this point.
      let found: [number, number] | null = null;
      for (let r = 1; r <= 4 && !found; r++)
        for (const [dx, dz] of spots.length % 2
          ? [
              [r, 0],
              [-r, 0],
              [0, r],
              [0, -r],
            ]
          : [
              [-r, 0],
              [r, 0],
              [0, -r],
              [0, r],
            ]) {
          const x = px + dx,
            z = pz + dz;
          if (!this.grid.isWater(x, z) && !this.grid.isBlocked(x, z) && this.grid.t(x, z) !== " ") {
            found = [x, z];
            break;
          }
        }
      if (found) spots.push(found);
    }
    const geo = new SphereGeometry(0.2, 8, 6).scale(1.3, 0.55, 0.85);
    const mat = new MeshStandardMaterial({ color: "#b39868", roughness: 1 });
    for (const [x, z] of spots) {
      const stack = new Group();
      const y = this.ground(x + 0.5, z + 0.5);
      let n = 0;
      for (let row = 0; row < 2; row++)
        for (let i = 0; i < 3 - row; i++) {
          const m = new Mesh(geo, mat);
          m.position.set(x + 0.5 - 0.27 + i * 0.27 + row * 0.13, y + 0.1 + row * 0.18, z + 0.5);
          m.rotation.y = (n++ % 2) * 0.2;
          stack.add(m);
        }
      stack.visible = false;
      this.levee.add(stack);
    }
  }

  /** A covered merchant cart with crates and bolts of cloth beside the market. */
  private buildCaravan(): void {
    const m = this.grid.map.places.market;
    if (!m) return;
    let cx = m.x + 0.5,
      cz = m.z + 0.5;
    for (const [dx, dz] of [
      [2, 1],
      [-2, 1],
      [2, -1],
      [-2, -1],
      [0, 2],
    ]) {
      const x = m.x + dx,
        z = m.z + dz;
      if (!this.grid.isWater(x, z) && !this.grid.isBlocked(x, z)) {
        cx = x + 0.5;
        cz = z + 0.5;
        break;
      }
    }
    const y = this.ground(cx, cz);
    const B = new Builder(materials());
    B.cbox("wood", cx, y + 0.42, cz, 1.3, 0.12, 0.8);
    B.cbox("woodDark", cx, y + 0.56, cz - 0.38, 1.3, 0.22, 0.05);
    B.cbox("woodDark", cx, y + 0.56, cz + 0.38, 1.3, 0.22, 0.05);
    for (const s of [-1, 1])
      B.add("woodDark", new SphereGeometry(0.24, 10, 6).scale(1, 1, 0.25), cx - 0.25, y + 0.26, cz + s * 0.45);
    B.cbox("wood", cx + 0.95, y + 0.4, cz, 0.7, 0.05, 0.05);
    // Canopy on four poles.
    for (const [dx, dz] of [
      [-0.6, -0.36],
      [0.6, -0.36],
      [-0.6, 0.36],
      [0.6, 0.36],
    ])
      B.cyl("wood", cx + dx, y + 0.48, cz + dz, 0.025, 0.65, 5);
    B.cbox("clothIndigo", cx, y + 1.15, cz, 1.4, 0.06, 0.9);
    B.cbox("crate", cx - 0.3, y + 0.62, cz, 0.36, 0.28, 0.36);
    B.cbox("crate", cx + 0.15, y + 0.6, cz - 0.1, 0.3, 0.24, 0.3);
    B.cyl("clothRed", cx + 0.4, y + 0.48, cz + 0.15, 0.08, 0.4, 8);
    B.cyl("clothBlue", cx + 0.25, y + 0.48, cz + 0.22, 0.08, 0.36, 8);
    B.cyl("metal", cx + 0.45, y + 0.48, cz - 0.2, 0.05, 0.3, 6);
    B.build(this.caravan);
    // A pennant so it reads as "something new is in town".
    const B2 = new Builder(materials());
    B2.cyl("woodDark", cx - 0.6, y + 1.15, cz - 0.36, 0.02, 0.6, 5);
    B2.cbox("clothRed", cx - 0.45, y + 1.65, cz - 0.36, 0.3, 0.18, 0.02);
    B2.build(this.caravan, { cast: false });
  }

  set(next: Partial<TownEventState>): void {
    this.state = { ...this.state, ...next };
    this.barriers.visible = this.state.bridgesClosed;
    this.caravan.visible = this.state.caravan;
    const shown = this.state.levee < 0 ? 0 : Math.round(this.state.levee * this.levee.children.length);
    this.levee.children.forEach((c, i) => (c.visible = i < shown));
    this.ember.visible = !!this.state.fireAt;
    if (this.state.fireAt) this.ember.position.copy(this.state.fireAt).add(new Vector3(0, -0.4, 0));
  }

  /** How far the water should sit above its normal level (eased). */
  get rise(): number {
    return this.waterRise;
  }

  update(dt: number, time: number, particles: Particles, nearCamera: (p: Vector3) => boolean): void {
    const target = this.state.highWater ? 0.16 : 0;
    this.waterRise += (target - this.waterRise) * (1 - Math.exp(-dt * 0.6));
    const fire = this.state.fireAt;
    if (fire) {
      const s = 1 + Math.sin(time * 13) * 0.12 + Math.sin(time * 7.3) * 0.08;
      this.ember.scale.set(s, s * 1.2, s);
      if (nearCamera(fire)) {
        this.smokeT -= dt;
        if (this.smokeT <= 0) {
          particles.puff(fire.clone().add(new Vector3(0, 0.1, 0)), "#3d3734", 1, 0.3, 0.9, 3.2);
          this.smokeT = 0.18;
        }
        this.sparkT -= dt;
        if (this.sparkT <= 0) {
          particles.burst(fire, "sparks", 5, { up: 2.2, spread: 1.2, size: 0.04, life: 0.9, grav: 0.15 });
          this.sparkT = 0.5 + Math.random() * 0.6;
        }
      }
    }
    if (this.state.bees && this.apiary && nearCamera(this.apiary)) {
      this.beeT -= dt;
      if (this.beeT <= 0) {
        particles.swarm(
          this.apiary.clone().add(new Vector3((Math.random() - 0.5) * 2, 0.3, (Math.random() - 0.5) * 2)),
          "bees",
          4,
          2.2,
        );
        this.beeT = 0.35;
      }
    }
  }

  dispose(): void {
    this.group.traverse((o) => {
      if (o instanceof Mesh && o.geometry) o.geometry.dispose();
    });
    (this.ember.material as MeshBasicMaterial).dispose();
  }
}

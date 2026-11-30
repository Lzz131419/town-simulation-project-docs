/**
 * How each action looks while a resident is doing it: the tool in hand, the body
 * pose, what flies off the work (chips, sparks, steam, bees …) and the small
 * symbols that float up.  Pure presentation; the server decides what happens.
 */
import {
  BoxGeometry,
  BufferGeometry,
  Color,
  ConeGeometry,
  CylinderGeometry,
  DynamicDrawUsage,
  Group,
  IcosahedronGeometry,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  Quaternion,
  RingGeometry,
  SphereGeometry,
  TorusGeometry,
  Vector3,
} from "three";

export type Pose =
  | "swing" // axe / pickaxe over the head
  | "hammer" // short strokes at waist height
  | "reap" // bent forward, sickle sweeping low
  | "crouch" // low, pulling plants
  | "reach" // arms up into the trees
  | "fish" // rod held out over the water
  | "knead" // both hands pushing forward
  | "stir" // one hand circling over a pot
  | "weave" // hands sliding left and right
  | "sweep" // broom side to side
  | "carry" // crate held in front
  | "offer" // both hands held out to someone
  | "talk" // gesturing while chatting
  | "trade" // coin held out, little nods
  | "drink" // cup to the mouth now and then
  | "sit" // sitting down
  | "clap" // sitting and clapping
  | "stroll" // slow circles
  | "hop" // playful jumps
  | "look" // turning to look around
  | "eat" // hand to mouth (short, after eating)
  | "shake"; // head shake when something could not be done

export type Prop =
  | "axe"
  | "pick"
  | "hammer"
  | "sickle"
  | "basket"
  | "rod"
  | "pin"
  | "ladle"
  | "shuttle"
  | "broom"
  | "crate"
  | "sandbag"
  | "gift"
  | "coin"
  | "cup"
  | "jar";

export type Fx =
  | "chips"
  | "stone"
  | "sparks"
  | "straw"
  | "leaves"
  | "fruit"
  | "bees"
  | "ripples"
  | "steam"
  | "smoke"
  | "flecks"
  | "dust"
  | "coins"
  | "notes"
  | "dots"
  | "waves"
  | "hearts";

export interface WorkStyle {
  pose: Pose;
  prop?: Prop;
  /** Second item in the left hand. */
  left?: Prop;
  fx?: Fx;
  /** Puff smoke from the roof of the building while working there. */
  chimney?: boolean;
  /** Which way to face: the water, the building at the place, or the other resident. */
  face?: "water" | "building" | "target";
  /** One character shown in the name tag while working. */
  sign: string;
}

export const WORK: Record<string, WorkStyle> = {
  farm: { pose: "reap", prop: "sickle", fx: "straw", sign: "收" },
  harvest_veg: { pose: "crouch", left: "basket", fx: "leaves", sign: "采" },
  harvest_flax: { pose: "reap", prop: "sickle", fx: "flecks", sign: "割" },
  gather: { pose: "reach", left: "basket", fx: "fruit", sign: "摘" },
  gather_honey: { pose: "crouch", prop: "jar", fx: "bees", sign: "蜜" },
  fish: { pose: "fish", prop: "rod", fx: "ripples", face: "water", sign: "钓" },
  chop: { pose: "swing", prop: "axe", fx: "chips", sign: "砍" },
  mine: { pose: "swing", prop: "pick", fx: "stone", face: "building", sign: "凿" },
  forage: { pose: "crouch", left: "basket", fx: "leaves", sign: "采" },
  craft: { pose: "swing", prop: "axe", fx: "chips", face: "building", sign: "劈" },
  bake: { pose: "knead", prop: "pin", fx: "dust", chimney: true, face: "building", sign: "焙" },
  weave: { pose: "weave", prop: "shuttle", fx: "flecks", face: "building", sign: "织" },
  assemble: { pose: "hammer", prop: "hammer", fx: "chips", face: "building", sign: "造" },
  cook: { pose: "stir", prop: "ladle", fx: "steam", chimney: true, face: "building", sign: "煮" },
  grill: { pose: "stir", prop: "ladle", fx: "smoke", face: "water", sign: "烤" },
  forge: { pose: "hammer", prop: "hammer", fx: "sparks", chimney: true, face: "building", sign: "锻" },
  brew: { pose: "drink", prop: "cup", fx: "steam", sign: "茶" },
  honey_tea: { pose: "drink", prop: "cup", fx: "steam", face: "building", sign: "茶" },
  picnic: { pose: "sit", prop: "basket", fx: "notes", sign: "餐" },
  buy: { pose: "trade", prop: "coin", fx: "coins", face: "building", sign: "买" },
  sell: { pose: "trade", prop: "crate", fx: "coins", face: "building", sign: "卖" },
  work: { pose: "sweep", prop: "broom", fx: "dust", face: "building", sign: "工" },
  deliver: { pose: "carry", prop: "crate", fx: "coins", face: "building", sign: "交" },
  contribute: { pose: "offer", prop: "coin", fx: "coins", face: "building", sign: "捐" },
  reinforce: { pose: "carry", prop: "sandbag", fx: "dust", sign: "堤" },
  upgrade_home: { pose: "hammer", prop: "hammer", fx: "chips", face: "building", sign: "修" },
  talk: { pose: "talk", fx: "dots", face: "target", sign: "聊" },
  gift: { pose: "offer", prop: "gift", fx: "hearts", face: "target", sign: "赠" },
  visit: { pose: "drink", prop: "cup", fx: "steam", face: "building", sign: "访" },
  stroll: { pose: "stroll", fx: "notes", sign: "游" },
  daydream: { pose: "sit", fx: "waves", face: "water", sign: "憩" },
  play: { pose: "hop", fx: "notes", sign: "玩" },
  browse: { pose: "look", sign: "逛" },
  watch_opera: { pose: "clap", fx: "notes", face: "building", sign: "戏" },
  boating: { pose: "sit", fx: "ripples", face: "water", sign: "舟" },
};

export const EAT_KINDS = new Set(["eat", "eat_fruit", "eat_soup", "eat_meal"]);

// --- props ----------------------------------------------------------------------

const M = {
  wood: new MeshStandardMaterial({ color: "#8a5a36", roughness: 0.85 }),
  darkWood: new MeshStandardMaterial({ color: "#5b3a22", roughness: 0.9 }),
  iron: new MeshStandardMaterial({ color: "#7b8288", roughness: 0.45, metalness: 0.6 }),
  straw: new MeshStandardMaterial({ color: "#d8b45f", roughness: 0.95 }),
  cloth: new MeshStandardMaterial({ color: "#c0392b", roughness: 0.9 }),
  sack: new MeshStandardMaterial({ color: "#a68a5b", roughness: 1 }),
  gold: new MeshStandardMaterial({ color: "#e0b43c", roughness: 0.35, metalness: 0.7, emissive: "#3a2a00" }),
  white: new MeshStandardMaterial({ color: "#f3efe6", roughness: 0.6 }),
  honey: new MeshStandardMaterial({ color: "#e3a42a", roughness: 0.3, emissive: "#3a2200" }),
  blue: new MeshStandardMaterial({ color: "#3e5c8a", roughness: 0.8 }),
};

function part(geo: BufferGeometry, mat: MeshStandardMaterial, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0): Mesh {
  const m = new Mesh(geo, mat);
  m.position.set(x, y, z);
  m.rotation.set(rx, ry, rz);
  m.castShadow = false;
  return m;
}

const handle = (len: number, r = 0.022) =>
  new CylinderGeometry(r, r, len, 6).rotateX(Math.PI / 2).translate(0, 0, len / 2);

/** A prop in hand coordinates: the hand is the origin, the handle runs along +z. */
export function makeProp(kind: Prop): Group {
  const g = new Group();
  switch (kind) {
    case "axe":
      g.add(part(handle(0.55), M.wood), part(new BoxGeometry(0.03, 0.16, 0.12), M.iron, 0, 0.05, 0.5));
      break;
    case "pick":
      g.add(part(handle(0.58), M.wood), part(new BoxGeometry(0.03, 0.05, 0.4), M.iron, 0, 0, 0.55, Math.PI / 2));
      break;
    case "hammer":
      g.add(part(handle(0.32), M.wood), part(new BoxGeometry(0.07, 0.07, 0.15), M.iron, 0, 0, 0.32, Math.PI / 2));
      break;
    case "sickle":
      g.add(
        part(handle(0.16, 0.02), M.wood),
        part(new TorusGeometry(0.12, 0.014, 4, 12, Math.PI * 1.2), M.iron, 0, 0.1, 0.22, 0, Math.PI / 2, 0),
      );
      break;
    case "basket":
      g.add(
        part(new CylinderGeometry(0.13, 0.1, 0.13, 10, 1, true), M.straw, 0, -0.06, 0),
        part(new CylinderGeometry(0.1, 0.1, 0.01, 10), M.straw, 0, -0.12, 0),
        part(new TorusGeometry(0.11, 0.012, 4, 12, Math.PI), M.straw, 0, 0, 0, 0, Math.PI / 2, 0),
      );
      break;
    case "rod":
      g.add(part(handle(1.5, 0.014), M.darkWood));
      g.rotation.x = -0.25; // tip a little up, out over the water
      g.userData.tip = new Vector3(0, 0, 1.5);
      break;
    case "pin":
      g.add(part(new CylinderGeometry(0.035, 0.035, 0.36, 8).rotateZ(Math.PI / 2), M.wood, 0, -0.02, 0.08));
      break;
    case "ladle":
      g.add(
        part(handle(0.36, 0.014), M.wood),
        part(new SphereGeometry(0.06, 8, 4, 0, Math.PI * 2, Math.PI / 2), M.wood, 0, -0.02, 0.36),
      );
      break;
    case "shuttle":
      g.add(part(new ConeGeometry(0.03, 0.22, 6).rotateZ(Math.PI / 2), M.blue, 0, 0, 0.06));
      break;
    case "broom":
      g.add(part(handle(0.7), M.wood), part(new ConeGeometry(0.1, 0.24, 8).rotateX(-Math.PI / 2), M.straw, 0, 0, 0.78));
      break;
    case "crate":
      g.add(part(new BoxGeometry(0.34, 0.24, 0.26), M.wood, -0.2, 0.02, 0.18));
      break;
    case "sandbag":
      g.add(part(new SphereGeometry(0.18, 8, 6).scale(1.2, 0.6, 0.9), M.sack, -0.2, 0.04, 0.18));
      break;
    case "gift":
      g.add(
        part(new BoxGeometry(0.2, 0.18, 0.2), M.cloth, -0.2, 0.02, 0.18),
        part(new BoxGeometry(0.21, 0.04, 0.05), M.gold, -0.2, 0.12, 0.18),
      );
      break;
    case "coin":
      g.add(part(new CylinderGeometry(0.05, 0.05, 0.012, 12).rotateX(Math.PI / 2), M.gold, 0, 0, 0.05));
      break;
    case "cup":
      g.add(part(new CylinderGeometry(0.045, 0.035, 0.07, 10), M.white, 0, 0.02, 0.04));
      break;
    case "jar":
      g.add(part(new SphereGeometry(0.07, 10, 8).scale(1, 1.1, 1), M.honey, 0, 0, 0.05));
      break;
  }
  return g;
}

// --- particles --------------------------------------------------------------------

const CAP = 360;
const PUFFS = 120;
const GRAVITY = 6.5;

interface Bit {
  alive: boolean;
  p: Vector3;
  v: Vector3;
  life: number;
  age: number;
  size: number;
  spin: number;
  drag: number;
  grav: number;
  grow: number;
  /** Bees and notes wander around a point instead of falling. */
  orbit: Vector3 | null;
  color: string;
}

const COLORS: Record<string, string[]> = {
  chips: ["#c08a55", "#a8703e", "#e0b07a"],
  stone: ["#8c8f93", "#6d7075", "#b4b2ab"],
  sparks: ["#ffcf5a", "#ff9a2e", "#fff3b0"],
  straw: ["#e8c766", "#d9a944", "#f3dc8f"],
  leaves: ["#6c9a3f", "#4f7d32", "#8fbf5a"],
  fruit: ["#d0503a", "#e07a3a"],
  bees: ["#f2c230", "#2a2320"],
  flecks: ["#8fb0e0", "#5d7fb0", "#d6e2f5"],
  dust: ["#e8e0cf", "#d7cdb8"],
  coins: ["#ffd65a", "#f3b62f"],
  splash: ["#d9eef5", "#a9d3e2", "#ffffff"],
  confetti: ["#d5f267", "#f4b8d0", "#c4e6f4", "#fff0a8"],
};

/** Many tiny flying bits drawn with two instanced meshes (solid bits and soft puffs). */
export class Particles {
  readonly group = new Group();
  private bits: Bit[] = [];
  private puffs: Bit[] = [];
  private bitMesh: InstancedMesh;
  private puffMesh: InstancedMesh;
  private rings: { mesh: Mesh; age: number; life: number; grow: number }[] = [];
  private m = new Matrix4();
  private q = new Quaternion();
  private s = new Vector3();
  private c = new Color();
  private ringGeo = new RingGeometry(0.82, 1, 32).rotateX(-Math.PI / 2);

  constructor() {
    this.bitMesh = new InstancedMesh(new BoxGeometry(1, 1, 1), new MeshBasicMaterial({ color: "#ffffff" }), CAP);
    this.puffMesh = new InstancedMesh(
      new IcosahedronGeometry(1, 1),
      new MeshBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.42, depthWrite: false }),
      PUFFS,
    );
    for (const mesh of [this.bitMesh, this.puffMesh]) {
      mesh.instanceMatrix.setUsage(DynamicDrawUsage);
      mesh.frustumCulled = false;
      mesh.count = 0;
      mesh.renderOrder = 4;
    }
    // Make sure instance colour buffers exist before the first frame.
    this.bitMesh.setColorAt(0, this.c.set("#ffffff"));
    this.puffMesh.setColorAt(0, this.c.set("#ffffff"));
    this.group.add(this.bitMesh, this.puffMesh);
  }

  private take(list: Bit[], cap: number): Bit | null {
    let b = list.find((x) => !x.alive);
    if (!b) {
      if (list.length >= cap) return null;
      b = {
        alive: false,
        p: new Vector3(),
        v: new Vector3(),
        life: 1,
        age: 0,
        size: 0.05,
        spin: 0,
        drag: 0,
        grav: 1,
        grow: 0,
        orbit: null,
        color: "#ffffff",
      };
      list.push(b);
    }
    b.alive = true;
    b.age = 0;
    b.orbit = null;
    b.drag = 0;
    b.grow = 0;
    return b;
  }

  /** A burst of small solid bits (chips, sparks, straw …). */
  burst(
    at: Vector3,
    kind: keyof typeof COLORS,
    n: number,
    opts: { up?: number; spread?: number; size?: number; life?: number; grav?: number } = {},
  ): void {
    const palette = COLORS[kind];
    for (let i = 0; i < n; i++) {
      const b = this.take(this.bits, CAP);
      if (!b) return;
      const spread = opts.spread ?? 1.4;
      b.p.copy(at);
      b.v.set(
        (Math.random() - 0.5) * spread,
        (opts.up ?? 1.8) * (0.6 + Math.random() * 0.6),
        (Math.random() - 0.5) * spread,
      );
      b.life = (opts.life ?? 0.7) * (0.7 + Math.random() * 0.6);
      b.size = (opts.size ?? 0.05) * (0.6 + Math.random() * 0.8);
      b.spin = (Math.random() - 0.5) * 14;
      b.grav = opts.grav ?? 1;
      b.color = palette[(Math.random() * palette.length) | 0];
    }
  }

  /** Bees, or anything that should buzz around a point for a while. */
  swarm(at: Vector3, kind: keyof typeof COLORS, n: number, life = 1.6): void {
    const palette = COLORS[kind];
    for (let i = 0; i < n; i++) {
      const b = this.take(this.bits, CAP);
      if (!b) return;
      b.orbit = at.clone();
      b.p.copy(at).add(new Vector3((Math.random() - 0.5) * 0.8, Math.random() * 0.5, (Math.random() - 0.5) * 0.8));
      b.v.set((Math.random() - 0.5) * 2, Math.random() - 0.5, (Math.random() - 0.5) * 2);
      b.life = life * (0.7 + Math.random() * 0.6);
      b.size = 0.035;
      b.spin = 0;
      b.grav = 0;
      b.color = palette[i % palette.length];
    }
  }

  /** Soft rising puffs: steam (white) or smoke (grey). */
  puff(at: Vector3, color: string, n = 1, size = 0.12, rise = 0.6, life = 1.8): void {
    for (let i = 0; i < n; i++) {
      const b = this.take(this.puffs, PUFFS);
      if (!b) return;
      b.p.copy(at).add(new Vector3((Math.random() - 0.5) * 0.15, 0, (Math.random() - 0.5) * 0.15));
      b.v.set((Math.random() - 0.5) * 0.15 + 0.08, rise * (0.7 + Math.random() * 0.5), (Math.random() - 0.5) * 0.15);
      b.life = life * (0.8 + Math.random() * 0.4);
      b.size = size;
      b.grow = size * 1.2;
      b.grav = 0;
      b.drag = 0.6;
      b.color = color;
    }
  }

  /** A flat ring that grows and fades on the ground or the water. */
  ring(at: Vector3, color: string, radius = 1, life = 0.9, opacity = 0.85): void {
    if (this.rings.length > 24) return;
    const mesh = new Mesh(
      this.ringGeo,
      new MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false }),
    );
    mesh.position.copy(at);
    mesh.renderOrder = 3;
    mesh.userData.opacity = opacity;
    mesh.scale.setScalar(0.15);
    this.group.add(mesh);
    this.rings.push({ mesh, age: 0, life, grow: radius });
  }

  update(dt: number, time: number): void {
    let n = 0;
    for (const b of this.bits) {
      if (!b.alive) continue;
      b.age += dt;
      if (b.age >= b.life) {
        b.alive = false;
        continue;
      }
      if (b.orbit) {
        // Wander around the hive point.
        const pull = this.s
          .copy(b.orbit)
          .sub(b.p)
          .multiplyScalar(3.5 * dt);
        b.v.add(pull);
        b.v.x += Math.sin(time * 9 + b.life * 30) * dt * 6;
        b.v.z += Math.cos(time * 8 + b.life * 20) * dt * 6;
        b.v.multiplyScalar(1 - dt * 1.2);
      } else {
        b.v.y -= GRAVITY * b.grav * dt;
      }
      b.p.addScaledVector(b.v, dt);
      const k = 1 - Math.max(0, b.age / b.life - 0.7) / 0.3;
      this.q.setFromAxisAngle(this.s.set(0.3, 1, 0.2).normalize(), b.age * b.spin);
      this.s.setScalar(b.size * k);
      this.m.compose(b.p, this.q, this.s);
      this.bitMesh.setMatrixAt(n, this.m);
      this.bitMesh.setColorAt(n, this.c.set(b.color));
      n++;
    }
    this.bitMesh.count = n;
    this.bitMesh.instanceMatrix.needsUpdate = true;
    if (this.bitMesh.instanceColor) this.bitMesh.instanceColor.needsUpdate = true;

    let p = 0;
    for (const b of this.puffs) {
      if (!b.alive) continue;
      b.age += dt;
      if (b.age >= b.life) {
        b.alive = false;
        continue;
      }
      b.v.multiplyScalar(1 - b.drag * dt);
      b.p.addScaledVector(b.v, dt);
      const t = b.age / b.life;
      // Fade by shrinking at the end (one shared material keeps it to a single draw call).
      const size = (b.size + b.grow * t) * (t > 0.75 ? 1 - (t - 0.75) / 0.25 : 1);
      this.q.identity();
      this.s.setScalar(Math.max(0.001, size));
      this.m.compose(b.p, this.q, this.s);
      this.puffMesh.setMatrixAt(p, this.m);
      this.puffMesh.setColorAt(p, this.c.set(b.color));
      p++;
    }
    this.puffMesh.count = p;
    this.puffMesh.instanceMatrix.needsUpdate = true;
    if (this.puffMesh.instanceColor) this.puffMesh.instanceColor.needsUpdate = true;

    this.rings = this.rings.filter((r) => {
      r.age += dt;
      const t = r.age / r.life;
      if (t >= 1) {
        this.group.remove(r.mesh);
        (r.mesh.material as MeshBasicMaterial).dispose();
        return false;
      }
      r.mesh.scale.setScalar(0.15 + r.grow * (1 - (1 - t) * (1 - t)));
      (r.mesh.material as MeshBasicMaterial).opacity = r.mesh.userData.opacity * (1 - t);
      return true;
    });
  }

  dispose(): void {
    for (const r of this.rings) (r.mesh.material as MeshBasicMaterial).dispose();
    this.bitMesh.geometry.dispose();
    this.puffMesh.geometry.dispose();
    (this.bitMesh.material as MeshBasicMaterial).dispose();
    (this.puffMesh.material as MeshBasicMaterial).dispose();
    this.ringGeo.dispose();
  }
}

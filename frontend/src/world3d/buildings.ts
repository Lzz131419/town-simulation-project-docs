/**
 * Procedural Jiangnan architecture: white plaster walls, dark tiled roofs with
 * curved slopes and upturned eaves, horse-head gable walls, timber frames.
 */
import { BufferAttribute, BufferGeometry, ConeGeometry, CylinderGeometry, Group, PlaneGeometry } from "three";
import { Builder } from "./builder";
import { Building } from "./map";
import { materials } from "./materials";
import { hash2, rng } from "./noise";

export interface BuildingState {
  level?: number; // homes 1-3
  done?: boolean; // project buildings
  progress?: number; // 0-1 for unfinished projects
  marketDay?: boolean;
}

const FLOOR = 1.25;

/** Curved gable roof with world-scaled UVs (tiles stay the same size on every roof). */
function roofGeometry(len: number, depth: number, rise: number, overhang: number, upturn: number): BufferGeometry {
  const segU = 12;
  const segV = 6;
  const pos: number[] = [];
  const uv: number[] = [];
  const L = len / 2 + overhang;
  const D = depth / 2 + overhang;
  const point = (side: number, iu: number, iv: number) => {
    const fu = iu / segU;
    const fv = iv / segV;
    const u = -L + 2 * L * fu;
    const across = D * (1 - fv) * side;
    let y = rise * Math.pow(fv, 1.35);
    const edge = Math.abs(u) / L;
    y += upturn * Math.pow(edge, 5) * Math.pow(1 - fv, 2);
    return [u, y, across, u * 2, (1 - fv) * Math.hypot(D, rise) * 2.4];
  };
  for (const side of [1, -1]) {
    for (let iu = 0; iu < segU; iu++)
      for (let iv = 0; iv < segV; iv++) {
        const a = point(side, iu, iv);
        const b = point(side, iu + 1, iv);
        const c = point(side, iu + 1, iv + 1);
        const d = point(side, iu, iv + 1);
        const tris = side > 0 ? [a, b, c, a, c, d] : [a, c, b, a, d, c];
        for (const p of tris) {
          pos.push(p[0], p[1], p[2]);
          uv.push(p[3], p[4]);
        }
      }
  }
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute("uv", new BufferAttribute(new Float32Array(uv), 2));
  g.computeVertexNormals();
  return g;
}

/** Triangle filling a gable end. */
function gableGeometry(depth: number, rise: number): BufferGeometry {
  const g = new BufferGeometry();
  const d = depth / 2;
  const pos = [-d, 0, 0, d, 0, 0, 0, rise, 0, d, 0, 0, -d, 0, 0, 0, rise, 0];
  g.setAttribute("position", new BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute("uv", new BufferAttribute(new Float32Array([0, 0, 1, 0, 0.5, 1, 1, 0, 0, 0, 0.5, 1]), 2));
  g.computeVertexNormals();
  return g;
}

interface Box {
  x0: number;
  z0: number;
  x1: number;
  z1: number;
}

function inner(b: Building, margin = 0.1): Box {
  return { x0: b.x + margin, z0: b.z + margin, x1: b.x + b.w - margin, z1: b.z + b.d - margin };
}

/** A gable roof over a rectangle; ridge along the longer side. */
function roof(
  B: Builder,
  r: Box,
  base: number,
  opts: { rise?: number; overhang?: number; upturn?: number } = {},
): void {
  const w = r.x1 - r.x0;
  const d = r.z1 - r.z0;
  const alongX = w >= d;
  const len = alongX ? w : d;
  const depth = alongX ? d : w;
  const rise = opts.rise ?? Math.min(1.1, 0.42 * depth + 0.15);
  const ov = opts.overhang ?? 0.3;
  const cx = (r.x0 + r.x1) / 2;
  const cz = (r.z0 + r.z1) / 2;
  B.add("roof", roofGeometry(len, depth, rise, ov, opts.upturn ?? 0.22), cx, base, cz, 0, alongX ? 0 : Math.PI / 2);
  // Ridge with curled ends.
  const ridgeLen = len + ov * 1.2;
  if (alongX) B.cbox("roofEdge", cx, base + rise + 0.05, cz, ridgeLen, 0.13, 0.16);
  else B.cbox("roofEdge", cx, base + rise + 0.05, cz, 0.16, 0.13, ridgeLen);
  for (const s of [-1, 1]) {
    const ex = alongX ? cx + (s * ridgeLen) / 2 : cx;
    const ez = alongX ? cz : cz + (s * ridgeLen) / 2;
    B.cbox("roofEdge", ex, base + rise + 0.16, ez, 0.14, 0.26, 0.14, 0, alongX ? 0 : s * 0.5, alongX ? -s * 0.5 : 0);
  }
  // Gable-end triangles.
  for (const s of [-1, 1]) {
    if (alongX) B.add("plaster", gableGeometry(depth, rise), cx + s * (len / 2), base, cz, 0, Math.PI / 2);
    else B.add("plaster", gableGeometry(depth, rise), cx, base, cz + s * (len / 2), 0, 0);
  }
}

/** Stepped horse-head walls rising above the roof at both gable ends. */
function horseHead(B: Builder, r: Box, base: number, rise: number): void {
  const w = r.x1 - r.x0;
  const d = r.z1 - r.z0;
  const alongX = w >= d;
  const depth = alongX ? d : w;
  const len = alongX ? w : d;
  const cx = (r.x0 + r.x1) / 2;
  const cz = (r.z0 + r.z1) / 2;
  const steps = depth > 2.6 ? 3 : 2;
  for (const s of [-1, 1]) {
    for (let i = 0; i < steps; i++) {
      const frac = 1 - i / steps;
      const span = depth * frac + 0.1;
      const top = base + rise * (0.35 + (0.75 * (i + 1)) / steps) + 0.2;
      const thick = 0.22;
      const ex = alongX ? cx + s * (len / 2 + 0.02) : cx;
      const ez = alongX ? cz : cz + s * (len / 2 + 0.02);
      const sw = alongX ? thick : span;
      const sd = alongX ? span : thick;
      B.cbox("plaster", ex, (base + top) / 2, ez, sw, top - base, sd);
      B.cbox("roofEdge", ex, top + 0.05, ez, sw + 0.12, 0.1, sd + 0.12);
      B.cbox("roofEdge", ex, top + 0.12, ez, alongX ? 0.08 : span + 0.12, 0.06, alongX ? span + 0.12 : 0.08);
    }
  }
}

function doorAndWindows(B: Builder, b: Building, r: Box, floors: number, seed: number, plinth = 0.14): void {
  const R = rng(seed);
  const h = FLOOR * floors;
  const sides: ("n" | "s" | "e" | "w")[] = ["n", "s", "e", "w"];
  for (const side of sides) {
    const horizontal = side === "n" || side === "s";
    const len = horizontal ? r.x1 - r.x0 : r.z1 - r.z0;
    const fixed = side === "n" ? r.z0 : side === "s" ? r.z1 : side === "w" ? r.x0 : r.x1;
    const out = side === "n" || side === "w" ? -0.02 : 0.02;
    const at = (u: number, y: number, ww: number, hh: number, key: string, depth = 0.06) => {
      if (horizontal) B.cbox(key, r.x0 + u, y, fixed + out, ww, hh, depth);
      else B.cbox(key, fixed + out, y, r.z0 + u, depth, hh, ww);
    };
    const door = side === b.door;
    if (door) {
      const u = len / 2;
      at(u, plinth + 0.5, 0.62, 1.0, "woodDark", 0.08);
      at(u, plinth + 1.06, 0.82, 0.1, "wood", 0.12);
      at(u - 0.36, plinth + 0.52, 0.07, 1.04, "wood", 0.1);
      at(u + 0.36, plinth + 0.52, 0.07, 1.04, "wood", 0.1);
    }
    const count = Math.max(1, Math.floor(len / 1.1));
    for (let f = 0; f < floors; f++) {
      for (let i = 0; i < count; i++) {
        const u = (len / count) * (i + 0.5);
        if (door && f === 0 && Math.abs(u - len / 2) < 0.7) continue;
        if (!horizontal && R() < 0.5 && f === 0) continue;
        const y = plinth + f * FLOOR + 0.72;
        at(u, y, 0.46, 0.42, "paperWindow", 0.05);
        at(u, y + 0.24, 0.56, 0.05, "woodDark", 0.08);
        at(u, y - 0.24, 0.56, 0.05, "woodDark", 0.08);
        at(u - 0.24, y, 0.045, 0.48, "woodDark", 0.08);
        at(u + 0.24, y, 0.045, 0.48, "woodDark", 0.08);
        at(u, y, 0.025, 0.42, "wood", 0.085);
        at(u, y, 0.46, 0.025, "wood", 0.085);
        at(u, y - 0.29, 0.64, 0.07, "stoneDark", 0.16);
      }
    }
    if (floors > 1) at(len / 2, plinth + FLOOR, len + 0.04, 0.08, "woodDark", 0.08);
  }
  void h;
}

function hangingLantern(B: Builder, x: number, y: number, z: number): void {
  B.cbox("woodDark", x, y + 0.26, z, 0.04, 0.12, 0.04);
  B.sphere("lantern", x, y, z, 0.13, 8, 1.25);
  B.cbox("woodDark", x, y + 0.16, z, 0.12, 0.03, 0.12);
  B.cbox("woodDark", x, y - 0.16, z, 0.1, 0.03, 0.1);
}

function doorFront(b: Building): [number, number] {
  return [b.door_tile[0] + 0.5, b.door_tile[1] + 0.5];
}

function house(
  B: Builder,
  b: Building,
  floors: number,
  seed: number,
  opts: { horse?: boolean; chimney?: boolean; lantern?: boolean } = {},
): void {
  const r = inner(b, 0.12);
  const plinth = 0.14;
  const wallHeight = FLOOR * floors + (b.kind === "home" ? (seed % 3) * 0.13 : 0);
  B.box("stoneDark", r.x0 - 0.04, 0, r.z0 - 0.04, r.x1 - r.x0 + 0.08, plinth, r.z1 - r.z0 + 0.08);
  B.box("plaster", r.x0, plinth, r.z0, r.x1 - r.x0, wallHeight, r.z1 - r.z0);
  doorAndWindows(B, b, r, floors, seed, plinth);
  const base = plinth + wallHeight;
  const depth = Math.min(r.x1 - r.x0, r.z1 - r.z0);
  const rise = Math.min(1.1, 0.42 * depth + 0.15);
  roof(B, r, base, { rise });
  if (opts.horse) horseHead(B, r, base, rise);
  if (opts.chimney) {
    const cx = r.x0 + (r.x1 - r.x0) * 0.75;
    const cz = r.z0 + (r.z1 - r.z0) * 0.3;
    B.cbox("stone", cx, base + rise * 0.7, cz, 0.3, rise * 1.2 + 0.4, 0.3);
    B.cbox("roofEdge", cx, base + rise * 1.3 + 0.24, cz, 0.38, 0.06, 0.38);
  }
  if (opts.lantern !== false) {
    const [fx, fz] = doorFront(b);
    const dx = b.door === "e" ? -0.45 : b.door === "w" ? 0.45 : 0.5;
    const dz = b.door === "s" ? -0.45 : b.door === "n" ? 0.45 : 0.5;
    // Lantern beside the door, under the eaves.
    const along = b.door === "n" || b.door === "s";
    const lx = along ? fx + 0.55 : fx + (b.door === "e" ? -0.25 : 0.25);
    const lz = along ? fz + (b.door === "s" ? -0.25 : 0.25) : fz + 0.55;
    void dx;
    void dz;
    hangingLantern(B, lx, plinth + 0.95, lz);
  }
}

/** Small functional details kept against the facade, outside the centre of the path. */
function frontage(B: Builder, b: Building, seed: number): void {
  const horizontal = b.door === "n" || b.door === "s";
  const nx = b.door === "e" ? 1 : b.door === "w" ? -1 : 0;
  const nz = b.door === "s" ? 1 : b.door === "n" ? -1 : 0;
  const x = b.x + b.w / 2 + nx * (b.w / 2 - 0.12);
  const z = b.z + b.d / 2 + nz * (b.d / 2 - 0.12);
  const box = (key: string, u: number, y: number, out: number, w: number, h: number, d: number) =>
    B.cbox(
      key,
      x + (horizontal ? u : nx * out),
      y,
      z + (horizontal ? nz * out : u),
      horizontal ? w : d,
      h,
      horizontal ? d : w,
    );
  box("stoneDark", 0, 0.06, 0.16, 0.95, 0.12, 0.32);
  box("wood", 0, 1.15, 0.05, 0.9, 0.1, 0.16);
  box("woodDark", 0.16, 0.6, 0.06, 0.08, 0.055, 0.04);
  const shop = ["tea_house", "bakery", "loom", "kitchen"].includes(b.kind);
  if (shop) {
    const cloth = b.kind === "tea_house" ? "clothGreen" : b.kind === "loom" ? "clothIndigo" : "clothOchre";
    box(cloth, 0, 1.32, 0.32, 1.45, 0.08, 0.65);
    box(cloth, 0, 1.22, 0.61, 1.45, 0.18, 0.05);
    for (const u of [-0.65, 0.65]) box("woodDark", u, 0.65, 0.55, 0.045, 1.3, 0.045);
    box("woodDark", 0.8, 1.85, 0.12, 0.32, 0.65, 0.1);
    for (const y of [1.7, 1.86, 2.02]) box("gold", 0.8, y, 0.18, 0.16, 0.04, 0.015);
  }
  if (b.kind === "home") {
    const u = (seed % 2 ? 1 : -1) * Math.min(0.95, (horizontal ? b.w : b.d) / 2 - 0.35);
    const px = x + (horizontal ? u : nx * 0.18);
    const pz = z + (horizontal ? nz * 0.18 : u);
    B.cyl("wood", px, 0, pz, 0.15, 0.22, 7, 0.19);
    B.sphere("greens", px, 0.36, pz, 0.21, 6, 0.8);
    if (seed % 3 === 0) {
      box("wood", -u, 0.22, 0.18, 0.65, 0.08, 0.28);
      for (const offset of [-0.24, 0.24]) box("woodDark", -u + offset, 0.1, 0.18, 0.06, 0.2, 0.22);
    }
  }
}

function posts(B: Builder, r: Box, height: number, key = "wood", spacing = 1.6): void {
  const nx = Math.max(1, Math.round((r.x1 - r.x0) / spacing));
  const nz = Math.max(1, Math.round((r.z1 - r.z0) / spacing));
  for (let i = 0; i <= nx; i++)
    for (const z of [r.z0, r.z1]) B.cyl(key, r.x0 + ((r.x1 - r.x0) * i) / nx, 0, z, 0.08, height, 6);
  for (let i = 1; i < nz; i++)
    for (const x of [r.x0, r.x1]) B.cyl(key, x, 0, r.z0 + ((r.z1 - r.z0) * i) / nz, 0.08, height, 6);
}

function scaffold(B: Builder, b: Building, progress: number): void {
  const r = inner(b, 0.15);
  const h = 2.2;
  B.box("soil", r.x0, 0, r.z0, r.x1 - r.x0, 0.06, r.z1 - r.z0);
  // Walls rise with funding progress.
  const built = Math.max(0.15, progress) * FLOOR * 1.4;
  B.box("plasterShade", r.x0 + 0.1, 0.06, r.z0 + 0.1, r.x1 - r.x0 - 0.2, built, 0.18);
  B.box("plasterShade", r.x0 + 0.1, 0.06, r.z1 - 0.28, r.x1 - r.x0 - 0.2, built * 0.7, 0.18);
  for (let x = r.x0; x <= r.x1 + 0.01; x += (r.x1 - r.x0) / 4)
    for (const z of [r.z0, r.z1]) B.cyl("bamboo", x, 0, z, 0.04, h, 5);
  for (let y = 0.7; y < h; y += 0.7) {
    B.cbox("bamboo", (r.x0 + r.x1) / 2, y, r.z0, r.x1 - r.x0, 0.05, 0.05);
    B.cbox("bamboo", (r.x0 + r.x1) / 2, y, r.z1, r.x1 - r.x0, 0.05, 0.05);
  }
  B.cyl("wood", r.x1 - 0.5, 0, r.z1 + 0.4, 0.18, 0.5, 8);
  B.cbox("wood", r.x0 + 0.6, 0.12, r.z1 + 0.45, 1.2, 0.24, 0.5);
}

const STALL_CLOTH = ["clothRed", "clothOchre", "clothBlue", "clothGreen", "clothWhite"];

export function stall(B: Builder, cx: number, cz: number, cloth: string, facing = 0): void {
  const w = 1.1;
  const d = 0.8;
  for (const [dx, dz] of [
    [-w / 2, -d / 2],
    [w / 2, -d / 2],
    [-w / 2, d / 2],
    [w / 2, d / 2],
  ])
    B.cyl("wood", cx + dx, 0, cz + dz, 0.035, 1.25, 5);
  B.add(cloth, roofGeometry(w, d, 0.28, 0.12, 0.05), cx, 1.22, cz, 0, facing);
  B.cbox("crate", cx, 0.38, cz + 0.1, w - 0.1, 0.12, 0.5);
  B.cbox("woodDark", cx, 0.18, cz + 0.1, w - 0.2, 0.36, 0.4);
  const R = rng(Math.round(cx * 31 + cz * 17));
  for (let i = 0; i < 5; i++) {
    const key = ["goods", "greens", "clothRed", "gold", "straw"][Math.floor(R() * 5)];
    B.sphere(key, cx - 0.4 + i * 0.2, 0.5, cz + 0.05 + R() * 0.15, 0.07 + R() * 0.03, 6);
  }
}

export function buildBuilding(b: Building, state: BuildingState): Group {
  const group = new Group();
  const mats = materials();
  const B = new Builder(mats);
  const seed = Math.round(hash2(b.x, b.z, 7) * 1e6);
  const r = inner(b, 0.12);
  switch (b.kind) {
    case "home": {
      const level = state.level ?? 1;
      house(B, b, level >= 3 ? 2 : 1, seed, { horse: level >= 2 });
      if (level >= 2) {
        // A little courtyard wall and a potted plant.
        const [fx, fz] = doorFront(b);
        B.cyl("stoneDark", fx + 0.7, 0, fz, 0.16, 0.25, 8, 0.2);
        B.sphere("greens", fx + 0.7, 0.38, fz, 0.2, 7);
      }
      break;
    }
    case "bakery":
      house(B, b, 1, seed, { chimney: true });
      B.cbox("straw", r.x0 + 0.5, 0.2, r.z1 + 0.35, 0.6, 0.4, 0.4);
      break;
    case "kitchen":
      house(B, b, 1, seed, { chimney: true, horse: true });
      B.cyl("metal", r.x0 - 0.45, 0.2, (r.z0 + r.z1) / 2, 0.32, 0.4, 10, 0.36);
      B.cyl("stoneDark", r.x0 - 0.45, 0, (r.z0 + r.z1) / 2, 0.38, 0.22, 10);
      B.sphere("ember", r.x0 - 0.45, 0.16, (r.z0 + r.z1) / 2, 0.12, 6);
      break;
    case "hall": {
      const p = inner(b, 0.05);
      B.box("stone", p.x0, 0, p.z0, p.x1 - p.x0, 0.32, p.z1 - p.z0);
      for (let i = 0; i < 3; i++) B.box("stone", p.x0 + 2.2, 0, p.z1 + i * 0.18, 2.4, 0.32 - i * 0.1, 0.18);
      const core = { x0: p.x0 + 0.5, z0: p.z0 + 0.4, x1: p.x1 - 0.5, z1: p.z1 - 1.1 };
      B.box("plaster", core.x0, 0.32, core.z0, core.x1 - core.x0, 1.8, core.z1 - core.z0);
      for (let i = 0; i < 6; i++)
        B.cyl("lacquer", p.x0 + 0.35 + (i * (p.x1 - p.x0 - 0.7)) / 5, 0.32, p.z1 - 0.35, 0.11, 1.95, 8);
      B.cbox("woodDark", (p.x0 + p.x1) / 2, 1.2, core.z1 + 0.03, 1.4, 1.6, 0.06);
      B.cbox("lacquer", (p.x0 + p.x1) / 2, 2.05, p.z1 - 0.3, 1.6, 0.42, 0.06);
      B.cbox("gold", (p.x0 + p.x1) / 2, 2.05, p.z1 - 0.26, 1.3, 0.28, 0.04);
      roof(B, { x0: p.x0, z0: p.z0, x1: p.x1, z1: p.z1 }, 2.27, { rise: 0.55, overhang: 0.45, upturn: 0.32 });
      roof(B, { x0: core.x0 + 0.6, z0: core.z0 + 0.2, x1: core.x1 - 0.6, z1: core.z1 - 0.1 }, 2.8, {
        rise: 1.0,
        overhang: 0.35,
        upturn: 0.35,
      });
      hangingLantern(B, p.x0 + 1.4, 1.85, p.z1 - 0.2);
      hangingLantern(B, p.x1 - 1.4, 1.85, p.z1 - 0.2);
      break;
    }
    case "pavilion": {
      const cx = b.x + b.w / 2;
      const cz = b.z + b.d / 2;
      B.cyl("stone", cx, 0, cz, 1.05, 0.25, 8);
      for (const [dx, dz] of [
        [-0.6, -0.6],
        [0.6, -0.6],
        [-0.6, 0.6],
        [0.6, 0.6],
      ])
        B.cyl("lacquer", cx + dx, 0.25, cz + dz, 0.07, 1.4, 8);
      B.add("roof", new ConeGeometry(1.25, 0.9, 4, 1), cx, 2.05, cz, 0, Math.PI / 4);
      B.cyl("gold", cx, 2.45, cz, 0.06, 0.35, 6);
      B.cbox("woodDark", cx, 0.55, cz, 0.9, 0.06, 0.9);
      break;
    }
    case "market": {
      for (let i = 0; i < 3; i++) stall(B, b.x + 0.7 + i * 1.3, b.z + 1.5, STALL_CLOTH[i], 0);
      break;
    }
    case "workshop":
    case "carpentry": {
      const shed = inner(b, 0.15);
      posts(B, shed, 1.6);
      B.box("plaster", shed.x0, 0, shed.z0, shed.x1 - shed.x0, 1.1, 0.16);
      roof(B, shed, 1.6, { rise: 0.75 });
      for (let i = 0; i < 6; i++) {
        const y = 0.13 + Math.floor(i / 3) * 0.22;
        B.add(
          "wood",
          new CylinderGeometry(0.11, 0.11, 1.1, 8),
          shed.x0 + 0.8,
          y,
          shed.z0 + 0.6 + (i % 3) * 0.24,
          Math.PI / 2,
          0,
          Math.PI / 2,
        );
      }
      B.cbox("woodDark", (shed.x0 + shed.x1) / 2 + 0.4, 0.45, (shed.z0 + shed.z1) / 2, 1.4, 0.1, 0.6);
      if (b.kind === "carpentry") {
        for (let i = 0; i < 2; i++) {
          const x = shed.x1 - 0.8 - i * 0.7;
          B.cbox("wood", x, 0.35, shed.z1 - 0.6, 0.45, 0.06, 0.45);
          for (const [dx, dz] of [
            [-0.18, -0.18],
            [0.18, -0.18],
            [-0.18, 0.18],
            [0.18, 0.18],
          ])
            B.cbox("wood", x + dx, 0.17, shed.z1 - 0.6 + dz, 0.05, 0.34, 0.05);
        }
      } else {
        B.cbox("metal", shed.x1 - 0.7, 0.4, shed.z1 - 0.6, 0.5, 0.3, 0.35);
        B.sphere("ember", shed.x1 - 0.7, 0.6, shed.z1 - 0.6, 0.1, 6);
      }
      break;
    }
    case "loom": {
      house(B, b, 1, seed);
      for (let i = 0; i < 3; i++) {
        const x = r.x0 + 0.6 + i * 1.4;
        const z = r.z0 - 0.75;
        B.cyl("bamboo", x - 0.5, 0, z, 0.03, 1.6, 5);
        B.cyl("bamboo", x + 0.5, 0, z, 0.03, 1.6, 5);
        B.cbox("bamboo", x, 1.58, z, 1.05, 0.04, 0.04);
        B.add(i % 2 ? "clothIndigo" : "clothBlue", new PlaneGeometry(0.9, 1.1), x, 1.02, z);
      }
      break;
    }
    case "tea_house": {
      house(B, b, 2, seed, { horse: false });
      // Balcony railing on the upper floor, facing the door side.
      const z = b.door === "n" ? r.z0 - 0.35 : r.z1 + 0.35;
      B.cbox("woodDark", (r.x0 + r.x1) / 2, 0.14 + FLOOR + 0.05, z, r.x1 - r.x0 + 0.2, 0.08, 0.7);
      B.cbox(
        "wood",
        (r.x0 + r.x1) / 2,
        0.14 + FLOOR + 0.35,
        z - (b.door === "n" ? 0.33 : -0.33),
        r.x1 - r.x0 + 0.2,
        0.06,
        0.05,
      );
      for (let x = r.x0; x <= r.x1; x += 0.35)
        B.cbox("wood", x, 0.14 + FLOOR + 0.2, z + (b.door === "n" ? -0.33 : 0.33), 0.035, 0.3, 0.035);
      for (let i = 0; i < 4; i++) hangingLantern(B, r.x0 + 0.6 + i * 1.2, 0.14 + FLOOR * 2 - 0.1, z);
      B.cyl("wood", r.x1 + 0.4, 0, z, 0.04, 2.8, 6);
      B.add("clothWhite", new PlaneGeometry(0.4, 0.9), r.x1 + 0.62, 2.3, z);
      break;
    }
    case "depot":
    case "warehouse": {
      if (b.kind === "warehouse" && !state.done) {
        scaffold(B, b, state.progress ?? 0);
        break;
      }
      const p = inner(b, 0.12);
      B.box("woodDark", p.x0, 0, p.z0, p.x1 - p.x0, 0.9, p.z1 - p.z0);
      B.box(b.kind === "warehouse" ? "plaster" : "wood", p.x0, 0.9, p.z0, p.x1 - p.x0, 1.1, p.z1 - p.z0);
      B.cbox("woodDark", (p.x0 + p.x1) / 2, 0.8, p.z0 - 0.03, 1.4, 1.6, 0.06);
      roof(B, p, 2.0, { rise: 0.9, upturn: 0.12 });
      for (let i = 0; i < 5; i++)
        B.box("crate", p.x0 + 0.2 + (i % 3) * 0.55, Math.floor(i / 3) * 0.45, p.z0 - 1.0, 0.45, 0.45, 0.45);
      B.cbox("lacquer", (p.x0 + p.x1) / 2, 1.8, p.z0 - 0.05, 1.2, 0.32, 0.05);
      break;
    }
    case "stage": {
      if (!state.done) {
        scaffold(B, b, state.progress ?? 0);
        break;
      }
      const p = inner(b, 0.1);
      B.box("stone", p.x0, 0, p.z0, p.x1 - p.x0, 0.75, p.z1 - p.z0);
      for (let i = 0; i < 4; i++)
        B.box("stone", (p.x0 + p.x1) / 2 - 0.6, 0, p.z0 - 0.2 - i * 0.2, 1.2, 0.75 - i * 0.18, 0.2);
      for (const [x, z] of [
        [p.x0 + 0.2, p.z0 + 0.2],
        [p.x1 - 0.2, p.z0 + 0.2],
        [p.x0 + 0.2, p.z1 - 0.2],
        [p.x1 - 0.2, p.z1 - 0.2],
      ])
        B.cyl("lacquer", x, 0.75, z, 0.1, 1.7, 8);
      B.box("clothRed", p.x0 + 0.25, 0.75, p.z1 - 0.3, p.x1 - p.x0 - 0.5, 1.6, 0.05);
      roof(B, p, 2.45, { rise: 0.9, overhang: 0.4, upturn: 0.4 });
      hangingLantern(B, p.x0 + 0.2, 2.2, p.z0 + 0.2);
      hangingLantern(B, p.x1 - 0.2, 2.2, p.z0 + 0.2);
      break;
    }
    case "mine": {
      const cx = b.x + b.w / 2;
      const cz = b.z + b.d / 2;
      for (let i = 0; i < 7; i++) {
        const R = rng(seed + i);
        B.sphere(
          i % 2 ? "rock" : "rockDark",
          cx - 1.2 + R() * 2.4,
          0.4 + R() * 0.6,
          cz - 0.9 + R() * 0.8,
          0.7 + R() * 0.5,
          7,
          0.8,
        );
      }
      B.cbox("rockDark", cx, 0.55, cz + 0.55, 0.9, 1.1, 0.3);
      B.cbox("ink", cx, 0.5, cz + 0.7, 0.62, 0.9, 0.05);
      for (const s of [-0.48, 0.48]) B.cbox("wood", cx + s, 0.6, cz + 0.75, 0.12, 1.2, 0.12);
      B.cbox("wood", cx, 1.22, cz + 0.75, 1.15, 0.14, 0.16);
      B.cbox("metal", cx + 0.9, 0.25, cz + 1.4, 0.5, 0.3, 0.35);
      B.sphere("rock", cx + 0.9, 0.45, cz + 1.4, 0.15, 6);
      break;
    }
    default:
      house(B, b, 1, seed);
  }
  if (["home", "bakery", "kitchen", "tea_house", "loom"].includes(b.kind)) frontage(B, b, seed);
  B.build(group, { userData: { pick: { type: "building", id: b.id, place: b.place ?? null } } });
  group.userData.pick = { type: "building", id: b.id, place: b.place ?? null };
  return group;
}

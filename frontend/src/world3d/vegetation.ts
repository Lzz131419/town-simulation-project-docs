/** Instanced trees, shrubs and grass tufts with seasonal colour and wind sway. */
import {
  BufferGeometry,
  Color,
  ConeGeometry,
  CylinderGeometry,
  Group,
  IcosahedronGeometry,
  InstancedMesh,
  Material,
  Matrix4,
  MeshStandardMaterial,
  Object3D,
  SphereGeometry,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { MapGrid, Tree } from "./map";
import { hash2, rng } from "./noise";
import { GRASS, Season, TREE_TINT } from "./palette";
import { Terrain } from "./terrain";

const sway = { value: 0 };

function flat(g: BufferGeometry): BufferGeometry {
  return g.index ? g.toNonIndexed() : g;
}

/** Inject a gentle wind sway into an instanced material's vertex shader. */
function windy<T extends Material>(mat: T, strength = 0.06): T {
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.windTime = sway;
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nuniform float windTime;")
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        #ifdef USE_INSTANCING
          vec2 seedXZ = instanceMatrix[3].xz;
          float bend = max(position.y, 0.0);
          transformed.x += sin(windTime * 1.3 + seedXZ.x * 0.7 + seedXZ.y * 0.3) * ${strength.toFixed(3)} * bend;
          transformed.z += cos(windTime * 1.1 + seedXZ.y * 0.6) * ${(strength * 0.6).toFixed(3)} * bend;
        #endif`,
      );
  };
  return mat;
}

function blobCanopy(parts: [number, number, number, number][], detail = 0): BufferGeometry {
  const geos = parts.map(([x, y, z, r]) => {
    const g = flat(new IcosahedronGeometry(r, detail));
    g.deleteAttribute("uv");
    g.translate(x, y, z);
    return g;
  });
  const merged = mergeGeometries(geos)!;
  merged.computeVertexNormals();
  return merged;
}

function willowCanopy(): BufferGeometry {
  // Open crown and individual hanging sprays: leave air and sightlines below the tree.
  const geos: BufferGeometry[] = [];
  const crown = flat(new IcosahedronGeometry(0.72, 1));
  crown.scale(1.2, 0.55, 1);
  crown.translate(0, 2.35, 0);
  geos.push(crown);
  for (let i = 0; i < 11; i++) {
    const a = i * 2.39996;
    const radius = 0.64 + hash2(i, 1, 3) * 0.3;
    const length = 0.65 + hash2(i, 4, 7) * 0.6;
    const leaf = flat(new IcosahedronGeometry(1, 1));
    leaf.scale(0.22 + (i % 3) * 0.035, length, 0.25);
    leaf.rotateZ(Math.cos(a) * 0.18);
    leaf.translate(Math.cos(a) * radius, 2.05 - length * 0.35, Math.sin(a) * radius);
    geos.push(leaf);
  }
  for (const g of geos) g.deleteAttribute("uv");
  const merged = mergeGeometries(geos)!;
  geos.forEach((g) => g.dispose());
  merged.computeVertexNormals();
  return merged;
}

function pineCanopy(): BufferGeometry {
  const geos = [
    [0.95, 1.1, 1.3],
    [0.75, 1.0, 1.95],
    [0.5, 0.9, 2.55],
  ].map(([r, h, y]) => {
    const g = flat(new ConeGeometry(r, h, 7));
    g.deleteAttribute("uv");
    g.translate(0, y, 0);
    return g;
  });
  const merged = mergeGeometries(geos)!;
  merged.computeVertexNormals();
  return merged;
}

const CANOPY: Record<string, () => BufferGeometry> = {
  willow: willowCanopy,
  pine: pineCanopy,
  maple: () =>
    blobCanopy([
      [0, 1.9, 0, 0.85],
      [0.45, 1.6, 0.2, 0.6],
      [-0.4, 1.7, -0.25, 0.6],
      [0.1, 2.35, -0.1, 0.55],
    ]),
  ginkgo: () =>
    blobCanopy([
      [0, 1.7, 0, 0.7],
      [0, 2.3, 0, 0.55],
      [0.3, 1.5, 0.25, 0.45],
    ]),
  peach: () =>
    blobCanopy([
      [0, 1.45, 0, 0.7],
      [0.4, 1.3, 0.1, 0.48],
      [-0.35, 1.35, -0.2, 0.5],
    ]),
  camphor: () =>
    blobCanopy([
      [0, 1.9, 0, 1.0],
      [0.6, 1.7, 0.3, 0.65],
      [-0.55, 1.75, -0.3, 0.7],
      [0, 2.4, 0.1, 0.6],
    ]),
  fruit: () =>
    blobCanopy([
      [0, 1.25, 0, 0.62],
      [0.32, 1.1, 0.15, 0.42],
      [-0.3, 1.15, -0.15, 0.42],
    ]),
};

interface Kind {
  canopy: InstancedMesh;
  trunk: InstancedMesh;
  trees: Tree[];
  vary: number[];
}

export class Vegetation {
  readonly group = new Group();
  private kinds = new Map<string, Kind>();
  private tufts: InstancedMesh;
  private flowers: InstancedMesh;
  private fruit: InstancedMesh;

  constructor(grid: MapGrid, terrain: Terrain) {
    const byKind = new Map<string, Tree[]>();
    for (const t of grid.map.props.trees) {
      const list = byKind.get(t.kind) ?? [];
      list.push(t);
      byKind.set(t.kind, list);
    }
    const trunkGeo = flat(new CylinderGeometry(0.09, 0.15, 1.6, 6));
    trunkGeo.translate(0, 0.8, 0);
    const trunkMat = new MeshStandardMaterial({ color: "#5a4030", roughness: 1 });
    const dummy = new Object3D();
    for (const [kind, trees] of byKind) {
      const canopyMat = windy(
        new MeshStandardMaterial({
          roughness: 0.95,
          flatShading: true,
        }),
        kind === "willow" ? 0.09 : 0.04,
      );
      const canopy = new InstancedMesh(CANOPY[kind]?.() ?? CANOPY.camphor(), canopyMat, trees.length);
      const trunk = new InstancedMesh(trunkGeo, trunkMat, trees.length);
      const vary: number[] = [];
      trees.forEach((t, i) => {
        const jx = (hash2(t.x, t.z, 1) - 0.5) * 0.5;
        const jz = (hash2(t.x, t.z, 2) - 0.5) * 0.5;
        const x = t.x + 0.5 + jx;
        const z = t.z + 0.5 + jz;
        dummy.position.set(x, terrain.heightAt(x, z) - 0.02, z);
        dummy.rotation.set(0, hash2(t.x, t.z, 3) * Math.PI * 2, 0);
        dummy.scale.set(t.s * (0.85 + hash2(t.x, t.z, 11) * 0.25), t.s * (0.88 + hash2(t.x, t.z, 12) * 0.25), t.s);
        dummy.updateMatrix();
        canopy.setMatrixAt(i, dummy.matrix);
        trunk.setMatrixAt(i, dummy.matrix);
        vary.push(0.85 + hash2(t.x, t.z, 4) * 0.3);
      });
      for (const m of [canopy, trunk]) {
        m.castShadow = true;
        m.receiveShadow = true;
      }
      this.kinds.set(kind, { canopy, trunk, trees, vary });
      this.group.add(canopy, trunk);
    }
    // Grass tufts and wild flowers on open grass.
    const R = rng(77);
    const tuftSpots: Matrix4[] = [];
    const flowerSpots: Matrix4[] = [];
    for (let z = 0; z < grid.h; z++)
      for (let x = 0; x < grid.w; x++) {
        const c = grid.t(x, z);
        if (c !== "g" && c !== "o" && c !== "h") continue;
        if (grid.isBlocked(x, z)) continue;
        const n = c === "h" ? 1 : 2;
        for (let i = 0; i < n; i++) {
          if (R() > 0.55) continue;
          const px = x + R();
          const pz = z + R();
          dummy.position.set(px, terrain.heightAt(px, pz), pz);
          dummy.rotation.set(0, R() * 6.28, 0);
          dummy.scale.setScalar(0.6 + R() * 0.7);
          dummy.updateMatrix();
          (R() < 0.18 ? flowerSpots : tuftSpots).push(dummy.matrix.clone());
        }
      }
    const tuftGeo = flat(new ConeGeometry(0.09, 0.32, 4));
    tuftGeo.translate(0, 0.16, 0);
    this.tufts = new InstancedMesh(
      tuftGeo,
      windy(new MeshStandardMaterial({ roughness: 1, flatShading: true }), 0.15),
      tuftSpots.length,
    );
    tuftSpots.forEach((m, i) => this.tufts.setMatrixAt(i, m));
    const flowerGeo = flat(new IcosahedronGeometry(0.07, 0));
    flowerGeo.translate(0, 0.18, 0);
    this.flowers = new InstancedMesh(
      flowerGeo,
      new MeshStandardMaterial({ roughness: 0.8, flatShading: true }),
      flowerSpots.length,
    );
    flowerSpots.forEach((m, i) => {
      this.flowers.setMatrixAt(i, m);
      this.flowers.setColorAt(i, new Color(["#f2c94c", "#f4a6b8", "#ffffff", "#c39bd3", "#f08a5d"][i % 5]));
    });
    // Fruit on orchard trees.
    const orchard = byKind.get("fruit") ?? [];
    this.fruit = new InstancedMesh(
      new SphereGeometry(0.08, 6, 4),
      new MeshStandardMaterial({ color: "#e0603a", roughness: 0.6 }),
      orchard.length * 6,
    );
    let k = 0;
    for (const t of orchard)
      for (let i = 0; i < 6; i++) {
        const a = (i / 6) * Math.PI * 2 + hash2(t.x, t.z, i);
        const x = t.x + 0.5 + Math.cos(a) * 0.55 * t.s;
        const z = t.z + 0.5 + Math.sin(a) * 0.55 * t.s;
        dummy.position.set(x, terrain.heightAt(x, z) + (1.0 + hash2(t.x, i, 9) * 0.4) * t.s, z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.setScalar(1);
        dummy.updateMatrix();
        this.fruit.setMatrixAt(k++, dummy.matrix);
      }
    this.tufts.receiveShadow = true;
    this.group.add(this.tufts, this.flowers, this.fruit);
    this.setSeason("spring");
  }

  setSeason(season: Season): void {
    for (const [kind, k] of this.kinds) {
      const base = new Color(TREE_TINT[kind]?.[season] ?? "#6f9a4f");
      k.trees.forEach((_, i) => k.canopy.setColorAt(i, base.clone().multiplyScalar(k.vary[i])));
      if (k.canopy.instanceColor) k.canopy.instanceColor.needsUpdate = true;
      // Bare branches in winter: shrink deciduous canopies.
      k.canopy.visible = !(season === "winter" && ["maple", "ginkgo", "peach", "fruit"].includes(kind));
    }
    const grass = GRASS[season].map((c) => new Color(c));
    for (let i = 0; i < this.tufts.count; i++) this.tufts.setColorAt(i, grass[i % 4].clone().multiplyScalar(0.8));
    if (this.tufts.instanceColor) this.tufts.instanceColor.needsUpdate = true;
    this.flowers.visible = season === "spring" || season === "summer";
    this.fruit.visible = season === "summer" || season === "autumn";
    (this.fruit.material as MeshStandardMaterial).color.set(season === "autumn" ? "#e0603a" : "#9fbf4a");
  }

  update(time: number): void {
    sway.value = time;
  }
}

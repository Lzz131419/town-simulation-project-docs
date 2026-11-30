/**
 * Ground: a painted terrain texture over a gently sculpted height field, stone
 * embankments along every canal, and an island skirt that drops into the mist
 * with waterfalls where the river leaves the map.
 */
import {
  BoxGeometry,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  DoubleSide,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
  ShaderMaterial,
  Texture,
  Vector3,
} from "three";
import { MapGrid } from "./map";
import { materials } from "./materials";
import { fbm, hash2 } from "./noise";
import { GRASS, Season } from "./palette";

export const WATER_LEVEL = -0.28;
export const BED = -0.95;
const PX = 16; // texture pixels per tile
const SUB = 4; // mesh subdivisions per tile

export class Terrain {
  readonly group = new Group();
  readonly heights: Float32Array; // per tile
  private textures = new Map<Season, Texture>();
  readonly material: MeshStandardMaterial;
  readonly ground: Mesh;
  readonly waterfalls: ShaderMaterial[] = [];

  constructor(readonly grid: MapGrid) {
    this.heights = this.tileHeights();
    this.material = new MeshStandardMaterial({ roughness: 1, metalness: 0 });
    this.ground = this.buildGround();
    this.group.add(this.ground);
    this.group.add(this.buildEmbankments());
    this.group.add(this.buildSkirt());
    this.setSeason("spring");
  }

  // --- heights ------------------------------------------------------------------
  private tileHeights(): Float32Array {
    const { w, h } = this.grid;
    const out = new Float32Array(w * h);
    // Distance from the edge of the hill region, for a rounded hillside.
    const dist = new Float32Array(w * h).fill(0);
    const queue: number[] = [];
    for (let z = 0; z < h; z++)
      for (let x = 0; x < w; x++) {
        if (this.grid.t(x, z) !== "h") continue;
        const edge = [
          [1, 0],
          [-1, 0],
          [0, 1],
          [0, -1],
        ].some(([dx, dz]) => this.grid.t(x + dx, z + dz) !== "h");
        if (edge) {
          dist[z * w + x] = 1;
          queue.push(z * w + x);
        }
      }
    while (queue.length) {
      const i = queue.shift()!;
      const x = i % w;
      const z = Math.floor(i / w);
      for (const [dx, dz] of [
        [1, 0],
        [-1, 0],
        [0, 1],
        [0, -1],
      ]) {
        const nx = x + dx;
        const nz = z + dz;
        if (this.grid.t(nx, nz) === "h" && dist[nz * w + nx] === 0) {
          dist[nz * w + nx] = dist[i] + 1;
          queue.push(nz * w + nx);
        }
      }
    }
    for (let z = 0; z < h; z++)
      for (let x = 0; x < w; x++) {
        const c = this.grid.t(x, z);
        let y = 0;
        if (this.grid.isWater(x, z)) y = BED;
        else if (c === "h") y = Math.min(3.2, dist[z * w + x] * 0.75) * (0.85 + 0.3 * fbm(x * 0.3, z * 0.3, 2, 5));
        else if (c === "F") y = 0.05 + 0.25 * fbm(x * 0.2, z * 0.2, 2, 7);
        out[z * w + x] = y;
      }
    return out;
  }

  tileHeight(x: number, z: number): number {
    const tx = Math.floor(x);
    const tz = Math.floor(z);
    if (tx < 0 || tz < 0 || tx >= this.grid.w || tz >= this.grid.h) return 0;
    return this.heights[tz * this.grid.w + tx];
  }

  /** Smoothed ground height at a world position (for placing props and people). */
  heightAt(x: number, z: number): number {
    const fx = x - 0.5;
    const fz = z - 0.5;
    const x0 = Math.floor(fx);
    const z0 = Math.floor(fz);
    const tx = fx - x0;
    const tz = fz - z0;
    const h = (a: number, b: number) => {
      const v = this.tileHeight(a + 0.5, b + 0.5);
      return v < 0 ? 0 : v;
    };
    const a = h(x0, z0) * (1 - tx) + h(x0 + 1, z0) * tx;
    const b = h(x0, z0 + 1) * (1 - tx) + h(x0 + 1, z0 + 1) * tx;
    return a * (1 - tz) + b * tz;
  }

  /** Walking surface follows the bridge deck, not the riverbed underneath it. */
  walkHeightAt(x: number, z: number): number {
    for (const b of this.grid.bridgeSpans) {
      const along = b.axis === "x" ? x : z;
      const across = b.axis === "x" ? z : x;
      if (along >= b.a && along <= b.b && across >= b.cross && across <= b.cross + b.width)
        return 0.06 + b.rise * Math.sin((Math.PI * (along - b.a)) / (b.b - b.a));
    }
    return this.heightAt(x, z);
  }

  private vertexHeight(vx: number, vz: number): number {
    // A vertex touches up to four tiles; land wins over water so banks stay crisp.
    const tiles: number[] = [];
    for (const [dx, dz] of [
      [-0.01, -0.01],
      [0.01, -0.01],
      [-0.01, 0.01],
      [0.01, 0.01],
    ]) {
      const x = Math.floor(vx + dx);
      const z = Math.floor(vz + dz);
      if (x < 0 || z < 0 || x >= this.grid.w || z >= this.grid.h) continue;
      tiles.push(this.heights[z * this.grid.w + x]);
    }
    if (!tiles.length) return 0;
    const land = tiles.filter((t) => t > BED + 0.01);
    if (land.length && land.length < tiles.length) return Math.min(...land, 0);
    return tiles.reduce((s, t) => s + t, 0) / tiles.length;
  }

  private buildGround(): Mesh {
    const { w, h } = this.grid;
    const geo = new PlaneGeometry(w, h, w * SUB, h * SUB);
    geo.rotateX(-Math.PI / 2);
    geo.translate(w / 2, 0, h / 2);
    const pos = geo.getAttribute("position") as BufferAttribute;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      let y = this.vertexHeight(x, z);
      if (y > BED + 0.01) y += (hash2(Math.round(x * 4), Math.round(z * 4), 11) - 0.5) * 0.03;
      pos.setY(i, y);
    }
    geo.computeVertexNormals();
    const mesh = new Mesh(geo, this.material);
    mesh.receiveShadow = true;
    mesh.userData.pick = { type: "ground" };
    return mesh;
  }

  // --- texture ------------------------------------------------------------------
  setSeason(season: Season): void {
    let tex = this.textures.get(season);
    if (!tex) {
      tex = this.paint(season);
      this.textures.set(season, tex);
    }
    this.material.map = tex;
    this.material.needsUpdate = true;
  }

  private paint(season: Season): Texture {
    const { w, h } = this.grid;
    const c = document.createElement("canvas");
    c.width = w * PX;
    c.height = h * PX;
    const g = c.getContext("2d")!;
    const img = g.createImageData(c.width, c.height);
    const grass = GRASS[season].map((s) => new Color(s));
    const tmp = new Color();
    const snow = season === "winter";
    for (let py = 0; py < c.height; py++) {
      for (let px = 0; px < c.width; px++) {
        const u = px / PX;
        const v = py / PX;
        // Jitter the lookup near tile borders so terrain types blend organically.
        const jx = (hash2(px, py, 1) - 0.5) * 0.35;
        const jy = (hash2(px, py, 2) - 0.5) * 0.35;
        const tx = Math.floor(u + jx);
        const tz = Math.floor(v + jy);
        const code = this.grid.t(Math.max(0, Math.min(w - 1, tx)), Math.max(0, Math.min(h - 1, tz)));
        const exact = this.grid.t(Math.floor(u), Math.floor(v));
        const n = fbm(u * 0.45, v * 0.45, 3, 3);
        const fine = hash2(px, py, 5);
        switch (exact === "r" || exact === "p" ? exact : code) {
          case "r": {
            // Running-bond stone slabs.
            const row = Math.floor(v * 2);
            const off = row % 2 ? 0.5 : 0;
            const sx = (u * 2 + off) % 1;
            const sy = (v * 2) % 1;
            const joint = sx < 0.06 || sy < 0.08;
            const shade = 0.62 + hash2(Math.floor(u * 2 + off), row, 9) * 0.12 + fine * 0.04;
            tmp.setRGB(shade, shade * 0.98, shade * 0.93);
            if (joint) tmp.multiplyScalar(0.72);
            break;
          }
          case "p": {
            const sx = (u * 2) % 1;
            const sy = (v * 2) % 1;
            const joint = sx < 0.05 || sy < 0.05;
            const shade = 0.7 + hash2(Math.floor(u * 2), Math.floor(v * 2), 13) * 0.08 + fine * 0.03;
            tmp.setRGB(shade, shade * 0.97, shade * 0.92);
            if (joint) tmp.multiplyScalar(0.8);
            break;
          }
          case "f": {
            const furrow = Math.sin(u * Math.PI * 8) * 0.5 + 0.5;
            if (snow) tmp.setRGB(0.86, 0.87, 0.85);
            else tmp.setRGB(0.42 + furrow * 0.1, 0.3 + furrow * 0.07, 0.2 + furrow * 0.04);
            break;
          }
          case "w":
          case "b":
          case "d":
            tmp.setRGB(0.18 + n * 0.1, 0.24 + n * 0.08, 0.2 + n * 0.06);
            break;
          case "h":
            tmp.setRGB(0.5 + n * 0.15, 0.47 + n * 0.12, 0.38 + n * 0.1).lerp(grass[1], 0.35 + n * 0.2);
            if (snow) tmp.lerp(new Color(0.9, 0.92, 0.93), 0.75);
            break;
          case "F":
            tmp.copy(grass[3]).multiplyScalar(0.72 + n * 0.2);
            if (snow) tmp.lerp(new Color(0.88, 0.9, 0.9), 0.7);
            break;
          case "o":
            tmp.copy(grass[2]).multiplyScalar(0.9 + n * 0.15);
            break;
          default: {
            const k = Math.min(3, Math.floor(n * 4.2));
            tmp.copy(grass[k]).lerp(grass[(k + 1) % 4], fine * 0.35);
            tmp.multiplyScalar(0.92 + fbm(u * 2.5, v * 2.5, 2, 8) * 0.16);
          }
        }
        const i = (py * c.width + px) * 4;
        img.data[i] = Math.min(255, tmp.r * 255);
        img.data[i + 1] = Math.min(255, tmp.g * 255);
        img.data[i + 2] = Math.min(255, tmp.b * 255);
        img.data[i + 3] = 255;
      }
    }
    g.putImageData(img, 0, 0);
    const tex = new CanvasTexture(c);
    tex.colorSpace = SRGBColorSpace;
    tex.anisotropy = 8;
    return tex;
  }

  // --- embankments --------------------------------------------------------------------
  private buildEmbankments(): Group {
    const group = new Group();
    const mats = materials();
    const walls: Matrix4[] = [];
    const coping: Matrix4[] = [];
    const { w, h } = this.grid;
    const wallH = -BED + 0.06;
    for (let z = 0; z < h; z++)
      for (let x = 0; x < w; x++) {
        if (this.grid.isWater(x, z)) continue;
        for (const [dx, dz] of [
          [1, 0],
          [-1, 0],
          [0, 1],
          [0, -1],
        ]) {
          if (!this.grid.isWater(x + dx, z + dz)) continue;
          if (x + dx < 0 || z + dz < 0 || x + dx >= w || z + dz >= h) continue;
          const cx = x + 0.5 + dx * 0.56;
          const cz = z + 0.5 + dz * 0.56;
          const ry = dx !== 0 ? Math.PI / 2 : 0;
          const m = new Matrix4().makeRotationY(ry).setPosition(cx, BED + wallH / 2, cz);
          walls.push(m);
          const c = new Matrix4().makeRotationY(ry).setPosition(x + 0.5 + dx * 0.5, 0.03, z + 0.5 + dz * 0.5);
          coping.push(c);
        }
      }
    const wall = new InstancedMesh(new BoxGeometry(1.02, wallH, 0.14), mats.stone, walls.length);
    walls.forEach((m, i) => wall.setMatrixAt(i, m));
    wall.receiveShadow = true;
    const cap = new InstancedMesh(new BoxGeometry(1.04, 0.09, 0.3), mats.stoneDark, coping.length);
    coping.forEach((m, i) => cap.setMatrixAt(i, m));
    cap.receiveShadow = true;
    cap.castShadow = true;
    group.add(wall, cap);
    return group;
  }

  // --- island skirt and waterfalls --------------------------------------------------------
  private buildSkirt(): Group {
    const group = new Group();
    const { w, h } = this.grid;
    const depth = 7;
    const positions: number[] = [];
    const colors: number[] = [];
    const top = new Color("#6d5a43");
    const bottom = new Color("#2d2a2a");
    const edge = (x0: number, z0: number, x1: number, z1: number) => {
      const steps = Math.max(Math.abs(x1 - x0), Math.abs(z1 - z0)) * 2;
      for (let i = 0; i < steps; i++) {
        const a = i / steps;
        const b = (i + 1) / steps;
        const ax = x0 + (x1 - x0) * a;
        const az = z0 + (z1 - z0) * a;
        const bx = x0 + (x1 - x0) * b;
        const bz = z0 + (z1 - z0) * b;
        const ay = Math.max(
          this.heightAt(Math.min(w - 0.01, Math.max(0.01, ax)), Math.min(h - 0.01, Math.max(0.01, az))),
          0,
        );
        const by = Math.max(
          this.heightAt(Math.min(w - 0.01, Math.max(0.01, bx)), Math.min(h - 0.01, Math.max(0.01, bz))),
          0,
        );
        const jag = (s: number) => -depth + (hash2(Math.round(s * 10), 3, 21) - 0.5) * 2.5;
        const ad = jag(ax + az);
        const bd = jag(bx + bz);
        positions.push(ax, ay, az, bx, by, bz, bx, bd, bz, ax, ay, az, bx, bd, bz, ax, ad, az);
        for (const t of [0, 0, 1, 0, 1, 1]) {
          const c = top.clone().lerp(bottom, t);
          colors.push(c.r, c.g, c.b);
        }
      }
    };
    edge(0, 0, w, 0);
    edge(w, 0, w, h);
    edge(w, h, 0, h);
    edge(0, h, 0, 0);
    const geo = new BufferGeometry();
    geo.setAttribute("position", new BufferAttribute(new Float32Array(positions), 3));
    geo.setAttribute("color", new BufferAttribute(new Float32Array(colors), 3));
    geo.computeVertexNormals();
    const skirt = new Mesh(geo, new MeshStandardMaterial({ vertexColors: true, roughness: 1, side: DoubleSide }));
    group.add(skirt);
    // Waterfalls where water meets the island edge.
    const falls: [number, number, number, number][] = [];
    for (let x = 0; x < w; x++) {
      if (this.grid.t(x, 0) === "w") falls.push([x + 0.5, 0, 0, 1]);
      if (this.grid.t(x, h - 1) === "w") falls.push([x + 0.5, h, 0, 1]);
    }
    for (let z = 0; z < h; z++) if (this.grid.t(0, z) === "w") falls.push([0, z + 0.5, 1, 0]);
    for (const [x, z, alongZ] of falls) {
      const mat = waterfallMaterial();
      this.waterfalls.push(mat);
      const plane = new Mesh(new PlaneGeometry(1.02, depth), mat);
      plane.position.set(x, WATER_LEVEL - depth / 2, z);
      if (alongZ) plane.rotation.y = Math.PI / 2;
      group.add(plane);
    }
    return group;
  }

  update(time: number): void {
    for (const m of this.waterfalls) m.uniforms.time.value = time;
  }
}

function waterfallMaterial(): ShaderMaterial {
  return new ShaderMaterial({
    transparent: true,
    side: DoubleSide,
    depthWrite: false,
    uniforms: { time: { value: 0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
    fragmentShader: `
      varying vec2 vUv; uniform float time;
      float h(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7))) * 43758.5453); }
      void main(){
        float streak = h(vec2(floor(vUv.x * 14.0), 0.0));
        float flow = fract(vUv.y * 3.0 + time * (0.8 + streak * 0.6));
        float s = smoothstep(0.0, 0.5, flow) * (0.55 + 0.45 * streak);
        float fade = smoothstep(0.0, 0.6, vUv.y);
        vec3 col = mix(vec3(0.62,0.76,0.78), vec3(0.95), s);
        gl_FragColor = vec4(col, (0.35 + 0.5 * s) * fade);
      }`,
  });
}

export function tileCenter(x: number, z: number): Vector3 {
  return new Vector3(x + 0.5, 0, z + 0.5);
}

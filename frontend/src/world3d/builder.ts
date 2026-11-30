/**
 * Geometry builder: collect many small parts per material, then merge them into
 * a handful of meshes.  Keeps draw calls low while buildings stay detailed.
 */
import {
  BoxGeometry,
  BufferGeometry,
  CylinderGeometry,
  Euler,
  Material,
  Matrix4,
  Mesh,
  Object3D,
  Quaternion,
  SphereGeometry,
  Vector3,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

type Key = string;

export class Builder {
  private parts = new Map<Key, BufferGeometry[]>();

  constructor(private materials: Record<string, Material>) {}

  add(key: Key, geo: BufferGeometry, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1): void {
    const m = new Matrix4().compose(
      new Vector3(x, y, z),
      new Quaternion().setFromEuler(new Euler(rx, ry, rz)),
      new Vector3(sx, sy, sz),
    );
    const g = geo.index ? geo.toNonIndexed() : geo.clone();
    g.applyMatrix4(m);
    if (!g.getAttribute("uv")) return;
    const list = this.parts.get(key) ?? [];
    list.push(g);
    this.parts.set(key, list);
  }

  /** Axis-aligned box from its min corner (x, y, z) and size. */
  box(key: Key, x: number, y: number, z: number, w: number, h: number, d: number, ry = 0): void {
    this.add(key, new BoxGeometry(w, h, d), x + w / 2, y + h / 2, z + d / 2, 0, ry);
  }

  /** Box centred at (cx, cy, cz). */
  cbox(key: Key, cx: number, cy: number, cz: number, w: number, h: number, d: number, ry = 0, rx = 0, rz = 0): void {
    this.add(key, new BoxGeometry(w, h, d), cx, cy, cz, rx, ry, rz);
  }

  cyl(key: Key, cx: number, y0: number, cz: number, r: number, h: number, seg = 8, rTop = r): void {
    this.add(key, new CylinderGeometry(rTop, r, h, seg), cx, y0 + h / 2, cz);
  }

  sphere(key: Key, cx: number, cy: number, cz: number, r: number, seg = 8, sy = 1): void {
    this.add(key, new SphereGeometry(r, seg, Math.max(4, seg - 2)), cx, cy, cz, 0, 0, 0, 1, sy, 1);
  }

  build(
    parent: Object3D,
    opts: { cast?: boolean; receive?: boolean; userData?: Record<string, unknown> } = {},
  ): Mesh[] {
    const out: Mesh[] = [];
    for (const [key, geos] of this.parts) {
      const merged = mergeGeometries(geos, false);
      geos.forEach((g) => g.dispose());
      if (!merged) continue;
      merged.computeVertexNormals();
      const mesh = new Mesh(merged, this.materials[key]);
      mesh.castShadow = opts.cast ?? true;
      mesh.receiveShadow = opts.receive ?? true;
      if (opts.userData) mesh.userData = { ...opts.userData };
      parent.add(mesh);
      out.push(mesh);
    }
    this.parts.clear();
    return out;
  }
}

/** One unobtrusive route for the player's resident, following the actual server waypoints. */
import {
  BufferAttribute,
  BufferGeometry,
  Group,
  DoubleSide,
  Mesh,
  MeshBasicMaterial,
  RingGeometry,
  Vector3,
} from "three";
import type { Resident } from "./characters";
import type { Terrain } from "./terrain";

export class RouteGuide {
  readonly group = new Group();
  private positions = new Float32Array(24576 * 3);
  private geometry = new BufferGeometry();
  private material = new MeshBasicMaterial({
    color: "#f5cf71",
    side: DoubleSide,
    depthWrite: false,
    transparent: true,
    opacity: 0.85,
  });
  private line: Mesh;
  private end = new Mesh(
    new RingGeometry(0.28, 0.4, 32).rotateX(-Math.PI / 2),
    new MeshBasicMaterial({ color: "#f5cf71", transparent: true, opacity: 0.8, depthWrite: false }),
  );

  constructor(private terrain: Terrain) {
    this.geometry.setAttribute("position", new BufferAttribute(this.positions, 3));
    this.line = new Mesh(this.geometry, this.material);
    this.line.frustumCulled = false;
    this.line.renderOrder = this.end.renderOrder = 4;
    this.group.add(this.line, this.end);
    this.group.visible = false;
  }

  update(resident: Resident | undefined): void {
    const route = resident?.remainingRoute;
    this.group.visible = !!resident && !!route?.length && !!resident.state.path.length && !resident.state.sleeping;
    if (!this.group.visible || !resident || !route) return;
    let count = 0,
      distance = 0;
    let lastX = resident.position.x,
      lastZ = resident.position.z;
    // World-space ribbons stay legible at high DPR; native WebGL lines are only one pixel wide.
    const vertex = (x: number, z: number) => {
      this.positions[count * 3] = x;
      this.positions[count * 3 + 1] = this.terrain.walkHeightAt(x, z) + 0.11;
      this.positions[count * 3 + 2] = z;
      count++;
    };
    for (const p of route) {
      const dx = p.x - lastX,
        dz = p.z - lastZ;
      const length = Math.hypot(dx, dz);
      if (length < 0.0001) continue;
      const ux = dx / length,
        uz = dz / length;
      const nx = -uz * 0.055,
        nz = ux * 0.055;
      let t = 0;
      while (t < length - 0.0001 && count + 6 <= this.positions.length / 3) {
        const phase = (distance + t) % 0.52;
        const visible = phase < 0.34;
        const next = Math.min(length, t + Math.max(0.0001, (visible ? 0.34 : 0.52) - phase), t + 0.2);
        if (visible) {
          const ax = lastX + ux * t,
            az = lastZ + uz * t;
          const bx = lastX + ux * next,
            bz = lastZ + uz * next;
          vertex(ax + nx, az + nz);
          vertex(ax - nx, az - nz);
          vertex(bx + nx, bz + nz);
          vertex(ax - nx, az - nz);
          vertex(bx - nx, bz - nz);
          vertex(bx + nx, bz + nz);
        }
        t = next;
      }
      distance += length;
      lastX = p.x;
      lastZ = p.z;
    }
    this.geometry.setDrawRange(0, count);
    this.geometry.attributes.position.needsUpdate = true;
    const dest = route[route.length - 1] as Vector3;
    this.end.position.set(dest.x, this.terrain.walkHeightAt(dest.x, dest.z) + 0.1, dest.z);
  }

  dispose(): void {
    this.geometry.dispose();
    this.material.dispose();
    this.end.geometry.dispose();
    this.end.material.dispose();
  }
}

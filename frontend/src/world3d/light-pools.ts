/** Warm pools around lamps: one instanced draw, no extra dynamic point lights. */
import { Group, InstancedMesh, Object3D, PlaneGeometry, ShaderMaterial, Vector3 } from "three";
import type { Terrain } from "./terrain";

export class LightPools {
  readonly group = new Group();
  private material = new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    uniforms: { strength: { value: 0 } },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform float strength;
      varying vec2 vUv;
      void main() {
        float d = length((vUv - 0.5) * 2.0);
        float a = (1.0 - smoothstep(0.05, 1.0, d));
        gl_FragColor = vec4(0.95, 0.62, 0.27, a * a * strength);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  private street: InstancedMesh;

  constructor(points: Vector3[], street: Vector3[], terrain: Terrain) {
    const geometry = new PlaneGeometry(2.8, 2.8).rotateX(-Math.PI / 2);
    const make = (spots: Vector3[]) => {
      const mesh = new InstancedMesh(geometry, this.material, spots.length);
      const obj = new Object3D();
      spots.forEach((p, i) => {
        obj.position.set(p.x, terrain.walkHeightAt(p.x, p.z) + 0.025, p.z);
        obj.updateMatrix();
        mesh.setMatrixAt(i, obj.matrix);
      });
      mesh.renderOrder = 2;
      this.group.add(mesh);
      return mesh;
    };
    make(points);
    this.street = make(street);
  }

  update(night: number, street: boolean): void {
    this.group.visible = night > 0.02;
    this.street.visible = street;
    this.material.uniforms.strength.value = night * 0.28;
  }

  dispose(): void {
    this.material.dispose();
  }
}

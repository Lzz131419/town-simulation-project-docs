/** Sky dome, the sea of clouds below the island, and the river mist that names the town. */
import {
  AdditiveBlending,
  BackSide,
  CanvasTexture,
  Color,
  DoubleSide,
  Group,
  Mesh,
  MeshBasicMaterial,
  NormalBlending,
  PlaneGeometry,
  RepeatWrapping,
  ShaderMaterial,
  SphereGeometry,
  Texture,
} from "three";
import { MapGrid } from "./map";
import { fbm } from "./noise";
import { WATER_LEVEL } from "./terrain";

function cloudTexture(size = 256, seed = 1, scale = 4): Texture {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d")!;
  const img = g.createImageData(size, size);
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      // Tileable: blend four offset samples.
      const u = x / size;
      const v = y / size;
      const n =
        fbm(u * scale, v * scale, 4, seed) * (1 - u) * (1 - v) +
        fbm((u - 1) * scale, v * scale, 4, seed) * u * (1 - v) +
        fbm(u * scale, (v - 1) * scale, 4, seed) * (1 - u) * v +
        fbm((u - 1) * scale, (v - 1) * scale, 4, seed) * u * v;
      const a = Math.max(0, Math.min(1, (n - 0.4) * 2.6));
      const i = (y * size + x) * 4;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = 255;
      img.data[i + 3] = a * 255;
    }
  g.putImageData(img, 0, 0);
  const t = new CanvasTexture(c);
  t.wrapS = t.wrapT = RepeatWrapping;
  return t;
}

/** Alpha mask: mist hugs the water and fades over land. */
function mistMask(grid: MapGrid): Texture {
  const scale = 4;
  const c = document.createElement("canvas");
  c.width = grid.w * scale;
  c.height = grid.h * scale;
  const g = c.getContext("2d")!;
  g.fillStyle = "#000";
  g.fillRect(0, 0, c.width, c.height);
  g.filter = "blur(6px)";
  g.fillStyle = "#fff";
  for (let z = 0; z < grid.h; z++)
    for (let x = 0; x < grid.w; x++)
      if (grid.isWater(x, z)) g.fillRect(x * scale - 1, z * scale - 1, scale + 2, scale + 2);
  return new CanvasTexture(c);
}

export class Atmosphere {
  readonly group = new Group();
  readonly sky: ShaderMaterial;
  private cloudSea: Mesh;
  private mists: { mesh: Mesh; speed: number }[] = [];
  private mistOpacity = 0.3;
  private under: Mesh;

  constructor(grid: MapGrid) {
    this.sky = new ShaderMaterial({
      side: BackSide,
      depthWrite: false,
      uniforms: {
        top: { value: new Color("#9cc3d5") },
        horizon: { value: new Color("#e9eee6") },
        bottom: { value: new Color("#d9e2de") },
        sunDir: { value: [0.3, 0.6, 0.2] },
        sunGlow: { value: new Color("#fff0d0") },
        stars: { value: 0 },
      },
      vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `
        uniform vec3 top; uniform vec3 horizon; uniform vec3 bottom; uniform vec3 sunDir; uniform vec3 sunGlow; uniform float stars;
        varying vec3 vDir;
        float hash(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,45.164))) * 43758.5453); }
        void main(){
          float h = vDir.y;
          vec3 col = h > 0.0 ? mix(horizon, top, pow(h, 0.6)) : mix(horizon, bottom, pow(-h, 0.5));
          float s = max(dot(normalize(vDir), normalize(sunDir)), 0.0);
          col += sunGlow * pow(s, 24.0) * 0.6 + sunGlow * pow(s, 4.0) * 0.12;
          if (stars > 0.0 && h > 0.05) {
            vec3 cell = floor(vDir * 220.0);
            float st = step(0.997, hash(cell));
            col += vec3(st) * stars * smoothstep(0.05, 0.4, h);
          }
          gl_FragColor = vec4(col, 1.0);
        }`,
    });
    const dome = new Mesh(new SphereGeometry(400, 32, 16), this.sky);
    dome.position.set(grid.w / 2, 0, grid.h / 2);
    dome.renderOrder = -10;
    this.group.add(dome);
    // Sea of clouds below the island.
    const cloudsTex = cloudTexture(256, 3, 3);
    cloudsTex.repeat.set(3, 3);
    this.cloudSea = new Mesh(
      new PlaneGeometry(420, 420),
      new MeshBasicMaterial({
        map: cloudsTex,
        transparent: true,
        opacity: 0.95,
        color: "#f3f1ea",
        depthWrite: false,
        fog: false,
      }),
    );
    this.cloudSea.rotation.x = -Math.PI / 2;
    this.cloudSea.position.set(grid.w / 2, -6.5, grid.h / 2);
    const under = new Mesh(new PlaneGeometry(420, 420), new MeshBasicMaterial({ color: "#dfe4df", fog: false }));
    this.under = under;
    under.rotation.x = -Math.PI / 2;
    under.position.set(grid.w / 2, -9, grid.h / 2);
    this.group.add(under, this.cloudSea);
    // Two drifting mist layers over the water.
    const mask = mistMask(grid);
    for (let i = 0; i < 3; i++) {
      const tex = cloudTexture(256, 10 + i, 5 + i);
      tex.repeat.set(2.5, 2);
      const mat = new ShaderMaterial({
        transparent: true,
        depthWrite: false,
        side: DoubleSide,
        blending: NormalBlending,
        uniforms: {
          map: { value: tex },
          mask: { value: mask },
          offset: { value: [0, 0] },
          opacity: { value: 0.3 },
          tint: { value: new Color("#f4f6f2") },
        },
        vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
        fragmentShader: `uniform sampler2D map; uniform sampler2D mask; uniform vec2 offset; uniform float opacity; uniform vec3 tint; varying vec2 vUv;
          void main(){ float a = texture2D(map, vUv * vec2(2.5, 2.0) + offset).a; float m = texture2D(mask, vUv).r;
          gl_FragColor = vec4(tint, a * m * opacity); }`,
      });
      const mesh = new Mesh(new PlaneGeometry(grid.w, grid.h), mat);
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set(grid.w / 2, WATER_LEVEL + 0.25 + i * 0.35, grid.h / 2);
      mesh.renderOrder = 5;
      this.mists.push({ mesh, speed: 0.004 + i * 0.003 });
      this.group.add(mesh);
    }
    void AdditiveBlending;
  }

  setSky(top: Color, horizon: Color, bottom: Color, sunDir: number[], glow: Color, stars: number): void {
    const u = this.sky.uniforms;
    u.top.value.copy(top);
    u.horizon.value.copy(horizon);
    u.bottom.value.copy(bottom);
    u.sunDir.value = sunDir;
    u.sunGlow.value.copy(glow);
    u.stars.value = stars;
    (this.cloudSea.material as MeshBasicMaterial).color.copy(bottom).lerp(new Color("#ffffff"), 0.25);
    (this.under.material as MeshBasicMaterial).color.copy(bottom).multiplyScalar(0.92);
  }

  setMist(opacity: number, tint: Color): void {
    this.mistOpacity = opacity;
    for (const { mesh } of this.mists) {
      const m = mesh.material as ShaderMaterial;
      m.uniforms.tint.value.copy(tint);
    }
  }

  update(time: number): void {
    const map = (this.cloudSea.material as MeshBasicMaterial).map!;
    map.offset.set(time * 0.002, time * 0.001);
    this.mists.forEach(({ mesh, speed }, i) => {
      const m = mesh.material as ShaderMaterial;
      m.uniforms.offset.value = [time * speed * (i % 2 ? -1 : 1), time * speed * 0.6];
      m.uniforms.opacity.value = this.mistOpacity * 0.55 * (1 - i * 0.25) * (0.85 + 0.15 * Math.sin(time * 0.2 + i));
    });
  }
}

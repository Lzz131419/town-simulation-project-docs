/** Animated canal water: flowing ripples, sky/sun reflection, lantern glints, rain rings, bank foam. */
import {
  Color,
  DataTexture,
  LinearFilter,
  Mesh,
  PlaneGeometry,
  RGBAFormat,
  ShaderMaterial,
  UniformsLib,
  UniformsUtils,
  Vector3,
} from "three";
import { MapGrid } from "./map";
import { WATER_LEVEL } from "./terrain";

export const MAX_GLOWS = 16;

const vertex = /* glsl */ `
  #include <fog_pars_vertex>
  varying vec3 vWorld;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vec4 mvPosition = viewMatrix * world;
    gl_Position = projectionMatrix * mvPosition;
    #include <fog_vertex>
  }
`;

const fragment = /* glsl */ `
  #include <fog_pars_fragment>
  uniform float time;
  uniform vec3 deep;
  uniform vec3 shallow;
  uniform vec3 sky;
  uniform vec3 sunDir;
  uniform vec3 sunColor;
  uniform float night;
  uniform float rain;
  uniform vec2 size;
  uniform sampler2D shore;
  uniform vec3 glows[${MAX_GLOWS}];
  uniform int glowCount;
  uniform vec3 glowColor;
  uniform float glowStrength;
  varying vec3 vWorld;

  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
  }
  float height(vec2 p, vec2 flow) {
    vec2 q = p - flow * time * 0.35;
    float h = noise(q * 1.6) * 0.5 + noise(q * 3.7 + 7.0) * 0.25 + noise(q * 8.0 - time * 0.4) * 0.12;
    h += sin(dot(p, vec2(0.7, 1.3)) * 2.0 + time * 1.3) * 0.05;
    return h;
  }
  float rainRings(vec2 p) {
    vec2 cell = floor(p * 0.85);
    vec2 f = fract(p * 0.85) - 0.5;
    float r = hash(cell);
    vec2 c = vec2(hash(cell + 3.1), hash(cell + 7.7)) - 0.5;
    float t = fract(time * (0.6 + r * 0.6) + r);
    float d = length(f - c * 0.6);
    if (r < 0.62) return 0.0;
    return smoothstep(0.04, 0.0, abs(d - t * 0.45)) * (1.0 - t);
  }
  void main() {
    vec2 p = vWorld.xz;
    bool canal = p.y > 22.6 && p.y < 25.4 && p.x < 28.5;
    vec2 flow = canal ? vec2(-1.0, 0.0) : vec2(0.0, 1.0);
    float e = 0.08;
    float h0 = height(p, flow);
    vec3 n = normalize(vec3(height(p - vec2(e, 0.0), flow) - height(p + vec2(e, 0.0), flow), 0.6,
                            height(p - vec2(0.0, e), flow) - height(p + vec2(0.0, e), flow)));
    n = normalize(n);
    vec3 viewDir = normalize(cameraPosition - vWorld);
    float fres = pow(1.0 - max(dot(viewDir, n), 0.0), 3.0);
    vec3 base = mix(deep, shallow, 0.35 + h0 * 0.4);
    vec3 col = mix(base, sky, 0.08 + fres * 0.45);
    vec3 refl = reflect(-sunDir, n);
    float spec = pow(max(dot(refl, viewDir), 0.0), 55.0);
    col += sunColor * spec * (1.0 - night) * 0.45 * (1.0 - rain * 0.85);
    if (rain > 0.0) col = mix(col, deep * 1.1, 0.35 * rain) + vec3(0.75, 0.8, 0.82) * rainRings(p) * 0.14 * rain;
    float sh = texture2D(shore, p / size).r;
    float foam = smoothstep(0.22, 0.6, sh) * (0.5 + 0.5 * noise(p * 6.0 + time * 0.6));
    col = mix(col, vec3(0.92, 0.95, 0.94), foam * 0.35 * (1.0 - night * 0.6));
    if (glowStrength > 0.01) for (int i = 0; i < ${MAX_GLOWS}; i++) {
      if (i >= glowCount) break;
      vec2 d = p - glows[i].xz;
      float stretch = length(vec2(d.x * 1.8, d.y * 0.9));
      float g = exp(-stretch * stretch * 0.7) * (0.6 + 0.4 * noise(p * 5.0 + time * 1.5));
      col += glowColor * g * glowStrength;
    }
    gl_FragColor = vec4(col, 0.9);
    #include <fog_fragment>
  }
`;

export class Water {
  readonly mesh: Mesh;
  readonly material: ShaderMaterial;

  constructor(grid: MapGrid) {
    const { w, h } = grid;
    const data = new Uint8Array(w * h * 4);
    for (let z = 0; z < h; z++)
      for (let x = 0; x < w; x++) {
        const land = grid.isWater(x, z) ? 0 : 255;
        const i = (z * w + x) * 4;
        data[i] = data[i + 1] = data[i + 2] = land;
        data[i + 3] = 255;
      }
    const shore = new DataTexture(data, w, h, RGBAFormat);
    shore.magFilter = shore.minFilter = LinearFilter;
    shore.needsUpdate = true;
    const glows = Array.from({ length: MAX_GLOWS }, () => new Vector3());
    this.material = new ShaderMaterial({
      transparent: true,
      fog: true,
      uniforms: UniformsUtils.merge([
        UniformsLib.fog,
        {
          time: { value: 0 },
          deep: { value: new Color("#2f5560") },
          shallow: { value: new Color("#7fa7a1") },
          sky: { value: new Color("#cfdfe0") },
          sunDir: { value: new Vector3(0.4, 0.8, 0.3).normalize() },
          sunColor: { value: new Color("#fff3dc") },
          night: { value: 0 },
          rain: { value: 0 },
          size: { value: [w, h] },
          shore: { value: shore },
          glows: { value: glows },
          glowCount: { value: 0 },
          glowColor: { value: new Color("#ffb257") },
          glowStrength: { value: 0 },
        },
      ]),
      vertexShader: vertex,
      fragmentShader: fragment,
    });
    this.material.uniforms.shore.value = shore;
    this.material.uniforms.glows.value = glows;
    const geo = new PlaneGeometry(w, h, 1, 1);
    geo.rotateX(-Math.PI / 2);
    geo.translate(w / 2, WATER_LEVEL, h / 2);
    this.mesh = new Mesh(geo, this.material);
    this.mesh.renderOrder = 1;
  }

  setGlows(points: Vector3[]): void {
    const arr = this.material.uniforms.glows.value as Vector3[];
    const n = Math.min(MAX_GLOWS, points.length);
    for (let i = 0; i < n; i++) arr[i].copy(points[i]);
    this.material.uniforms.glowCount.value = n;
  }

  update(time: number): void {
    this.material.uniforms.time.value = time;
  }
}

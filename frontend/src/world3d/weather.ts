/** Rain, snow, fireflies and chimney smoke. */
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Group,
  LineBasicMaterial,
  LineSegments,
  Points,
  PointsMaterial,
  Texture,
  Vector3,
} from "three";
import { Season } from "./palette";
import { Weather } from "./lighting";

function softDot(): Texture {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.5, "rgba(255,255,255,0.5)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  return new CanvasTexture(c);
}

const DOT = softDot();
const RAIN = 2600;
const SNOW = 1500;
const BOX = 44;

export class WeatherFx {
  readonly group = new Group();
  private rain: LineSegments;
  private rainPos: Float32Array;
  private snow: Points;
  private snowPos: Float32Array;
  private flies: Points;
  private smoke: Points;
  private smokeSeeds: { base: Vector3; age: number; life: number }[] = [];
  private center = new Vector3();

  constructor(smokeSpots: Vector3[], flySpots: Vector3[]) {
    this.rainPos = new Float32Array(RAIN * 6);
    for (let i = 0; i < RAIN; i++) this.resetDrop(i, Math.random() * 14);
    const rg = new BufferGeometry();
    rg.setAttribute("position", new BufferAttribute(this.rainPos, 3));
    this.rain = new LineSegments(rg, new LineBasicMaterial({ color: "#c9d6e0", transparent: true, opacity: 0.45 }));
    this.rain.frustumCulled = false;
    this.snowPos = new Float32Array(SNOW * 3);
    for (let i = 0; i < SNOW; i++) {
      this.snowPos[i * 3] = (Math.random() - 0.5) * BOX;
      this.snowPos[i * 3 + 1] = Math.random() * 14;
      this.snowPos[i * 3 + 2] = (Math.random() - 0.5) * BOX;
    }
    const sg = new BufferGeometry();
    sg.setAttribute("position", new BufferAttribute(this.snowPos, 3));
    this.snow = new Points(
      sg,
      new PointsMaterial({ size: 0.22, map: DOT, transparent: true, depthWrite: false, color: "#ffffff" }),
    );
    this.snow.frustumCulled = false;
    const fp = new Float32Array(flySpots.length * 3);
    flySpots.forEach((p, i) => fp.set([p.x, p.y, p.z], i * 3));
    const fg = new BufferGeometry();
    fg.setAttribute("position", new BufferAttribute(fp, 3));
    fg.userData.base = fp.slice();
    this.flies = new Points(
      fg,
      new PointsMaterial({
        size: 0.28,
        map: DOT,
        transparent: true,
        depthWrite: false,
        color: "#fff2a0",
        blending: AdditiveBlending,
      }),
    );
    const smokeCount = Math.max(1, smokeSpots.length) * 14;
    const sp = new Float32Array(smokeCount * 3);
    for (let i = 0; i < smokeCount; i++)
      this.smokeSeeds.push({
        base: smokeSpots[i % Math.max(1, smokeSpots.length)] ?? new Vector3(),
        age: Math.random() * 4,
        life: 3.5 + Math.random() * 2,
      });
    const smg = new BufferGeometry();
    smg.setAttribute("position", new BufferAttribute(sp, 3));
    this.smoke = new Points(
      smg,
      new PointsMaterial({
        size: 0.9,
        map: DOT,
        transparent: true,
        depthWrite: false,
        color: "#d8d8d4",
        opacity: 0.35,
      }),
    );
    this.smoke.frustumCulled = false;
    this.group.add(this.rain, this.snow, this.flies, this.smoke);
    this.set("sunny", "spring", 0);
  }

  private resetDrop(i: number, y = 14): void {
    const x = this.center.x + (Math.random() - 0.5) * BOX;
    const z = this.center.z + (Math.random() - 0.5) * BOX;
    this.rainPos.set([x, y, z, x + 0.05, y - 0.55, z + 0.02], i * 6);
  }

  set(weather: Weather, season: Season, night: number): void {
    const wet = weather === "rain" || weather === "storm";
    this.rain.visible = wet && season !== "winter";
    this.snow.visible = (wet || weather === "cloudy") && season === "winter";
    (this.rain.material as LineBasicMaterial).opacity = weather === "storm" ? 0.6 : 0.4;
    this.flies.visible = season === "summer" && night > 0.6 && !wet;
    this.smoke.visible = !wet || weather === "rain";
  }

  update(dt: number, time: number, focus: Vector3, smokeActive: boolean): void {
    this.center.copy(focus);
    if (this.rain.visible) {
      for (let i = 0; i < RAIN; i++) {
        const o = i * 6;
        this.rainPos[o + 1] -= dt * 22;
        this.rainPos[o + 4] -= dt * 22;
        if (this.rainPos[o + 4] < -0.3) this.resetDrop(i);
      }
      this.rain.geometry.attributes.position.needsUpdate = true;
    }
    if (this.snow.visible) {
      for (let i = 0; i < SNOW; i++) {
        const o = i * 3;
        this.snowPos[o + 1] -= dt * 1.1;
        this.snowPos[o] += Math.sin(time + i) * dt * 0.3;
        if (this.snowPos[o + 1] < 0) {
          this.snowPos[o] = focus.x + (Math.random() - 0.5) * BOX;
          this.snowPos[o + 1] = 14;
          this.snowPos[o + 2] = focus.z + (Math.random() - 0.5) * BOX;
        }
      }
      this.snow.geometry.attributes.position.needsUpdate = true;
    }
    if (this.flies.visible) {
      const base = this.flies.geometry.userData.base as Float32Array;
      const pos = this.flies.geometry.attributes.position.array as Float32Array;
      for (let i = 0; i < pos.length; i += 3) {
        pos[i] = base[i] + Math.sin(time * 0.7 + i) * 0.5;
        pos[i + 1] = base[i + 1] + Math.sin(time * 1.3 + i * 0.3) * 0.25;
        pos[i + 2] = base[i + 2] + Math.cos(time * 0.6 + i) * 0.5;
      }
      this.flies.geometry.attributes.position.needsUpdate = true;
      (this.flies.material as PointsMaterial).opacity = 0.5 + 0.5 * Math.sin(time * 3);
    }
    if (this.smoke.visible) {
      const pos = this.smoke.geometry.attributes.position.array as Float32Array;
      this.smokeSeeds.forEach((s, i) => {
        s.age += dt;
        if (s.age > s.life) s.age = 0;
        const t = s.age / s.life;
        pos[i * 3] = s.base.x + Math.sin(time * 0.5 + i) * 0.2 + t * 0.8;
        pos[i * 3 + 1] = smokeActive ? s.base.y + t * 3.2 : -50;
        pos[i * 3 + 2] = s.base.z + t * 0.4;
      });
      this.smoke.geometry.attributes.position.needsUpdate = true;
    }
  }
}

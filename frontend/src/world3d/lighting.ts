/**
 * Time of day, weather and season → sun, sky, fog, mist, window and lantern glow.
 * Lamp light on the ground is drawn by LightPools (no per-pixel point lights).
 */
import { AmbientLight, Color, DirectionalLight, FogExp2, HemisphereLight, Scene, Vector3 } from "three";
import { Atmosphere } from "./sky";
import { materials } from "./materials";
import { Season } from "./palette";

export type Weather = "sunny" | "cloudy" | "rain" | "storm" | "fog";

interface Key {
  m: number;
  sun: string;
  sunI: number;
  sky: string;
  ground: string;
  hemiI: number;
  fog: string;
  top: string;
  horizon: string;
  night: number;
  exposure: number;
}

const KEYS: Key[] = [
  {
    m: 0,
    sun: "#8fa3d9",
    sunI: 0.62,
    sky: "#34437a",
    ground: "#1f2536",
    hemiI: 1.05,
    fog: "#1f2742",
    top: "#0c1430",
    horizon: "#27345a",
    night: 1,
    exposure: 0.95,
  },
  {
    m: 300,
    sun: "#8a96c9",
    sunI: 0.55,
    sky: "#3a4778",
    ground: "#20263a",
    hemiI: 0.85,
    fog: "#2a3352",
    top: "#141d3d",
    horizon: "#3b4670",
    night: 0.95,
    exposure: 0.95,
  },
  {
    m: 360,
    sun: "#ffb08a",
    sunI: 1.1,
    sky: "#c6a9b8",
    ground: "#5a4a48",
    hemiI: 0.7,
    fog: "#d8c3c0",
    top: "#7d9bc4",
    horizon: "#f2c6b0",
    night: 0.45,
    exposure: 1.0,
  },
  {
    m: 450,
    sun: "#ffe0b8",
    sunI: 2.1,
    sky: "#bcd3e0",
    ground: "#6e6a55",
    hemiI: 0.85,
    fog: "#dfe6e3",
    top: "#8fb7d3",
    horizon: "#eef0e6",
    night: 0,
    exposure: 1.0,
  },
  {
    m: 720,
    sun: "#fff6e6",
    sunI: 2.6,
    sky: "#c4dbe8",
    ground: "#737259",
    hemiI: 0.95,
    fog: "#e3ebea",
    top: "#86b4d6",
    horizon: "#eef3ee",
    night: 0,
    exposure: 1.0,
  },
  {
    m: 1000,
    sun: "#ffe7c4",
    sunI: 2.3,
    sky: "#c6d6e0",
    ground: "#76705a",
    hemiI: 0.9,
    fog: "#e6e8e2",
    top: "#8ab3d2",
    horizon: "#f1eee3",
    night: 0,
    exposure: 1.0,
  },
  {
    m: 1090,
    sun: "#ff9f5c",
    sunI: 1.6,
    sky: "#d8a98e",
    ground: "#5d4a3a",
    hemiI: 0.85,
    fog: "#e7c3a6",
    top: "#6f8fbf",
    horizon: "#f6bf8f",
    night: 0.25,
    exposure: 1.02,
  },
  {
    m: 1160,
    sun: "#c56a5a",
    sunI: 0.6,
    sky: "#6a5f86",
    ground: "#2e2a36",
    hemiI: 0.6,
    fog: "#5d5576",
    top: "#2e3c6e",
    horizon: "#b07a7a",
    night: 0.7,
    exposure: 0.98,
  },
  {
    m: 1230,
    sun: "#8fa3d9",
    sunI: 0.62,
    sky: "#34437a",
    ground: "#1f2536",
    hemiI: 1.05,
    fog: "#222b48",
    top: "#0f1736",
    horizon: "#2b3760",
    night: 1,
    exposure: 0.95,
  },
  {
    m: 1440,
    sun: "#8fa3d9",
    sunI: 0.62,
    sky: "#34437a",
    ground: "#1f2536",
    hemiI: 1.05,
    fog: "#1f2742",
    top: "#0c1430",
    horizon: "#27345a",
    night: 1,
    exposure: 0.95,
  },
];

type ColorKey = "sun" | "sky" | "ground" | "fog" | "top" | "horizon";
const COLOR_KEYS: ColorKey[] = ["sun", "sky", "ground", "fog", "top", "horizon"];
const PARSED: Record<ColorKey, Color>[] = [];

/** Key colours parsed once instead of on every frame. */
function parsed(i: number): Record<ColorKey, Color> {
  if (!PARSED[i])
    PARSED[i] = Object.fromEntries(COLOR_KEYS.map((k) => [k, new Color(KEYS[i][k])])) as Record<ColorKey, Color>;
  return PARSED[i];
}

function sample(minute: number): Key & { c: Record<string, Color> } {
  let i = 0;
  while (i < KEYS.length - 2 && KEYS[i + 1].m <= minute) i++;
  const a = KEYS[i];
  const b = KEYS[i + 1];
  const t = Math.max(0, Math.min(1, (minute - a.m) / (b.m - a.m)));
  const lerp = (x: number, y: number) => x + (y - x) * t;
  const ca = parsed(i);
  const cb = parsed(i + 1);
  const col = (k: ColorKey) => ca[k].clone().lerp(cb[k], t);
  return {
    ...a,
    sunI: lerp(a.sunI, b.sunI),
    hemiI: lerp(a.hemiI, b.hemiI),
    night: lerp(a.night, b.night),
    exposure: lerp(a.exposure, b.exposure),
    c: {
      sun: col("sun"),
      sky: col("sky"),
      ground: col("ground"),
      fog: col("fog"),
      top: col("top"),
      horizon: col("horizon"),
    },
  };
}

const GREY = new Color("#9aa3a6");
const STORM = new Color("#4d5560");
const FOG_WHITE = new Color("#e9ece8");
const WINTER_FOG = new Color("#e6ecf2");
const WINTER_SUN = new Color("#e8f0ff");
const AUTUMN_SUN = new Color("#ffd29a");
const MIST_NIGHT = new Color("#9aa6c8");
const MIST_DAY = new Color("#f4f6f2");

export class Lighting {
  readonly sun = new DirectionalLight("#ffffff", 2);
  readonly hemi = new HemisphereLight("#cfe0ea", "#6b6a55", 0.9);
  readonly ambient = new AmbientLight("#ffffff", 0.15);
  readonly fog = new FogExp2("#e3ebea", 0.008);
  night = 0;
  lanternStreet = false;
  exposure = 1;
  private flash = 0;
  private nextFlash = 0;
  sunDir = new Vector3(0.5, 0.8, -0.3);

  constructor(
    private scene: Scene,
    private atmosphere: Atmosphere,
    center: Vector3,
    shadowSize: number,
  ) {
    this.sun.position.copy(center).add(new Vector3(30, 40, -20));
    this.sun.target.position.copy(center);
    this.setShadowSize(shadowSize);
    {
      const cam = this.sun.shadow.camera;
      cam.left = -42;
      cam.right = 42;
      cam.top = 34;
      cam.bottom = -34;
      cam.near = 1;
      cam.far = 160;
      this.sun.shadow.bias = -0.0006;
      this.sun.shadow.normalBias = 0.03;
      this.sun.shadow.radius = 3;
    }
    scene.add(this.sun, this.sun.target, this.hemi, this.ambient);
    scene.fog = this.fog;
    this.center = center;
  }

  setShadowSize(size: number): void {
    this.sun.castShadow = size > 0;
    if (size > 0 && this.sun.shadow.mapSize.x !== size) {
      this.sun.shadow.mapSize.set(size, size);
      this.sun.shadow.map?.dispose();
      this.sun.shadow.map = null;
    }
  }

  private center: Vector3;

  apply(minute: number, weather: Weather, season: Season, time: number, lanternStreet = false): void {
    const k = sample(((minute % 1440) + 1440) % 1440);
    let sunI = k.sunI;
    let hemiI = k.hemiI;
    let density = 0.0042;
    // A brief, soft dawn haze; ordinary days no longer carry all-day river mist.
    const clockMinute = ((minute % 1440) + 1440) % 1440;
    const dawn = Math.max(0, Math.min(1, (clockMinute - 330) / 30, (420 - clockMinute) / 60));
    let mist = 0.18 * dawn * dawn * (3 - 2 * dawn);
    const fogCol = k.c.fog.clone();
    const top = k.c.top.clone();
    const horizon = k.c.horizon.clone();
    const dim = (amount: number, toward: Color) => {
      fogCol.lerp(toward.clone().multiplyScalar(1 - k.night * 0.7), amount);
      top.lerp(toward.clone().multiplyScalar(1 - k.night * 0.75), amount);
      horizon.lerp(toward.clone().multiplyScalar(1 - k.night * 0.7), amount);
    };
    if (weather === "cloudy") {
      sunI *= 0.45;
      hemiI *= 0.95;
      density *= 1.4;
      dim(0.45, GREY);
    } else if (weather === "rain") {
      sunI *= 0.25;
      hemiI *= 0.85;
      density *= 1.6;
      mist = 0;
      dim(0.45, GREY);
    } else if (weather === "storm") {
      sunI *= 0.08;
      hemiI *= 0.6;
      density *= 2.8;
      mist = 0;
      dim(0.8, STORM);
    } else if (weather === "fog") {
      sunI *= 0.65;
      density *= 2.2;
      mist = Math.max(mist, 0.22);
      dim(0.3, FOG_WHITE);
    }
    if (season === "winter") {
      fogCol.lerp(WINTER_FOG, 0.15 * (1 - k.night));
      k.c.sun.lerp(WINTER_SUN, 0.3);
    } else if (season === "autumn") {
      k.c.sun.lerp(AUTUMN_SUN, 0.2);
    }
    // Lightning.
    if (weather === "storm" && time > this.nextFlash) {
      this.flash = 1;
      this.nextFlash = time + 4 + Math.random() * 9;
    }
    this.flash *= 0.86;
    // Sun path: rises in the east (+x), sets in the west.
    const dayT = (minute - 360) / 720;
    const a = Math.max(0, Math.min(1, dayT)) * Math.PI;
    const elev = Math.sin(a);
    this.sunDir.set(Math.cos(a), Math.max(0.15, elev * 0.95), -0.38).normalize();
    if (dayT < 0 || dayT > 1) this.sunDir.set(-0.4, 0.75, 0.45).normalize(); // moonlight
    this.sun.position.copy(this.center).addScaledVector(this.sunDir, 60);
    this.sun.color.copy(k.c.sun);
    this.sun.intensity = sunI;
    this.hemi.color.copy(k.c.sky);
    this.hemi.groundColor.copy(k.c.ground);
    this.hemi.intensity = hemiI + this.flash * 2.5;
    this.ambient.intensity = 0.12 + k.night * 0.16 + this.flash;
    this.fog.color.copy(fogCol);
    this.fog.density = density;
    this.night = k.night;
    this.exposure = k.exposure;
    this.scene.background = fogCol;
    this.atmosphere.setSky(
      top,
      horizon,
      fogCol,
      [this.sunDir.x, this.sunDir.y, this.sunDir.z],
      k.c.sun,
      Math.max(0, k.night - (weather === "sunny" ? 0 : 0.7)),
    );
    this.atmosphere.setMist(Math.min(1, mist), k.night > 0.5 ? MIST_NIGHT : MIST_DAY);
    const mats = materials();
    mats.paperWindow.emissiveIntensity = k.night * 1.25;
    mats.window.emissiveIntensity = k.night;
    mats.lantern.emissiveIntensity = 0.25 + k.night * 2.2;
    this.lanternStreet = lanternStreet;
  }
}

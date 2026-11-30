/**
 * Town3D: the whole water town as one object the UI can drive.
 *
 *   const town = new Town3D(container, map, { me: "wangjue" });
 *   town.setState({ minute, weather, season, agents, homes, projects, ... });
 *   town.onPick = (hit) => ...;
 */
import {
  ACESFilmicToneMapping,
  Box3,
  Color,
  Group,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  PCFShadowMap,
  RingGeometry,
  Raycaster,
  Scene,
  SphereGeometry,
  SRGBColorSpace,
  Timer,
  Vector2,
  Vector3,
  WebGLRenderer,
  WebGLRenderTarget,
  HalfFloatType,
} from "three";
import { CSS2DObject, CSS2DRenderer } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/examples/jsm/postprocessing/ShaderPass.js";
import { FXAAShader } from "three/examples/jsm/shaders/FXAAShader.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { Builder } from "./builder";
import { buildBridges } from "./bridges";
import { buildBuilding, BuildingState, stall } from "./buildings";
import { CameraRig } from "./camera";
import { Floaters, Resident, ResidentView } from "./characters";
import { Fields } from "./fields";
import { LightPools } from "./light-pools";
import { Lighting, Weather } from "./lighting";
import { MapGrid, WorldMap } from "./map";
import { materials } from "./materials";
import { RouteGuide } from "./route-guide";
import { Season } from "./palette";
import { Atmosphere } from "./sky";
import { Terrain, WATER_LEVEL } from "./terrain";
import { Vegetation } from "./vegetation";
import { Water } from "./water";
import { WeatherFx } from "./weather";
import { EAT_KINDS, Particles, WORK, WorkStyle } from "./work";
import { TownEvents } from "./events";
import "./world3d.css";

export type Quality = "high" | "medium" | "low";

/**
 * What each quality tier turns on.  Every tier keeps the same models, water and
 * lighting; only resolution, shadows and night bloom differ.
 */
const TIERS: Record<Quality, { dpr: number; shadows: number; bloom: boolean; aa: boolean }> = {
  high: { dpr: 2, shadows: 2048, bloom: true, aa: true },
  medium: { dpr: 1.5, shadows: 1024, bloom: false, aa: true },
  low: { dpr: 1, shadows: 0, bloom: false, aa: false },
};

export function autoQuality(): Quality {
  const cores = navigator.hardwareConcurrency || 4;
  return cores >= 8 ? "high" : cores >= 4 ? "medium" : "low";
}

const WATER_DEEP = new Color("#24535c");
const WATER_DEEP_NIGHT = new Color("#0b1524");
const WATER_SHALLOW = new Color("#5f9a95");
const WATER_SHALLOW_NIGHT = new Color("#1c2c40");
const WATER_SKY = new Color("#9fc4d0");

export interface SceneState {
  tick: number;
  minute: number;
  /** Real seconds the current tick lasts, and how far into it the state already is (0-1). */
  tickSeconds: number;
  tickProgress?: number;
  minutesPerTick?: number;
  paused?: boolean;
  /** Real seconds between authoritative position updates (a tick is split into strides). */
  strideSeconds?: number;
  weather: Weather;
  season: Season;
  agents: Record<string, ResidentView>;
  homeLevels: Record<string, number>;
  projects: Record<string, { done: boolean; progress: number }>;
  marketDay: boolean;
  firePlace: string | null;
  festival: boolean;
  /** River over its banks / bridges closed / levee progress (-1 = no flood defence running). */
  highWater?: boolean;
  bridgesClosed?: boolean;
  levee?: number;
  /** A merchant caravan is at the market; bees are swarming at the apiary. */
  caravan?: boolean;
  bees?: boolean;
}

export interface Pick {
  type: "agent" | "building" | "place" | "ground";
  id?: string;
  place?: string | null;
  point?: Vector3;
  screen: { x: number; y: number };
}

export class Town3D {
  readonly grid: MapGrid;
  private renderer: WebGLRenderer;
  private labels: CSS2DRenderer;
  private scene = new Scene();
  readonly rig: CameraRig;
  private terrain: Terrain;
  private water: Water;
  private veg: Vegetation;
  private fields: Fields;
  private atmosphere: Atmosphere;
  private lighting: Lighting;
  private lightPools: LightPools;
  private fx: WeatherFx;
  private floaters = new Floaters();
  private particles = new Particles();
  private events: TownEvents;
  /** Per resident: the work phase we set up spots for, and effect timers. */
  private workFx = new Map<
    string,
    { key: string; timer: number; chimney: number; building: string | null; partner: string | null }
  >();
  private buildingTops = new Map<string, Vector3>();
  private routeGuide: RouteGuide;
  private composer: EffectComposer | null = null;
  private bloom: UnrealBloomPass | null = null;
  private fxaa: ShaderPass | null = null;
  private buildings = new Map<string, { group: Group; key: string }>();
  private buildingRoot = new Group();
  private residents = new Map<string, Resident>();
  private residentRoot = new Group();
  private marketStalls = new Group();
  private riverLanterns = new Group();
  private ring: Mesh;
  private placeLabels: { obj: CSS2DObject; kind: "place" | "district" }[] = [];
  private clock = new Timer();
  private frame = 0;
  private state: SceneState;
  private stateAt = performance.now();
  private stateProgress = 0;
  private quality: Quality;
  private dpr = 1;
  private frameTimes: number[] = [];
  private lastFrameAt = 0;
  private shadowSun = new Vector3();
  private shadowDirty = true;

  private raycaster = new Raycaster();
  private hoverAt = 0;
  private down: { x: number; y: number } | null = null;
  private selected: string | null = null;
  private disposed = false;
  private resizer: ResizeObserver;
  onPick: ((p: Pick) => void) | null = null;
  onHover: ((p: Pick | null) => void) | null = null;

  constructor(
    private container: HTMLElement,
    map: WorldMap,
    private opts: { me?: string | null; quality?: Quality } = {},
  ) {
    this.grid = new MapGrid(map);
    const quality = opts.quality ?? autoQuality();
    this.quality = quality;
    this.renderer = new WebGLRenderer({
      antialias: TIERS[quality].aa,
      powerPreference: "high-performance",
    });
    this.dpr = Math.min(window.devicePixelRatio, TIERS[quality].dpr);
    this.renderer.setPixelRatio(this.dpr);
    this.renderer.outputColorSpace = SRGBColorSpace;
    this.renderer.toneMapping = ACESFilmicToneMapping;
    // Shadows are cached: the sun moves slowly, so the map is redrawn only when it has
    // turned noticeably or a building changed.  Residents use soft blob shadows instead.
    this.renderer.shadowMap.enabled = TIERS[quality].shadows > 0;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.renderer.domElement.className = "w3-canvas";
    container.appendChild(this.renderer.domElement);
    this.labels = new CSS2DRenderer();
    this.labels.domElement.className = "w3-labels";
    container.appendChild(this.labels.domElement);

    this.rig = new CameraRig(this.renderer.domElement, { w: this.grid.w, h: this.grid.h });
    this.terrain = new Terrain(this.grid);
    this.routeGuide = new RouteGuide(this.terrain);
    this.events = new TownEvents(this.grid, this.terrain);
    this.water = new Water(this.grid);
    this.veg = new Vegetation(this.grid, this.terrain);
    this.fields = new Fields(this.grid, this.terrain);
    this.lightPools = new LightPools(this.fields.lanterns, this.fields.streetLanternPoints, this.terrain);
    this.atmosphere = new Atmosphere(this.grid);
    const center = new Vector3(this.grid.w / 2, 0, this.grid.h / 2);
    this.lighting = new Lighting(this.scene, this.atmosphere, center, TIERS[quality].shadows);
    const flySpots = this.fields.lanterns.map((p) => p.clone().add(new Vector3(0, -0.6, 0)));
    this.fx = new WeatherFx(this.fields.smokeSpots, flySpots);
    this.water.setGlows([...this.fields.lanterns].sort((a, b) => a.z - b.z));
    this.ring = new Mesh(
      new RingGeometry(0.42, 0.55, 32).rotateX(-Math.PI / 2),
      new MeshBasicMaterial({ color: "#C0392B", transparent: true, opacity: 0.9, depthWrite: false }),
    );
    this.ring.visible = false;
    this.ring.renderOrder = 3;

    this.scene.add(
      this.atmosphere.group,
      this.terrain.group,
      this.water.mesh,
      buildBridges(this.grid),
      this.veg.group,
      this.fields.group,
      this.lightPools.group,
      this.buildingRoot,
      this.residentRoot,
      this.fx.group,
      this.floaters.group,
      this.particles.group,
      this.events.group,
      this.routeGuide.group,
      this.marketStalls,
      this.riverLanterns,
      this.ring,
    );
    this.buildMarketDay();
    this.buildRiverLanterns();
    this.buildLabels();
    if (TIERS[quality].bloom) this.setupComposer();

    this.state = {
      tick: 0,
      minute: 480,
      tickSeconds: 12.5,
      weather: "sunny",
      season: "spring",
      agents: {},
      homeLevels: {},
      projects: {},
      marketDay: false,
      firePlace: null,
      festival: false,
    };
    this.syncBuildings();
    this.bindPointer();
    this.resizer = new ResizeObserver(() => this.resize());
    this.resizer.observe(container);
    this.resize();
    this.loop();
  }

  // --- state ---------------------------------------------------------------------
  setState(patch: Partial<SceneState>): void {
    const prev = this.state;
    this.state = { ...this.state, ...patch };
    // Restart the in-tick clock only when the tick (or its known progress) changes; frames
    // sent between ticks (strides, commands) must not make the sun jump back.
    if (patch.minute !== undefined && (patch.minute !== prev.minute || patch.tickProgress !== undefined)) {
      this.stateAt = performance.now();
      this.stateProgress = patch.tickProgress ?? 0;
    }
    if (patch.season && patch.season !== prev.season) {
      this.terrain.setSeason(patch.season);
      this.veg.setSeason(patch.season);
      this.fields.setSeason(patch.season);
      this.shadowDirty = true;
    }
    if (patch.homeLevels || patch.projects || patch.firePlace !== undefined) {
      this.syncBuildings();
    }
    if (patch.projects) {
      const done = Object.fromEntries(Object.entries(this.state.projects).map(([k, v]) => [k, v.done]));
      this.fields.setProjects(done);
    }
    if (patch.agents) this.syncResidents(patch.agents);
    this.marketStalls.visible = this.state.marketDay;
    if (patch.firePlace !== undefined && patch.firePlace !== prev.firePlace) this.placeFire();
    this.events.set({
      highWater: !!this.state.highWater,
      bridgesClosed: !!this.state.bridgesClosed,
      levee: this.state.levee ?? -1,
      caravan: !!this.state.caravan,
      bees: !!this.state.bees,
    });
  }

  private syncBuildings(): void {
    for (const b of this.grid.map.buildings) {
      const st: BuildingState = {};
      if (b.kind === "home") st.level = this.state.homeLevels[b.id] ?? 1;
      if (b.project) {
        const p = this.state.projects[b.project];
        st.done = p?.done ?? false;
        st.progress = p?.progress ?? 0;
      }
      const key = JSON.stringify(st);
      const existing = this.buildings.get(b.id);
      if (existing && existing.key === key) continue;
      this.shadowDirty = true;
      this.buildingTops.delete(b.id);
      if (existing) {
        this.buildingRoot.remove(existing.group);
        existing.group.traverse((o) => (o as Mesh).geometry?.dispose());
      }
      const group = buildBuilding(b, st);
      let base = Infinity;
      for (const [x, z] of [
        [b.x, b.z],
        [b.x + b.w, b.z],
        [b.x, b.z + b.d],
        [b.x + b.w, b.z + b.d],
      ])
        base = Math.min(base, this.terrain.heightAt(x, z));
      group.position.y = base > 0.05 ? base - 0.05 : 0;
      this.buildingRoot.add(group);
      this.buildings.set(b.id, { group, key });
    }
  }

  private syncResidents(agents: Record<string, ResidentView>): void {
    for (const [id, view] of Object.entries(agents)) {
      let r = this.residents.get(id);
      if (!r) {
        r = new Resident(view, this.terrain, id === this.opts.me);
        this.residents.set(id, r);
        this.residentRoot.add(r.root);
      } else {
        r.apply(view, this.state.tick);
      }
    }
  }

  /** Show a short floating note above a resident ("+3 谷物"). */
  float(agentId: string, text: string, tone: "gain" | "loss" | "info" = "gain"): void {
    const r = this.residents.get(agentId);
    if (r) this.floaters.spawn(r.figure, text, tone);
  }

  say(agentId: string, text: string): void {
    this.residents.get(agentId)?.say(text);
  }

  // --- work: where to stand, what to face, what flies off -------------------------

  private hash(s: string): number {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    return (h >>> 0) / 4294967296;
  }

  private buildingAt(x: number, z: number): string | null {
    const place = this.grid.placeNear(x, z, 2.5);
    const pb = place ? this.grid.map.places[place]?.building : undefined;
    if (pb) return pb;
    // Homes (visits, renovating): the building whose door is on this tile.
    let best: string | null = null;
    let bestD = 2.5;
    for (const b of this.grid.map.buildings) {
      const d = Math.hypot(b.door_tile[0] - x, b.door_tile[1] - z);
      if (d < bestD) {
        bestD = d;
        best = b.id;
      }
    }
    return best;
  }

  private buildingTop(id: string): Vector3 | null {
    let top = this.buildingTops.get(id);
    if (!top) {
      const g = this.buildings.get(id)?.group;
      if (!g) return null;
      const box = new Box3().setFromObject(g);
      if (box.isEmpty()) return null;
      top = new Vector3((box.min.x + box.max.x) / 2, box.max.y, (box.min.z + box.max.z) / 2);
      this.buildingTops.set(id, top);
    }
    return top;
  }

  private nearestWater(x: number, z: number, radius = 5): Vector3 | null {
    let best: Vector3 | null = null;
    let bestD = Infinity;
    for (let dz = -radius; dz <= radius; dz++)
      for (let dx = -radius; dx <= radius; dx++) {
        // Open water only: piers and bridges count as "water" for walking but not for fishing.
        if (this.grid.t(x + dx, z + dz) !== "w") continue;
        const d = dx * dx + dz * dz;
        if (d < bestD) {
          bestD = d;
          best = new Vector3(x + dx + 0.5, WATER_LEVEL, z + dz + 0.5);
        }
      }
    return best;
  }

  /** When a resident starts a new piece of work: pick a free spot, a facing and a water point. */
  private prepareWork(id: string, r: Resident): void {
    const w = r.state.work;
    const kind = r.workKind;
    const key = kind && w ? `${kind}:${w.start}` : "";
    let fx = this.workFx.get(id);
    if (fx && fx.key === key) {
      // Chatting: keep looking at the other person as they shuffle about.
      const partner = fx.partner;
      if (key && r.workStyle?.face === "target" && partner) {
        const other = this.residents.get(partner);
        if (other) {
          r.faceTarget = other.figure;
          other.turnTowards(r.figure);
        }
      }
      return;
    }
    fx = { key, timer: 0, chimney: 0, building: null, partner: null };
    this.workFx.set(id, fx);
    r.faceTarget = null;
    r.waterSpot = null;
    r.setSpot(0, 0);
    if (!key || !w) return;
    const style = r.workStyle as WorkStyle;
    const x = r.state.x,
      z = r.state.z;
    fx.building = this.buildingAt(x, z);
    // Several residents doing the same thing at one spot spread out around it.
    const crowd = [...this.residents.values()].filter(
      (o) => o !== r && o.workKind && o.state.x === x && o.state.z === z,
    ).length;
    const h = this.hash(id);
    if (crowd > 0 || style.pose === "reap" || style.pose === "crouch" || style.pose === "reach") {
      for (let i = 0; i < 8; i++) {
        const a = (h + i / 8) * Math.PI * 2;
        const rad = 0.55 + ((h * 7 + i * 0.3) % 1) * 0.6;
        const ox = Math.cos(a) * rad,
          oz = Math.sin(a) * rad;
        const tx = Math.floor(x + 0.5 + ox),
          tz = Math.floor(z + 0.5 + oz);
        if (!this.grid.isWater(tx, tz) && !this.grid.isBlocked(tx, tz)) {
          r.setSpot(ox, oz);
          break;
        }
      }
    }
    const center = new Vector3(x + 0.5, 0, z + 0.5);
    if (style.face === "water" || style.prop === "rod") {
      const water = this.nearestWater(x, z);
      if (water) {
        r.faceTarget = water;
        const dir = water.clone().sub(center).setY(0);
        const d = Math.max(1, dir.length());
        dir.normalize();
        r.waterSpot = center.clone().addScaledVector(dir, Math.min(2.8, d + 1.2));
        r.waterSpot.y = WATER_LEVEL;
      }
    } else if (style.face === "building" && fx.building) {
      r.faceTarget = this.buildingTop(fx.building)?.clone() ?? null;
    } else if (style.face === "target") {
      // A plain chat at the plaza has no named partner: turn to whoever is closest.
      fx.partner = w.target ?? this.nearestAwake(r, 4);
      r.faceTarget = fx.partner ? (this.residents.get(fx.partner)?.figure ?? null) : null;
    } else {
      const a = h * Math.PI * 2;
      r.faceTarget = center.clone().add(new Vector3(Math.sin(a) * 3, 0, Math.cos(a) * 3));
    }
  }

  private nearestAwake(r: Resident, radius: number): string | null {
    let best: string | null = null;
    let bestD = radius;
    for (const [id, o] of this.residents) {
      if (o === r || o.asleep || o.state.away) continue;
      const d = o.figure.distanceTo(r.figure);
      if (d < bestD) {
        bestD = d;
        best = id;
      }
    }
    return best;
  }

  /** Chips, sparks, steam, bees … while working; only near the camera. */
  private workEffects(id: string, r: Resident, dt: number): void {
    const style = r.workStyle;
    const fx = this.workFx.get(id);
    const impacts = r.takeImpacts();
    if (!style || !fx || r.busyWalking || r.asleep) return;
    const f = r.figure;
    const near = f.distanceTo(this.rig.view.target) < Math.max(36, this.rig.distance * 0.9);
    if (!near) return;
    const hand = r.handWorld();
    const P = this.particles;
    for (let i = 0; i < impacts; i++) {
      switch (style.fx) {
        case "chips":
          P.burst(hand, "chips", 7, { up: 2, spread: 1.6, size: 0.06 });
          break;
        case "stone":
          P.burst(hand, "stone", 7, { up: 2, spread: 1.5, size: 0.06 });
          P.burst(hand, "sparks", 3, { up: 2.5, spread: 2, size: 0.03, life: 0.35, grav: 0.4 });
          break;
        case "sparks":
          P.burst(hand, "sparks", 12, { up: 2.6, spread: 2.4, size: 0.035, life: 0.45, grav: 0.5 });
          break;
        case "straw":
          P.burst(new Vector3(hand.x, f.y + 0.25, hand.z), "straw", 6, { up: 1.4, spread: 1.2, size: 0.05 });
          break;
        case "leaves":
          P.burst(new Vector3(hand.x, f.y + 0.15, hand.z), "leaves", 5, { up: 1.5, spread: 1, size: 0.05 });
          break;
        case "fruit":
          P.burst(new Vector3(hand.x, f.y + 1.55, hand.z), "fruit", 1, { up: 0.2, spread: 0.2, size: 0.11, life: 0.6 });
          P.burst(new Vector3(hand.x, f.y + 1.6, hand.z), "leaves", 3, {
            up: 0.4,
            spread: 0.8,
            size: 0.045,
            life: 0.9,
            grav: 0.3,
          });
          break;
        case "flecks":
          P.burst(hand, "flecks", 4, { up: 0.8, spread: 0.8, size: 0.03, life: 0.9, grav: 0.2 });
          break;
        case "dust":
          P.puff(new Vector3(f.x, f.y + 0.08, f.z), "#e2d8c3", 2, 0.08, 0.25, 1.1);
          break;
        case "coins":
          P.burst(hand, "coins", 3, { up: 1.6, spread: 0.5, size: 0.05, life: 0.6 });
          break;
        case "hearts":
          this.floaters.spawn(f, "♥", "icon", { cls: "is-heart", height: 1.5, life: 1600 });
          break;
        case "notes":
          this.floaters.spawn(f, Math.random() > 0.5 ? "♪" : "♫", "icon", { height: 1.5, life: 1800 });
          break;
        case "dots":
          this.floaters.spawn(f, "…", "icon", { cls: "is-talk", height: 1.65, life: 1400, rise: 0.3 });
          break;
        case "waves":
          this.floaters.spawn(f, "～", "icon", { height: 1.3, life: 2200, rise: 0.5 });
          break;
      }
    }
    // Continuous effects on a timer.
    fx.timer -= dt;
    if (fx.timer <= 0) {
      switch (style.fx) {
        case "bees":
          P.swarm(new Vector3(hand.x, hand.y + 0.25, hand.z), "bees", 3, 1.8);
          fx.timer = 0.45;
          break;
        case "ripples":
          if (r.waterSpot) P.ring(r.waterSpot.clone().setY(WATER_LEVEL + 0.02), "#e8f4f6", 0.55, 1.4, 0.6);
          else P.ring(new Vector3(f.x, WATER_LEVEL + 0.02, f.z), "#e8f4f6", 1.2, 1.6, 0.5);
          fx.timer = 1.6;
          break;
        case "steam":
          P.puff(new Vector3(hand.x, hand.y + 0.12, hand.z), "#f7f4ee", 1, 0.05, 0.45, 1.4);
          fx.timer = 0.32;
          break;
        case "smoke":
          P.puff(new Vector3(hand.x, hand.y + 0.05, hand.z), "#8d8780", 1, 0.08, 0.6, 1.6);
          fx.timer = 0.28;
          break;
        default:
          fx.timer = 1;
      }
    }
    if (style.chimney && fx.building) {
      fx.chimney -= dt;
      if (fx.chimney <= 0) {
        const top = this.buildingTop(fx.building);
        if (top) this.particles.puff(top.clone().add(new Vector3(0, 0.2, 0)), "#d9d3ca", 1, 0.13, 0.65, 2.4);
        fx.chimney = 0.55;
      }
    }
  }

  /**
   * An action just finished: a burst on the ground, the result popping up and the
   * building at the place answering with a puff.  `kind` is the action type.
   */
  celebrate(agentId: string, kind: string, data: Record<string, unknown> = {}): void {
    const r = this.residents.get(agentId);
    if (!r) return;
    const f = r.figure;
    if (f.distanceTo(this.rig.view.target) > Math.max(48, this.rig.distance * 1.2)) return;
    const P = this.particles;
    if (EAT_KINDS.has(kind)) {
      r.play("eat", 2400);
      P.puff(new Vector3(f.x, f.y + 1.0, f.z), "#f7f4ee", 2, 0.04, 0.4, 1);
      return;
    }
    const style = WORK[kind];
    const ground = new Vector3(f.x, f.y + 0.04, f.z);
    const social = kind === "talk" || kind === "gift" || kind === "visit";
    const trade = kind === "buy" || kind === "sell" || kind === "deliver" || kind === "contribute";
    P.ring(ground, social ? "#f4b8d0" : trade ? "#ffd65a" : "#d5f267", 1.3, 0.8);
    if (!style) return;
    const head = new Vector3(f.x, f.y + 1.25, f.z);
    if (social) {
      for (let i = 0; i < 3; i++)
        setTimeout(() => this.floaters.spawn(f, "♥", "icon", { cls: "is-heart", height: 1.4, life: 1600 }), i * 180);
      const partner = typeof data.partner === "string" ? this.residents.get(data.partner) : null;
      if (partner) P.ring(new Vector3(partner.figure.x, partner.figure.y + 0.04, partner.figure.z), "#f4b8d0", 1, 0.8);
    } else if (trade) {
      P.burst(head, "coins", 10, { up: 2.4, spread: 1.4, size: 0.06, life: 0.8 });
    } else {
      P.burst(head, "confetti", 10, { up: 2.6, spread: 1.6, size: 0.05, life: 0.9 });
    }
    if (kind === "fish" && r.waterSpot) {
      const s = r.waterSpot.clone().setY(WATER_LEVEL + 0.05);
      P.burst(s, "splash", 14, { up: 2.4, spread: 1.4, size: 0.05, life: 0.7 });
      P.ring(s, "#ffffff", 0.9, 1, 0.8);
    }
    const bid = this.workFx.get(agentId)?.building ?? this.buildingAt(r.state.x, r.state.z);
    const top = bid && style.face === "building" ? this.buildingTop(bid) : null;
    if (top) {
      P.puff(top.clone().add(new Vector3(0, 0.3, 0)), "#ffffff", 3, 0.14, 0.9, 1.4);
      P.burst(top.clone().add(new Vector3(0, 0.4, 0)), "confetti", 8, { up: 2, spread: 2, size: 0.07, life: 1 });
    }
  }

  /** Something could not be done: a little head shake. */
  react(agentId: string, what: "blocked"): void {
    const r = this.residents.get(agentId);
    if (!r || what !== "blocked") return;
    r.play("shake", 900);
    this.floaters.spawn(r.figure, "?", "icon", { cls: "is-warn", height: 1.5, life: 1300, rise: 0.4 });
  }

  select(id: string | null): void {
    this.selected = id;
    for (const [rid, r] of this.residents) r.selected = rid === id;
  }

  follow(id: string | null): void {
    if (!id) {
      this.rig.setFollow(null);
      return;
    }
    this.rig.setFollow(() => this.residents.get(id)?.position ?? null);
    this.rig.flyTo({ distance: Math.min(this.rig.distance, 30) }, 1.0);
  }

  focusTile(x: number, z: number, distance = 28): void {
    this.rig.setFollow(null);
    this.rig.flyTo({ target: new Vector3(x + 0.5, 0, z + 0.5), distance }, 1.4);
  }

  residentScreen(id: string): { x: number; y: number } | null {
    const r = this.residents.get(id);
    if (!r) return null;
    const p = r.position
      .clone()
      .add(new Vector3(0, 1.2, 0))
      .project(this.rig.camera);
    const rect = this.renderer.domElement.getBoundingClientRect();
    return { x: rect.left + ((p.x + 1) / 2) * rect.width, y: rect.top + ((1 - p.y) / 2) * rect.height };
  }

  /** Opening shot: sweep from high above into the town. */
  intro(): void {
    const v = this.rig.view;
    v.distance = 150;
    v.pitch = 1.2;
    v.yaw = Math.PI * 0.1;
    this.rig.flyTo({ distance: 62, pitch: 0.88, yaw: Math.PI / 4 }, 3.6);
  }

  setReplay(on: boolean): void {
    this.container.classList.toggle("w3-replay", on);
  }

  // --- static extras ------------------------------------------------------------------
  private buildMarketDay(): void {
    const B = new Builder(materials());
    const pz = this.grid.map.places.plaza;
    const cloth = ["clothRed", "clothOchre", "clothBlue", "clothGreen", "clothWhite", "clothIndigo"];
    let i = 0;
    for (const dx of [-3.6, -1.8, 1.8, 3.6])
      for (const dz of [-2.6, 2.4]) stall(B, pz.x + 0.5 + dx, pz.z + 0.5 + dz, cloth[i++ % cloth.length]);
    B.build(this.marketStalls);
    this.marketStalls.visible = false;
  }

  private buildRiverLanterns(): void {
    const mat = materials().lantern;
    const geo = new SphereGeometry(0.11, 8, 6);
    const path = this.grid.map.river.path;
    for (let i = 0; i < 40; i++) {
      const [x, z] = path[(i * 7) % path.length];
      const m = new Mesh(geo, mat);
      m.position.set(x + (i % 3) * 0.5 - 0.5, WATER_LEVEL + 0.1, z + (i % 5) * 0.2);
      m.userData.phase = i * 0.37;
      this.riverLanterns.add(m);
    }
    this.riverLanterns.visible = false;
  }

  /** Fire: flickering embers, smoke and sparks on the roof of the burning building. */
  private placeFire(): void {
    const pid = this.state.firePlace;
    const place = pid ? this.grid.map.places[pid] : null;
    const top = place?.building ? this.buildingTop(place.building) : null;
    this.events.set({ fireAt: top ? top.clone() : null });
  }

  private buildLabels(): void {
    for (const [id, p] of Object.entries(this.grid.map.places)) {
      const el = document.createElement("div");
      el.className = "w3-place";
      el.textContent = p.name;
      el.dataset.place = id;
      const obj = new CSS2DObject(el);
      const b = p.building ? this.grid.map.buildings.find((x) => x.id === p.building) : null;
      obj.position.set(b ? b.x + b.w / 2 : p.x + 0.5, b ? 3.6 : 1.6, b ? b.z + b.d / 2 : p.z + 0.5);
      this.scene.add(obj);
      this.placeLabels.push({ obj, kind: "place" });
    }
    for (const d of this.grid.map.districts) {
      const el = document.createElement("div");
      el.className = "w3-district";
      el.textContent = d.name;
      const obj = new CSS2DObject(el);
      obj.position.set(d.label[0], 2, d.label[1]);
      this.scene.add(obj);
      this.placeLabels.push({ obj, kind: "district" });
    }
  }

  /** Night bloom: single-sample HDR + FXAA avoids costly multisample resolves; half-resolution glow. */
  private setupComposer(): void {
    const size = new Vector2();
    this.renderer.getSize(size);
    const target = new WebGLRenderTarget(size.x, size.y, { type: HalfFloatType, samples: 0 });
    this.composer = new EffectComposer(this.renderer, target);
    this.composer.addPass(new RenderPass(this.scene, this.rig.camera));
    const bloom = new UnrealBloomPass(new Vector2(size.x / 2, size.y / 2), 0.35, 0.6, 0.86);
    const setSize = bloom.setSize.bind(bloom);
    bloom.setSize = (w: number, h: number) => setSize(Math.max(1, w / 2), Math.max(1, h / 2));
    this.bloom = bloom;
    this.composer.addPass(bloom);
    this.composer.addPass(new OutputPass());
    this.fxaa = new ShaderPass(FXAAShader);
    this.composer.addPass(this.fxaa);
  }

  private disposeComposer(): void {
    if (!this.composer) return;
    for (const pass of this.composer.passes) pass.dispose();
    this.composer.dispose();
    this.composer = null;
    this.bloom = null;
    this.fxaa = null;
  }

  /** Switch tier at runtime (antialiasing takes effect on the next page load). */
  setQuality(q: Quality): void {
    if (q === this.quality) return;
    this.quality = q;
    const tier = TIERS[q];
    this.dpr = Math.min(window.devicePixelRatio, tier.dpr);
    this.renderer.setPixelRatio(this.dpr);
    const hadShadows = this.renderer.shadowMap.enabled;
    this.renderer.shadowMap.enabled = tier.shadows > 0;
    this.lighting.setShadowSize(tier.shadows);
    if (hadShadows !== this.renderer.shadowMap.enabled)
      this.scene.traverse((o) => {
        const m = (o as Mesh).material;
        if (m) for (const x of Array.isArray(m) ? m : [m]) x.needsUpdate = true;
      });
    if (tier.bloom && !this.composer) this.setupComposer();
    if (!tier.bloom && this.composer) {
      this.disposeComposer();
      this.composer = null;
      this.bloom = null;
    }
    this.shadowDirty = true;
    this.frameTimes = [];
    this.resize();
  }

  get currentQuality(): Quality {
    return this.quality;
  }

  /**
   * If frames keep missing the display rate, render fewer pixels (never below 1x).
   * Resolution is the cost that scales with screen size; models and effects stay.
   */
  private govern(now: number): void {
    if (this.lastFrameAt) this.frameTimes.push(now - this.lastFrameAt);
    this.lastFrameAt = now;
    if (this.frameTimes.length < 120) return;
    const sorted = [...this.frameTimes].sort((a, b) => a - b);
    this.frameTimes = [];
    const p75 = sorted[Math.floor(sorted.length * 0.75)];
    if (p75 > 21 && this.dpr > 1 && document.visibilityState === "visible") {
      this.dpr = Math.max(1, this.dpr - 0.25);
      this.renderer.setPixelRatio(this.dpr);
      this.resize();
    }
  }

  // --- input -----------------------------------------------------------------------
  private pickAt(clientX: number, clientY: number): Pick | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1,
    );
    this.raycaster.setFromCamera(ndc, this.rig.camera);
    const targets: Object3D[] = [this.residentRoot, this.buildingRoot, this.terrain.ground];
    const hits = this.raycaster.intersectObjects(targets, true);
    const screen = { x: clientX, y: clientY };
    for (const h of hits) {
      let o: Object3D | null = h.object;
      while (o && !o.userData.pick) o = o.parent;
      const info = o?.userData.pick;
      if (!info) continue;
      if (info.type === "agent") return { type: "agent", id: info.id, point: h.point, screen };
      if (info.type === "building") return { type: "building", id: info.id, place: info.place, point: h.point, screen };
      if (info.type === "ground") {
        const place = this.grid.placeNear(h.point.x - 0.5, h.point.z - 0.5, 2.2);
        return place ? { type: "place", place, point: h.point, screen } : { type: "ground", point: h.point, screen };
      }
    }
    return null;
  }

  private bindPointer(): void {
    const el = this.renderer.domElement;
    el.addEventListener("pointerdown", (e) => (this.down = { x: e.clientX, y: e.clientY }));
    el.addEventListener("pointerup", (e) => {
      if (!this.down || e.button !== 0) return;
      const moved = Math.hypot(e.clientX - this.down.x, e.clientY - this.down.y);
      this.down = null;
      if (moved > 5) return;
      const hit = this.pickAt(e.clientX, e.clientY);
      if (hit) this.onPick?.(hit);
    });
    el.addEventListener("dblclick", (e) => {
      const hit = this.pickAt(e.clientX, e.clientY);
      if (hit?.type === "agent" && hit.id) this.follow(hit.id);
      else if (hit?.point)
        this.rig.flyTo(
          { target: new Vector3(hit.point.x, 0, hit.point.z), distance: Math.max(22, this.rig.distance * 0.6) },
          0.9,
        );
    });
    el.addEventListener("pointermove", (e) => {
      const now = performance.now();
      if (now - this.hoverAt < 60 || this.down) return;
      this.hoverAt = now;
      const hit = this.pickAt(e.clientX, e.clientY);
      const id = hit?.type === "agent" ? hit.id : null;
      for (const [rid, r] of this.residents) r.hovered = rid === id;
      el.style.cursor = hit && hit.type !== "ground" ? "pointer" : "";
      this.onHover?.(hit && hit.type !== "ground" ? hit : null);
    });
  }

  // --- loop --------------------------------------------------------------------------
  private resize(): void {
    const w = this.container.clientWidth || 1;
    const h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h);
    this.labels.setSize(w, h);
    if (this.composer) {
      this.composer.setPixelRatio(this.dpr);
      this.composer.setSize(w, h);
    }
    this.fxaa?.uniforms.resolution.value.set(1 / (w * this.dpr), 1 / (h * this.dpr));
    this.rig.resize(w, h);
  }

  private loop = (): void => {
    if (this.disposed) return;
    this.frame = requestAnimationFrame(this.loop);
    this.clock.update();
    const dt = Math.min(0.1, this.clock.getDelta());
    const time = this.clock.getElapsed();
    const st = this.state;
    const now = performance.now();
    this.govern(now);
    const elapsed = (now - this.stateAt) / 1000;
    const minute =
      st.minute +
      (st.paused ? 0 : Math.min(0.999, this.stateProgress + elapsed / Math.max(0.2, st.tickSeconds))) *
        (st.minutesPerTick ?? 10);
    this.rig.update(dt);
    this.lighting.apply(minute, st.weather, st.season, time, !!st.projects.lantern_street?.done);
    this.renderer.toneMappingExposure = this.lighting.exposure;
    const night = this.lighting.night;
    this.lightPools.update(night, !!st.projects.lantern_street?.done);
    if (this.bloom) this.bloom.strength = night * 0.6;
    const u = this.water.material.uniforms;
    u.night.value = night;
    u.glowStrength.value = night * 1.1;
    u.rain.value = st.weather === "rain" || st.weather === "storm" ? 1 : 0;
    u.sunDir.value.copy(this.lighting.sunDir);
    u.sky.value.copy(this.lighting.fog.color).lerp(WATER_SKY, 0.35 * (1 - night));
    u.sunColor.value.copy(this.lighting.sun.color);
    u.deep.value.copy(WATER_DEEP).lerp(WATER_DEEP_NIGHT, night * 0.85);
    u.shallow.value.copy(WATER_SHALLOW).lerp(WATER_SHALLOW_NIGHT, night * 0.85);

    this.water.update(time);
    this.terrain.update(time);
    this.veg.update(time);
    this.fields.update(time);
    this.atmosphere.update(time);
    this.fx.set(st.weather, st.season, this.lighting.night);
    const hour = minute / 60;
    const cooking = (hour > 6 && hour < 9) || (hour > 11 && hour < 13) || (hour > 17 && hour < 19.5);
    this.fx.update(dt, time, this.rig.view.target, cooking);
    this.riverLanterns.visible = st.festival && this.lighting.night > 0.4;
    if (this.riverLanterns.visible) {
      for (const m of this.riverLanterns.children) {
        m.position.z += dt * 0.15;
        if (m.position.z > this.grid.h) m.position.z = 0;
        m.position.y = WATER_LEVEL + 0.1 + Math.sin(time * 2 + m.userData.phase) * 0.02;
      }
    }
    const showNames = this.rig.distance < 30;
    const stride = st.strideSeconds ?? st.tickSeconds;
    const tickNow =
      st.tick + (st.paused ? 0 : Math.min(0.999, this.stateProgress + elapsed / Math.max(0.2, st.tickSeconds)));
    for (const [id, r] of this.residents) {
      this.prepareWork(id, r);
      r.update(dt, time, stride, tickNow);
      r.setTagVisible(showNames);
      this.workEffects(id, r, dt);
    }
    this.events.update(
      dt,
      time,
      this.particles,
      (p) => p.distanceTo(this.rig.view.target) < Math.max(40, this.rig.distance),
    );
    this.water.mesh.position.y = this.events.rise;
    this.particles.update(dt, time);
    for (const l of this.placeLabels)
      l.obj.visible = l.kind === "place" ? this.rig.distance < 72 && this.rig.distance > 16 : this.rig.distance >= 72;
    const sel = this.selected ? this.residents.get(this.selected) : null;
    this.ring.visible = !!sel;
    if (sel) {
      this.ring.position.set(sel.position.x, sel.position.y + 0.03, sel.position.z);
      this.ring.scale.setScalar(1 + Math.sin(time * 4) * 0.08);
    }
    this.floaters.update();
    this.routeGuide.update(this.opts.me ? this.residents.get(this.opts.me) : undefined);
    if (this.renderer.shadowMap.enabled) {
      const sun = this.lighting.sunDir;
      if (this.shadowDirty || sun.angleTo(this.shadowSun) > 0.004) {
        this.shadowSun.copy(sun);
        this.shadowDirty = false;
        this.renderer.shadowMap.needsUpdate = true;
      }
    }
    // Bloom only matters for lamps and windows; in daylight render straight to the screen.
    if (this.composer && night > 0.05) this.composer.render();
    else this.renderer.render(this.scene, this.rig.camera);
    this.labels.render(this.scene, this.rig.camera);
  };

  /** Data URL of the current frame (used by tests and the share button). */
  snapshot(): string {
    // The drawing buffer is not preserved between frames, so draw one now and read it at once.
    if (this.composer && this.lighting.night > 0.05) this.composer.render();
    else this.renderer.render(this.scene, this.rig.camera);
    return this.renderer.domElement.toDataURL("image/png");
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.resizer.disconnect();
    this.rig.dispose();
    this.lightPools.dispose();
    this.routeGuide.dispose();
    this.particles.dispose();
    this.events.dispose();
    this.disposeComposer();
    this.scene.traverse((o) => {
      const mesh = o as Mesh;
      if (mesh.geometry) mesh.geometry.dispose();
    });
    this.renderer.dispose();
    this.renderer.domElement.remove();
    this.labels.domElement.remove();
    for (const r of this.residents.values()) r.dispose();
  }
}

/** Residents: small round figures that walk the server's paths, work, chat and sleep. */
import {
  BoxGeometry,
  BufferGeometry,
  CircleGeometry,
  Color,
  ConeGeometry,
  CylinderGeometry,
  Group,
  Line,
  LineBasicMaterial,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  RingGeometry,
  SphereGeometry,
  Vector3,
} from "three";
import { CSS2DObject } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { Terrain, WATER_LEVEL } from "./terrain";
import { makeProp, Pose, WORK, WorkStyle } from "./work";

export interface WorkView {
  kind: string;
  start: number;
  until: number;
  target: string | null;
}

export interface ResidentView {
  id: string;
  name: string;
  kind: string;
  color: string;
  job: string | null;
  x: number;
  z: number;
  path: [number, number][];
  task: string | null;
  /** The on-the-spot phase of the current action (null while walking or idle). */
  work?: WorkView | null;
  activity: string;
  bubble: { text: string; until: number } | null;
  sleeping: string | null;
  away?: boolean;
}

const SKIN = new MeshStandardMaterial({ color: "#f0cfb0", roughness: 0.8 });
const HAIR = new MeshStandardMaterial({ color: "#2a2320", roughness: 0.9 });
const HAT = new MeshStandardMaterial({ color: "#d8b96a", roughness: 0.9, flatShading: true });
const PANTS = new MeshStandardMaterial({ color: "#3d3a38", roughness: 0.9 });
const SHADOW = new MeshBasicMaterial({ color: "#000000", transparent: true, opacity: 0.22, depthWrite: false });
const HAT_JOBS = new Set(["farm", "harvest_veg", "harvest_flax", "fish", "gather", "gather_honey", "forage"]);
const RING_SEGMENTS = 48;

const geo = {
  leg: new BoxGeometry(0.1, 0.32, 0.11).translate(0, -0.16, 0),
  arm: new CylinderGeometry(0.045, 0.04, 0.3, 6).translate(0, -0.15, 0),
  torso: new CylinderGeometry(0.15, 0.21, 0.44, 8),
  head: new SphereGeometry(0.16, 12, 10),
  hair: new SphereGeometry(0.168, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2),
  hat: new ConeGeometry(0.3, 0.16, 10),
  shadow: new CircleGeometry(0.28, 16).rotateX(-Math.PI / 2),
  marker: new ConeGeometry(0.11, 0.22, 4),
  bobber: new SphereGeometry(0.05, 8, 6),
  workRing: new RingGeometry(0.46, 0.56, RING_SEGMENTS, 1, -Math.PI / 2, Math.PI * 2).rotateX(-Math.PI / 2),
  workTrack: new RingGeometry(0.46, 0.56, RING_SEGMENTS).rotateX(-Math.PI / 2),
};
const BOBBER = new MeshBasicMaterial({ color: "#d0402b" });
const LINE = new LineBasicMaterial({ color: "#f4f1e8", transparent: true, opacity: 0.7 });
const RING_FILL = new MeshBasicMaterial({ color: "#d5f267", transparent: true, opacity: 0.95, depthWrite: false });
const RING_TRACK = new MeshBasicMaterial({ color: "#161616", transparent: true, opacity: 0.28, depthWrite: false });

/** Target joint angles for one frame; the figure eases towards them. */
interface Joints {
  armLx: number;
  armLz: number;
  armRx: number;
  armRz: number;
  legLx: number;
  legRx: number;
  y: number;
  lean: number;
  turn: number;
  head: number;
}

const REST: Joints = { armLx: 0, armLz: 0, armRx: 0, armRz: 0, legLx: 0, legRx: 0, y: 0, lean: 0, turn: 0, head: 0 };

export class Resident {
  readonly root = new Group();
  /** Holds the figure; shifted a little while working so several people at one spot don't overlap. */
  private holder = new Group();
  private body = new Group();
  private legL = new Group();
  private legR = new Group();
  private armL = new Group();
  private armR = new Group();
  private headGroup = new Group();
  private handR = new Group();
  private handL = new Group();
  private marker: Mesh | null = null;
  private tag: CSS2DObject;
  private tagEl: HTMLDivElement;
  private progEl: HTMLElement;
  private bubbleEl: HTMLDivElement;
  private bubble: CSS2DObject;
  private trail: Vector3[] = [];
  private lastPath: [number, number][] = [];
  private walkPhase = Math.random() * 6;
  private heading = 0;
  private walkSpeed = 2;
  private delta = new Vector3();
  private lastBubbleKey = "";
  private bubbleUntil = 0;
  // --- work presentation ---
  private style: WorkStyle | null = null;
  private styleKind = "";
  private propR: Group | null = null;
  private propL: Group | null = null;
  private workKey = "";
  private workSeen = 0;
  private progressShown = -1;
  private transient: { pose: Pose; until: number } | null = null;
  private spot = new Vector3();
  private spotNow = new Vector3();
  private strollAngle = Math.random() * 6;
  private lastStrike = 0;
  private impacts = 0;
  private rodLine: Line | null = null;
  private bobber: Mesh | null = null;
  private ring: Mesh | null = null;
  private ringTrack: Mesh | null = null;
  /** Where to look while working (set by the town each frame). */
  faceTarget: Vector3 | null = null;
  /** Spot in the water for a fishing line, if any. */
  waterSpot: Vector3 | null = null;
  /** 0-1 progress of the current work phase, or -1. */
  progress = -1;
  state: ResidentView;
  selected = false;
  hovered = false;

  constructor(
    view: ResidentView,
    private terrain: Terrain,
    readonly isMe: boolean,
  ) {
    this.state = view;
    const cloth = new MeshStandardMaterial({ color: new Color(view.color), roughness: 0.85 });
    this.legL.position.set(-0.06, 0.34, 0);
    this.legR.position.set(0.06, 0.34, 0);
    this.legL.add(new Mesh(geo.leg, PANTS));
    this.legR.add(new Mesh(geo.leg, PANTS));
    const torso = new Mesh(geo.torso, cloth);
    torso.position.y = 0.56;
    this.armL.position.set(-0.2, 0.74, 0);
    this.armR.position.set(0.2, 0.74, 0);
    this.armL.add(new Mesh(geo.arm, cloth), this.handL);
    this.armR.add(new Mesh(geo.arm, cloth), this.handR);
    this.handL.position.y = -0.3;
    this.handR.position.y = -0.3;
    const head = new Mesh(geo.head, SKIN);
    const hair = new Mesh(geo.hair, HAIR);
    hair.position.y = 0.01;
    hair.rotation.x = -0.25;
    this.headGroup.position.y = 0.94;
    this.headGroup.add(head, hair);
    this.body.rotation.order = "YXZ";
    this.body.add(this.legL, this.legR, torso, this.armL, this.armR, this.headGroup);
    if (view.kind === "npc" && view.job && HAT_JOBS.has(view.job)) {
      const hat = new Mesh(geo.hat, HAT);
      hat.position.y = 0.16;
      this.headGroup.add(hat);
    }
    this.body.traverse((o) => {
      if (o instanceof Mesh) {
        // Residents move every frame; the cached sun shadow map skips them and the
        // soft disc under their feet does the job.
        o.castShadow = false;
        o.userData.pick = { type: "agent", id: view.id };
      }
    });
    const shadow = new Mesh(geo.shadow, SHADOW);
    shadow.position.y = 0.015;
    shadow.renderOrder = 2;
    this.holder.add(this.body, shadow);
    this.root.add(this.holder);
    if (isMe) {
      this.marker = new Mesh(geo.marker, new MeshBasicMaterial({ color: "#C0392B" }));
      this.marker.rotation.x = Math.PI;
      this.marker.position.y = 1.55;
      this.holder.add(this.marker);
      // A ground ring that fills up while the player's resident works.
      this.ringTrack = new Mesh(geo.workTrack, RING_TRACK);
      this.ring = new Mesh(geo.workRing.clone(), RING_FILL);
      for (const m of [this.ringTrack, this.ring]) {
        m.position.y = 0.03;
        m.renderOrder = 3;
        m.visible = false;
        this.holder.add(m);
      }
    }
    this.tagEl = document.createElement("div");
    this.tagEl.className = "w3-tag" + (view.kind === "player" ? " is-player" : "") + (isMe ? " is-me" : "");
    const dot = document.createElement("i");
    dot.style.background = /^#[0-9a-fA-F]{6}$/.test(view.color) ? view.color : "#888";
    this.progEl = document.createElement("b");
    this.progEl.className = "w3-prog";
    const name = document.createElement("span");
    name.textContent = view.name;
    this.tagEl.append(dot, this.progEl, name);
    this.tag = new CSS2DObject(this.tagEl);
    this.tag.position.set(0, 1.42, 0);
    // The renderer positions the outer element with a CSS transform, so the
    // pop/float animations live on an inner element and never fight it.
    const anchor = document.createElement("div");
    anchor.className = "w3-anchor";
    this.bubbleEl = document.createElement("div");
    this.bubbleEl.className = "w3-bubble";
    anchor.append(this.bubbleEl);
    this.bubble = new CSS2DObject(anchor);
    this.bubble.position.set(0, 1.85, 0);
    this.bubble.visible = false;
    this.holder.add(this.tag, this.bubble);
    this.root.userData.pick = { type: "agent", id: view.id };
    const p = this.tileToWorld(view.x, view.z);
    this.root.position.copy(p);
    this.lastPath = view.path;
    this.trail = view.path.map(([x, z]) => this.tileToWorld(x, z));
    this.apply(view, 0);
  }

  private tileToWorld(x: number, z: number): Vector3 {
    const wx = x + 0.5;
    const wz = z + 0.5;
    return new Vector3(wx, this.terrain.walkHeightAt(wx, wz), wz);
  }

  /** New authoritative state from the server. */
  apply(view: ResidentView, tick: number): void {
    const prev = this.state;
    this.state = view;
    const moved = prev.x !== view.x || prev.z !== view.z;
    const changed =
      this.lastPath.length !== view.path.length ||
      this.lastPath.some((p, i) => !view.path[i] || p[0] !== view.path[i][0] || p[1] !== view.path[i][1]);
    if (moved || changed) {
      const passed = this.lastPath.findIndex(([x, z]) => x === view.x && z === view.z);
      const suffix = passed >= 0 ? this.lastPath.slice(passed + 1) : this.lastPath;
      const continuing =
        (!moved || passed >= 0) &&
        suffix.length === view.path.length &&
        suffix.every((p, i) => p[0] === view.path[i][0] && p[1] === view.path[i][1]);
      if (!continuing) {
        const anchor = this.tileToWorld(view.x, view.z);
        if (Math.hypot(view.x - prev.x, view.z - prev.z) > 14 && passed < 0) this.root.position.copy(anchor); // explicit relocation / historical scrub
        this.trail = view.path.map(([x, z]) => this.tileToWorld(x, z));
        // Re-route at the current authoritative tile, without cutting a blocked corner.
        const next = this.trail[0];
        const dx = next ? next.x - anchor.x : 0,
          dz = next ? next.z - anchor.z : 0;
        const px = this.root.position.x - anchor.x,
          pz = this.root.position.z - anchor.z;
        const dot = px * dx + pz * dz;
        const onFirstSegment = !!next && Math.abs(px * dz - pz * dx) < 0.025 && dot >= 0 && dot <= dx * dx + dz * dz;
        if (!onFirstSegment && this.root.position.distanceTo(anchor) > 0.025) this.trail.unshift(anchor);
      }
      // Normal position packets only acknowledge progress along the SAME route.
      // They must not restart interpolation or append duplicate waypoints.
    }
    this.lastPath = view.path;
    this.setStyle(view.work && view.path.length === 0 ? view.work.kind : "");
    const asleep = !!view.sleeping;
    this.body.visible = !asleep;
    const bubbleKey = view.bubble ? `${view.bubble.until}:${view.bubble.text}` : "";
    if (view.bubble && view.bubble.until > tick && bubbleKey !== this.lastBubbleKey) {
      this.lastBubbleKey = bubbleKey;
      this.bubbleEl.textContent = view.bubble.text;
      this.bubble.visible = true;
      this.bubbleUntil = performance.now() + 6000;
    } else if (asleep) {
      this.bubbleUntil = 0;
      this.bubbleEl.textContent = "Zzz";
      this.bubbleEl.classList.add("is-sleep");
      this.bubble.visible = true;
    } else {
      this.bubbleEl.classList.remove("is-sleep");
      if (performance.now() > this.bubbleUntil) this.bubble.visible = false;
    }
  }

  /** Swap tools when the action changes. */
  private setStyle(kind: string): void {
    if (kind === this.styleKind) return;
    this.styleKind = kind;
    this.style = kind ? (WORK[kind] ?? null) : null;
    for (const p of [this.propR, this.propL]) p?.removeFromParent();
    this.propR = this.propL = null;
    if (this.style?.prop) {
      this.propR = makeProp(this.style.prop);
      this.handR.add(this.propR);
    }
    if (this.style?.left) {
      this.propL = makeProp(this.style.left);
      this.handL.add(this.propL);
    }
    this.bobber?.removeFromParent();
    if (this.rodLine) {
      this.rodLine.removeFromParent();
      this.rodLine.geometry.dispose();
    }
    this.bobber = null;
    this.rodLine = null;
    if (this.style?.prop === "rod") {
      this.bobber = new Mesh(geo.bobber, BOBBER);
      this.rodLine = new Line(new BufferGeometry().setFromPoints([new Vector3(), new Vector3()]), LINE);
      this.rodLine.frustumCulled = false;
      this.root.parent?.add(this.bobber, this.rodLine);
    }
    this.progEl.textContent = this.style?.sign ?? "";
    this.tagEl.classList.toggle("is-working", !!this.style);
    this.progressShown = -1;
    if (!this.style) this.progress = -1;
  }

  /** A short one-off animation (eating, shaking the head …). */
  play(pose: Pose, ms: number): void {
    this.transient = { pose, until: performance.now() + ms };
  }

  /** Turn to look at someone (when standing still and not busy with work). */
  turnTowards(p: Vector3): void {
    if (this.trail.length || this.style) return;
    const f = this.figure;
    const dx = p.x - f.x,
      dz = p.z - f.z;
    if (dx * dx + dz * dz > 0.01) this.heading = Math.atan2(dx, dz);
  }

  /** Visual offset from the server tile while working (several people at one spot). */
  setSpot(x: number, z: number): void {
    this.spot.set(x, 0, z);
  }

  say(text: string, ms = 5000): void {
    this.bubbleEl.classList.remove("is-sleep");
    this.bubbleEl.textContent = text;
    this.bubble.visible = true;
    this.bubbleUntil = performance.now() + ms;
  }

  setTagVisible(v: boolean): void {
    this.tag.visible = v || this.selected || this.hovered || this.marker !== null;
    this.tagEl.classList.toggle("is-selected", this.selected);
  }

  /** World position of the figure (including the working offset). */
  get position(): Vector3 {
    return this.root.position;
  }

  /** Where the figure is drawn right now. */
  get figure(): Vector3 {
    return this.root.position.clone().add(this.holder.position);
  }

  /** Tip of the tool / the hands, in world space (for particles). */
  handWorld(out = new Vector3()): Vector3 {
    const tip = this.propR?.userData.tip as Vector3 | undefined;
    if (this.propR && !tip) {
      // The far end of the tool's bounding box is a good guess for the "business end".
      return this.propR.localToWorld(out.set(0, 0, 0.45));
    }
    return this.handR.localToWorld(out.set(0, 0, 0.1));
  }

  get workStyle(): WorkStyle | null {
    return this.style;
  }

  get workKind(): string {
    return this.styleKind;
  }

  get asleep(): boolean {
    return !!this.state.sleeping;
  }

  get busyWalking(): boolean {
    return this.trail.length > 0;
  }

  /** Number of tool strikes since the last call (for chips and sparks). */
  takeImpacts(): number {
    const n = this.impacts;
    this.impacts = 0;
    return n;
  }

  get remainingRoute(): readonly Vector3[] {
    return this.trail;
  }

  update(dt: number, time: number, tickSeconds: number, tickNow = 0): void {
    if (!this.state.sleeping && performance.now() > this.bubbleUntil) this.bubble.visible = false;
    // Follow the confirmed route continuously, with at most two tiles of visual anticipation.
    // This absorbs packet jitter; rewards and arrival remain exclusively server-authoritative.
    let moving = false;
    if (this.trail.length && this.trail.length >= this.state.path.length - 1) {
      const lag = Math.max(0, this.trail.length - this.state.path.length - 1);
      const desired = (1 / Math.max(0.1, tickSeconds)) * (1 + Math.min(0.5, lag * 0.18));
      this.walkSpeed += (desired - this.walkSpeed) * (1 - Math.exp(-dt * 4));
      let step = this.walkSpeed * dt;
      while (step > 0 && this.trail.length) {
        const target = this.trail[0];
        const d = this.delta.copy(target).sub(this.root.position);
        d.y = 0;
        const len = d.length();
        if (len <= step) {
          this.root.position.x = target.x;
          this.root.position.z = target.z;
          this.trail.shift();
          step -= len;
        } else {
          d.multiplyScalar(step / len);
          this.root.position.add(d);
          step = 0;
        }
        if (len > 0.001) this.heading = Math.atan2(d.x, d.z);
        moving = true;
      }
      this.root.position.y = this.terrain.walkHeightAt(this.root.position.x, this.root.position.z);
    }

    // --- working offset: drift to a free spot next to the tile, back when leaving ---
    const working = !moving && !!this.style && !this.state.sleeping;
    const want = working ? this.spot : this.delta.set(0, 0, 0);
    this.spotNow.lerp(want, 1 - Math.exp(-dt * (working ? 3 : 8)));
    let stroll = false;
    if (working && this.style?.pose === "stroll") {
      this.strollAngle += dt * 0.55;
      this.holder.position.set(
        this.spotNow.x + Math.cos(this.strollAngle) * 0.9,
        0,
        this.spotNow.z + Math.sin(this.strollAngle) * 0.9,
      );
      this.heading = Math.atan2(-Math.sin(this.strollAngle), Math.cos(this.strollAngle));
      stroll = true;
    } else {
      this.holder.position.set(this.spotNow.x, 0, this.spotNow.z);
    }
    if (this.spotNow.lengthSq() > 1e-4 || stroll) {
      const gx = this.root.position.x + this.holder.position.x,
        gz = this.root.position.z + this.holder.position.z;
      this.holder.position.y = this.terrain.walkHeightAt(gx, gz) - this.root.position.y;
    }

    // --- facing ---
    if (working && this.faceTarget && !stroll) {
      const f = this.figure;
      const dx = this.faceTarget.x - f.x,
        dz = this.faceTarget.z - f.z;
      if (dx * dx + dz * dz > 0.01) this.heading = Math.atan2(dx, dz);
    }
    let diff = this.heading - this.body.rotation.y;
    diff = Math.atan2(Math.sin(diff), Math.cos(diff));
    this.body.rotation.y += diff * Math.min(1, dt * 10);

    // --- progress (measured from when this client first saw the phase) ---
    const w = this.state.work;
    if (working && w && tickNow > 0) {
      const key = `${w.kind}:${w.start}:${w.until}`;
      if (key !== this.workKey) {
        this.workKey = key;
        this.workSeen = Math.max(w.start, Math.min(tickNow, w.until - 0.25));
      }
      this.progress = Math.max(0, Math.min(1, (tickNow - this.workSeen) / Math.max(0.25, w.until - this.workSeen)));
    } else if (!working) {
      this.progress = -1;
      this.workKey = "";
    }
    this.showProgress();

    // --- pose ---
    const now = performance.now();
    if (this.transient && now > this.transient.until) this.transient = null;
    const j = { ...REST };
    if (moving || stroll) {
      this.walkPhase += dt * (stroll ? 6 : 11);
      const s = Math.sin(this.walkPhase);
      j.legLx = s * (stroll ? 0.4 : 0.6);
      j.legRx = -j.legLx;
      j.armLx = -s * 0.5;
      j.armRx = s * 0.5;
      j.y = Math.abs(Math.cos(this.walkPhase)) * 0.04;
    } else if (this.transient) {
      this.posed(this.transient.pose, time, j);
    } else if (working && this.style) {
      this.posed(this.style.pose, time, j);
    } else {
      // Standing about: breathe, and now and then look around.
      j.y = Math.sin(time * 2 + this.walkPhase) * 0.012;
      const look = Math.sin(time * 0.37 + this.walkPhase * 3);
      j.head = Math.abs(look) > 0.6 ? Math.sign(look) * 0.5 * (Math.abs(look) - 0.6) * 2.5 : 0;
    }
    const k = 1 - Math.exp(-dt * 16);
    this.armL.rotation.x += (j.armLx - this.armL.rotation.x) * k;
    this.armL.rotation.z += (j.armLz - this.armL.rotation.z) * k;
    this.armR.rotation.x += (j.armRx - this.armR.rotation.x) * k;
    this.armR.rotation.z += (j.armRz - this.armR.rotation.z) * k;
    this.legL.rotation.x += (j.legLx - this.legL.rotation.x) * k;
    this.legR.rotation.x += (j.legRx - this.legR.rotation.x) * k;
    this.body.position.y += (j.y - this.body.position.y) * k;
    this.body.rotation.x += (j.lean - this.body.rotation.x) * k;
    this.body.rotation.z += (j.turn - this.body.rotation.z) * k;
    this.headGroup.rotation.y += (j.head - this.headGroup.rotation.y) * k;

    this.updateRod(time, working);
    if (this.marker) {
      this.marker.position.y = 1.55 + Math.sin(time * 3) * 0.06 + (this.body.position.y < -0.1 ? -0.25 : 0);
      this.marker.rotation.y = time * 1.5;
    }
  }

  /** Joint targets for each pose.  `t` is seconds; strokes register impacts for particles. */
  private posed(pose: Pose, t: number, j: Joints): void {
    const ph = t + this.walkPhase;
    switch (pose) {
      case "swing": {
        // Slow wind-up, fast strike: a sawtooth eased at both ends.
        const c = (ph * 0.9) % 1;
        const up = c < 0.7 ? c / 0.7 : 1 - (c - 0.7) / 0.3;
        j.armRx = -0.45 - up * 2.4;
        j.armLx = -0.35 - up * 2.1;
        j.armLz = 0.25;
        j.armRz = -0.15;
        j.lean = 0.25 - up * 0.2;
        this.strike(c > 0.92, ph);
        break;
      }
      case "hammer": {
        const c = (ph * 1.6) % 1;
        const up = c < 0.6 ? c / 0.6 : 1 - (c - 0.6) / 0.4;
        j.armRx = -0.7 - up * 1.1;
        j.armLx = -0.9;
        j.armLz = 0.35;
        j.lean = 0.3;
        this.strike(c > 0.9, ph);
        break;
      }
      case "reap": {
        const s = Math.sin(ph * 3.2);
        j.lean = 0.45;
        j.y = -0.05;
        j.armRx = -0.9;
        j.armRz = 0.2 + s * 0.6;
        j.armLx = -0.7;
        j.armLz = -0.2;
        j.legLx = -0.25;
        j.legRx = 0.2;
        this.strike(s > 0.95, ph);
        break;
      }
      case "crouch": {
        const s = Math.sin(ph * 2.6);
        j.y = -0.14;
        j.lean = 0.4;
        j.legLx = -0.7;
        j.legRx = -0.5;
        j.armRx = -0.8 + s * 0.45;
        j.armLx = -0.5;
        this.strike(s > 0.96, ph);
        break;
      }
      case "reach": {
        const s = Math.sin(ph * 2.2);
        j.armRx = -2.7 + s * 0.3;
        j.armRz = 0.15;
        j.armLx = -0.5;
        j.head = 0;
        j.lean = -0.12;
        j.y = Math.max(0, s) * 0.05;
        this.strike(s < -0.97, ph);
        break;
      }
      case "fish": {
        j.armRx = -0.75 + Math.sin(ph * 0.7) * 0.05;
        j.armLx = -0.6;
        j.armLz = 0.2;
        j.lean = 0.05;
        break;
      }
      case "knead": {
        const s = Math.sin(ph * 4);
        j.armRx = -1.05 + s * 0.3;
        j.armLx = -1.05 + s * 0.3;
        j.armRz = -0.25;
        j.armLz = 0.25;
        j.lean = 0.2 + s * 0.06;
        this.strike(s > 0.97, ph);
        break;
      }
      case "stir": {
        j.armRx = -1.0 + Math.sin(ph * 4) * 0.25;
        j.armRz = Math.cos(ph * 4) * 0.3;
        j.armLx = -0.4;
        j.lean = 0.15;
        this.strike(Math.sin(ph * 4) > 0.97, ph);
        break;
      }
      case "weave": {
        const s = Math.sin(ph * 2.4);
        j.armRx = -1.1;
        j.armLx = -1.1;
        j.armRz = -0.2 + s * 0.45;
        j.armLz = 0.2 + s * 0.45;
        j.turn = s * 0.05;
        this.strike(Math.abs(s) > 0.98, ph);
        break;
      }
      case "sweep": {
        const s = Math.sin(ph * 2.8);
        j.armRx = -0.55;
        j.armLx = -0.75;
        j.armRz = s * 0.45;
        j.armLz = s * 0.45;
        j.lean = 0.2;
        this.strike(Math.abs(s) > 0.97, ph);
        break;
      }
      case "carry": {
        j.armRx = -1.15;
        j.armLx = -1.15;
        j.armRz = -0.15;
        j.armLz = 0.15;
        j.y = Math.abs(Math.sin(ph * 3)) * 0.03;
        j.lean = -0.05;
        this.strike(Math.sin(ph * 1.5) > 0.99, ph);
        break;
      }
      case "offer": {
        j.armRx = -1.35 + Math.sin(ph * 2) * 0.08;
        j.armLx = -1.35 + Math.sin(ph * 2) * 0.08;
        j.armRz = -0.1;
        j.armLz = 0.1;
        j.lean = 0.12;
        j.head = Math.sin(ph * 1.3) * 0.1;
        this.strike(Math.sin(ph * 1.2) > 0.99, ph);
        break;
      }
      case "talk": {
        const s = Math.sin(ph * 3.1);
        j.armRx = -0.6 + Math.max(0, s) * 0.7;
        j.armRz = 0.25;
        j.armLx = -0.25 + Math.max(0, -s) * 0.5;
        j.head = Math.sin(ph * 1.7) * 0.25;
        j.y = Math.abs(Math.sin(ph * 2.2)) * 0.015;
        this.strike(Math.sin(ph * 0.9) > 0.995, ph);
        break;
      }
      case "trade": {
        const s = Math.sin(ph * 2);
        j.armRx = -1.1 + s * 0.15;
        j.armLx = -0.3;
        j.head = Math.sin(ph * 1.1) * 0.2;
        j.lean = 0.08 + Math.max(0, s) * 0.08;
        this.strike(s > 0.99, ph);
        break;
      }
      case "drink": {
        const c = (ph * 0.35) % 1;
        const sip = c > 0.6 ? Math.sin(((c - 0.6) / 0.4) * Math.PI) : 0;
        j.armRx = -0.9 - sip * 1.4;
        j.armRz = -0.35 * sip;
        j.armLx = -0.2;
        j.lean = -0.05 * sip;
        this.strike(c < 0.05, ph);
        break;
      }
      case "eat": {
        const s = Math.max(0, Math.sin(ph * 5));
        j.armRx = -1.2 - s * 1.0;
        j.armRz = -0.4;
        j.head = 0;
        j.y = s * 0.01;
        break;
      }
      case "sit": {
        j.y = -0.3;
        j.legLx = -1.45;
        j.legRx = -1.45;
        j.armRx = -0.5;
        j.armLx = -0.5;
        j.lean = -0.08 + Math.sin(ph * 0.8) * 0.03;
        j.head = Math.sin(ph * 0.4) * 0.3;
        this.strike(Math.sin(ph * 0.7) > 0.995, ph);
        break;
      }
      case "clap": {
        const s = Math.sin(ph * 9);
        j.y = -0.3;
        j.legLx = -1.45;
        j.legRx = -1.45;
        j.armRx = -1.25;
        j.armLx = -1.25;
        j.armRz = -0.35 + s * 0.2;
        j.armLz = 0.35 - s * 0.2;
        this.strike(Math.sin(ph * 1.1) > 0.995, ph);
        break;
      }
      case "hop": {
        const c = (ph * 1.4) % 1;
        const air = Math.sin(c * Math.PI);
        j.y = air * 0.32;
        j.armRx = -2.6 * air;
        j.armLx = -2.6 * air;
        j.armRz = 0.3;
        j.armLz = -0.3;
        j.legLx = -0.3 * air;
        j.legRx = 0.3 * air;
        this.strike(c < 0.04, ph);
        break;
      }
      case "look": {
        j.head = Math.sin(ph * 0.6) * 0.8;
        j.turn = 0;
        j.armRx = 0.35;
        j.armLx = 0.35;
        j.armRz = -0.25;
        j.armLz = 0.25;
        break;
      }
      case "shake": {
        j.head = Math.sin(ph * 18) * 0.45;
        j.armRz = 0.25;
        j.armLz = -0.25;
        break;
      }
      case "stroll":
        break;
    }
  }

  /** Count a tool strike once per stroke. */
  private strike(hit: boolean, ph: number): void {
    if (hit && ph - this.lastStrike > 0.3) {
      this.lastStrike = ph;
      this.impacts++;
    }
  }

  private showProgress(): void {
    const p = this.progress;
    const shown = p < 0 ? -1 : Math.round(p * 50) / 50;
    if (shown === this.progressShown) return;
    this.progressShown = shown;
    if (shown < 0) {
      this.progEl.style.removeProperty("--p");
      if (this.ring) this.ring.visible = this.ringTrack!.visible = false;
      return;
    }
    this.progEl.style.setProperty("--p", `${Math.round(shown * 360)}deg`);
    if (this.ring && this.ringTrack) {
      this.ring.visible = this.ringTrack.visible = true;
      const segs = Math.max(1, Math.round(shown * RING_SEGMENTS));
      this.ring.geometry.setDrawRange(0, segs * 6);
    }
  }

  /** Fishing line from the rod tip to a bobber on the water. */
  private updateRod(time: number, working: boolean): void {
    if (!this.rodLine || !this.bobber || !this.propR) return;
    if (!this.bobber.parent && this.root.parent) this.root.parent.add(this.bobber, this.rodLine);
    const show = working && !!this.waterSpot;
    this.rodLine.visible = this.bobber.visible = show;
    if (!show) return;
    const tip = this.propR.localToWorld((this.propR.userData.tip as Vector3).clone());
    const spot = this.waterSpot!;
    const bob = Math.sin(time * 2.4 + this.walkPhase) * 0.025 - (Math.sin(time * 0.9) > 0.93 ? 0.05 : 0);
    this.bobber.position.set(spot.x, WATER_LEVEL + 0.03 + bob, spot.z);
    const pos = this.rodLine.geometry.getAttribute("position");
    pos.setXYZ(0, tip.x, tip.y, tip.z);
    pos.setXYZ(1, this.bobber.position.x, this.bobber.position.y, this.bobber.position.z);
    pos.needsUpdate = true;
  }

  dispose(): void {
    this.tagEl.remove();
    this.bubble.element.remove();
    this.bobber?.removeFromParent();
    if (this.rodLine) {
      this.rodLine.removeFromParent();
      this.rodLine.geometry.dispose();
    }
    this.ring?.geometry.dispose();
  }
}

/** Short-lived floating text ("+3 谷物") above a resident. */
export class Floaters {
  readonly group = new Group();
  private items: { obj: CSS2DObject; born: number; base: Vector3; life: number; rise: number; drift: number }[] = [];

  spawn(
    at: Vector3,
    text: string,
    tone: "gain" | "loss" | "info" | "icon" = "gain",
    opts: { life?: number; height?: number; rise?: number; cls?: string } = {},
  ): void {
    const el = document.createElement("div");
    el.className = `w3-float is-${tone}` + (opts.cls ? ` ${opts.cls}` : "");
    el.textContent = text;
    const obj = new CSS2DObject(el);
    const base = at.clone().add(new Vector3(0, opts.height ?? 1.6, 0));
    obj.position.copy(base);
    this.group.add(obj);
    this.items.push({
      obj,
      born: performance.now(),
      base,
      life: opts.life ?? 1800,
      rise: opts.rise ?? 0.9,
      drift: tone === "icon" ? (Math.random() - 0.5) * 0.6 : 0,
    });
  }

  update(): void {
    const now = performance.now();
    this.items = this.items.filter((it) => {
      const t = (now - it.born) / it.life;
      if (t >= 1) {
        this.group.remove(it.obj);
        it.obj.element.remove();
        return false;
      }
      it.obj.position.set(it.base.x + it.drift * t, it.base.y + t * it.rise, it.base.z);
      it.obj.element.style.opacity = String(1 - Math.max(0, t - 0.6) / 0.4);
      return true;
    });
  }
}

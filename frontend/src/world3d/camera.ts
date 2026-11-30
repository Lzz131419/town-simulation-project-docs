/**
 * Diorama camera: orbit a target at a fixed-ish tilt, pan by dragging the
 * ground, zoom with the wheel or pinch, rotate in 90° steps (Q/E) or by
 * right-dragging, follow a resident, and fly between views.
 */
import { MathUtils, PerspectiveCamera, Plane, Raycaster, Vector2, Vector3 } from "three";

export interface View {
  target: Vector3;
  distance: number;
  yaw: number;
  pitch: number;
}

const GROUND = new Plane(new Vector3(0, 1, 0), 0);

export class CameraRig {
  readonly camera: PerspectiveCamera;
  readonly view: View;
  private goal: View;
  private follow: (() => Vector3 | null) | null = null;
  private drag: { kind: "pan" | "rotate"; x: number; y: number; ground: Vector3 | null; yaw: number } | null = null;
  private pinch: { d: number; distance: number } | null = null;
  private keys = new Set<string>();
  private fly: { from: View; to: View; t: number; dur: number } | null = null;
  onUserMove: (() => void) | null = null;
  private ray = new Raycaster();

  constructor(
    private el: HTMLElement,
    private bounds: { w: number; h: number },
  ) {
    this.camera = new PerspectiveCamera(30, 1, 0.5, 900);
    this.view = { target: new Vector3(bounds.w / 2, 0, bounds.h / 2), distance: 78, yaw: Math.PI / 4, pitch: 0.92 };
    this.goal = { ...this.view, target: this.view.target.clone() };
    this.bind();
    this.place();
  }

  get distance(): number {
    return this.view.distance;
  }

  setFollow(fn: (() => Vector3 | null) | null): void {
    this.follow = fn;
  }

  flyTo(to: Partial<View>, dur = 1.6): void {
    const from = { ...this.view, target: this.view.target.clone() };
    const goal: View = {
      target: (to.target ?? this.goal.target).clone(),
      distance: to.distance ?? this.goal.distance,
      yaw: to.yaw ?? this.goal.yaw,
      pitch: to.pitch ?? this.goal.pitch,
    };
    this.goal = { ...goal, target: goal.target.clone() };
    this.fly = { from, to: goal, t: 0, dur };
  }

  rotate(steps: number): void {
    this.goal.yaw += (steps * Math.PI) / 2;
  }

  zoom(factor: number): void {
    this.goal.distance = MathUtils.clamp(this.goal.distance * factor, 14, 120);
  }

  resize(w: number, h: number): void {
    this.camera.aspect = w / Math.max(1, h);
    this.camera.updateProjectionMatrix();
  }

  private groundAt(clientX: number, clientY: number): Vector3 | null {
    const r = this.el.getBoundingClientRect();
    const ndc = new Vector2(((clientX - r.left) / r.width) * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(ndc, this.camera);
    const hit = new Vector3();
    return this.ray.ray.intersectPlane(GROUND, hit) ? hit : null;
  }

  private bind(): void {
    const el = this.el;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "touch" && this.pinch) return;
      const rotate = e.button === 2 || e.ctrlKey || e.shiftKey;
      this.drag = {
        kind: rotate ? "rotate" : "pan",
        x: e.clientX,
        y: e.clientY,
        ground: this.groundAt(e.clientX, e.clientY),
        yaw: this.goal.yaw,
      };
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener("pointermove", (e) => {
      if (!this.drag) return;
      const dx = e.clientX - this.drag.x;
      const dy = e.clientY - this.drag.y;
      if (Math.abs(dx) + Math.abs(dy) < 3) return;
      this.follow = null;
      this.fly = null;
      this.onUserMove?.();
      if (this.drag.kind === "rotate") {
        this.goal.yaw = this.drag.yaw - dx * 0.006;
        this.goal.pitch = MathUtils.clamp(this.goal.pitch - dy * 0.004, 0.55, 1.35);
        this.drag.y = e.clientY;
      } else if (this.drag.ground) {
        const now = this.groundAt(e.clientX, e.clientY);
        if (now) {
          const delta = this.drag.ground.clone().sub(now);
          this.goal.target.add(delta);
          this.view.target.add(delta);
          this.clamp();
          this.place();
        }
      }
    });
    const end = (e: PointerEvent) => {
      this.drag = null;
      if (el.hasPointerCapture(e.pointerId)) el.releasePointerCapture(e.pointerId);
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
    el.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        this.zoom(Math.exp(e.deltaY * 0.0012));
        this.onUserMove?.();
      },
      { passive: false },
    );
    el.addEventListener(
      "touchstart",
      (e) => {
        if (e.touches.length === 2) {
          this.drag = null;
          const d = Math.hypot(
            e.touches[0].clientX - e.touches[1].clientX,
            e.touches[0].clientY - e.touches[1].clientY,
          );
          this.pinch = { d, distance: this.goal.distance };
        }
      },
      { passive: true },
    );
    el.addEventListener(
      "touchmove",
      (e) => {
        if (e.touches.length === 2 && this.pinch) {
          const d = Math.hypot(
            e.touches[0].clientX - e.touches[1].clientX,
            e.touches[0].clientY - e.touches[1].clientY,
          );
          this.goal.distance = MathUtils.clamp(this.pinch.distance * (this.pinch.d / d), 14, 120);
        }
      },
      { passive: true },
    );
    el.addEventListener("touchend", () => (this.pinch = null));
    window.addEventListener("keydown", this.onKeyDown);
    window.addEventListener("keyup", this.onKeyUp);
    window.addEventListener("blur", this.onBlur);
  }

  private onKeyDown = (e: KeyboardEvent): void => {
    if ((e.target as HTMLElement)?.closest?.("input, textarea, select, [contenteditable]")) return;
    const k = e.key.toLowerCase();
    if (k === "q") this.rotate(-1);
    else if (k === "e") this.rotate(1);
    else if (["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(k)) this.keys.add(k);
    else if (k === "=" || k === "+") this.zoom(0.85);
    else if (k === "-") this.zoom(1.18);
  };

  private onKeyUp = (e: KeyboardEvent): void => {
    this.keys.delete(e.key.toLowerCase());
  };

  private onBlur = (): void => this.keys.clear();

  /** Remove the window-level listeners (the canvas ones go away with the canvas). */
  dispose(): void {
    window.removeEventListener("keydown", this.onKeyDown);
    window.removeEventListener("keyup", this.onKeyUp);
    window.removeEventListener("blur", this.onBlur);
  }

  private clamp(): void {
    for (const v of [this.goal.target, this.view.target]) {
      v.x = MathUtils.clamp(v.x, -4, this.bounds.w + 4);
      v.z = MathUtils.clamp(v.z, -4, this.bounds.h + 4);
    }
  }

  update(dt: number): void {
    if (this.keys.size) {
      this.follow = null;
      const speed = this.view.distance * 0.9 * dt;
      const f = new Vector3(-Math.sin(this.view.yaw), 0, -Math.cos(this.view.yaw));
      const r = new Vector3(Math.cos(this.view.yaw), 0, -Math.sin(this.view.yaw));
      if (this.keys.has("w") || this.keys.has("arrowup")) this.goal.target.addScaledVector(f, speed);
      if (this.keys.has("s") || this.keys.has("arrowdown")) this.goal.target.addScaledVector(f, -speed);
      if (this.keys.has("a") || this.keys.has("arrowleft")) this.goal.target.addScaledVector(r, -speed);
      if (this.keys.has("d") || this.keys.has("arrowright")) this.goal.target.addScaledVector(r, speed);
    }
    if (this.follow) {
      const p = this.follow();
      if (p) this.goal.target.set(p.x, 0, p.z);
    }
    this.clamp();
    if (this.fly) {
      this.fly.t += dt / this.fly.dur;
      const t = Math.min(1, this.fly.t);
      const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      const { from, to } = this.fly;
      this.view.target.lerpVectors(from.target, to.target, e);
      this.view.distance = from.distance + (to.distance - from.distance) * e;
      this.view.yaw = from.yaw + (to.yaw - from.yaw) * e;
      this.view.pitch = from.pitch + (to.pitch - from.pitch) * e;
      if (t >= 1) this.fly = null;
    } else {
      const k = 1 - Math.exp(-dt * 8);
      this.view.target.lerp(this.goal.target, k);
      this.view.distance += (this.goal.distance - this.view.distance) * k;
      this.view.yaw += (this.goal.yaw - this.view.yaw) * k;
      this.view.pitch += (this.goal.pitch - this.view.pitch) * k;
    }
    this.place();
  }

  private place(): void {
    const { target, distance, yaw, pitch } = this.view;
    const horizontal = Math.cos(pitch) * distance;
    this.camera.position.set(
      target.x + Math.sin(yaw) * horizontal,
      target.y + Math.sin(pitch) * distance,
      target.z + Math.cos(yaw) * horizontal,
    );
    this.camera.lookAt(target);
  }
}

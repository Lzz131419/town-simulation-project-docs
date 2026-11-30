/**
 * Procedural ambience (no audio files): flowing water always, birds by day,
 * crickets at night, rain when it rains.  Starts only after a user gesture.
 */

type Weather = "sunny" | "cloudy" | "rain" | "storm" | "fog";

class Ambience {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private water: GainNode | null = null;
  private rain: GainNode | null = null;
  private timers: number[] = [];
  private night = false;
  private weather: Weather = "sunny";

  private noise(ctx: AudioContext): AudioBufferSourceNode {
    const buf = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const d = buf.getChannelData(0);
    let last = 0;
    for (let i = 0; i < d.length; i++) {
      // Brown-ish noise: smoother, like moving water.
      last = (last + 0.02 * (Math.random() * 2 - 1)) / 1.02;
      d[i] = last * 3.5;
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.loop = true;
    return src;
  }

  start(): void {
    if (this.ctx) {
      void this.ctx.resume();
      return;
    }
    const ctx = new AudioContext();
    this.ctx = ctx;
    this.master = ctx.createGain();
    this.master.gain.value = 0.35;
    this.master.connect(ctx.destination);
    // River.
    const w = this.noise(ctx);
    const lp = ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.value = 520;
    this.water = ctx.createGain();
    this.water.gain.value = 0.5;
    w.connect(lp).connect(this.water).connect(this.master);
    w.start();
    // Rain: brighter noise.
    const r = this.noise(ctx);
    const hp = ctx.createBiquadFilter();
    hp.type = "highpass";
    hp.frequency.value = 1400;
    this.rain = ctx.createGain();
    this.rain.gain.value = 0;
    r.connect(hp).connect(this.rain).connect(this.master);
    r.start();
    this.timers.push(window.setInterval(() => this.critter(), 900));
    this.apply();
  }

  stop(): void {
    this.timers.forEach((t) => clearInterval(t));
    this.timers = [];
    void this.ctx?.close();
    this.ctx = null;
  }

  set(night: boolean, weather: Weather): void {
    this.night = night;
    this.weather = weather;
    this.apply();
  }

  private apply(): void {
    if (!this.ctx || !this.rain) return;
    const wet = this.weather === "rain" || this.weather === "storm";
    this.rain.gain.setTargetAtTime(wet ? (this.weather === "storm" ? 0.35 : 0.2) : 0, this.ctx.currentTime, 1.5);
  }

  private critter(): void {
    const ctx = this.ctx;
    if (!ctx || !this.master || this.weather === "rain" || this.weather === "storm") return;
    if (Math.random() > (this.night ? 0.7 : 0.35)) return;
    const t = ctx.currentTime;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    g.gain.value = 0;
    osc.connect(g).connect(this.master);
    if (this.night) {
      // Cricket: short high pulses.
      osc.frequency.value = 4200 + Math.random() * 400;
      for (let i = 0; i < 3; i++) {
        g.gain.setValueAtTime(0.025, t + i * 0.07);
        g.gain.setValueAtTime(0, t + i * 0.07 + 0.035);
      }
      osc.start(t);
      osc.stop(t + 0.25);
    } else {
      // Bird: a quick falling chirp.
      const f = 2200 + Math.random() * 1600;
      osc.frequency.setValueAtTime(f, t);
      osc.frequency.exponentialRampToValueAtTime(f * 0.6, t + 0.12);
      g.gain.linearRampToValueAtTime(0.04, t + 0.02);
      g.gain.linearRampToValueAtTime(0, t + 0.14);
      osc.start(t);
      osc.stop(t + 0.16);
    }
  }
}

export const ambience = new Ambience();

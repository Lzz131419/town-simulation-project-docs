/**
 * Scene benchmark (not part of the Playwright suite).  Needs the Vite dev server on :5173.
 *
 *   node tests/bench-scene.mjs <label> [--quality=high|low|auto] [--seconds=8] [--dpr=2]
 *
 * Uses the system Chrome with the real GPU (ANGLE Metal on macOS), a fixed 1600x1000 viewport
 * and the demo page (no backend), so before/after runs see the same scene and camera.
 * Writes screenshots and results.json to ../.local/bench/<label>/.
 */
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const args = Object.fromEntries(
  process.argv.slice(3).map((a) => {
    const [k, v] = a.replace(/^--/, "").split("=");
    return [k, v ?? "1"];
  }),
);
const label = process.argv[2] ?? "run";
const seconds = Number(args.seconds ?? 8);
const dpr = Number(args.dpr ?? 2);
const quality = args.quality ?? "high";
const fixed = args.fixed === "1";
const base = args.base ?? "http://127.0.0.1:5173";
const out = resolve(import.meta.dirname, "../../.local/bench", label);
mkdirSync(out, { recursive: true });

// Same three lighting conditions, each from the default overview and a street-level view.
const SCENES = [
  { name: "day-overview", q: "minute=600" },
  { name: "day-street", q: "minute=600&view=street" },
  { name: "night-overview", q: "minute=1290" },
  { name: "night-street", q: "minute=1290&view=street" },
  { name: "rain-overview", q: "minute=780&weather=rain&season=autumn" },
  { name: "rain-street", q: "minute=780&weather=rain&season=autumn&view=street" },
];

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--disable-gpu-vsync=false"],
});
const results = [];
for (const s of SCENES) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: dpr });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  const q = quality === "auto" ? s.q : `${s.q}&quality=${quality}`;
  // "frozen" keeps the camera fixed: no intro sweep, residents still wander (see demo.ts).
  await page.goto(`${base}/demo.html?${fixed ? "still" : "frozen"}&${q}`);
  await page.waitForFunction(() => window.__town !== undefined, null, { timeout: 30000 });
  if (fixed)
    await page.evaluate(
      ({ minute, dpr, quality }) => {
        const town = window.__town;
        // Fixed resolution on BOTH revisions; hold the sun/camera while a resident walks.
        town.govern = () => {};
        town.dpr = Math.min(dpr, quality === "low" ? 1 : quality === "medium" ? 1.5 : 2);
        town.renderer.setPixelRatio(town.dpr);
        town.resize();
        town.setState({ minute, tickSeconds: 1e9, strideSeconds: 0.5, paused: true });
        const agents = structuredClone(town.state.agents);
        let step = 0;
        setInterval(() => {
          const offset = ++step % 12;
          agents.wangjue.x = 14 + (offset <= 6 ? offset : 12 - offset);
          agents.wangjue.z = 15;
          agents.wangjue.path = [];
          town.setState({ agents: structuredClone(agents) });
        }, 500);
      },
      { minute: Number(new URLSearchParams(s.q).get("minute")), dpr, quality },
    );
  await page.waitForTimeout(3000); // shader compile, first frames
  const r = await page.evaluate(async (secs) => {
    const town = window.__town;
    const renderer = town.renderer;
    let calls = 0;
    let tris = 0;
    const render = renderer.render.bind(renderer);
    renderer.info.autoReset = false;
    renderer.render = (scene, camera) => {
      renderer.info.reset();
      render(scene, camera);
      calls += renderer.info.render.calls;
      tris += renderer.info.render.triangles;
    };
    const work = [];
    const perFrame = [];
    const loop = town.loop;
    town.loop = () => {
      const t0 = performance.now();
      calls = 0;
      tris = 0;
      loop();
      work.push(performance.now() - t0);
      perFrame.push([calls, tris]);
    };
    const stamps = [];
    await new Promise((done) => {
      const end = performance.now() + secs * 1000;
      const f = (t) => {
        stamps.push(t);
        if (t < end) requestAnimationFrame(f);
        else done();
      };
      requestAnimationFrame(f);
    });
    town.loop = loop;
    const gaps = stamps.slice(1).map((t, i) => t - stamps[i]);
    const sorted = [...gaps].sort((a, b) => a - b);
    const pct = (arr, p) => arr[Math.min(arr.length - 1, Math.floor(arr.length * p))];
    const mean = (arr) => arr.reduce((a, b) => a + b, 0) / Math.max(1, arr.length);
    const sd = Math.sqrt(mean(gaps.map((g) => (g - mean(gaps)) ** 2)));
    const ws = [...work].sort((a, b) => a - b);
    const last = perFrame[perFrame.length - 1] ?? [0, 0];
    return {
      fps: +(1000 / mean(gaps)).toFixed(1),
      frameMs: {
        mean: +mean(gaps).toFixed(2),
        p50: +pct(sorted, 0.5).toFixed(2),
        p95: +pct(sorted, 0.95).toFixed(2),
        p99: +pct(sorted, 0.99).toFixed(2),
        max: +sorted[sorted.length - 1].toFixed(1),
        sd: +sd.toFixed(2),
      },
      longFrames: {
        over20: gaps.filter((g) => g > 20).length,
        over33: gaps.filter((g) => g > 33.4).length,
        frames: gaps.length,
      },
      cpuMs: { mean: +mean(work).toFixed(2), p95: +pct(ws, 0.95).toFixed(2), max: +ws[ws.length - 1].toFixed(1) },
      drawCalls: last[0],
      drawCallsMean: +mean(perFrame.map((f) => f[0])).toFixed(1),
      drawCallsP95: pct(
        perFrame.map((f) => f[0]).sort((a, b) => a - b),
        0.95,
      ),
      trianglesMean: Math.round(mean(perFrame.map((f) => f[1]))),
      triangles: last[1],
      geometries: renderer.info.memory.geometries,
      textures: renderer.info.memory.textures,
      programs: renderer.info.programs?.length ?? null,
      pixelRatio: renderer.getPixelRatio(),
      domLabels: document.querySelectorAll(".w3-labels > *").length,
      gpu: (() => {
        const gl = renderer.getContext();
        const ext = gl.getExtension("WEBGL_debug_renderer_info");
        return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
      })(),
    };
  }, seconds);
  await page.screenshot({ path: `${out}/${s.name}.jpg`, type: "jpeg", quality: 88 });
  results.push({ scene: s.name, query: q, ...r, errors });
  console.log(
    s.name.padEnd(16),
    JSON.stringify({ fps: r.fps, frameMs: r.frameMs, cpuMs: r.cpuMs, calls: r.drawCalls, tris: r.triangles }),
  );
  await ctx.close();
}
const browserVersion = browser.version();
await browser.close();
writeFileSync(
  `${out}/results.json`,
  JSON.stringify(
    {
      label,
      date: new Date().toISOString(),
      seconds,
      dpr,
      quality,
      fixed,
      browserVersion,
      viewport: "1600x1000",
      results,
    },
    null,
    2,
  ),
);
console.log(`→ ${out}`);

import { chromium } from "playwright";
const b = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"],
});
const VARIANTS = {
  base: "",
  noBloom: "t.composer=null;",
  noShadow:
    "t.renderer.shadowMap.enabled=false; t.scene.traverse(o=>{if(o.material){[].concat(o.material).forEach(m=>m.needsUpdate=true)}});",
  noPoint: "t.lighting.lamps.forEach(l=>l.visible=false);",
  dpr15: "t.renderer.setPixelRatio(1.5); t.resize();",
  allFour: "t.composer=null; t.lighting.lamps.forEach(l=>l.visible=false); t.renderer.setPixelRatio(1.5); t.resize();",
};
for (const scene of ["minute=600", "minute=1290&view=street"])
  for (const [name, js] of Object.entries(VARIANTS)) {
    const ctx = await b.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
    const p = await ctx.newPage();
    await p.goto(`http://127.0.0.1:5173/demo.html?frozen&quality=high&${scene}`);
    await p.waitForFunction(() => window.__town);
    await p.waitForTimeout(1500);
    await p.evaluate(`(()=>{const t=window.__town;${js}})()`);
    await p.waitForTimeout(1500);
    const fps = await p.evaluate(
      () =>
        new Promise((r) => {
          let n = 0;
          const s = performance.now();
          const f = () => {
            n++;
            if (performance.now() - s < 4000) requestAnimationFrame(f);
            else r(+(n / ((performance.now() - s) / 1000)).toFixed(1));
          };
          requestAnimationFrame(f);
        }),
    );
    console.log(scene.padEnd(24), name.padEnd(10), fps);
    await ctx.close();
  }
await b.close();

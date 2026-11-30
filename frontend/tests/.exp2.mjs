import { chromium } from "playwright";
const b = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-angle=metal"] });
const ctx = await b.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
const p = await ctx.newPage();
await p.goto(`http://127.0.0.1:5173/demo.html?frozen&quality=high&minute=600`);
await p.waitForFunction(() => window.__town);
await p.waitForTimeout(1500);
console.log(
  await p.evaluate(() => {
    const t = window.__town;
    const out = {};
    const names = [
      "atmosphere",
      "terrain",
      "water",
      "veg",
      "fields",
      "buildingRoot",
      "residentRoot",
      "fx",
      "floaters",
      "marketStalls",
      "riverLanterns",
    ];
    for (const ch of t.scene.children) {
      let meshes = 0,
        tris = 0,
        inst = 0;
      ch.traverse((o) => {
        if (o.isMesh || o.isPoints || o.isLine) {
          if (!o.visible) return;
          meshes++;
          if (o.isInstancedMesh) inst++;
          const g = o.geometry;
          const n = (g.index ? g.index.count : g.attributes.position.count) / 3;
          tris += n * (o.isInstancedMesh ? o.count : 1);
        }
      });
      const key =
        names.find((n) => t[n] && (t[n] === ch || t[n].group === ch || t[n].mesh === ch)) ||
        ch.type + ":" + (ch.name || "");
      out[key] = { meshes, inst, tris: Math.round(tris) };
    }
    return JSON.stringify(out, null, 0);
  }),
);
await b.close();

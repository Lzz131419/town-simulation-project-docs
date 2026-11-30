import { expect, test } from "@playwright/test";

/** The 3D scene renders under different times, weathers and seasons without errors. */
const CASES = [
  "minute=540",
  "minute=1290&festival&built&season=summer",
  "minute=780&weather=rain&season=autumn",
  "minute=600&season=winter&weather=cloudy",
  "minute=660&market&view=street&built&quality=low",
];

for (const query of CASES) {
  test(`scene renders: ${query}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(`/demo.html?still&${query}`);
    await page.waitForFunction(() => (window as unknown as { __town?: unknown }).__town !== undefined);
    await page.waitForTimeout(2500);
    const stats = await page.evaluate(async () => {
      const town = (window as unknown as { __town: { snapshot(): string } }).__town;
      const canvas = new Image();
      canvas.src = town.snapshot();
      await canvas.decode();
      const c = document.createElement("canvas");
      c.width = 64;
      c.height = 40;
      const g = c.getContext("2d")!;
      g.drawImage(canvas, 0, 0, 64, 40);
      const d = g.getImageData(0, 0, 64, 40).data;
      let min = 255;
      let max = 0;
      for (let i = 0; i < d.length; i += 4) {
        const l = (d[i] + d[i + 1] + d[i + 2]) / 3;
        min = Math.min(min, l);
        max = Math.max(max, l);
      }
      return { min, max };
    });
    expect(errors).toEqual([]);
    expect(stats.max - stats.min).toBeGreaterThan(40); // not a blank frame
  });
}

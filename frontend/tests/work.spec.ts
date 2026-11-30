import { expect, test } from "@playwright/test";

/**
 * Work on the map (demo page, no backend): every kind of work shows its tool,
 * pose and progress, and finishing it produces effects without page errors.
 */
const KINDS = [
  "farm,harvest_veg,harvest_flax,gather,gather_honey,fish,chop,mine,forage,craft",
  "bake,weave,assemble,cook,grill,forge,brew,honey_tea,picnic,buy",
  "sell,work,deliver,contribute,reinforce,talk,gift,stroll,daydream,play",
  "browse,watch_opera,boating",
];

for (const kinds of KINDS) {
  test(`work shows on the map: ${kinds.split(",")[0]}…`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(`/demo.html?work=${kinds}&quality=low&still`);
    await page.waitForFunction(() => !!(window as any).__town);
    // Everyone reaches their spot, then at least one round of work completes (3 ticks of 2 s).
    await page.waitForFunction(
      () => [...(window as any).__town.residents.values()].every((r: any) => !r.workKind || !r.busyWalking),
      null,
      { timeout: 45000 },
    );
    await page.waitForTimeout(6500);
    const seen = await page.evaluate(() => {
      const town = (window as any).__town;
      return [...town.residents.values()]
        .filter((r: any) => r.workKind)
        .map((r: any) => ({ kind: r.workKind, progress: r.progress, sign: r.progEl.textContent }));
    });
    const expected = kinds.split(",");
    expect(seen.map((s: { kind: string }) => s.kind).sort()).toEqual(
      expected.slice(0, Math.min(expected.length, 10)).sort(),
    );
    for (const s of seen) {
      expect(s.sign.length).toBe(1);
      expect(s.progress).toBeGreaterThanOrEqual(0);
      expect(s.progress).toBeLessThanOrEqual(1);
    }
    expect(errors).toEqual([]);
  });
}

test("town events render: levee, closed bridges, caravan, bees and fire", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/demo.html?levee=0.5&closed&caravan&bees&fire=bakery&quality=low&still");
  await page.waitForFunction(() => !!(window as any).__town);
  await page.waitForTimeout(2500);
  const s = await page.evaluate(() => {
    const ev = (window as any).__town.events;
    const stacks = ev.levee.children;
    return {
      shown: stacks.filter((c: any) => c.visible).length,
      total: stacks.length,
      barriers: ev.barriers.visible,
      caravan: ev.caravan.visible,
      fire: ev.ember.visible,
      rise: ev.rise,
    };
  });
  expect(s.total).toBeGreaterThan(8);
  expect(s.shown).toBe(Math.round(s.total * 0.5));
  expect(s.barriers && s.caravan && s.fire).toBe(true);
  expect(s.rise).toBeGreaterThan(0);
  expect(errors).toEqual([]);
});

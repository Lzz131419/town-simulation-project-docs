import { expect, test } from "@playwright/test";

test("quality changes keep selection, camera and weather usable", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/demo.html?still&minute=1290&quality=high");
  await page.waitForFunction(() => !!(window as any).__town);
  const result = await page.evaluate(async () => {
    const town = (window as any).__town;
    const frames = () => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done())));
    const samples = [];
    for (const quality of ["low", "medium", "high", "low", "medium", "high"]) {
      town.setQuality(quality);
      town.setState({ weather: "rain", minute: 1290 });
      await frames();
      samples.push({ quality: town.currentQuality, textures: town.renderer.info.memory.textures });
    }
    town.select("wangjue");
    town.focusTile(15, 15, 26);
    return { samples, selected: town.selected, weather: town.state.weather, image: town.snapshot().length };
  });
  expect(result.samples.map((s: any) => s.quality)).toEqual(["low", "medium", "high", "low", "medium", "high"]);
  expect(result.samples[5].textures).toBeLessThanOrEqual(result.samples[2].textures + 2);
  expect(result.selected).toBe("wangjue");
  expect(result.weather).toBe("rain");
  expect(result.image).toBeGreaterThan(1000);
  await page.waitForTimeout(1600);
  const distance = await page.evaluate(() => (window as any).__town.rig.distance);
  await page.mouse.move(650, 400);
  await page.mouse.wheel(0, -300);
  await page.waitForTimeout(600);
  expect(await page.evaluate(() => (window as any).__town.rig.distance)).toBeLessThan(distance);
  expect(errors).toEqual([]);
});

test("slow live clock accepts commands promptly and walks between ticks", async ({ page }) => {
  await page.addLocatorHandler(page.getByRole("dialog", { name: "离开期间" }), async () => {
    await page.getByRole("button", { name: "知道了", exact: true }).click();
  });
  await page.goto("/");
  await page.getByLabel("用户名").fill("wangjue");
  await page.getByLabel("密码").fill("wangjue");
  await page.getByRole("button", { name: "进入小镇" }).click();
  await expect(page.locator(".topbar")).toBeVisible({ timeout: 30000 });
  const catalog = await (await page.request.get("/api/catalog")).json();
  expect(catalog.time.day_minutes).toBe(30);
  expect(catalog.time.tick_seconds).toBe(12.5);
  let world = (await (await page.request.get("/api/world")).json()).world;
  if (world.agents.wangjue.sleeping) await page.request.post("/api/command", { data: { type: "wake" } });
  const before = world.agents.wangjue;
  const fishery = catalog.places.fishery;
  const destination = Math.abs(before.x - fishery.x) + Math.abs(before.z - fishery.z) < 4 ? "herb_garden" : "fishery";
  const started = Date.now();
  const command = await page.request.post("/api/command", {
    data: { type: "act", action: { type: "go", place: destination } },
  });
  expect(command.ok()).toBeTruthy();
  expect(Date.now() - started).toBeLessThan(2000);
  await expect
    .poll(
      async () => {
        world = (await (await page.request.get("/api/world")).json()).world;
        return Math.abs(world.agents.wangjue.x - before.x) + Math.abs(world.agents.wangjue.z - before.z);
      },
      { timeout: 3000 },
    )
    .toBeGreaterThan(0);
  await page.getByRole("button", { name: "生活手册", exact: true }).click();
  await expect(page.locator(".drawer")).toContainText("小镇一天约 30 分钟");
  await page.getByLabel("画面细节").selectOption("medium");
  await expect.poll(() => page.evaluate(() => (window as any).__town.currentQuality)).toBe("medium");
  await page.request.post("/api/command", { data: { type: "cancel" } });
  const stopped = (await (await page.request.get("/api/world")).json()).world.agents.wangjue;
  await page.waitForTimeout(800);
  const later = (await (await page.request.get("/api/world")).json()).world.agents.wangjue;
  expect([later.x, later.z]).toEqual([stopped.x, stopped.z]);
});

test("jittered position packets keep walking continuous and route follows corners", async ({ page }) => {
  await page.goto("/demo.html?still&quality=low");
  await page.waitForFunction(() => !!(window as any).__town);
  const result = await page.evaluate(() => {
    const town = (window as any).__town;
    cancelAnimationFrame(town.frame);
    const resident = town.residents.get("wangjue");
    const route: [number, number][] = [];
    for (let x = 15; x <= 20; x++) route.push([x, 15]);
    for (let z = 16; z <= 21; z++) route.push([20, z]);
    const view = { ...resident.state, x: 14, z: 15, path: route, task: "go", sleeping: null };
    resident.root.position.set(14.5, town.terrain.walkHeightAt(14.5, 15.5), 15.5);
    resident.apply(view, 0);
    let ack = 0;
    const gaps = [0.08, -0.04, 0.12, 0.01];
    const speeds: number[] = [];
    let previous = resident.position.clone();
    let cutCorner = false;
    for (let frame = 1; frame <= 300; frame++) {
      const t = frame / 60;
      if (ack < route.length && t >= (ack + 1) * 0.5 + gaps[ack % gaps.length]) {
        const [x, z] = route[ack++];
        resident.apply({ ...view, x, z, path: route.slice(ack) }, 0);
      }
      resident.update(1 / 60, t, 0.5);
      if (t > 0.25) speeds.push(Math.hypot(resident.position.x - previous.x, resident.position.z - previous.z) * 60);
      cutCorner ||= resident.position.x < 20.49 && resident.position.z > 15.51;
      previous.copy(resident.position);
      town.routeGuide.update(resident);
    }
    const routeVisible = town.routeGuide.group.visible;
    const end = town.routeGuide.end.position.toArray();
    const bridge = town.grid.bridgeSpans.find((b: any) => b.axis === "x");
    const bridgeHeight = town.terrain.walkHeightAt((bridge.a + bridge.b) / 2, bridge.cross + 0.5);
    const position = resident.position.clone();
    resident.apply({ ...resident.state, path: [], task: null }, 0);
    town.routeGuide.update(resident);
    return {
      stalls: speeds.filter((s) => s < 0.1).length,
      min: Math.min(...speeds),
      max: Math.max(...speeds),
      cutCorner,
      routeVisible,
      end,
      cancelled: !town.routeGuide.group.visible,
      teleport: position.distanceTo(resident.position),
      bridgeHeight,
    };
  });
  expect(result.stalls).toBe(0);
  expect(result.max).toBeLessThan(2.6);
  expect(result.min).toBeGreaterThan(1.7);
  expect(result.cutCorner).toBe(false);
  expect(result.routeVisible).toBe(true);
  expect([result.end[0], result.end[2]]).toEqual([20.5, 21.5]);
  expect(result.cancelled).toBe(true);
  expect(result.teleport).toBe(0);
  expect(result.bridgeHeight).toBeGreaterThan(0.5);
});

test("changing a destination ahead preserves forward movement", async ({ page }) => {
  await page.goto("/demo.html?still&quality=low");
  await page.waitForFunction(() => !!(window as any).__town);
  const result = await page.evaluate(() => {
    const town = (window as any).__town;
    cancelAnimationFrame(town.frame);
    const r = town.residents.get("wangjue");
    const view = {
      ...r.state,
      x: 14,
      z: 15,
      path: [
        [15, 15],
        [16, 15],
      ],
      task: "go",
      sleeping: null,
    };
    r.root.position.set(14.5, town.terrain.walkHeightAt(14.5, 15.5), 15.5);
    r.apply(view, 0);
    for (let frame = 0; frame < 15; frame++) r.update(1 / 60, frame / 60, 0.5);
    const before = r.position.x;
    r.apply(
      {
        ...view,
        path: [
          [15, 15],
          [15, 16],
        ],
      },
      0,
    );
    const first = r.remainingRoute[0].x;
    r.update(1 / 60, 0.25, 0.5);
    return { before, after: r.position.x, first };
  });
  expect(result.before).toBeGreaterThan(14.5);
  expect(result.first).toBe(15.5);
  expect(result.after).toBeGreaterThan(result.before);
});

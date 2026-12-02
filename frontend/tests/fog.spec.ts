import { expect, test } from "@playwright/test";

test("river mist is brief and light, with no extra mist during rain", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/demo.html?still&minute=720");
  await page.waitForFunction(() => !!(window as unknown as { __town?: unknown }).__town);
  const result = await page.evaluate(() => {
    const town = (
      window as unknown as {
        __town: {
          lighting: {
            apply(minute: number, weather: string, season: string, time: number): void;
            atmosphere: { mistOpacity: number };
            fog: { density: number };
          };
        };
      }
    ).__town;
    const sample = (minute: number, weather = "sunny") => {
      town.lighting.apply(minute, weather, "spring", 0);
      return { mist: town.lighting.atmosphere.mistOpacity, density: town.lighting.fog.density };
    };
    return {
      clear: [0, 300, 330, 420, 720, 1080, 1439].map((minute) => sample(minute).mist),
      dawn: [345, 360, 390].map((minute) => sample(minute).mist),
      rain: ["rain", "storm"].map((weather) => sample(360, weather).mist),
      fog: sample(120, "fog"),
      normal: sample(720),
    };
  });
  expect(result.clear).toEqual([0, 0, 0, 0, 0, 0, 0]);
  expect(result.rain).toEqual([0, 0]);
  for (const mist of result.dawn) {
    expect(mist).toBeGreaterThan(0);
    expect(mist).toBeLessThanOrEqual(0.18);
  }
  expect(result.dawn[1]).toBeGreaterThan(result.dawn[0]);
  expect(result.dawn[1]).toBeGreaterThan(result.dawn[2]);
  expect(result.fog.mist).toBeGreaterThan(0);
  expect(result.fog.mist).toBeLessThanOrEqual(0.25);
  expect(result.fog.density).toBeGreaterThan(result.normal.density);
  expect(result.fog.density).toBeLessThan(result.normal.density * 2.5);
  expect(errors).toEqual([]);
});

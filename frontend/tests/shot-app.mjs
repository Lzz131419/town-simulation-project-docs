/**
 * Log into the running app and screenshot it (not part of the Playwright suite).
 *   node tests/shot-app.mjs <label> [--user=wangjue]
 */
import { chromium } from "playwright";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const label = process.argv[2] ?? "app";
const user = (process.argv.find((a) => a.startsWith("--user=")) ?? "--user=wangjue").slice(7);
const out = resolve(import.meta.dirname, "../../.local/bench", label);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
await page.goto("http://127.0.0.1:5173/");
await page.waitForTimeout(1500);
await page.screenshot({ path: `${out}/app-login.jpg`, type: "jpeg", quality: 85 });
const inputs = page.locator("input");
if ((await inputs.count()) >= 2) {
  await inputs.nth(0).fill(user);
  await inputs.nth(1).fill(user);
  await page.keyboard.press("Enter");
}
await page.waitForTimeout(9000);
await page.screenshot({ path: `${out}/app-game.jpg`, type: "jpeg", quality: 85 });
const info = await page.evaluate(() => ({
  text: document.body.innerText.slice(0, 600),
  canvas: !!document.querySelector("canvas.w3-canvas"),
}));
writeFileSync(`${out}/app.json`, JSON.stringify({ errors, ...info }, null, 2));
console.log(JSON.stringify({ errors, canvas: info.canvas }, null, 1));
await browser.close();

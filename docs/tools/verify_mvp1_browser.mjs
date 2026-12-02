// Runs the existing course verifier; does not change its assertions or sample counts.
import { createRequire } from 'node:module';
import { writeFile, mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { chromium } = require('@playwright/test');
const url = process.env.TOWN_COURSE_DEMO_URL ?? 'http://127.0.0.1:18011';
const output = resolve(process.argv[2] ?? '.local/course-browser');
await mkdir(output, { recursive: true });
const browser = await chromium.launch({ channel: process.env.TOWN_E2E_CHANNEL || undefined });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${url}/docs/test/browser-verification.html`);
  await page.frameLocator('#product').locator('#day').waitFor();
  await page.locator('#verify').click();
  await page.waitForFunction(() => document.querySelector('#result').textContent.trim().startsWith('{'), undefined, { timeout: 180000 });
  const result = JSON.parse(await page.locator('#result').innerText());
  result.pageErrors = errors;
  result.executedAt = new Date().toISOString();
  result.browserVersion = browser.version();
  result.executor = 'Codex automated browser; not classroom acceptance';
  await writeFile(resolve(output, 'mvp1-browser.json'), JSON.stringify(result, null, 2)+'\n');
  await page.locator('#product').screenshot({ path: resolve(output, 'mvp1-day30.png') });
  console.log(JSON.stringify({status: result.status, errors, p95: Object.fromEntries(['step','restore','profile','ui'].map(k => [k,result[k]?.p95Ms]))}, null, 2));
  if (result.status !== 'PASS' || errors.length) process.exitCode = 1;
} finally {
  await browser.close();
}

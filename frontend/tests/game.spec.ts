import { expect, Page, test } from "@playwright/test";

/**
 * End-to-end flows against a running stack (backend on :8000, Vite on :5173).
 * Start them with `npm start`, then `npm run test:browser`.
 */
async function login(page: Page, user = "wangjue"): Promise<void> {
  await page.goto("/");
  await page.getByLabel("用户名").fill(user);
  await page.getByLabel("密码").fill(user);
  await page.getByRole("button", { name: "进入小镇" }).click();
  await expect(page.locator(".topbar")).toBeVisible({ timeout: 30000 });
}

test("wrong password shows a clear message", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("用户名").fill("wangjue");
  await page.getByLabel("密码").fill("not-the-password");
  await page.getByRole("button", { name: "进入小镇" }).click();
  await expect(page.getByRole("alert")).toHaveText("用户名或密码不正确");
});

test("the HUD shows the day, my resident and the panels", async ({ page }) => {
  await login(page);
  await expect(page.locator(".me")).toContainText("王崛");
  for (const name of ["集市", "议事厅", "邻里", "信笺", "我的分身", "生活手册", "小镇记事", "归档"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.locator(".drawer")).toBeVisible();
  }
});

test("post and cancel an order in the market", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "集市", exact: true }).click();
  await page.getByRole("tab", { name: /邻里挂单/ }).click();
  await page.getByRole("radio", { name: "求购" }).click();
  await page.getByRole("button", { name: "挂单", exact: true }).click();
  await expect(page.locator(".toast", { hasText: "挂单已挂出" })).toBeVisible();
  await page.getByRole("button", { name: "撤单" }).first().click();
  await expect(page.locator(".toast", { hasText: "挂单已撤回" })).toBeVisible();
});

test("save a plan and switch to plan mode", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "我的分身", exact: true }).click();
  await page.getByRole("button", { name: "加入计划" }).click();
  await page.getByRole("button", { name: "保存并按计划行动" }).click();
  await expect(page.locator(".control button.on")).toHaveText("按计划");
});

test("write a letter to another player", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "信笺", exact: true }).click();
  await page.getByLabel("内容").fill("明早一起去钓鱼？");
  await page.getByRole("button", { name: "寄出" }).click();
  await expect(page.locator(".toast", { hasText: "信已寄给" })).toBeVisible();
});

test("the default-password reminder shows and the password can be changed", async ({ page }) => {
  await login(page, "yaofuen");
  await expect(page.locator(".toast", { hasText: "初始密码" })).toBeVisible();
  await page.getByRole("button", { name: "生活手册", exact: true }).click();
  await page.getByLabel("原密码").fill("yaofuen");
  await page.getByLabel(/新密码/).fill("mist-river-2026");
  await page.getByRole("button", { name: "修改密码" }).click();
  await expect(page.locator(".toast", { hasText: "密码已修改" })).toBeVisible();
});

test("phones get the light companion view", async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  await page.goto("/");
  await page.getByLabel("用户名").fill("zhangguo");
  await page.getByLabel("密码").fill("zhangguo");
  await page.getByRole("button", { name: "进入小镇" }).click();
  await expect(page.locator(".companion")).toBeVisible({ timeout: 30000 });
  await expect(page.locator("canvas")).toHaveCount(0);
  await ctx.close();
});

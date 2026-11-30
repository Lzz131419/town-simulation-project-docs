import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  workers: 1,
  use: {
    channel: process.env.TOWN_E2E_CHANNEL,
    baseURL: process.env.TOWN_E2E_BASE_URL ?? "http://127.0.0.1:5173",
    viewport: { width: 1280, height: 800 },
    screenshot: "only-on-failure",
    launchOptions: {
      args:
        process.env.TOWN_E2E_GPU === "1"
          ? ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"]
          : ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
    },
  },
});

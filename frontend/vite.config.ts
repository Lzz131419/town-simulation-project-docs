import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { fileURLToPath } from "node:url";

const shared = fileURLToPath(new URL("../shared", import.meta.url));

export default defineConfig({
  plugins: [vue()],
  cacheDir: process.env.TOWN_VITE_CACHE_DIR ?? "node_modules/.vite",
  resolve: { alias: { "@shared": shared } },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    fs: { allow: [".", shared] },
    proxy: {
      "/api": { target: process.env.TOWN_API_PROXY ?? "http://127.0.0.1:8000", ws: true, changeOrigin: false },
    },
  },
  build: {
    chunkSizeWarningLimit: 1600,
    rollupOptions: { output: { manualChunks: { three: ["three"] } } },
  },
});

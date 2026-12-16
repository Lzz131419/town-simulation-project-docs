<template>
  <div v-if="store.state.showGod" class="veil" @click.self="close">
    <article class="god" role="dialog" aria-modal="true" aria-label="上帝之手">
      <header class="mast">
        <span class="logo"><Hand :size="20" /></span>
        <h1>上帝之手</h1>
        <span class="chip quiet">干预小镇的运行</span>
        <button class="icon-btn close" aria-label="合上" title="合上" @click="close"><X :size="18" /></button>
      </header>
      <div class="content">
        <section>
          <h2>天灾</h2>
          <div class="row">
            <button
              v-for="k in disasters"
              :key="k.key"
              class="btn small"
              :disabled="busy"
              @click="send({ type: 'god.disaster', kind: k.key })"
            >
              {{ k.name }}
            </button>
          </div>
          <button class="btn small warm" :disabled="busy" @click="send({ type: 'god.drought' })">
            🌵 开始干旱（久旱成荒）
          </button>
        </section>
        <section>
          <h2>天气（今日）</h2>
          <div class="row">
            <button
              v-for="w in weathers"
              :key="w.key"
              class="btn small"
              :disabled="busy"
              @click="send({ type: 'god.weather', weather: w.key })"
            >
              {{ w.name }}
            </button>
          </div>
        </section>
        <section>
          <h2>年景（当前：{{ climateName }}）</h2>
          <div class="row">
            <button
              v-for="c in climates"
              :key="c.key"
              class="btn small"
              :disabled="busy"
              @click="send({ type: 'god.climate', year: c.key })"
            >
              {{ c.name }}
            </button>
          </div>
        </section>
        <section>
          <h2>人事</h2>
          <div class="row">
            <button class="btn small" :disabled="busy" @click="send({ type: 'god.newcomer' })">🛶 来一位新居民</button>
          </div>
        </section>
        <section class="danger-zone">
          <h2>重新开档</h2>
          <p class="faint small">旧档会自动归档到 .local/archive，历史不可撤销。</p>
          <button class="btn small danger" :disabled="busy" @click="reset">🌱 重新开档（全新小镇）</button>
        </section>
      </div>
    </article>
  </div>
</template>

<script setup lang="ts">
import { Hand, X } from "lucide-vue-next";
import { computed, ref } from "vue";
import { store } from "../../state/store";

const busy = ref(false);
const world = store.world;

const disasters = [
  { key: "flood_chain", name: "🌊 洪涝" },
  { key: "plague", name: "🦠 瘟疫" },
  { key: "snow", name: "❄️ 雪灾" },
  { key: "locust", name: "🦗 蝗灾" },
];
const weathers = [
  { key: "sunny", name: "☀️ 晴" },
  { key: "cloudy", name: "☁️ 多云" },
  { key: "rain", name: "🌧 雨" },
  { key: "storm", name: "⛈ 暴雨" },
  { key: "fog", name: "🌫 雾" },
];
const climates = [
  { key: "normal", name: "平年" },
  { key: "good", name: "丰年" },
  { key: "bad", name: "灾年" },
];

function close(): void {
  store.state.showGod = false;
}

async function send(body: Record<string, unknown>): Promise<void> {
  if (busy.value) return;
  busy.value = true;
  try {
    await store.command(body);
  } finally {
    busy.value = false;
  }
}

async function reset(): Promise<void> {
  if (!window.confirm("确定重新开档吗？当前小镇的全部历史会归档，无法撤销。")) return;
  busy.value = true;
  try {
    const ok = await store.command({ type: "reset" }, "小镇已重新开档");
    if (ok !== null) {
      setTimeout(() => window.location.reload(), 600);
    }
  } finally {
    busy.value = false;
  }
}

const climateName = computed(() => {
  const year = (world.value?.director as { climate_year?: string } | undefined)?.climate_year ?? "normal";
  return climates.find((c) => c.key === year)?.name ?? "平年";
});
</script>

<style scoped>
.veil {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  background: rgba(22, 22, 22, 0.42);
  padding: 20px;
}
.god {
  width: min(560px, 92vw);
  max-height: 84vh;
  display: flex;
  flex-direction: column;
  background: var(--paper);
  border: 1.5px solid var(--ink);
  border-radius: 14px;
  box-shadow: var(--shadow);
  overflow: hidden;
}
.mast {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1.5px solid var(--border);
}
.mast h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 800;
}
.mast .logo {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  background: var(--lime);
  border: 1.5px solid var(--ink);
  border-radius: 9px;
}
.icon-btn.close {
  margin-left: auto;
}
.content {
  overflow-y: auto;
  padding: 14px 18px;
}
section {
  margin-bottom: 16px;
}
h2 {
  margin: 0 0 6px;
  font-size: 14px;
  font-weight: 800;
  color: var(--ink);
}
.row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.warm {
  margin-top: 8px;
}
.danger-zone {
  border-top: 1.5px dashed var(--border);
  padding-top: 12px;
}
.danger {
  background: var(--red);
  color: #fff;
  font-weight: 700;
}
.faint {
  margin: 0 0 8px;
}
</style>

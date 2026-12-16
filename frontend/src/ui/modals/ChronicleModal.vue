<template>
  <div v-if="store.state.showChronicle" class="veil" @click.self="close">
    <article class="chronicle" role="dialog" aria-modal="true" aria-label="雾河镇志">
      <header class="mast">
        <span class="logo"><ScrollText :size="20" /></span>
        <h1>雾河镇志</h1>
        <span class="chip quiet">大事记与年景</span>
        <button class="icon-btn close" aria-label="合上" title="合上" @click="close"><X :size="18" /></button>
      </header>
      <nav class="tabs">
        <button class="btn small" :class="{ primary: tab === 'chronicle' }" @click="tab = 'chronicle'">大事记</button>
        <button class="btn small" :class="{ primary: tab === 'stats' }" @click="tab = 'stats'">统计</button>
      </nav>
      <div class="content">
        <template v-if="tab === 'chronicle'">
          <p v-if="!entries.length" class="empty">镇志还是一片空白——快进几天，让小镇发生些什么。</p>
          <section v-for="group in groups" :key="group.key" class="season">
            <h2 class="season-title">{{ group.title }}</h2>
            <ul>
              <li v-for="e in group.events" :key="e.seq" class="entry">
                <span class="day">第{{ dayLabel(e.tick) }}日</span>
                <span class="text">{{ e.text }}</span>
              </li>
            </ul>
          </section>
        </template>
        <template v-else>
          <ul class="stats">
            <li>
              <span>当前</span
              ><b
                >{{ world?.day ?? 1 }} 日 · {{ seasonName }}季 · 居民 {{ agentCount }} 人 · 公库
                {{ world?.treasury ?? 0 }} 镇币</b
              >
            </li>
            <li>
              <span>灾害</span><b>{{ counts.disaster }} 场</b>
            </li>
            <li>
              <span>饥荒</span><b>{{ counts.famine }} 场</b>
            </li>
            <li>
              <span>开仓赈济</span><b>{{ counts.relief }} 次</b>
            </li>
            <li>
              <span>议案通过</span><b>{{ counts.hall }} 项</b>
            </li>
            <li>
              <span>工程落成</span><b>{{ counts.project }} 项</b>
            </li>
            <li>
              <span>灯会</span><b>{{ counts.festival }} 场</b>
            </li>
            <li>
              <span>时间快进</span><b>{{ counts.skip }} 次</b>
            </li>
          </ul>
          <p class="faint small">统计来自镇志记录（大事），日常劳作与闲聊不在其中。</p>
        </template>
      </div>
    </article>
  </div>
</template>

<script setup lang="ts">
import { ScrollText, X } from "lucide-vue-next";
import { computed, ref } from "vue";
import type { FeedEvent } from "../../state/protocol.gen";
import { store } from "../../state/store";

const tab = ref<"chronicle" | "stats">("chronicle");
const world = store.world;
const catalog = store.state.catalog;

function close(): void {
  store.state.showChronicle = false;
}

const entries = computed(() => store.state.chronicle ?? []);

function dateOf(tick: number) {
  const t = catalog?.time;
  const start = t?.start_minute ?? 480;
  const per = t?.minutes_per_tick ?? 10;
  const perSeason = t?.days_per_season ?? 30;
  const day = Math.floor((start + tick * per) / 1440) + 1;
  const year = Math.floor((day - 1) / (perSeason * 4)) + 1;
  const season = Math.floor((day - 1) / perSeason) % 4;
  const dayInSeason = ((day - 1) % perSeason) + 1;
  return { day, year, season, dayInSeason };
}

function dayLabel(tick: number): string {
  return `${dateOf(tick).year === 1 ? "元年" : `${dateOf(tick).year}年`}·${seasonLabel(dateOf(tick).season)} 第${dateOf(tick).dayInSeason}`;
}

const seasonNames = ["春", "夏", "秋", "冬"];
function seasonLabel(season: number): string {
  return seasonNames[season] ?? "春";
}

const groups = computed(() => {
  const out: { key: string; title: string; events: FeedEvent[] }[] = [];
  for (const e of entries.value) {
    const d = dateOf(e.tick);
    const key = `${d.year}-${d.season}`;
    let g = out.find((x) => x.key === key);
    if (!g) {
      g = { key, title: `${d.year === 1 ? "元年" : `${d.year}年`}·${seasonLabel(d.season)}季`, events: [] };
      out.push(g);
    }
    g.events.push(e);
  }
  return out;
});

const counts = computed(() => ({
  disaster: entries.value.filter((e) => e.type === "disaster.start").length,
  famine: entries.value.filter((e) => e.type === "famine.begin").length,
  relief: entries.value.filter((e) => e.type === "famine.relief").length,
  hall: entries.value.filter((e) => e.type === "hall.closed").length,
  project: entries.value.filter((e) => e.type === "project.completed").length,
  festival: entries.value.filter((e) => e.type === "festival").length,
  skip: entries.value.filter((e) => e.type === "fast_forward.done").length,
}));

const seasonName = computed(() => {
  const s = world.value?.season ?? "spring";
  return catalog?.seasons?.[s] ?? "春";
});
const agentCount = computed(() => Object.keys(world.value?.agents ?? {}).length);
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
.chronicle {
  position: relative;
  width: min(680px, 92vw);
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
  background: var(--yellow);
  border: 1.5px solid var(--ink);
  border-radius: 9px;
}
.icon-btn.close {
  margin-left: auto;
}
.tabs {
  display: flex;
  gap: 8px;
  padding: 10px 16px;
  border-bottom: 1.5px solid var(--border);
  background: var(--surface);
}
.content {
  overflow-y: auto;
  padding: 14px 18px;
}
.season {
  margin-bottom: 16px;
}
.season-title {
  margin: 0 0 6px;
  font-size: 15px;
  font-weight: 800;
  color: var(--ink);
}
.entry {
  display: flex;
  gap: 10px;
  padding: 4px 0;
  font-size: var(--t-s);
  border-bottom: 1px dashed var(--border-subtle);
}
.day {
  flex: none;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.text {
  color: var(--text);
}
.stats {
  list-style: none;
  margin: 0;
  padding: 0;
}
.stats li {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 8px 0;
  border-bottom: 1px dashed var(--border-subtle);
}
.stats span {
  color: var(--muted);
}
.empty {
  color: var(--muted);
  padding: 24px 0;
  text-align: center;
}
.faint {
  margin-top: 12px;
}
</style>

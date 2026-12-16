<template>
  <header class="topbar" aria-label="时间与天气">
    <div class="brand">
      <span class="mark" aria-hidden="true"><Sprout :size="20" :stroke-width="2.2" /></span>
      <strong>雾河镇</strong>
    </div>
    <div class="time chip-lg" :title="`${seasonName}季，${weatherName}`">
      <component :is="weatherIcon" :size="17" :stroke-width="2.2" aria-hidden="true" />
      <span class="num">{{ seasonName }} 第{{ day }}日 {{ hhmm(minute) }}</span>
      <span class="sub">{{ shichen(minute) }}</span>
      <span class="sep" aria-hidden="true" />
      <span>{{ weatherName }}</span>
    </div>
    <span v-if="marketDay" class="chip lime">集市日</span>
    <span v-if="flood" class="chip alert">筑堤 {{ flood.donated }}/{{ flood.goal }} 木材</span>
    <span v-if="!store.state.replay" class="chip ff" role="group" aria-label="时间快进">
      <button class="ff-btn" :disabled="ffBusy" @click="fastForward(30)">
        {{ ffBusy ? "快进中…" : "⏩ 快进1月" }}
      </button>
      <button class="ff-btn" :disabled="ffBusy" @click="fastForward(60)">快进半年</button>
      <button class="ff-btn" :disabled="ffBusy" @click="fastForward(120)">快进1年</button>
    </span>
    <button class="chip chronicle-btn" :disabled="!!store.state.replay" @click="openChronicle">📜 镇志</button>
    <button class="chip chronicle-btn" :disabled="!!store.state.replay" @click="openGod">👁 上帝之手</button>
    <p v-if="card" class="card-text">{{ card }}</p>
  </header>
</template>

<script setup lang="ts">
import { Cloud, CloudFog, CloudLightning, CloudRain, Sprout, Sun } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref } from "vue";
import { store } from "../../state/store";
import { hhmm, shichen } from "../format";

const world = store.world;
const local = ref(0);
const timer = setInterval(() => (local.value = performance.now()), 1000);
onBeforeUnmount(() => clearInterval(timer));

const shown = computed(() => store.state.replay?.world ?? world.value);
const minute = computed(() => {
  const w = shown.value;
  if (!w) return 480;
  if (store.state.replay) return w.minute;
  const timing = store.state.catalog?.time;
  const elapsed = Math.max(0, (local.value - store.state.clockReceivedAt) / 1000);
  const progress = Math.min(0.999, (w.tick_progress ?? 0) + elapsed / (timing?.tick_seconds ?? 12.5));
  return (
    w.minute + Math.min((timing?.minutes_per_tick ?? 10) - 1, Math.floor(progress * (timing?.minutes_per_tick ?? 10)))
  );
});
const weather = computed(() => shown.value?.weather ?? "sunny");
const weatherIcon = computed(
  () => ({ sunny: Sun, cloudy: Cloud, rain: CloudRain, storm: CloudLightning, fog: CloudFog })[weather.value] ?? Sun,
);
const weatherName = computed(() => store.state.catalog?.weather[weather.value] ?? "");
const seasonName = computed(() => store.state.catalog?.seasons[shown.value?.season ?? "spring"] ?? "春");
const day = computed(() => shown.value?.day ?? 1);
const marketDay = computed(() => world.value?.market_day.active ?? false);
const card = computed(() => world.value?.director.card_text ?? "");
const flood = computed(() => {
  const f = world.value?.director.flood;
  return f && !f.settled && world.value && world.value.tick < f.deadline ? f : null;
});
const ffBusy = computed(() => store.state.fastForward);
function openChronicle(): void {
  store.state.showChronicle = true;
  void store.loadChronicle();
}
function openGod(): void {
  store.state.showGod = true;
}
async function fastForward(days: number): Promise<void> {
  if (ffBusy.value) return;
  store.state.fastForward = true;
  const ok = await store.command({ type: "fast_forward", days });
  if (ok === null)
    store.state.fastForward = false; // rejected: show toast, unlock
  else setTimeout(() => (store.state.fastForward = false), 120000); // safety net
}
</script>

<style scoped>
.topbar {
  position: absolute;
  top: 16px;
  left: 16px;
  right: 380px;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  pointer-events: none;
}
.topbar > * {
  pointer-events: auto;
}
.brand {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 5px 14px 5px 6px;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: 12px;
  box-shadow: var(--shadow);
}
.brand strong {
  font-size: 19px;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ink);
}
.mark {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  background: var(--lime);
  border: 1.5px solid var(--ink);
  border-radius: 10px 8px 11px 7px;
  transform: rotate(-5deg);
  color: var(--ink);
}
.chip-lg {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 40px;
  padding: 4px 14px;
  border: 1.5px solid var(--border);
  border-radius: 999px;
  box-shadow: var(--shadow);
  font-weight: 650;
  font-size: var(--t-m);
}
.time {
  background: var(--yellow);
}
.sub {
  color: var(--muted);
  font-weight: 500;
}
.sep {
  width: 1.5px;
  height: 14px;
  background: rgba(22, 22, 22, 0.35);
}
.chip.alert {
  background: var(--red);
  color: #fff;
  min-height: 28px;
}
.chip.ff {
  gap: 4px;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--surface);
}
.ff-btn {
  border: 1.5px solid var(--border);
  border-radius: 999px;
  background: var(--lime);
  color: var(--ink);
  font-weight: 700;
  font-size: var(--t-s);
  padding: 3px 10px;
  cursor: pointer;
}
.chronicle-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 3px 12px;
  border: 1.5px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  font-weight: 700;
  font-size: var(--t-s);
  color: var(--ink);
  cursor: pointer;
  box-shadow: var(--shadow);
}
.chronicle-btn:disabled {
  opacity: 0.5;
  cursor: default;
}
.ff-btn:disabled {
  background: var(--border);
  color: var(--muted);
  cursor: wait;
}
.card-text {
  margin: 0;
  max-width: 420px;
  padding: 6px 12px;
  background: rgba(255, 255, 255, 0.92);
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
  font-size: var(--t-s);
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
@media (max-width: 1100px) {
  .card-text {
    display: none;
  }
}
</style>

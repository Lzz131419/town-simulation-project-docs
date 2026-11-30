<template>
  <div class="stack">
    <PanelTabs v-model="filter" :tabs="FILTERS" />
    <section v-if="report && filter === 'town'" class="report box">
      <h3>近来的小镇</h3>
      <svg viewBox="0 0 300 70" class="spark" role="img" aria-label="公库余额与居民人均镇币走势">
        <polyline :points="line(report.days.map((d) => d.treasury))" class="treasury" />
        <polyline :points="line(report.days.map((d) => d.cash / Math.max(1, d.residents)))" class="cash" />
      </svg>
      <p class="legend">
        <span><i class="key treasury" />公库余额</span>
        <span><i class="key cash" />居民人均镇币</span>
      </p>
      <div class="stats">
        <div>
          <b class="num">{{ report.town.trades }}</b><span>笔买卖</span>
        </div>
        <div>
          <b class="num">{{ report.town.deliveries }}</b><span>次交付</span>
        </div>
        <div>
          <b class="num">{{ report.town.festivals }}</b><span>场灯会</span>
        </div>
      </div>
      <ol class="leaders">
        <li v-for="(l, i) in report.leaders.slice(0, 5)" :key="l.id">
          <span class="rank num">{{ i + 1 }}</span>
          <strong>{{ l.name }}</strong>
          <span class="faint num">{{ l.xp }} 经验</span>
        </li>
      </ol>
    </section>
    <p v-if="!groups.length" class="empty">这里还没有记事</p>
    <section v-for="g in groups" :key="g.day" class="day">
      <h3 class="day-head">第{{ g.day }}日</h3>
      <ul class="feed">
        <li v-for="e in g.items" :key="e.seq" :class="{ mine: involves(e), town: TOWN.has(e.type) }">
          <span class="t num">{{ hhmm(minuteOf(e.tick)) }}</span>
          <span class="x">{{ e.text }}</span>
        </li>
      </ul>
    </section>
    <button v-if="!exhausted" class="btn small more" :disabled="loading" @click="more">加载更早的记事</button>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { api } from "../../state/api";
import { store } from "../../state/store";
import type { FeedEvent } from "../../state/types";
import { hhmm } from "../format";
import PanelTabs from "./PanelTabs.vue";

const FILTERS = [
  { id: "all", label: "全部" },
  { id: "mine", label: "与我有关" },
  { id: "town", label: "小镇大事" },
];
const T = () => store.state.catalog?.time ?? { start_minute: 480, minutes_per_tick: 10 };
function dayOf(tick: number): number {
  return Math.floor((T().start_minute + tick * T().minutes_per_tick) / 1440) + 1;
}
function minuteOf(tick: number): number {
  return (T().start_minute + tick * T().minutes_per_tick) % 1440;
}
const TOWN = new Set([
  "card",
  "weather",
  "season",
  "festival",
  "festival.scheduled",
  "hall.proposed",
  "hall.closed",
  "project.completed",
  "flood",
  "market_day",
  "levy",
  "market.shipped",
  "day",
]);
const filter = ref("all");
const older = ref<FeedEvent[]>([]);
const loading = ref(false);
const exhausted = ref(false);
type Report = {
  days: { treasury: number; cash: number; residents: number }[];
  town: { trades: number; deliveries: number; festivals: number };
  leaders: { id: string; name: string; xp: number; reputation: number }[];
};
const report = ref<Report | null>(null);
const uid = computed(() => store.state.user?.id ?? "");

function involves(e: FeedEvent): boolean {
  const d = e.data ?? {};
  return (
    e.actor === uid.value ||
    [d.partner, d.buyer, d.seller].includes(uid.value) ||
    ((d.participants as string[]) ?? []).includes(uid.value)
  );
}
const all = computed(() => {
  const seen = new Set<number>();
  return [...store.state.feed]
    .reverse()
    .concat(older.value)
    .filter((e) => !seen.has(e.seq) && seen.add(e.seq));
});
const shown = computed(() =>
  all.value
    .filter((e) => (filter.value === "mine" ? involves(e) : filter.value === "town" ? TOWN.has(e.type) : true))
    .slice(0, 200),
);

const groups = computed(() => {
  const out: { day: number; items: FeedEvent[] }[] = [];
  for (const e of shown.value) {
    const d = dayOf(e.tick);
    if (!out.length || out[out.length - 1].day !== d) out.push({ day: d, items: [] });
    out[out.length - 1].items.push(e);
  }
  return out;
});

async function more(): Promise<void> {
  loading.value = true;
  const oldest = all.value[all.value.length - 1]?.seq;
  const q = new URLSearchParams({ limit: "60" });
  if (oldest) q.set("before", String(oldest));
  if (filter.value === "mine") q.set("mine", "true");
  if (filter.value === "town") q.set("types", [...TOWN].join(","));
  try {
    const r = await api.get<{ events: FeedEvent[] }>(`/api/events?${q}`);
    older.value.push(...r.events);
    exhausted.value = r.events.length < 60;
  } finally {
    loading.value = false;
  }
}
function line(values: number[]): string {
  if (!values.length) return "";
  const max = Math.max(1, ...values);
  return values.map((v, i) => `${(i / Math.max(1, values.length - 1)) * 300},${66 - (v / max) * 60}`).join(" ");
}
watch(filter, () => {
  older.value = [];
  exhausted.value = false;
});
onMounted(async () => {
  report.value = await api.get<Report>("/api/report").catch(() => null);
});
</script>

<style scoped>
.report {
  display: grid;
  gap: 10px;
}
.spark {
  width: 100%;
  height: 72px;
  border-bottom: 1.5px solid var(--border-subtle);
}
polyline {
  fill: none;
  stroke-width: 2.5;
  stroke-linejoin: round;
}
polyline.treasury {
  stroke: var(--ink);
}
polyline.cash {
  stroke: #e0a300;
}
.legend {
  display: flex;
  gap: 16px;
  margin: 0;
  font-size: var(--t-xs);
  color: var(--muted);
}
.key {
  display: inline-block;
  width: 14px;
  height: 4px;
  margin-right: 5px;
  vertical-align: middle;
  border-radius: 2px;
}
.key.treasury {
  background: var(--ink);
}
.key.cash {
  background: #e0a300;
}
.stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
}
.stats div {
  display: grid;
  justify-items: center;
  padding: 8px 0;
}
.stats div + div {
  border-left: 1.5px solid var(--border-subtle);
}
.stats b {
  font-size: 22px;
  color: var(--ink);
}
.stats span {
  font-size: var(--t-xs);
  color: var(--muted);
}
.leaders {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
  font-size: var(--t-s);
}
.leaders li {
  display: grid;
  grid-template-columns: 24px 1fr auto;
  align-items: center;
  gap: 8px;
}
.rank {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  font-size: 11px;
  font-weight: 700;
}
.leaders li:first-child .rank {
  background: var(--lime);
}
.day-head {
  position: sticky;
  top: -4px;
  z-index: 1;
  display: inline-block;
  margin-bottom: 6px;
  padding: 1px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: var(--yellow);
  font-size: var(--t-s);
}
.feed {
  list-style: none;
  margin: 0;
  padding: 0;
}
.feed li {
  position: relative;
  display: grid;
  grid-template-columns: 48px 1fr;
  gap: 10px;
  padding: 8px 6px 8px 16px;
  border-bottom: 1.5px solid var(--border-subtle);
  font-size: var(--t-m);
  line-height: 1.55;
}
.feed li::before {
  content: "";
  position: absolute;
  left: 2px;
  top: 15px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--border-subtle);
}
.feed li.town::before {
  width: 9px;
  height: 9px;
  top: 13px;
  left: 1px;
  border: 1.5px solid var(--ink);
  background: var(--blue);
}
.feed li.mine::before {
  width: 9px;
  height: 9px;
  top: 13px;
  left: 1px;
  border: 1.5px solid var(--ink);
  background: var(--lime);
}
.feed li.mine .x {
  font-weight: 650;
  color: var(--ink);
}
.t {
  color: var(--faint);
  font-size: var(--t-s);
  padding-top: 1px;
}
.more {
  justify-self: center;
}
</style>

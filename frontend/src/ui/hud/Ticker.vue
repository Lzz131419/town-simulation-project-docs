<template>
  <TransitionGroup name="toast" tag="ul" class="toasts" :class="{ aside: !!store.state.drawer }" aria-live="polite">
    <li v-for="t in store.state.toasts" :key="t.id" class="toast" :class="t.tone">
      <Check v-if="t.tone === 'good'" :size="16" :stroke-width="2.6" aria-hidden="true" />
      <AlertCircle v-else-if="t.tone === 'bad'" :size="16" :stroke-width="2.4" aria-hidden="true" />
      <Info v-else :size="16" :stroke-width="2.4" aria-hidden="true" />
      <span>{{ t.text }}</span>
    </li>
  </TransitionGroup>
  <aside v-if="recent.length" class="feed mount" :class="{ folded }" aria-label="小镇动态">
    <button class="feed-head" :aria-expanded="!folded" @click="folded = !folded">
      <span class="dot" aria-hidden="true" />
      <strong>小镇动态</strong>
      <ChevronDown :size="16" class="chev" aria-hidden="true" />
    </button>
    <ul v-if="!folded">
      <li v-for="e in recent" :key="e.seq" :class="kind(e)">
        <span class="t num">{{ hhmm(minuteOf(e.tick)) }}</span>
        <span class="x">{{ e.text }}</span>
      </li>
    </ul>
  </aside>
</template>

<script setup lang="ts">
import { AlertCircle, Check, ChevronDown, Info } from "lucide-vue-next";
import { computed, ref } from "vue";
import { store } from "../../state/store";
import type { FeedEvent } from "../../state/types";
import { hhmm } from "../format";

const TOWN = new Set([
  "card",
  "weather",
  "festival",
  "festival.scheduled",
  "hall.proposed",
  "hall.closed",
  "project.completed",
  "flood",
  "market_day",
]);
const SHOWN = new Set([
  ...TOWN,
  "book.trade",
  "badge",
  "level_up",
  "twin.ask",
  "home.claimed",
  "presence",
  "family.dinner",
  "say",
  "action.done",
  "action.blocked",
  "plan.paused",
  "plan.finished",
]);
const uid = computed(() => store.state.user?.id ?? "");
const folded = ref(false);

const recent = computed(() => {
  const eligible = store.state.feed.filter(
    (e) =>
      SHOWN.has(e.type) &&
      (e.type !== "action.done" || e.actor === uid.value) &&
      (e.type !== "action.blocked" || e.actor === uid.value),
  );
  const seen = new Map<string, number>();
  const compact: FeedEvent[] = [];
  for (const e of [...eligible].reverse()) {
    const key = `${e.type}:${e.actor}:${e.text}`;
    const newer = seen.get(key);
    if (newer !== undefined && newer - e.tick < 6) continue;
    seen.set(key, e.tick);
    compact.push(e);
  }
  // Reserve room for recent town events; ordinary repetitive activity cannot bury them.
  const important = compact.filter((e) => TOWN.has(e.type)).slice(0, 2);
  const rest = compact.filter((e) => !important.includes(e)).slice(0, 5 - important.length);
  return [...important, ...rest].sort((a, b) => a.seq - b.seq);
});

function kind(e: FeedEvent): string {
  if (e.actor === uid.value) return "mine";
  if (TOWN.has(e.type)) return "town";
  return "";
}

function minuteOf(tick: number): number {
  const t = store.state.catalog?.time ?? { start_minute: 480, minutes_per_tick: 10 };
  return (t.start_minute + tick * t.minutes_per_tick) % 1440;
}
</script>

<style scoped>
.toasts {
  position: absolute;
  top: 72px;
  left: 50%;
  transform: translateX(-50%);
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  justify-items: center;
  gap: 8px;
  z-index: 30;
  pointer-events: none;
  transition: left 0.25s ease;
}
/* With a drawer open, centre toasts in the free space left of it. */
.toasts.aside {
  left: calc(50vw - 146px);
}
.toast {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: min(560px, 80vw);
  padding: 9px 16px;
  border-radius: 10px;
  background: var(--ink);
  color: #fff;
  font-size: var(--t-m);
  font-weight: 600;
  box-shadow: 4px 4px 0 var(--lime);
  pointer-events: auto;
}
.toast.bad {
  box-shadow: 4px 4px 0 var(--red);
}
.toast.info {
  box-shadow: 4px 4px 0 var(--blue);
}
.toast-enter-from {
  opacity: 0;
  transform: translateY(-8px);
}
.toast-enter-active {
  transition: all 0.2s ease-out;
}
.feed {
  position: absolute;
  left: 16px;
  bottom: 24px;
  width: min(380px, 34vw);
  padding: 4px 6px 8px;
  border-radius: 14px;
  box-shadow: var(--shadow);
  pointer-events: auto;
}
.feed.folded {
  width: auto;
  padding-bottom: 4px;
}
.feed-head {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px 8px 6px;
  border: 0;
  background: none;
  cursor: pointer;
  font-size: var(--t-m);
  color: var(--ink);
}
.dot {
  width: 9px;
  height: 9px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--lime);
}
.chev {
  margin-left: auto;
  color: var(--muted);
  transition: transform 0.15s;
}
.folded .chev {
  transform: rotate(-90deg);
}
ul:not(.toasts) {
  list-style: none;
  margin: 0;
  padding: 0;
}
.feed li {
  position: relative;
  display: grid;
  grid-template-columns: 42px 1fr;
  gap: 8px;
  padding: 6px 8px 6px 14px;
  border-top: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
  line-height: 1.5;
}
.feed li::before {
  content: "";
  position: absolute;
  left: 4px;
  top: 12px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--border-subtle);
}
.feed li.mine::before {
  width: 7px;
  height: 7px;
  top: 11px;
  left: 3px;
  border: 1.5px solid var(--ink);
  background: var(--lime);
}
.feed li.town::before {
  width: 7px;
  height: 7px;
  top: 11px;
  left: 3px;
  border: 1.5px solid var(--ink);
  background: var(--blue);
}
.t {
  color: var(--faint);
}
.x {
  color: var(--text);
}
@media (max-width: 720px) {
  .feed {
    display: none;
  }
}
</style>

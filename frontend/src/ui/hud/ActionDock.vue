<template>
  <section v-if="agent" class="dock" aria-label="行动">
    <div v-if="agent.sleeping" class="bar mount">
      <span class="status"><Moon :size="16" aria-hidden="true" />{{ agent.name }}正在睡觉</span>
      <button class="btn primary" @click="store.command({ type: 'wake' })">叫醒我</button>
    </div>
    <template v-else>
      <div v-if="agent.task" class="doing" :class="{ working: !!work }">
        <span class="pulse" aria-hidden="true" />
        <span>{{ agent.activity }}</span>
        <template v-if="work">
          <span
            class="meter"
            role="progressbar"
            :aria-valuenow="Math.round(work.p * 100)"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-label="agent.activity"
          >
            <i :style="{ width: `${Math.round(work.p * 100)}%` }" />
          </span>
          <span class="left num">{{ work.left > 1 ? `约${work.left}秒` : "快好了" }}</span>
        </template>
        <button
          class="btn small"
          :title="work ? '现在停下，这次的收获就没有了' : ''"
          @click="store.command({ type: 'cancel' })"
        >
          停下
        </button>
      </div>
      <div class="bar mount">
        <button
          class="btn"
          :disabled="!food"
          :title="food ? actionName(food) : '背包里没有吃的'"
          @click="food && store.act({ type: food })"
        >
          <Utensils :size="16" aria-hidden="true" />吃点东西
        </button>
        <button class="btn" @click="store.act({ type: 'rest' })">
          <BedDouble :size="16" aria-hidden="true" />回家睡觉
        </button>
        <template v-if="here">
          <span class="divider" aria-hidden="true" />
          <span class="here"><MapPin :size="15" aria-hidden="true" />{{ here.name }}</span>
          <button
            v-for="a in hereActions"
            :key="a.kind"
            class="btn primary"
            :title="a.hint"
            :disabled="a.disabled"
            @click="store.act({ type: a.kind })"
          >
            {{ a.name }}
          </button>
        </template>
        <span class="divider" aria-hidden="true" />
        <button class="btn" :class="{ lime: picking }" :aria-expanded="picking" @click="picking = !picking">
          <Navigation :size="16" aria-hidden="true" />前往…
        </button>
      </div>
    </template>
    <div v-if="picking" class="picker mount" role="menu">
      <div v-for="d in districts" :key="d.name" class="district">
        <h3>{{ d.name }}</h3>
        <div class="row wrap">
          <button v-for="p in d.places" :key="p.id" class="btn small" role="menuitem" @click="go(p.id)">
            {{ p.name }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { BedDouble, MapPin, Moon, Navigation, Utensils } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { store } from "../../state/store";
import { qty } from "../../state/types";
import { actionName, goods } from "../format";

const FOOD = ["eat_meal", "eat_soup", "eat_fruit", "eat"];
const DISTRICT = { center: "中心街区", south: "南岸", craft: "手作街区", east: "东岸原野", harbor: "渡口" } as Record<
  string,
  string
>;
const agent = computed(() => store.myAgent);
const picking = ref(false);

// Work progress between server frames: remember when the current tick arrived.
const now = ref(performance.now());
let base = { tick: 0, progress: 0, at: performance.now() };
watch(
  () => store.world.value?.tick,
  (t) => {
    base = { tick: t ?? 0, progress: store.world.value?.tick_progress ?? 0, at: performance.now() };
  },
  { immediate: true },
);
const timer = window.setInterval(() => (now.value = performance.now()), 250);
onBeforeUnmount(() => window.clearInterval(timer));

const work = computed(() => {
  const w = agent.value?.work;
  if (!w || agent.value?.path?.length) return null;
  const secs = store.state.catalog?.time.tick_seconds ?? 12.5;
  const tickNow = base.tick + Math.min(0.999, base.progress + (now.value - base.at) / 1000 / secs);
  const p = Math.max(0, Math.min(1, (tickNow - w.start) / Math.max(0.25, w.until - w.start)));
  return { p, left: Math.max(0, Math.ceil((w.until - tickNow) * secs)) };
});

const food = computed(() => {
  const a = agent.value;
  const cat = store.state.catalog;
  if (!a || !cat) return null;
  return (
    FOOD.find((k) => Object.entries(cat.actions[k].effect?.inputs ?? {}).every(([i, n]) => qty(a.inventory, i) >= n)) ??
    null
  );
});

const here = computed(() => {
  const a = agent.value;
  const cat = store.state.catalog;
  if (!a || !cat) return null;
  let best: { id: string; name: string } | null = null;
  let bestD = 2.5;
  for (const [id, p] of Object.entries(cat.places)) {
    const d = Math.hypot(p.x - a.x, p.z - a.z);
    if (d <= bestD) {
      bestD = d;
      best = { id, name: p.name };
    }
  }
  return best;
});

const hereActions = computed(() => {
  const cat = store.state.catalog;
  const a = agent.value;
  if (!cat || !a || !here.value) return [];
  return Object.entries(cat.actions)
    .filter(
      ([k, v]) => v.place === here.value!.id && !["buy", "sell", "contribute", "deliver", "talk", "gift"].includes(k),
    )
    .map(([kind, v]) => {
      const inputs = v.recipe?.inputs ?? v.effect?.inputs ?? {};
      const missing = Object.entries(inputs).some(([i, n]) => qty(a.inventory, i) < n);
      const hint = [
        v.energy ? `消耗${v.energy}精力` : "",
        Object.keys(inputs).length ? `需要${goods(inputs)}` : "",
        v.recipe ? `得到${goods(v.recipe.outputs)}` : "",
      ]
        .filter(Boolean)
        .join("，");
      return { kind, name: v.name, hint, disabled: missing };
    });
});

const districts = computed(() => {
  const cat = store.state.catalog;
  if (!cat) return [];
  const groups: Record<string, { id: string; name: string }[]> = {};
  for (const [id, p] of Object.entries(cat.places)) (groups[p.district] ??= []).push({ id, name: p.name });
  return Object.entries(groups).map(([d, places]) => ({ name: DISTRICT[d] ?? d, places }));
});

function go(place: string): void {
  picking.value = false;
  void store.act({ type: "go", place });
}
</script>

<style scoped>
.dock {
  position: absolute;
  left: 50%;
  bottom: 24px;
  transform: translateX(-50%);
  display: grid;
  justify-items: center;
  gap: 8px;
  pointer-events: auto;
  max-width: calc(100vw - 560px);
}
.bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 14px;
  box-shadow: var(--shadow);
}
.divider {
  width: 1.5px;
  height: 24px;
  background: var(--border-subtle);
}
.here,
.status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0 4px;
  font-weight: 700;
  color: var(--ink);
}
.doing {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 5px 6px 5px 12px;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: 999px;
  box-shadow: var(--shadow);
  font-size: var(--t-s);
  font-weight: 600;
}
.meter {
  position: relative;
  width: 96px;
  height: 10px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: var(--surface-2, #f2efe6);
  overflow: hidden;
}
.meter i {
  position: absolute;
  inset: 0 auto 0 0;
  background: var(--lime);
  border-right: 1.5px solid var(--ink);
  transition: width 0.25s linear;
}
.left {
  min-width: 46px;
  color: var(--muted);
  font-size: var(--t-xs, 12px);
}
.pulse {
  width: 9px;
  height: 9px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--lime);
  animation: pulse 1.4s ease-in-out infinite;
}
@keyframes pulse {
  50% {
    transform: scale(1.35);
  }
}
.picker {
  position: absolute;
  bottom: calc(100% + 10px);
  width: min(600px, calc(100vw - 32px));
  padding: 16px 18px;
  display: grid;
  gap: 12px;
}
.district h3 {
  font-size: var(--t-s);
  color: var(--muted);
  font-weight: 650;
  margin-bottom: 6px;
}
@media (max-width: 1200px) {
  .dock {
    max-width: calc(100vw - 140px);
    bottom: 230px;
  }
}
</style>

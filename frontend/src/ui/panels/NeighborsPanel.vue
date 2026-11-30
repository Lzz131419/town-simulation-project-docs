<template>
  <div v-if="w">
    <PanelTabs
      v-model="tab"
      :tabs="[
        { id: 'list', label: '街坊' },
        { id: 'web', label: '关系网' },
      ]"
    />
    <section v-if="tab === 'list'" class="stack">
      <ul class="people">
        <li v-for="a in people" :key="a.id" :class="{ me: a.id === uid }">
          <button class="who" @click="focus(a.id)">
            <span class="av" :style="{ background: safe(a.color) }">{{ a.name.slice(-1) }}</span>
            <strong>{{ a.name }}</strong>
            <span class="chip" :class="a.kind === 'player' ? (a.away ? 'quiet' : 'lime') : 'yellow'">{{
              a.kind === "player" ? (a.away ? "分身代管" : "在线") : a.personality
            }}</span>
          </button>
          <span class="act faint">{{ a.sleeping ? "在睡觉" : a.activity }}</span>
          <span v-if="a.id !== uid" class="rel" :title="relationWord(a.rel)">
            <span class="meter" :class="{ lime: a.rel >= 70 }"><i :style="{ width: a.rel + '%' }" /></span>
            <span class="rw">{{ relationWord(a.rel) }}</span>
          </span>
        </li>
      </ul>
    </section>
    <section v-else>
      <p class="hint small">线越粗，两人越亲近；只画关系“熟人”以上的连线。点名字可以在小镇里找到对方。</p>
      <svg viewBox="-150 -150 300 300" class="web box" role="img" aria-label="居民关系网">
        <line
          v-for="e in edges"
          :key="e.key"
          :x1="e.x1"
          :y1="e.y1"
          :x2="e.x2"
          :y2="e.y2"
          :stroke-width="e.w"
          :class="{ mine: e.mine }"
        />
        <g v-for="n in nodes" :key="n.id" class="node" :transform="`translate(${n.x},${n.y})`" @click="focus(n.id)">
          <circle r="9" :fill="n.color" :class="{ me: n.id === uid }" />
          <text :y="n.y < 0 ? -14 : 22">{{ n.name }}</text>
        </g>
      </svg>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { store } from "../../state/store";
import { relationWord } from "../format";
import PanelTabs from "./PanelTabs.vue";

const emit = defineEmits<{ focus: [id: string] }>();
const tab = ref("list");
const w = store.world;
const uid = computed(() => store.state.user?.id ?? "");

const people = computed(() => {
  const world = w.value;
  if (!world) return [];
  const me = world.agents[uid.value];
  return Object.values(world.agents)
    .map((a) => ({
      ...a,
      rel: me?.relations[a.id] ?? 30,
      personality: store.state.catalog?.personalities[a.personality]?.name ?? "",
    }))
    .sort((a, b) => (a.id === uid.value ? -1 : b.id === uid.value ? 1 : b.rel - a.rel));
});

const nodes = computed(() => {
  const list = people.value;
  return list.map((a, i) => {
    const ang = (i / list.length) * Math.PI * 2 - Math.PI / 2;
    return {
      id: a.id,
      name: a.name,
      color: /^#[0-9a-f]{6}$/i.test(a.color) ? a.color : "#888",
      x: Math.cos(ang) * 115,
      y: Math.sin(ang) * 115,
    };
  });
});
const edges = computed(() => {
  const world = w.value;
  if (!world) return [];
  const pos = Object.fromEntries(nodes.value.map((n) => [n.id, n]));
  const out = [];
  for (const a of Object.values(world.agents))
    for (const [b, v] of Object.entries(a.relations)) {
      if (a.id >= b || !pos[b] || !pos[a.id]) continue;
      const back = world.agents[b]?.relations[a.id] ?? v;
      const m = (v + back) / 2;
      if (m < 50) continue;
      out.push({
        key: a.id + b,
        x1: pos[a.id].x,
        y1: pos[a.id].y,
        x2: pos[b].x,
        y2: pos[b].y,
        w: (m - 40) / 12,
        mine: a.id === uid.value || b === uid.value,
      });
    }
  return out;
});

function safe(c: string): string {
  return /^#[0-9a-f]{6}$/i.test(c) ? c : "#888";
}
function focus(id: string): void {
  const a = w.value?.agents[id];
  if (!a) return;
  emit("focus", id);
  window.dispatchEvent(new CustomEvent("town:focus-agent", { detail: id }));
}
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
}
.hint {
  margin: 0 0 10px;
  padding: 7px 11px;
  border-radius: 9px;
  background: var(--surface-muted);
  color: var(--muted);
}
.people {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
}
.people li {
  display: grid;
  grid-template-columns: 1fr 86px;
  gap: 2px 12px;
  align-items: center;
  padding: 8px 12px;
  border: 1.5px solid var(--border-subtle);
  border-radius: var(--radius);
  transition: border-color 0.12s;
}
.people li:hover {
  border-color: var(--ink);
}
.people li.me {
  border-color: var(--ink);
  background: var(--surface-soft);
  box-shadow: 2px 2px 0 var(--ink);
}
.who {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 0;
  background: none;
  padding: 0;
  cursor: pointer;
  text-align: left;
  font: inherit;
  color: var(--ink);
}
.who strong {
  font-size: var(--t-m);
}
.who .chip {
  padding: 0 7px;
  font-size: 11px;
}
.av {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  text-shadow: 0 1px 0 rgba(0, 0, 0, 0.3);
}
.act {
  grid-column: 1;
  font-size: var(--t-xs);
  padding-left: 36px;
}
.rel {
  grid-column: 2;
  grid-row: 1 / span 2;
  display: grid;
  gap: 3px;
  justify-items: end;
}
.rel .meter {
  width: 100%;
}
.rw {
  font-size: 11px;
  color: var(--muted);
}
.web {
  width: 100%;
  height: auto;
  padding: 6px;
  background: var(--surface-soft);
}
.web line {
  stroke: #bdbdb3;
}
.web line.mine {
  stroke: var(--ink);
}
.node {
  cursor: pointer;
}
.node circle {
  stroke: var(--ink);
  stroke-width: 1.5;
}
.node circle.me {
  stroke-width: 3;
}
.node text {
  font: 700 10px var(--sans);
  text-anchor: middle;
  fill: var(--ink);
  paint-order: stroke;
  stroke: #fff;
  stroke-width: 3px;
}
</style>

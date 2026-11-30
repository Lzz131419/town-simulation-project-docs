<template>
  <div class="companion">
    <header class="top mount">
      <span class="av">{{ agent?.name.slice(-1) }}</span>
      <div class="who">
        <strong>{{ agent?.name }}</strong>
        <span class="faint small">{{ w?.clock }} · {{ weather }}</span>
      </div>
      <span class="chip yellow num"><Coins :size="14" />{{ agent?.cash ?? 0 }}</span>
      <button class="icon-btn" aria-label="退出" title="退出" @click="store.logout()"><LogOut :size="17" /></button>
    </header>
    <section v-if="agent" class="card mount">
      <p class="act">{{ agent.sleeping ? "正在睡觉" : agent.activity }}</p>
      <div v-for="m in meters" :key="m.label" class="m">
        <span class="small">{{ m.label }}</span><span class="meter" :class="m.tone"
          ><i :style="{ width: m.v + '%' }" /></span
        ><span class="num small">{{ m.v }}</span>
      </div>
      <div class="control" role="radiogroup" aria-label="控制方式">
        <button
          v-for="c in CONTROLS"
          :key="c.mode"
          role="radio"
          :aria-checked="agent.control === c.mode"
          :class="{ on: agent.control === c.mode }"
          @click="store.command({ type: 'control', mode: c.mode })"
        >
          {{ c.label }}
        </button>
      </div>
    </section>
    <nav class="tabs mount">
      <button v-for="t in TABS" :key="t.id" :class="{ on: tab === t.id }" @click="tab = t.id">
        <component :is="t.icon" :size="17" />{{ t.label }}
      </button>
    </nav>
    <main class="card mount">
      <TwinPanel v-if="tab === 'twin'" />
      <LettersPanel v-else-if="tab === 'letters'" />
      <HallPanel v-else-if="tab === 'hall'" />
      <article v-else-if="tab === 'paper'" class="paper">
        <template v-if="store.state.paper">
          <h2>{{ store.state.paper.headline }}</h2>
          <section v-for="a in store.state.paper.articles" :key="a.title" class="box">
            <h3>{{ a.title }}</h3>
            <p>{{ a.body }}</p>
          </section>
        </template>
        <p v-else class="empty">第一期日报会在明天凌晨出版</p>
      </article>
    </main>
    <p class="faint small foot">手机上是轻量版：看动态、批准分身、读日报、写信。完整的小镇请在电脑上打开。</p>
    <DigestModal />
  </div>
</template>

<script setup lang="ts">
import { Coins, Landmark, LogOut, Mail, Newspaper, Sparkles } from "lucide-vue-next";
import { computed, ref } from "vue";
import { store } from "../../state/store";
import DigestModal from "../modals/DigestModal.vue";
import HallPanel from "../panels/HallPanel.vue";
import LettersPanel from "../panels/LettersPanel.vue";
import TwinPanel from "../panels/TwinPanel.vue";

const CONTROLS = [
  { mode: "manual", label: "亲自" },
  { mode: "plan", label: "按计划" },
  { mode: "auto", label: "托管" },
];
const TABS = [
  { id: "twin", label: "分身", icon: Sparkles },
  { id: "paper", label: "日报", icon: Newspaper },
  { id: "letters", label: "信笺", icon: Mail },
  { id: "hall", label: "议事", icon: Landmark },
];
const tab = ref("twin");
const w = store.world;
const agent = computed(() => store.myAgent);
const weather = computed(() => store.state.catalog?.weather[w.value?.weather ?? "sunny"] ?? "");
const meters = computed(() => {
  const a = agent.value!;
  return [
    { label: "精力", v: a.energy, tone: a.energy < 25 ? "warn" : "" },
    { label: "饱腹", v: 100 - a.hunger, tone: a.hunger > 70 ? "warn" : "lime" },
    { label: "心情", v: a.mood, tone: "" },
  ];
});
</script>

<style scoped>
.companion {
  position: fixed;
  inset: 0;
  overflow: auto;
  background: var(--surface-soft);
  padding: 12px 12px 24px;
  display: grid;
  gap: 12px;
  align-content: start;
}
.top {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
}
.av {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--lime);
  font-weight: 900;
}
.who {
  flex: 1;
  display: grid;
}
.who strong {
  font-size: var(--t-l);
}
.card {
  padding: 14px;
}
.act {
  margin: 0 0 8px;
  font-weight: 650;
  color: var(--ink);
}
.m {
  display: grid;
  grid-template-columns: 34px 1fr 28px;
  gap: 8px;
  align-items: center;
  margin: 6px 0;
}
.control {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin-top: 12px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  overflow: hidden;
}
.control button {
  border: 0;
  background: var(--surface);
  padding: 8px 0;
  font: 650 var(--t-s) var(--sans);
  color: var(--muted);
  cursor: pointer;
}
.control button + button {
  border-left: 1.5px solid var(--ink);
}
.control button.on {
  background: var(--lime);
  color: var(--ink);
}
.tabs {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;
  padding: 4px;
  border-radius: 14px;
}
.tabs button {
  display: grid;
  justify-items: center;
  gap: 2px;
  border: 1.5px solid transparent;
  border-radius: 10px;
  background: transparent;
  padding: 6px 0;
  font: 650 var(--t-xs) var(--sans);
  color: var(--muted);
  cursor: pointer;
}
.tabs button.on {
  border-color: var(--ink);
  background: var(--lime);
  color: var(--ink);
}
.paper {
  display: grid;
  gap: 10px;
}
.paper h2 {
  font-size: 20px;
  font-weight: 900;
}
.paper p {
  margin: 4px 0 0;
  line-height: 1.8;
}
.small {
  font-size: var(--t-xs);
}
.foot {
  text-align: center;
}
</style>

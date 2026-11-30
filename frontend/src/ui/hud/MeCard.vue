<template>
  <section v-if="agent" class="me mount" aria-label="我的居民">
    <header class="row">
      <span class="avatar" aria-hidden="true">{{ agent.name.slice(-1) }}</span>
      <div class="who">
        <div class="row name-line">
          <strong>{{ agent.name }}</strong>
          <span class="chip lime">{{ agent.level }} 级</span>
        </div>
        <p class="activity">{{ activity }}</p>
      </div>
    </header>
    <div class="meters">
      <div v-for="m in meters" :key="m.key" class="m">
        <span class="label">{{ m.label }}</span>
        <span class="meter" :class="m.tone"><i :style="{ width: m.value + '%' }" /></span>
        <span class="num v" :class="{ low: m.tone === 'warn' }">{{ m.value }}</span>
      </div>
    </div>
    <div class="control" role="radiogroup" aria-label="谁来安排行动">
      <button
        v-for="c in CONTROLS"
        :key="c.mode"
        role="radio"
        :aria-checked="agent.control === c.mode"
        :class="{ on: agent.control === c.mode }"
        :title="c.hint"
        @click="setControl(c.mode)"
      >
        {{ c.label }}
      </button>
    </div>
    <p v-if="agent.control === 'plan'" class="note">计划还剩 {{ me?.plan.length ?? 0 }} 步</p>
    <button v-if="pending" class="pending" @click="store.state.drawer = 'twin'">
      <BellRing :size="14" aria-hidden="true" /> 分身有 {{ pending }} 件事等你批准
    </button>
  </section>
</template>

<script setup lang="ts">
import { BellRing } from "lucide-vue-next";
import { computed } from "vue";
import { store } from "../../state/store";

const CONTROLS = [
  { mode: "manual", label: "亲自", hint: "你点什么，居民就做什么" },
  { mode: "plan", label: "按计划", hint: "依次执行“我的分身”里排好的计划" },
  { mode: "auto", label: "托管", hint: "按你的习惯和委托契约自己生活" },
] as const;

const agent = computed(() => store.myAgent);
const me = store.me;
const pending = computed(() => me.value?.pending.length ?? 0);
const activity = computed(() => {
  const a = agent.value;
  if (!a) return "";
  if (a.sleeping) return a.home ? "在家安睡" : "在长椅上打盹";
  return a.activity;
});
const meters = computed(() => {
  const a = agent.value!;
  return [
    { key: "energy", label: "精力", value: a.energy, tone: a.energy < 25 ? "warn" : "" },
    { key: "full", label: "饱腹", value: 100 - a.hunger, tone: a.hunger > 70 ? "warn" : "" },
    { key: "mood", label: "心情", value: a.mood, tone: a.mood < 30 ? "warn" : "" },
  ];
});

function setControl(mode: string): void {
  void store.command({ type: "control", mode });
}
</script>

<style scoped>
.me {
  position: absolute;
  top: 76px;
  left: 16px;
  width: 260px;
  padding: 14px 16px 14px;
  pointer-events: auto;
}
header {
  align-items: center;
  gap: 11px;
}
.avatar {
  flex: none;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--surface);
  font-size: 18px;
  font-weight: 750;
  color: var(--ink);
}
.who {
  min-width: 0;
}
.name-line strong {
  font-size: 17px;
  font-weight: 750;
  color: var(--ink);
}
.activity {
  margin: 1px 0 0;
  font-size: var(--t-s);
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 180px;
}
.meters {
  display: grid;
  gap: 8px;
  margin: 14px 0 12px;
}
.m {
  display: grid;
  grid-template-columns: 32px 1fr 26px;
  align-items: center;
  gap: 8px;
  font-size: var(--t-s);
}
.label {
  color: var(--muted);
}
.v {
  text-align: right;
  font-weight: 650;
}
.v.low {
  color: var(--red-ink);
}
.control {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 4px;
  padding: 3px;
  border: 1.5px solid var(--border);
  border-radius: 10px;
}
.control button {
  border: 1.5px solid transparent;
  border-radius: 7px;
  background: transparent;
  padding: 4px 0;
  font-size: var(--t-s);
  font-weight: 600;
  color: var(--muted);
  cursor: pointer;
}
.control button:hover {
  color: var(--ink);
}
.control button.on {
  background: var(--lime);
  border-color: var(--ink);
  color: var(--ink);
}
.note {
  margin: 9px 0 0;
  font-size: var(--t-xs);
  color: var(--muted);
}
.pending {
  display: flex;
  align-items: center;
  gap: 5px;
  width: 100%;
  margin-top: 10px;
  padding: 6px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 9px;
  background: var(--pink);
  font-size: var(--t-s);
  font-weight: 650;
  cursor: pointer;
}
@media (max-width: 720px) {
  .me {
    top: auto;
    bottom: 150px;
    width: 230px;
  }
}
</style>

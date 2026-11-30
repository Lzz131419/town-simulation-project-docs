<template>
  <div v-if="w && cat">
    <PanelTabs
      v-model="tab"
      :tabs="[
        { id: 'works', label: '公共工程' },
        { id: 'votes', label: '议案', badge: toVote },
        { id: 'rules', label: '现行规定' },
      ]"
    />

    <section v-if="tab === 'works'" class="stack">
      <div v-if="flood" class="flood box">
        <h3>暴雨筑堤</h3>
        <p class="small">
          已捐 {{ flood.donated }}/{{ flood.goal }} 份木材，还剩约 {{ hoursLeft }} 小时。筑堤成功，桥就不会被冲断。
        </p>
        <span class="meter warn"><i :style="{ width: (flood.donated / flood.goal) * 100 + '%' }" /></span>
        <button class="btn primary small" @click="store.act({ type: 'reinforce' }, '去议事厅筑堤')">
          捐2份木材筑堤
        </button>
      </div>
      <article v-for="p in projects" :key="p.id" class="project box" :class="{ done: p.done }">
        <header class="row between">
          <h3>{{ p.name }}</h3>
          <span class="chip" :class="p.done ? 'lime' : 'yellow'">{{ p.done ? "已落成" : `建设中 ${p.pct}%` }}</span>
        </header>
        <p class="effect">{{ p.effect }}</p>
        <div v-for="n in p.needs" :key="n.item" class="need">
          <div class="row between">
            <span class="muted">{{ itemName(n.item) }}</span>
            <span class="num"
              ><b>{{ n.have }}</b> / {{ n.target }}</span
            >
          </div>
          <span class="meter" :class="{ lime: n.have >= n.target }"
            ><i :style="{ width: Math.min(100, (n.have / n.target) * 100) + '%' }"
          /></span>
        </div>
        <div v-if="!p.done" class="give">
          <select v-model="giveItem[p.id]" class="input" aria-label="捐什么">
            <option v-for="n in p.needs.filter((x) => x.have < x.target)" :key="n.item" :value="n.item">
              {{ itemName(n.item) }}
            </option>
          </select>
          <input v-model.number="giveQty[p.id]" class="input q" type="number" min="1" max="10" aria-label="数量" />
          <button class="btn primary" @click="give(p.id)">前往捐建</button>
        </div>
      </article>
    </section>

    <section v-else-if="tab === 'votes'" class="stack">
      <p class="muted small">
        每位居民一票，表决一天。赞成多于反对、且到场投票的人过半就通过。公库可用 {{ w.proposals.available }} 镇币。
      </p>
      <article v-for="p in open" :key="p.id" class="proposal box">
        <header class="row between">
          <h3>{{ p.text }}</h3>
          <span class="chip yellow">剩约 {{ Math.max(0, Math.ceil((p.closes - w.tick) / 6)) }} 小时</span>
        </header>
        <p class="small muted">
          {{ agentName(p.by) }}提议<template v-if="p.reason">：{{ p.reason }}</template>
        </p>
        <div class="tally">
          <span class="yes" :style="{ flex: count(p, 'yes') || 0.001 }">赞成 {{ count(p, "yes") }}</span>
          <span class="no" :style="{ flex: count(p, 'no') || 0.001 }">反对 {{ count(p, "no") }}</span>
        </div>
        <div class="row between">
          <span class="faint small">{{ p.votes[uid] ? "你已投票，可以改投" : "你还没投票" }}</span>
          <div class="row">
            <button class="btn small" :class="{ primary: p.votes[uid] === 'yes' }" @click="vote(p.id, 'yes')">
              赞成
            </button>
            <button class="btn small" :class="{ primary: p.votes[uid] === 'no' }" @click="vote(p.id, 'no')">
              反对
            </button>
          </div>
        </div>
      </article>
      <p v-if="!open.length" class="empty">眼下没有待表决的议案</p>
      <form class="propose box" @submit.prevent="propose">
        <h3>提一个议案</h3>
        <label class="field"
          >关于
          <select v-model="draft.kind">
            <option value="param">调整一项规定</option>
            <option value="fund">从公库拨款修工程</option>
            <option value="festival" :disabled="!w.projects.lantern_street?.done">举办灯会</option>
          </select>
        </label>
        <template v-if="draft.kind === 'param'">
          <label class="field"
            >规定
            <select v-model="draft.param">
              <option v-for="(v, k) in cat.params" :key="k" :value="k">
                {{ v.name }}（现在 {{ w.params[k] }}{{ v.unit }}）
              </option>
            </select>
          </label>
          <label class="field"
            >改为（{{ cat.params[draft.param].min }}–{{ cat.params[draft.param].max
            }}{{ cat.params[draft.param].unit }}）
            <input
              v-model.number="draft.value"
              type="number"
              :min="cat.params[draft.param].min"
              :max="cat.params[draft.param].max"
            />
          </label>
        </template>
        <template v-else-if="draft.kind === 'fund'">
          <label class="field"
            >工程
            <select v-model="draft.project">
              <option v-for="p in projects.filter((x) => !x.done)" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </label>
          <label class="field">拨款（镇币）<input v-model.number="draft.amount" type="number" min="1" /></label>
        </template>
        <label class="field">理由<input v-model="draft.reason" maxlength="120" placeholder="一句话说说为什么" /></label>
        <button class="btn primary" type="submit">提交议案</button>
      </form>
      <details v-if="closed.length">
        <summary class="muted small">往期议案</summary>
        <ul class="closed">
          <li v-for="p in closed" :key="p.id">
            <span :class="p.status">{{ p.status === "passed" ? "通过" : "未过" }}</span>{{ p.text
            }}<span class="faint small">{{ p.result }}</span>
          </li>
        </ul>
      </details>
    </section>

    <section v-else class="stack">
      <dl class="rules">
        <template v-for="(v, k) in cat.params" :key="k">
          <dt>{{ v.name }}</dt>
          <dd class="num">{{ w.params[k] }}{{ v.unit }}</dd>
          <dd class="faint small">{{ HELP[k] }}</dd>
        </template>
      </dl>
      <p class="small muted">
        公库现有 {{ w.treasury }} 镇币，其中 {{ w.treasury - w.proposals.available }} 已划给在建工程。
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { store } from "../../state/store";
import type { Proposal } from "../../state/types";
import { agentName, itemName } from "../format";
import PanelTabs from "./PanelTabs.vue";

const HELP: Record<string, string> = {
  market_tax_pct: "邻里挂单成交时，卖方交给公库的比例。",
  levy_pct: "每天按镇币结余（超过保留部分）收取的公共维护金。",
  commission_reward_pct: "交付站委托酬劳的倍率。",
  market_day_interval: "隔几天办一次集市日。",
};
const tab = ref("works");
const w = store.world;
const cat = computed(() => store.state.catalog);
const uid = computed(() => store.state.user?.id ?? "");
const giveItem = reactive<Record<string, string>>({});
const giveQty = reactive<Record<string, number>>({});
const draft = reactive({ kind: "param", param: "market_tax_pct", value: 1, project: "dock", amount: 50, reason: "" });

const projects = computed(() => {
  const world = w.value;
  const c = cat.value;
  if (!world || !c) return [];
  return Object.entries(c.projects)
    .map(([id, p]) => {
      const st = world.projects[id];
      const needs = Object.entries(p.needs).map(([item, target]) => ({ item, target, have: st?.progress[item] ?? 0 }));
      if (!giveItem[id]) giveItem[id] = needs.find((n) => n.have < n.target)?.item ?? "wood";
      if (!giveQty[id]) giveQty[id] = 2;
      const total = needs.reduce((acc, n) => acc + n.target, 0) || 1;
      const pct = Math.round((needs.reduce((acc, n) => acc + Math.min(n.have, n.target), 0) / total) * 100);
      return { id, name: p.name, effect: p.effect, done: st?.done ?? false, needs, pct };
    })
    .sort((a, b) => Number(a.done) - Number(b.done));
});
const flood = computed(() => {
  const f = w.value?.director.flood;
  return f && !f.settled && w.value && w.value.tick < f.deadline ? f : null;
});
const hoursLeft = computed(() =>
  flood.value && w.value ? Math.max(0, Math.ceil((flood.value.deadline - w.value.tick) / 6)) : 0,
);
const open = computed(() => (w.value?.proposals.items ?? []).filter((p) => p.status === "open"));
const closed = computed(() =>
  (w.value?.proposals.items ?? [])
    .filter((p) => p.status !== "open")
    .slice(-6)
    .reverse(),
);
const toVote = computed(() => open.value.filter((p) => !p.votes[uid.value]).length);

function count(p: Proposal, c: string): number {
  return Object.values(p.votes).filter((v) => v === c).length;
}
function give(pid: string): void {
  void store.act(
    { type: "contribute", project: pid, item: giveItem[pid], qty: Math.max(1, Math.min(10, giveQty[pid] || 1)) },
    "已出发去议事厅捐建",
  );
}
function vote(pid: number, choice: string): void {
  void store.command({ type: "vote", proposal: pid, choice }, choice === "yes" ? "投了赞成票" : "投了反对票");
}
function propose(): void {
  const body: Record<string, unknown> = { kind: draft.kind, reason: draft.reason };
  if (draft.kind === "param") Object.assign(body, { param: draft.param, value: draft.value });
  if (draft.kind === "fund") Object.assign(body, { project: draft.project, amount: draft.amount });
  void store.command({ type: "propose", proposal: body }, "议案已提交，表决一天");
}
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
  margin: 0;
}
.project {
  display: grid;
  gap: 10px;
}
.project.done {
  background: var(--surface-soft);
}
.project h3,
.proposal h3 {
  font-size: 16px;
}
.effect {
  margin: -4px 0 2px;
  font-size: var(--t-s);
  color: var(--muted);
}
.need {
  display: grid;
  gap: 5px;
  font-size: var(--t-s);
}
.need b {
  color: var(--ink);
}
.give {
  display: grid;
  grid-template-columns: 1fr 64px auto;
  gap: 8px;
  margin-top: 4px;
}
.give .input {
  min-height: 36px;
}
.flood {
  display: grid;
  gap: 8px;
  border-color: var(--ink);
  background: var(--pink);
}
.proposal {
  display: grid;
  gap: 8px;
}
.proposal header {
  align-items: flex-start;
  gap: 10px;
}
.tally {
  display: flex;
  height: 24px;
  border: 1.5px solid var(--ink);
  border-radius: 8px;
  overflow: hidden;
  font-size: 12px;
  font-weight: 650;
}
.tally span {
  display: flex;
  align-items: center;
  padding: 0 8px;
  white-space: nowrap;
  min-width: 64px;
}
.tally .yes {
  background: var(--lime);
}
.tally .no {
  background: var(--pink);
  border-left: 1.5px solid var(--ink);
}
.propose {
  display: grid;
  gap: 10px;
}
summary {
  cursor: pointer;
}
.closed {
  margin: 8px 0;
  padding-left: 0;
  list-style: none;
  display: grid;
  gap: 8px;
  font-size: var(--t-s);
}
.closed li {
  display: grid;
  grid-template-columns: 44px 1fr;
  gap: 2px 8px;
}
.closed li .faint {
  grid-column: 2;
}
.passed,
.rejected {
  justify-self: start;
  padding: 0 6px;
  border: 1.5px solid var(--ink);
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
}
.passed {
  background: var(--lime);
}
.rejected {
  background: var(--pink);
}
.rules {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 2px 12px;
  margin: 0;
}
.rules dt {
  font-weight: 700;
  color: var(--ink);
}
.rules dd {
  margin: 0;
  font-weight: 700;
}
.rules dd.small {
  grid-column: 1 / -1;
  padding-bottom: 10px;
  margin-bottom: 6px;
  border-bottom: 1.5px solid var(--border-subtle);
  font-weight: 400;
}
</style>

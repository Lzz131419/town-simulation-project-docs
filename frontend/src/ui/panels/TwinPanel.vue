<template>
  <div v-if="me && cat">
    <PanelTabs
      v-model="tab"
      :tabs="[
        { id: 'plan', label: '计划' },
        { id: 'ai', label: 'AI 规划' },
        { id: 'contract', label: '委托契约' },
        { id: 'log', label: '待办与记录', badge: me.pending.length },
      ]"
    />

    <section v-if="tab === 'plan'" class="stack">
      <p class="hint small">最多 8 步。保存后切到“按计划”，居民会依次去做；某一步做不成会停下来等你。</p>
      <ol v-if="steps.length" class="steps">
        <li v-for="(s, i) in steps" :key="i">
          <span class="no num">{{ i + 1 }}</span>
          <span class="what">{{ describeAction(s) }}</span>
          <button class="icon-btn sm" :disabled="i === 0" aria-label="上移" title="上移" @click="move(i, -1)">
            <ArrowUp :size="15" />
          </button>
          <button class="icon-btn sm" aria-label="删除" title="删除" @click="steps.splice(i, 1)">
            <Trash2 :size="15" />
          </button>
        </li>
      </ol>
      <p v-else class="empty">计划是空的，从下面添加第一步</p>
      <div class="add box">
        <label class="field"
          >添加一步
          <select v-model="pick.type">
            <optgroup v-for="g in groups" :key="g.label" :label="g.label">
              <option v-for="a in g.items" :key="a.id" :value="a.id">{{ a.name }}</option>
            </optgroup>
          </select>
        </label>
        <label v-if="needsItem" class="field"
          >物资
          <select v-model="pick.item">
            <option v-for="it in itemChoices" :key="it.id" :value="it.id">{{ it.name }}</option>
          </select>
        </label>
        <label v-if="pick.type === 'contribute'" class="field"
          >工程
          <select v-model="pick.project">
            <option v-for="(p, k) in cat.projects" :key="k" :value="k">{{ p.name }}</option>
          </select>
        </label>
        <label v-if="['buy', 'sell', 'contribute'].includes(pick.type)" class="field"
          >数量<input v-model.number="pick.qty" type="number" min="1" max="10"
        /></label>
        <label v-if="['talk', 'gift', 'visit'].includes(pick.type)" class="field"
          >对象
          <select v-model="pick.target">
            <option v-for="a in others" :key="a.id" :value="a.id">{{ a.name }}</option>
          </select>
        </label>
        <label v-if="pick.type === 'go'" class="field"
          >地点
          <select v-model="pick.place">
            <option v-for="(p, k) in cat.places" :key="k" :value="k">{{ p.name }}</option>
          </select>
        </label>
        <button class="btn" :disabled="steps.length >= 8" @click="addStep"><Plus :size="15" />加入计划</button>
      </div>
      <div class="row">
        <button class="btn" @click="savePlan(false)">保存计划</button>
        <button class="btn primary" :disabled="!steps.length" @click="savePlan(true)">保存并按计划行动</button>
      </div>
    </section>

    <section v-else-if="tab === 'ai'" class="stack">
      <template v-if="model?.configured">
        <p class="small muted">
          用你自己的模型（{{ model.model }}）排计划。今天已用 {{ model.usage.today }}/{{ model.usage.limit }}
          次；只在你在线时调用，离开后分身只按规则和契约生活。
        </p>
        <label class="field"
          >想让分身做什么<textarea
            v-model="instruction"
            maxlength="500"
            placeholder="比如：先填饱肚子，再攒木材去捐码头"
          />
        </label>
        <div class="row">
          <button class="btn primary" :disabled="thinking" @click="plan">
            {{ thinking ? "AI 正在想…" : "让 AI 排计划" }}
          </button>
          <button v-if="thinking" class="btn" @click="cancelPlan">取消</button>
        </div>
        <div v-if="result" class="result box">
          <p class="summary">{{ result.summary }}</p>
          <ol class="steps compact">
            <li v-for="(s, i) in result.steps" :key="i">{{ describeAction(s) }}</li>
          </ol>
          <button class="btn primary small" @click="startPlan">按这份计划行动</button>
        </div>
      </template>
      <p v-else class="muted small">
        填写一个兼容 OpenAI Chat Completions 的服务（服务商提供的 HTTPS /v1 地址），就能让 AI
        帮你排计划。不填也能正常玩。
      </p>
      <form class="model box" @submit.prevent="saveModel">
        <h3>模型连接</h3>
        <label class="field">接口地址<input v-model="mform.base_url" placeholder="https://服务商域名/v1" /></label>
        <label class="field">模型名<input v-model="mform.model" placeholder="例如 deepseek-chat" /></label>
        <label class="field"
          >API Key<input
            v-model="mform.api_key"
            type="password"
            autocomplete="off"
            :placeholder="model?.configured ? '留空则保持原来的密钥' : ''"
        /></label>
        <div class="row wrap">
          <button class="btn primary" type="submit">保存连接</button>
          <button v-if="model?.configured" type="button" class="btn" :disabled="thinking" @click="test">
            测试连接
          </button>
          <button v-if="model?.configured" type="button" class="btn quiet" @click="removeModel">删除</button>
        </div>
        <p v-if="model?.usage.recent.length" class="faint small">
          最近一次：{{
            model.usage.recent[0].status === "ok"
              ? "成功"
              : (model.usage.recent[0].error ?? model.usage.recent[0].status)
          }}
        </p>
      </form>
    </section>

    <section v-else-if="tab === 'contract'" class="stack">
      <p class="hint small">你离开时（或选择“托管”时），分身照你的习惯生活，但必须遵守这份契约。</p>
      <div class="grid2 box">
        <label class="field">保留余额（不花到这以下）<input v-model.number="c.reserve" type="number" min="0" /></label>
        <label class="field">每天最多花<input v-model.number="c.daily_budget" type="number" min="0" /></label>
        <label class="field">超过多少镇币先问我<input v-model.number="c.ask_above" type="number" min="0" /></label>
        <label class="field"
          >最低卖价（商行原价的 {{ Math.round(c.min_sell_ratio * 100) }}%）<input
            v-model.number="c.min_sell_ratio"
            type="range"
            min="0.5"
            max="1.5"
            step="0.05"
        /></label>
      </div>
      <fieldset>
        <legend class="small muted">允许分身做的事</legend>
        <label v-for="k in CATS" :key="k.id" class="check"
          ><input v-model="c.allow" type="checkbox" :value="k.id" />{{ k.label }}</label
        >
      </fieldset>
      <fieldset>
        <legend class="small muted">不许卖掉</legend>
        <label v-for="it in itemChoices" :key="it.id" class="check"
          ><input v-model="c.never_sell" type="checkbox" :value="it.id" />{{ it.name }}</label
        >
      </fieldset>
      <fieldset>
        <legend class="small muted">议事厅投票</legend>
        <label v-for="v in VOTES" :key="v.id" class="check"
          ><input v-model="c.vote" type="radio" :value="v.id" />{{ v.label }}</label
        >
      </fieldset>
      <button class="btn primary" @click="saveContract">保存契约</button>
      <hr class="rule" />
      <h3 class="sub">分身学到的习惯</h3>
      <p class="muted small">来自你亲自操作的记录，分身会更常做你常做的事。</p>
      <div v-for="s in style" :key="s.id" class="style">
        <span class="small">{{ s.label }}</span>
        <span class="meter lime"><i :style="{ width: s.pct + '%' }" /></span>
        <span class="num small">{{ s.n }}</span>
      </div>
      <p v-if="favourite" class="small">
        最常做的活：<span class="chip yellow">{{ favourite }}</span>
      </p>
    </section>

    <section v-else class="stack">
      <h3 class="sub">等你批准</h3>
      <p v-if="!me.pending.length" class="empty">没有待批准的请求</p>
      <ul class="pending">
        <li v-for="p in me.pending" :key="p.id">
          <span class="why"><BellRing :size="15" />{{ p.why }}（{{ p.cost }} 镇币）</span>
          <span class="row">
            <button class="btn small primary" @click="store.command({ type: 'twin.approve', pending: p.id }, '已批准')">
              批准
            </button>
            <button class="btn small" @click="store.command({ type: 'twin.reject', pending: p.id }, '已拒绝')">
              拒绝
            </button>
          </span>
        </li>
      </ul>
      <h3 class="sub">分身做过的决定</h3>
      <p v-if="!me.twin_log.length" class="empty">分身还没替你做过决定</p>
      <ul class="log">
        <li v-for="e in [...me.twin_log].reverse()" :key="e.id" :class="{ undone: e.undone }">
          <span class="faint small num">{{ tickLabel(e.tick) }}</span>
          <span>{{ e.text ?? e.kind }}</span>
          <button
            v-if="e.reversible && !e.undone && e.day === w?.day"
            class="btn small"
            @click="store.command({ type: 'twin.undo', entry: e.id }, '已撤销')"
          >
            撤销
          </button>
          <span v-else-if="e.undone" class="faint small">已撤销</span>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ArrowUp, BellRing, Plus, Trash2 } from "lucide-vue-next";
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api, ApiError } from "../../state/api";
import { store } from "../../state/store";
import type { Action, Contract } from "../../state/types";
import { actionName, describeAction, tickLabel } from "../format";
import PanelTabs from "./PanelTabs.vue";

const CATS = [
  { id: "production", label: "生产干活" },
  { id: "food", label: "吃喝" },
  { id: "trade", label: "买卖" },
  { id: "civic", label: "委托与捐建" },
  { id: "social", label: "串门聊天" },
  { id: "leisure", label: "消遣" },
  { id: "rest", label: "回家睡觉" },
];
const VOTES = [
  { id: "abstain", label: "弃权" },
  { id: "with_friends", label: "提议人是好朋友就赞成" },
  { id: "yes", label: "一律赞成" },
  { id: "no", label: "一律反对" },
];
const CAT_LABEL: Record<string, string> = {
  production: "生产",
  food: "吃喝",
  trade: "买卖",
  civic: "公益",
  social: "社交",
  leisure: "消遣",
  rest: "休息",
  move: "走动",
};

interface ModelInfo {
  configured: boolean;
  base_url: string;
  model: string;
  usage: { today: number; limit: number; recent: { status: string; error: string | null }[] };
}

const tab = ref("plan");
const me = store.me;
const w = store.world;
const cat = computed(() => store.state.catalog);
const steps = ref<Action[]>([]);
const pick = reactive<Action & { type: string }>({
  type: "farm",
  item: "bread",
  qty: 1,
  target: "",
  place: "plaza",
  project: "warehouse",
});
const c = reactive<Contract>({
  reserve: 20,
  daily_budget: 30,
  allow: [],
  never_sell: [],
  min_sell_ratio: 0.8,
  ask_above: 40,
  vote: "abstain",
});
const model = ref<ModelInfo | null>(null);
const mform = reactive({ base_url: "", model: "", api_key: "" });
const instruction = ref("");
const thinking = ref(false);
const result = ref<{ summary: string; steps: Action[] } | null>(null);

watch(
  () => me.value?.plan,
  (p) => (steps.value = p ? p.map((s) => ({ ...s })) : []),
  { immediate: true },
);
watch(
  () => me.value?.contract,
  (k) => k && Object.assign(c, JSON.parse(JSON.stringify(k))),
  { immediate: true },
);

const groups = computed(() => {
  const cc = cat.value;
  if (!cc) return [];
  const by: Record<string, { id: string; name: string }[]> = {};
  for (const [id, a] of Object.entries(cc.actions)) (by[a.category] ??= []).push({ id, name: a.name });
  return Object.entries(by).map(([k, items]) => ({ label: CAT_LABEL[k] ?? k, items }));
});
const needsItem = computed(() => ["buy", "sell", "contribute", "deliver", "gift"].includes(pick.type));
const itemChoices = computed(() => {
  const cc = cat.value;
  if (!cc) return [];
  if (pick.type === "deliver" && tab.value === "plan")
    return Object.entries(cc.requests).map(([id, r]) => ({ id, name: r.name }));
  if (pick.type === "contribute" && tab.value === "plan")
    return [
      { id: "wood", name: "木材" },
      { id: "cloth", name: "布料" },
      { id: "cash", name: "镇币" },
    ];
  return Object.entries(cc.items)
    .filter(([id]) => id !== "spoiled")
    .map(([id, v]) => ({ id, name: v.name }));
});
const others = computed(() => Object.values(w.value?.agents ?? {}).filter((a) => a.id !== store.state.user?.id));
const style = computed(() => {
  const s = me.value?.style ?? {};
  const keys = ["production", "trade", "social", "leisure", "civic", "generosity"];
  const labels: Record<string, string> = {
    production: "生产",
    trade: "买卖",
    social: "社交",
    leisure: "消遣",
    civic: "公益",
    generosity: "慷慨",
  };
  const max = Math.max(1, ...keys.map((k) => (s[k] as number) ?? 0));
  return keys.map((k) => ({
    id: k,
    label: labels[k],
    n: (s[k] as number) ?? 0,
    pct: (((s[k] as number) ?? 0) / max) * 100,
  }));
});
const favourite = computed(() => {
  const kinds = me.value?.style.kinds ?? {};
  const top = Object.entries(kinds).sort((a, b) => b[1] - a[1])[0];
  return top ? actionName(top[0]) : "";
});

function move(i: number, d: number): void {
  const [s] = steps.value.splice(i, 1);
  steps.value.splice(i + d, 0, s);
}
function addStep(): void {
  const a: Action = { type: pick.type };
  if (needsItem.value) a.item = pick.item;
  if (["buy", "sell", "contribute"].includes(pick.type)) a.qty = Math.max(1, Math.min(10, pick.qty ?? 1));
  if (pick.type === "contribute") a.project = pick.project;
  if (["talk", "gift", "visit"].includes(pick.type)) {
    if (!pick.target && pick.type !== "talk") return store.toast("请选择对象", "bad");
    if (pick.target) a.target = pick.target;
  }
  if (pick.type === "go") a.place = pick.place;
  steps.value.push(a);
}
async function savePlan(run: boolean): Promise<void> {
  const ok = await store.command({ type: "plan", steps: steps.value }, run ? undefined : "计划已保存");
  if (ok && run) await store.command({ type: "control", mode: "plan" }, "开始按计划行动");
}
async function startPlan(): Promise<void> {
  await store.command({ type: "control", mode: "plan" }, "开始按计划行动");
}
function saveContract(): void {
  void store.command({ type: "contract", contract: { ...c, min_sell_ratio: Number(c.min_sell_ratio) } }, "契约已更新");
}

async function loadModel(): Promise<void> {
  try {
    model.value = await api.get<ModelInfo>("/api/model");
    mform.base_url = model.value.base_url;
    mform.model = model.value.model;
  } catch {
    model.value = null;
  }
}
async function saveModel(): Promise<void> {
  try {
    await api.put("/api/model", mform);
    mform.api_key = "";
    store.toast("模型连接已保存", "good");
    await loadModel();
  } catch (e) {
    store.toast((e as ApiError).message, "bad");
  }
}
async function removeModel(): Promise<void> {
  await api.del("/api/model").catch(() => undefined);
  await loadModel();
}
async function plan(): Promise<void> {
  thinking.value = true;
  result.value = null;
  try {
    result.value = await api.post("/api/agent/plan", { instruction: instruction.value }, 60000);
    store.toast("AI 排好了计划，已存进计划栏", "good");
  } catch (e) {
    store.toast((e as ApiError).message, "bad", 7000);
  } finally {
    thinking.value = false;
    void loadModel();
  }
}
async function test(): Promise<void> {
  thinking.value = true;
  try {
    const r = await api.post<{ summary: string }>("/api/agent/test", {}, 60000);
    store.toast(`连接正常：${r.summary || "模型已回应"}`, "good", 6000);
  } catch (e) {
    store.toast((e as ApiError).message, "bad", 7000);
  } finally {
    thinking.value = false;
    void loadModel();
  }
}
async function cancelPlan(): Promise<void> {
  await api.post("/api/agent/cancel").catch(() => undefined);
}
onMounted(loadModel);
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
  margin: 0;
}
.hint {
  padding: 7px 11px;
  border-radius: 9px;
  background: var(--surface-muted);
  color: var(--muted);
  line-height: 1.6;
}
.sub {
  font-size: 15px;
}
.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
}
.steps li {
  display: grid;
  grid-template-columns: 26px 1fr auto auto;
  align-items: center;
  gap: 8px;
  padding: 7px 8px 7px 10px;
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
  background: var(--surface);
  font-size: var(--t-s);
}
.steps li:first-child {
  border-color: var(--ink);
  box-shadow: 2px 2px 0 var(--ink);
}
.steps .no {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--yellow);
  font-size: 12px;
  font-weight: 800;
}
.steps li:first-child .no {
  background: var(--lime);
}
.what {
  color: var(--ink);
  font-weight: 600;
}
.icon-btn.sm {
  width: 30px;
  height: 30px;
}
.steps.compact {
  list-style: decimal;
  padding-left: 20px;
  gap: 2px;
}
.steps.compact li {
  display: list-item;
  border: 0;
  padding: 2px 0;
  box-shadow: none;
  background: none;
}
.add,
.model,
.result {
  display: grid;
  gap: 10px;
}
.add .btn,
.model .btn {
  justify-self: start;
}
.result {
  border-color: var(--ink);
  background: var(--surface-soft);
}
.summary {
  margin: 0;
  font-weight: 650;
  color: var(--ink);
}
.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
fieldset {
  margin: 0;
  border: 1.5px solid var(--border-subtle);
  border-radius: var(--radius);
  padding: 10px 12px 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
legend {
  padding: 0 6px;
  font-weight: 700;
}
.check {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px 3px 6px;
  border: 1.5px solid var(--border-subtle);
  border-radius: 999px;
  font-size: var(--t-s);
  cursor: pointer;
  transition:
    background 0.12s,
    border-color 0.12s;
}
.check:hover {
  border-color: var(--ink);
}
.check:has(input:checked) {
  border-color: var(--ink);
  background: var(--lime);
  color: var(--ink);
  font-weight: 650;
}
.check input {
  accent-color: var(--ink);
  margin: 0;
}
.style {
  display: grid;
  grid-template-columns: 40px 1fr 30px;
  align-items: center;
  gap: 8px;
}
.pending,
.log {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
}
.pending li {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
  align-items: center;
  padding: 9px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: var(--pink);
  font-size: var(--t-s);
}
.why {
  display: flex;
  gap: 6px;
  align-items: center;
  font-weight: 650;
  color: var(--ink);
}
.log li {
  display: grid;
  grid-template-columns: 86px 1fr auto;
  gap: 4px 8px;
  align-items: center;
  padding: 7px 2px;
  border-bottom: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
}
.log li.undone span:nth-child(2) {
  text-decoration: line-through;
  color: var(--faint);
}
</style>

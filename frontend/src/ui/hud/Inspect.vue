<template>
  <div v-if="sel" ref="card" class="inspect mount" :style="pos" role="dialog" :aria-label="title">
    <button class="close icon-btn" aria-label="关闭" @click="close"><X :size="18" /></button>

    <!-- A resident -->
    <template v-if="sel.type === 'agent' && agent">
      <header class="row">
        <i class="dot" :style="{ background: safeColor(agent.color) }" />
        <h2>{{ agent.name }}</h2>
        <span class="chip" :class="agent.kind === 'player' ? 'blue' : 'yellow'">{{
          agent.kind === "player" ? "玩家" : personality
        }}</span>
        <span class="chip lime">{{ agent.level }} 级</span>
      </header>
      <p class="muted act">{{ agent.sleeping ? "正在睡觉" : agent.activity }}</p>
      <p v-if="agent.bio" class="bio">{{ agent.bio }}</p>
      <p v-if="agent.family" class="faint small">家人：{{ familyNames }}（{{ agent.family.kin }}）</p>
      <div v-if="!isMe" class="rel">
        <span class="small">我们的关系</span>
        <span class="meter lime"><i :style="{ width: rel + '%' }" /></span>
        <span class="small">{{ relationWord(rel) }}</span>
      </div>
      <div class="mini row">
        <span class="small">心情 {{ agent.mood }}</span>
        <span class="small">精力 {{ agent.energy }}</span>
        <span v-if="agent.intent" class="chip pink">今天想{{ actionName(agent.intent.focus) }}</span>
      </div>
      <ul v-if="agent.memories?.length" class="memories">
        <li v-for="m in agent.memories.slice(-3).reverse()" :key="m.tick + m.text">{{ m.text }}</li>
      </ul>
      <div v-if="!isMe" class="row wrap actions">
        <button class="btn small primary" :disabled="!!agent.sleeping" @click="act({ type: 'talk', target: agent.id })">
          去聊聊
        </button>
        <select v-model="giftItem" class="input gift" aria-label="送什么">
          <option v-for="g in giftable" :key="g" :value="g">{{ itemName(g) }}</option>
        </select>
        <button
          class="btn small"
          :disabled="!giftable.length"
          @click="act({ type: 'gift', target: agent.id, item: giftItem })"
        >
          送一份
        </button>
        <button
          class="btn small"
          :disabled="!agent.home || rel < 40"
          :title="rel < 40 ? '关系到“熟人”才好意思去串门' : ''"
          @click="act({ type: 'visit', target: agent.id })"
        >
          去串门
        </button>
        <button v-if="agent.kind === 'player'" class="btn small" @click="write">写信</button>
        <button class="btn small quiet" @click="$emit('follow', agent.id)">跟随镜头</button>
      </div>
      <div v-else class="row actions">
        <button class="btn small quiet" @click="$emit('follow', agent.id)">跟随镜头</button>
      </div>
    </template>

    <!-- A place -->
    <template v-else-if="sel.type === 'place' && place">
      <header class="row">
        <h2>{{ place.name }}</h2>
        <span class="chip">{{ districtName }}</span>
      </header>
      <p v-if="projectInfo && !projectInfo.done" class="muted">
        {{ projectInfo.name }}还在修建，完成后{{ projectInfo.effect }}。
      </p>
      <p v-if="onFire" class="warn">这里走了水，正在修缮，暂时停业。</p>
      <ul v-if="actions.length" class="acts">
        <li v-for="a in actions" :key="a.kind">
          <div>
            <strong>{{ a.name }}</strong>
            <span class="faint small">{{ a.hint }}</span>
          </div>
          <button class="btn small primary" :disabled="a.disabled" :title="a.why" @click="act({ type: a.kind })">
            去做
          </button>
        </li>
      </ul>
      <div v-if="sel.id === 'depot'" class="stack">
        <h3>今日委托</h3>
        <ul class="acts">
          <li v-for="r in requests" :key="r.id">
            <div>
              <strong>{{ r.name }}</strong>
              <span class="faint small">交 {{ goods(r.inputs) }}，得 {{ r.reward }} 镇币</span>
            </div>
            <button
              class="btn small primary"
              :disabled="r.done || !r.ready"
              @click="act({ type: 'deliver', item: r.id })"
            >
              {{ r.done ? "已交付" : "交付" }}
            </button>
          </li>
        </ul>
      </div>
      <div class="row wrap actions">
        <button v-if="sel.id === 'market'" class="btn small" @click="openDrawer('market')">打开集市面板</button>
        <button v-if="sel.id === 'hall' || projectInfo" class="btn small" @click="openDrawer('hall')">
          议事与工程
        </button>
        <button class="btn small" @click="act({ type: 'go', place: sel.id })">走过去</button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { X } from "lucide-vue-next";
import { computed, ref } from "vue";
import { store, Drawer } from "../../state/store";
import { qty } from "../../state/types";
import type { Action } from "../../state/types";
import { actionName, goods, itemName, relationWord } from "../format";

defineEmits<{ follow: [id: string] }>();

const DISTRICT: Record<string, string> = {
  center: "中心街区",
  south: "南岸",
  craft: "手作街区",
  east: "东岸原野",
  harbor: "渡口",
};
const GIFTS = ["bread", "fruit", "vegetable", "fish", "honey", "soup", "meal"];
const sel = computed(() => store.state.selection);
const world = store.world;
const uid = computed(() => store.state.user?.id ?? "");
const mine = computed(() => store.myAgent);
const agent = computed(() => (sel.value?.type === "agent" ? (world.value?.agents[sel.value.id] ?? null) : null));
const isMe = computed(() => agent.value?.id === uid.value);
const rel = computed(() => (agent.value && mine.value ? (mine.value.relations[agent.value.id] ?? 30) : 30));
const personality = computed(() => store.state.catalog?.personalities[agent.value?.personality ?? ""]?.name ?? "");
const familyNames = computed(() => {
  const a = agent.value;
  if (!a?.family || !world.value) return "";
  return Object.values(world.value.agents)
    .filter((b) => b.id !== a.id && b.family?.group === a.family!.group)
    .map((b) => b.name)
    .join("、");
});
const giftable = computed(() => (mine.value ? GIFTS.filter((g) => qty(mine.value!.inventory, g) > 0) : []));
const giftItem = ref("bread");

const place = computed(() =>
  sel.value?.type === "place" ? (store.state.catalog?.places[sel.value.id] ?? null) : null,
);
const districtName = computed(() => DISTRICT[place.value?.district ?? ""] ?? "");
const projectInfo = computed(() => {
  const pid = place.value?.project;
  if (!pid || !store.state.catalog || !world.value) return null;
  return { ...store.state.catalog.projects[pid], done: world.value.projects[pid]?.done ?? false };
});
const onFire = computed(() => world.value?.director.fire?.place === sel.value?.id);
const actions = computed(() => {
  const cat = store.state.catalog;
  const a = mine.value;
  if (!cat || !a || !sel.value) return [];
  return Object.entries(cat.actions)
    .filter(
      ([k, v]) => v.place === sel.value!.id && !["buy", "sell", "contribute", "deliver", "talk", "gift"].includes(k),
    )
    .map(([kind, v]) => {
      const inputs = v.recipe?.inputs ?? v.effect?.inputs ?? {};
      const missing = Object.entries(inputs).filter(([i, n]) => qty(a.inventory, i) < n);
      const locked = v.requires && !world.value?.projects[v.requires]?.done;
      const parts = [];
      if (v.energy) parts.push(`耗${v.energy}精力`);
      if (Object.keys(inputs).length) parts.push(`用${goods(inputs)}`);
      if (v.recipe) parts.push(`得${goods(v.recipe.outputs)}`);
      if (v.effect) parts.push(`饱腹+${v.effect.hunger} 精力+${v.effect.energy}`);
      return {
        kind,
        name: v.name,
        hint: parts.join("，"),
        disabled: missing.length > 0 || !!locked || onFire.value,
        why: locked ? "工程建成后开放" : missing.length ? `还缺${goods(Object.fromEntries(missing))}` : "",
      };
    });
});
const requests = computed(() => {
  const cat = store.state.catalog;
  const a = mine.value;
  const me = store.me.value;
  if (!cat || !a) return [];
  const today = world.value?.day ?? 0;
  const done = me && me.deliveries.day === today ? me.deliveries.items : [];
  return Object.entries(cat.requests).map(([id, r]) => ({
    id,
    ...r,
    done: done.includes(id),
    ready: Object.entries(r.inputs).every(([i, n]) => qty(a.inventory, i) >= n),
  }));
});

const title = computed(() => agent.value?.name ?? place.value?.name ?? "");
const pos = computed(() => {
  const s = sel.value!;
  const w = 340;
  const x = Math.min(window.innerWidth - w - 60, Math.max(16, s.x + 18));
  const y = Math.min(window.innerHeight - 420, Math.max(16, s.y - 60));
  return { left: `${x}px`, top: `${y}px`, width: `${w}px` };
});

function safeColor(c: string): string {
  return /^#[0-9a-fA-F]{6}$/.test(c) ? c : "#888";
}
async function act(a: Action): Promise<void> {
  const ok = await store.act(a, `已出发：${actionName(a.type)}`);
  if (ok) close();
}
function close(): void {
  store.state.selection = null;
}
function openDrawer(d: Drawer): void {
  store.state.drawer = d;
  close();
}
function write(): void {
  store.state.drawer = "letters";
  store.state.letterTo = agent.value!.id;
  close();
}
</script>

<style scoped>
.inspect {
  position: absolute;
  z-index: 20;
  padding: 16px 18px 16px;
  max-height: calc(100vh - 32px);
  overflow: auto;
  pointer-events: auto;
}
.close {
  position: absolute;
  top: 10px;
  right: 10px;
}
header {
  gap: 8px;
  padding-right: 40px;
  flex-wrap: wrap;
}
header h2 {
  font-size: 20px;
}
.dot {
  width: 13px;
  height: 13px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
}
.act {
  margin: 6px 0;
  font-size: var(--t-s);
}
.bio {
  margin: 4px 0 8px;
  padding: 8px 10px;
  border-radius: 9px;
  background: var(--surface-muted);
  font-size: var(--t-s);
  line-height: 1.7;
}
.small {
  font-size: var(--t-xs);
}
.rel {
  display: grid;
  grid-template-columns: auto 1fr auto;
  gap: 8px;
  align-items: center;
  margin: 10px 0;
  font-size: var(--t-s);
}
.mini {
  gap: 12px;
  flex-wrap: wrap;
  font-size: var(--t-s);
  color: var(--muted);
}
.memories {
  margin: 10px 0 4px;
  padding: 8px 0 0 18px;
  border-top: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
  color: var(--muted);
}
.actions {
  margin-top: 12px;
  gap: 6px;
}
.gift {
  width: auto;
  min-height: 30px;
  padding: 0 6px;
  font-size: var(--t-s);
}
.acts {
  list-style: none;
  margin: 10px 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.acts li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 9px 11px;
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
}
.acts li div {
  display: grid;
}
.acts strong {
  color: var(--ink);
}
.warn {
  padding: 8px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 9px;
  background: var(--pink);
  font-size: var(--t-s);
}
</style>

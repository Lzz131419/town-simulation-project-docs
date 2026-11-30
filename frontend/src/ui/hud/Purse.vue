<template>
  <section class="purse" aria-label="我的家当">
    <button class="chip-lg" title="现金" @click="bag = !bag">
      <Coins :size="17" :stroke-width="2.2" class="coin" aria-hidden="true" />
      <span class="num">{{ agent?.cash ?? 0 }}</span>
      <span class="unit">镇币</span>
    </button>
    <button class="chip-lg" :class="{ full: bagFull }" title="背包" :aria-expanded="bag" @click="bag = !bag">
      <Package :size="17" :stroke-width="2.2" aria-hidden="true" />
      <span class="num">{{ used }} / {{ agent?.capacity ?? 0 }}</span>
    </button>
    <button class="round" :class="{ unread: store.state.paperUnread }" title="雾河日报" @click="openPaper">
      <Newspaper :size="18" :stroke-width="2.2" />
    </button>
    <button class="round" :title="store.state.sound ? '关闭环境声' : '打开环境声'" @click="toggleSound">
      <Volume2 v-if="store.state.sound" :size="18" :stroke-width="2.2" />
      <VolumeX v-else :size="18" :stroke-width="2.2" />
    </button>
    <button class="round" title="退出登录" @click="store.logout()">
      <LogOut :size="18" :stroke-width="2.2" />
    </button>
    <span class="link" :class="store.state.status" :title="statusText" />
  </section>
  <div v-if="bag" class="bag-pop mount" role="dialog" aria-label="背包">
    <header class="row between">
      <h3>背包</h3>
      <button class="icon-btn" aria-label="收起背包" @click="bag = false"><X :size="18" /></button>
    </header>
    <ul v-if="items.length" class="grid">
      <li v-for="it in items" :key="it.id" :title="it.fresh !== null ? `新鲜度 ${it.fresh}` : ''">
        <ItemGlyph :id="it.id" />
        <span>{{ itemName(it.id) }}</span>
        <span class="num n">{{ it.n }}</span>
        <i v-if="it.fresh !== null" class="fresh" :style="{ width: it.fresh + '%' }" />
      </li>
    </ul>
    <p v-else class="empty">背包空空的，去田里或作坊干点活吧</p>
  </div>
</template>

<script setup lang="ts">
import { Coins, LogOut, Newspaper, Package, Volume2, VolumeX, X } from "lucide-vue-next";
import { computed, ref } from "vue";
import { ambience } from "../../audio/ambience";
import { store } from "../../state/store";
import { totalItems } from "../../state/types";
import ItemGlyph from "../ItemGlyph.vue";
import { inventoryList, itemName } from "../format";

const agent = computed(() => store.myAgent);
const bag = ref(false);
const used = computed(() => (agent.value ? totalItems(agent.value.inventory) : 0));
const bagFull = computed(() => !!agent.value && used.value >= agent.value.capacity - 2);
const items = computed(() => (agent.value ? inventoryList(agent.value.inventory) : []));
const statusText = computed(
  () => ({ online: "已连接小镇", connecting: "正在重新连接…", offline: "已断开" })[store.state.status],
);

function openPaper(): void {
  store.state.showPaper = true;
  store.state.paperUnread = false;
}
function toggleSound(): void {
  store.state.sound = !store.state.sound;
  if (store.state.sound) ambience.start();
  else ambience.stop();
}
</script>

<style scoped>
.purse {
  position: absolute;
  top: 16px;
  right: 16px;
  display: flex;
  align-items: center;
  gap: 8px;
  pointer-events: auto;
}
.chip-lg {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 40px;
  padding: 4px 14px;
  border: 1.5px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  box-shadow: var(--shadow);
  font-size: var(--t-m);
  font-weight: 700;
  cursor: pointer;
}
.chip-lg:hover {
  background: var(--yellow);
}
.chip-lg.full {
  background: var(--pink);
}
.unit {
  font-weight: 500;
  color: var(--muted);
  font-size: var(--t-s);
}
.coin {
  color: var(--gold);
}
.round {
  position: relative;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1.5px solid var(--border);
  border-radius: 50%;
  background: var(--surface);
  box-shadow: var(--shadow);
  cursor: pointer;
}
.round:hover {
  background: var(--yellow);
}
.round.unread::after {
  content: "";
  position: absolute;
  top: -2px;
  right: -2px;
  width: 11px;
  height: 11px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--red);
}
.link {
  width: 10px;
  height: 10px;
  border: 1.5px solid var(--ink);
  border-radius: 50%;
  background: var(--lime);
}
.link.connecting {
  background: var(--yellow);
  animation: blink 1s infinite;
}
.link.offline {
  background: var(--red);
}
@keyframes blink {
  50% {
    opacity: 0.3;
  }
}
.bag-pop {
  position: absolute;
  top: 70px;
  right: 84px;
  width: 340px;
  max-height: 60vh;
  overflow: auto;
  padding: 14px 16px 16px;
  pointer-events: auto;
  z-index: 15;
}
.grid {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.grid li {
  position: relative;
  display: grid;
  grid-template-columns: 26px 1fr auto;
  align-items: center;
  gap: 4px;
  padding: 6px 8px 8px;
  border: 1.5px solid var(--border-subtle);
  border-radius: 10px;
  font-size: var(--t-s);
  overflow: hidden;
}
.n {
  font-weight: 750;
}
.fresh {
  position: absolute;
  left: 0;
  bottom: 0;
  height: 3px;
  background: var(--lime);
}
</style>

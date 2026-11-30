<template>
  <nav class="dock mount" aria-label="面板">
    <button
      v-for="t in tabs"
      :key="t.id ?? 'none'"
      class="tab"
      :class="{ on: store.state.drawer === t.id }"
      :aria-pressed="store.state.drawer === t.id"
      :aria-label="t.full"
      :title="t.full"
      @click="toggle(t.id)"
    >
      <component :is="t.icon" :size="20" :stroke-width="2.1" aria-hidden="true" />
      <span>{{ t.label }}</span>
      <b v-if="t.badge" class="badge num">{{ t.badge }}</b>
    </button>
  </nav>
</template>

<script setup lang="ts">
import { Archive, BookOpen, Landmark, Mail, ScrollText, Sparkles, Store, Users } from "lucide-vue-next";
import { computed } from "vue";
import { store, Drawer } from "../../state/store";

const tabs = computed(() => {
  const w = store.world.value;
  const me = store.me.value;
  const uid = store.state.user?.id ?? "";
  const toVote = w ? w.proposals.items.filter((p) => p.status === "open" && !p.votes[uid]).length : 0;
  return [
    { id: "market" as Drawer, label: "集市", full: "集市", icon: Store, badge: 0 },
    { id: "hall" as Drawer, label: "议事", full: "议事厅", icon: Landmark, badge: toVote },
    { id: "neighbors" as Drawer, label: "邻里", full: "邻里", icon: Users, badge: 0 },
    { id: "letters" as Drawer, label: "信笺", full: "信笺", icon: Mail, badge: store.state.unread },
    { id: "twin" as Drawer, label: "分身", full: "我的分身", icon: Sparkles, badge: me?.pending.length ?? 0 },
    { id: "handbook" as Drawer, label: "手册", full: "生活手册", icon: BookOpen, badge: 0 },
    { id: "log" as Drawer, label: "记事", full: "小镇记事", icon: ScrollText, badge: 0 },
    { id: "archive" as Drawer, label: "归档", full: "归档", icon: Archive, badge: 0 },
  ];
});

function toggle(id: Drawer): void {
  store.state.drawer = store.state.drawer === id ? null : id;
  if (id === "letters") void store.loadLetters();
}
</script>

<style scoped>
.dock {
  position: absolute;
  right: 16px;
  top: 50%;
  transform: translateY(-50%);
  display: grid;
  gap: 4px;
  padding: 6px;
  border-radius: 14px;
  box-shadow: var(--shadow);
  pointer-events: auto;
}
.tab {
  position: relative;
  display: grid;
  justify-items: center;
  gap: 1px;
  width: 52px;
  padding: 7px 0 5px;
  border: 1.5px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--text);
  font-size: 11px;
  font-weight: 650;
  cursor: pointer;
}
.tab:hover {
  background: var(--yellow);
  border-color: var(--ink);
}
.tab.on {
  background: var(--lime);
  border-color: var(--ink);
  box-shadow: 2px 2px 0 var(--ink);
}
.badge {
  position: absolute;
  top: 2px;
  right: 3px;
  min-width: 18px;
  height: 18px;
  padding: 0 4px;
  border: 1.5px solid var(--ink);
  border-radius: 9px;
  background: var(--pink);
  color: var(--ink);
  font: 750 10px/15px var(--sans);
}
</style>

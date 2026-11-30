<template>
  <Transition name="slide">
    <section v-if="drawer" class="drawer mount" :aria-label="info.title">
      <header class="head">
        <span class="icon" aria-hidden="true"><component :is="info.icon" :size="20" :stroke-width="2.2" /></span>
        <h2 class="marked">{{ info.title }}</h2>
        <button class="icon-btn close" aria-label="收起面板" title="收起" @click="store.state.drawer = null">
          <X :size="20" />
        </button>
      </header>
      <div class="body">
        <MarketPanel v-if="drawer === 'market'" />
        <HallPanel v-else-if="drawer === 'hall'" />
        <NeighborsPanel v-else-if="drawer === 'neighbors'" />
        <LettersPanel v-else-if="drawer === 'letters'" />
        <TwinPanel v-else-if="drawer === 'twin'" />
        <HandbookPanel v-else-if="drawer === 'handbook'" />
        <LogPanel v-else-if="drawer === 'log'" />
        <ArchivePanel v-else-if="drawer === 'archive'" />
      </div>
    </section>
  </Transition>
</template>

<script setup lang="ts">
import { Archive, BookOpen, Landmark, Mail, ScrollText, Sparkles, Store, Users, X } from "lucide-vue-next";
import { computed } from "vue";
import { store } from "../../state/store";
import ArchivePanel from "./ArchivePanel.vue";
import HallPanel from "./HallPanel.vue";
import HandbookPanel from "./HandbookPanel.vue";
import LettersPanel from "./LettersPanel.vue";
import LogPanel from "./LogPanel.vue";
import MarketPanel from "./MarketPanel.vue";
import NeighborsPanel from "./NeighborsPanel.vue";
import TwinPanel from "./TwinPanel.vue";

const INFO = {
  market: { title: "集市", icon: Store },
  hall: { title: "议事厅", icon: Landmark },
  neighbors: { title: "邻里", icon: Users },
  letters: { title: "信笺", icon: Mail },
  twin: { title: "我的分身", icon: Sparkles },
  handbook: { title: "生活手册", icon: BookOpen },
  log: { title: "小镇记事", icon: ScrollText },
  archive: { title: "归档", icon: Archive },
} as const;
const drawer = computed(() => store.state.drawer);
const info = computed(() => INFO[(drawer.value ?? "market") as keyof typeof INFO]);
</script>

<style scoped>
.drawer {
  position: absolute;
  top: 76px;
  right: 92px;
  /* Stop above the action dock so its context buttons stay reachable. */
  bottom: 96px;
  width: min(480px, calc(100vw - 120px));
  display: grid;
  grid-template-rows: auto 1fr;
  pointer-events: auto;
  z-index: 10;
  overflow: hidden;
}
.head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 16px 12px 20px;
}
.icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: var(--lime);
  color: var(--ink);
}
.head h2 {
  font-size: 22px;
}
.close {
  margin-left: auto;
}
.body {
  overflow: auto;
  padding: 4px 20px 22px;
  min-height: 0;
}
.slide-enter-from,
.slide-leave-to {
  opacity: 0;
  transform: translateX(16px);
}
.slide-enter-active,
.slide-leave-active {
  transition:
    opacity 0.16s,
    transform 0.2s ease-out;
}
</style>

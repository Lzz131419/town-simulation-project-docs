<template>
  <section class="timeline" :class="{ open: !!replay }" aria-label="回看往日">
    <template v-if="!replay">
      <button class="btn small back" @click="store.openReplay()">
        <History :size="15" aria-hidden="true" />回看往日
      </button>
    </template>
    <template v-else>
      <span class="label"><History :size="16" aria-hidden="true" />往日</span>
      <input
        class="range"
        type="range"
        :min="replay.range.first"
        :max="replay.range.last"
        :value="replay.tick"
        step="6"
        aria-label="拖动选择回看的时刻"
        @input="onInput"
      />
      <span class="num when">{{ tickLabel(replay.tick) }}</span>
      <button class="btn small primary" @click="store.closeReplay()">回到此刻</button>
    </template>
  </section>
</template>

<script setup lang="ts">
import { History } from "lucide-vue-next";
import { computed } from "vue";
import { store } from "../../state/store";
import { tickLabel } from "../format";

const replay = computed(() => store.state.replay);
let pending: ReturnType<typeof setTimeout> | null = null;

function onInput(e: Event): void {
  const tick = Number((e.target as HTMLInputElement).value);
  if (replay.value) replay.value.tick = tick;
  if (pending) clearTimeout(pending);
  pending = setTimeout(() => void store.scrub(tick), 180);
}
</script>

<style scoped>
.timeline {
  position: absolute;
  left: 50%;
  bottom: 24px;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 10px;
  pointer-events: auto;
}
.timeline:not(.open) {
  left: auto;
  right: 92px;
  transform: none;
}
.back {
  box-shadow: var(--shadow);
}
.timeline.open {
  width: min(760px, calc(100vw - 32px));
  padding: 8px 10px 8px 14px;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow-lg);
  z-index: 12;
}
.label {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  background: var(--pink);
  font-weight: 700;
}
.range {
  flex: 1;
  accent-color: var(--ink);
}
.when {
  font-size: var(--t-s);
  font-weight: 650;
  min-width: 108px;
}
</style>

<template>
  <div class="stack">
    <form class="compose box" @submit.prevent="send">
      <label class="field"
        >写给
        <select v-model="to">
          <option v-for="p in players" :key="p.id" :value="p.id">{{ p.name }}{{ p.away ? "（离开中）" : "" }}</option>
        </select>
      </label>
      <label class="field"
        >内容<textarea v-model="text" maxlength="500" placeholder="约人一起钓鱼，或者商量下一笔买卖" />
      </label>
      <div class="row between">
        <span class="faint small num">{{ text.length }}/500</span>
        <button class="btn primary" type="submit" :disabled="!text.trim() || !to"><Send :size="15" />寄出</button>
      </div>
    </form>
    <p v-if="!store.state.letters.length" class="empty">还没有信。信只在玩家之间往来，对方离开时也能收到。</p>
    <ul class="letters">
      <li v-for="l in store.state.letters" :key="l.id" :class="{ out: l.from === uid }">
        <header class="row between">
          <strong>{{ l.from === uid ? `寄给${agentName(l.to)}` : `${agentName(l.from)}来信` }}</strong>
          <span class="faint small">{{ tickLabel(l.tick) }}</span>
        </header>
        <p>{{ l.text }}</p>
        <button v-if="l.from !== uid" class="btn small" @click="to = l.from"><Reply :size="14" />回信</button>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { Reply, Send } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { api, ApiError } from "../../state/api";
import { store } from "../../state/store";
import type { Letter } from "../../state/types";
import { agentName, tickLabel } from "../format";

const uid = computed(() => store.state.user?.id ?? "");
const players = computed(() =>
  Object.values(store.world.value?.agents ?? {}).filter((a) => a.kind === "player" && a.id !== uid.value),
);
const to = ref(store.state.letterTo || "");
const text = ref("");
watch(
  () => store.state.letterTo,
  (v) => v && (to.value = v),
);
watch(
  players,
  (p) => {
    if (!to.value && p.length) to.value = p[0].id;
  },
  { immediate: true },
);

async function send(): Promise<void> {
  try {
    const letter = await api.post<Letter>("/api/messages", { to: to.value, text: text.value.trim() });
    store.state.letters.unshift(letter);
    text.value = "";
    store.state.letterTo = "";
    store.toast(`信已寄给${agentName(to.value)}`, "good");
  } catch (e) {
    store.toast((e as ApiError).message, "bad");
  }
}
</script>

<style scoped>
.small {
  font-size: var(--t-xs);
}
.compose {
  display: grid;
  gap: 10px;
  border-color: var(--ink);
  box-shadow: var(--shadow);
}
.letters {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.letters li {
  display: grid;
  gap: 6px;
  padding: 12px 14px;
  border: 1.5px solid var(--ink);
  border-radius: var(--radius);
  background: var(--yellow);
}
.letters li.out {
  margin-left: 28px;
  border-color: var(--border-subtle);
  background: var(--surface-muted);
}
.letters strong {
  color: var(--ink);
}
.letters p {
  margin: 0;
  font-size: var(--t-m);
  line-height: 1.75;
  color: var(--text);
  white-space: pre-wrap;
}
.letters .btn {
  justify-self: start;
}
</style>

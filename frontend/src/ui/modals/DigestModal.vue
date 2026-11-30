<template>
  <div v-if="d" class="veil" @click.self="close">
    <article class="letter" role="dialog" aria-modal="true" aria-label="离开期间">
      <header class="head">
        <span class="moon"><Moon :size="20" /></span>
        <h2>你离开的这{{ d.hours }}小时</h2>
      </header>
      <p class="story">{{ d.story }}</p>
      <section v-if="d.pending.length">
        <h3><span class="chip pink">分身想先问问你</span></h3>
        <ul>
          <li v-for="p in d.pending" :key="p.id">
            <span>{{ p.why }}（{{ p.cost }} 镇币）</span>
            <span class="row">
              <button class="btn small primary" @click="decide('twin.approve', p.id)">批准</button>
              <button class="btn small" @click="decide('twin.reject', p.id)">不用了</button>
            </span>
          </li>
        </ul>
      </section>
      <section v-if="d.decisions.length">
        <h3><span class="chip yellow">分身替你做的决定</span></h3>
        <ul>
          <li v-for="e in d.decisions" :key="e.id" :class="{ undone: undone.has(e.id) }">
            <span>{{ e.label }}</span>
            <button v-if="e.can_undo && !undone.has(e.id)" class="btn small" @click="undo(e.id)">撤销</button>
          </li>
        </ul>
      </section>
      <section v-if="d.about_you.length">
        <h3><span class="chip blue">镇上与你有关的事</span></h3>
        <ul class="plain">
          <li v-for="t in d.about_you" :key="t">{{ t }}</li>
        </ul>
      </section>
      <footer class="row between">
        <span class="faint small">撤销只对当天与商行的买卖和未成交的挂单有效，会按原价补回，不会改写记事。</span>
        <button class="btn primary" @click="close"><Check :size="16" />知道了</button>
      </footer>
    </article>
  </div>
</template>

<script setup lang="ts">
import { Check, Moon } from "lucide-vue-next";
import { computed, reactive } from "vue";
import { store } from "../../state/store";

const d = computed(() => store.state.digest);
const undone = reactive(new Set<number>());

async function decide(type: string, id: number): Promise<void> {
  const ok = await store.command({ type, pending: id }, type === "twin.approve" ? "已批准，居民出发了" : "已拒绝");
  if (ok && d.value) d.value.pending = d.value.pending.filter((p) => p.id !== id);
}
async function undo(id: number): Promise<void> {
  const ok = await store.command({ type: "twin.undo", entry: id }, "已撤销");
  if (ok) undone.add(id);
}
function close(): void {
  store.state.digest = null;
}
</script>

<style scoped>
.veil {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  background: rgba(22, 22, 22, 0.42);
  padding: 20px;
}
.letter {
  width: min(560px, 100%);
  max-height: calc(100vh - 40px);
  overflow: auto;
  padding: 22px 26px 20px;
  background: var(--surface);
  border: 1.5px solid var(--ink);
  border-radius: var(--radius-lg);
  box-shadow: 6px 6px 0 var(--ink);
  animation: rise 0.3s ease-out;
}
.head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.moon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1.5px solid var(--ink);
  border-radius: 12px;
  background: var(--blue);
  transform: rotate(-6deg);
}
h2 {
  margin: 0;
  font-size: var(--t-xl);
  font-weight: 900;
}
.story {
  margin: 0 0 8px;
  padding: 12px 14px;
  border-radius: var(--radius);
  background: var(--surface-soft);
  border: 1.5px solid var(--border-subtle);
  font-size: var(--t-m);
  line-height: 1.85;
}
h3 {
  margin: 16px 0 8px;
  font-size: var(--t-s);
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1.5px solid var(--border-subtle);
  font-size: var(--t-s);
}
li.undone span {
  text-decoration: line-through;
  color: var(--faint);
}
.plain li {
  display: list-item;
  margin-left: 16px;
  list-style: disc;
}
footer {
  margin-top: 18px;
  gap: 16px;
  align-items: center;
}
.small {
  font-size: var(--t-xs);
}
@keyframes rise {
  from {
    transform: translateY(14px);
    opacity: 0;
  }
}
</style>

<template>
  <div v-if="store.state.showPaper" class="veil" @click.self="close">
    <article class="paper" role="dialog" aria-modal="true" aria-label="雾河日报">
      <header class="mast">
        <span class="logo"><Newspaper :size="20" /></span>
        <h1>雾河日报</h1>
        <span v-if="issue" class="chip yellow num">第{{ issue.issue }}期</span>
        <span v-if="issue" class="chip quiet">第{{ issue.day - 1 }}日见闻</span>
        <button class="icon-btn close" aria-label="合上" title="合上" @click="close"><X :size="18" /></button>
      </header>
      <div class="content">
        <template v-if="issue">
          <h2 class="headline">{{ issue.headline }}</h2>
          <div class="cols">
            <section v-for="(a, i) in issue.articles" :key="a.title" class="article" :class="'t' + (i % 3)">
              <h3>{{ a.title }}</h3>
              <p>{{ a.body }}</p>
            </section>
          </div>
          <footer class="row between">
            <span class="faint small">{{ issue.source === "model" ? "由小镇模型执笔" : "由报馆按昨日记事编排" }}</span>
            <span class="row">
              <button
                v-for="d in past"
                :key="d.day"
                class="btn small"
                :class="{ primary: d.day === issue.day }"
                @click="open(d.day)"
              >
                第{{ d.day - 1 }}日
              </button>
            </span>
          </footer>
        </template>
        <p v-else class="empty">第一期日报会在明天凌晨出版</p>
      </div>
    </article>
  </div>
</template>

<script setup lang="ts">
import { Newspaper, X } from "lucide-vue-next";
import { ref, watch } from "vue";
import { api } from "../../state/api";
import { store } from "../../state/store";
import type { Newspaper as Issue } from "../../state/types";

const issue = ref<Issue | null>(null);
const past = ref<{ day: number; headline: string }[]>([]);

watch(
  () => store.state.showPaper,
  async (v) => {
    if (!v) return;
    issue.value = store.state.paper;
    past.value = (
      await api
        .get<{ issues: { day: number; headline: string }[] }>("/api/newspapers?limit=7")
        .catch(() => ({ issues: [] }))
    ).issues;
    if (!issue.value && past.value.length) await open(past.value[0].day);
  },
);

async function open(day: number): Promise<void> {
  issue.value = await api.get<Issue>(`/api/newspapers/${day}`).catch(() => issue.value);
}
function close(): void {
  store.state.showPaper = false;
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
.paper {
  width: min(860px, 100%);
  max-height: calc(100vh - 40px);
  display: grid;
  grid-template-rows: auto 1fr;
  background: var(--surface);
  border: 1.5px solid var(--ink);
  border-radius: var(--radius-lg);
  box-shadow: 6px 6px 0 var(--ink);
  overflow: hidden;
  animation: drop 0.3s ease-out;
}
.mast {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 18px;
  border-bottom: 1.5px solid var(--ink);
  background: var(--lime);
}
.logo {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: var(--surface);
  transform: rotate(-5deg);
}
.mast h1 {
  margin: 0 6px 0 0;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 0.06em;
}
.mast .chip {
  background: var(--surface);
}
.mast .chip.yellow {
  background: var(--yellow);
}
.close {
  margin-left: auto;
  background: var(--surface);
}
.content {
  padding: 22px 26px 18px;
  overflow: auto;
}
.headline {
  display: inline;
  font-size: 28px;
  font-weight: 900;
  line-height: 1.5;
  background: linear-gradient(transparent 62%, var(--pink) 62% 92%, transparent 92%);
}
.cols {
  margin-top: 18px;
  columns: 2 260px;
  column-gap: 16px;
}
.article {
  break-inside: avoid;
  margin-bottom: 14px;
  padding: 12px 14px;
  border: 1.5px solid var(--ink);
  border-radius: var(--radius);
}
.article.t0 {
  background: var(--surface-soft);
}
.article.t1 {
  background: #f1f9fc;
}
.article.t2 {
  background: #fbfde9;
}
.article h3 {
  font-size: 16px;
  margin-bottom: 6px;
}
.article p {
  margin: 0;
  font-size: var(--t-m);
  line-height: 1.85;
  color: var(--text);
  text-align: justify;
}
footer {
  margin-top: 6px;
  padding-top: 12px;
  border-top: 1.5px solid var(--border-subtle);
  flex-wrap: wrap;
  gap: 8px;
}
.small {
  font-size: var(--t-xs);
}
@keyframes drop {
  from {
    transform: translateY(-16px);
    opacity: 0;
  }
}
@media (max-width: 720px) {
  .mast {
    flex-wrap: wrap;
  }
  .headline {
    font-size: 22px;
  }
}
</style>

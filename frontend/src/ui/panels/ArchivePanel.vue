<template>
  <div class="stack">
    <p class="hint small">
      归档记下你此刻的计划、委托契约和家当。恢复时只拿回计划和契约，小镇里的东西和别人的生活不会倒退。
    </p>
    <form class="row make" @submit.prevent="create">
      <input v-model="name" class="input" maxlength="60" placeholder="给这份归档起个名字" aria-label="归档名称" />
      <button class="btn primary" type="submit">存一份</button>
    </form>
    <p v-if="!list.length" class="empty">还没有归档</p>
    <ul class="archives">
      <li v-for="a in list" :key="a.id">
        <span class="ic"><Archive :size="17" /></span>
        <div class="grow">
          <strong>{{ a.name }}</strong>
          <p class="faint small">{{ a.clock }}，{{ a.cash }} 镇币，{{ a.items }} 件物资，{{ a.level }} 级</p>
        </div>
        <span class="row">
          <button class="btn small" @click="restore(a.id)">恢复计划</button>
          <button class="btn quiet small" @click="remove(a.id)">删除</button>
        </span>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { Archive } from "lucide-vue-next";
import { onMounted, ref } from "vue";
import { api, ApiError } from "../../state/api";
import { store } from "../../state/store";

interface ArchiveRow {
  id: number;
  name: string;
  clock: string;
  cash: number;
  items: number;
  level: number;
}
const list = ref<ArchiveRow[]>([]);
const name = ref("");

async function load(): Promise<void> {
  list.value = (await api.get<{ archives: ArchiveRow[] }>("/api/archives")).archives;
}
async function run(fn: () => Promise<unknown>, done: string): Promise<void> {
  try {
    await fn();
    store.toast(done, "good");
    await load();
  } catch (e) {
    store.toast((e as ApiError).message, "bad");
  }
}
const create = () => run(() => api.post("/api/archives", { name: name.value }), "已存档").then(() => (name.value = ""));
const restore = (id: number) => run(() => api.post(`/api/archives/${id}/restore`), "计划和契约已恢复");
const remove = (id: number) => run(() => api.del(`/api/archives/${id}`), "已删除");
onMounted(load);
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
.make .input {
  flex: 1;
}
.archives {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 8px;
}
.archives li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1.5px solid var(--border-subtle);
  border-radius: var(--radius);
}
.archives li:hover {
  border-color: var(--ink);
}
.ic {
  display: grid;
  place-items: center;
  flex: none;
  width: 34px;
  height: 34px;
  border: 1.5px solid var(--ink);
  border-radius: 10px;
  background: var(--blue);
}
.grow {
  flex: 1;
  min-width: 0;
}
.grow strong {
  color: var(--ink);
}
</style>

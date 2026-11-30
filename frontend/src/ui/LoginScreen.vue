<template>
  <div class="login">
    <div ref="stage" class="stage" />
    <div class="hello mount">
      <p class="brand">
        <span class="mark"><Sprout :size="16" /></span>雾河镇
      </p>
      <h1>你好，<br /><span class="hl">邻居。</span></h1>
      <p class="lead">河雾散开的清晨，镇上的人已经开始一天的营生。登录后，你的居民就从这里醒来。</p>
    </div>
    <form class="card mount" @submit.prevent="submit">
      <h2>登录小镇</h2>
      <p class="label">选择居民</p>
      <div class="picks" role="group" aria-label="选择居民">
        <button
          v-for="r in RESIDENTS"
          :key="r.id"
          type="button"
          class="pick"
          :class="{ on: username === r.id }"
          :aria-pressed="username === r.id"
          @click="choose(r.id)"
        >
          <b>{{ r.name.slice(-1) }}</b>
          <span>{{ r.name }}</span>
          <Check v-if="username === r.id" class="tick" :size="14" />
        </button>
      </div>
      <label class="field">用户名<input v-model="username" autocomplete="username" required /></label>
      <div class="pw">
        <label class="field"
          >密码<input
            ref="pwInput"
            v-model="password"
            :type="reveal ? 'text' : 'password'"
            autocomplete="current-password"
            required
        /></label>
        <button type="button" class="eye" :aria-label="reveal ? '隐藏明文' : '显示明文'" @click="reveal = !reveal">
          <EyeOff v-if="reveal" :size="17" /><Eye v-else :size="17" />
        </button>
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="btn primary go" type="submit" :disabled="busy">
        <span>{{ busy ? "正在进入…" : "进入小镇" }}</span><ArrowRight :size="18" />
      </button>
      <p class="faint small">演示账号的用户名和密码相同，例如 wangjue。</p>
    </form>
  </div>
</template>

<script setup lang="ts">
import { ArrowRight, Check, Eye, EyeOff, Sprout } from "lucide-vue-next";
import { onBeforeUnmount, onMounted, ref } from "vue";
import type { ApiError } from "../state/api";
import { api } from "../state/api";
import { store } from "../state/store";
import type { WorldMap } from "../world3d/map";
import { Town3D } from "../world3d/Town3D";

const stage = ref<HTMLDivElement | null>(null);
const username = ref("");
const password = ref("");
const error = ref("");
const busy = ref(false);
const reveal = ref(false);
const pwInput = ref<HTMLInputElement | null>(null);
// The six player residents of the demo town (backend/app/kernel/content.py PLAYERS).
const RESIDENTS = [
  { id: "zhangguo", name: "张果" },
  { id: "wangjue", name: "王崛" },
  { id: "lizhanbo", name: "李展博" },
  { id: "sunxiang", name: "孙祥" },
  { id: "qianjunhao", name: "钱俊昊" },
  { id: "yaofuen", name: "姚富恩" },
];
function choose(id: string): void {
  username.value = id;
  error.value = "";
  pwInput.value?.focus();
}
let town: Town3D | null = null;

async function submit(): Promise<void> {
  busy.value = true;
  error.value = "";
  try {
    await store.login(username.value.trim(), password.value);
  } catch (e) {
    error.value = (e as ApiError).message;
  } finally {
    busy.value = false;
  }
}

onMounted(async () => {
  try {
    const map = await api.get<WorldMap>("/api/map");
    if (!stage.value) return;
    town = new Town3D(stage.value, map, { quality: store.state.quality ?? undefined });
    town.setState({ minute: 420, weather: "sunny", season: "spring", tickSeconds: 6 });
    town.intro();
  } catch {
    /* the form still works without the backdrop */
  }
});
onBeforeUnmount(() => town?.dispose());
</script>

<style scoped>
.login {
  position: fixed;
  inset: 0;
  background: var(--surface-soft);
}
.stage {
  position: absolute;
  inset: 0;
}
.hello {
  position: absolute;
  z-index: 2;
  top: clamp(16px, 6vh, 56px);
  left: clamp(16px, 5vw, 64px);
  width: min(380px, calc(100vw - 32px));
  padding: 18px 22px 20px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 12px;
  font-weight: 800;
}
.mark {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 1.5px solid var(--ink);
  border-radius: 8px;
  background: var(--lime);
  transform: rotate(-6deg);
}
h1 {
  margin: 0 0 12px;
  font-size: 40px;
  font-weight: 900;
  line-height: 1.25;
  color: var(--ink);
}
.hl {
  padding: 0 6px;
  background: linear-gradient(transparent 45%, var(--lime) 45% 92%, transparent 92%);
}
.lead {
  margin: 0;
  font-size: var(--t-s);
  line-height: 1.8;
  color: var(--muted);
}
.card {
  position: absolute;
  z-index: 2;
  top: 50%;
  right: clamp(16px, 6vw, 96px);
  transform: translateY(-50%);
  display: grid;
  gap: 12px;
  width: min(420px, calc(100vw - 32px));
  padding: 24px 26px 20px;
}
h2 {
  margin: 0 0 2px;
  font-size: 24px;
  font-weight: 900;
}
.label {
  margin: 0 0 -4px;
  font-size: var(--t-xs);
  font-weight: 650;
  color: var(--muted);
}
.picks {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}
.pick {
  position: relative;
  display: grid;
  justify-items: start;
  gap: 1px;
  padding: 8px 10px;
  border: 1.5px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    transform 0.12s,
    box-shadow 0.12s,
    background 0.12s;
}
.pick:hover {
  background: var(--yellow);
}
.pick b {
  font-size: 17px;
  font-weight: 900;
  line-height: 1.2;
}
.pick span {
  font-size: 11px;
  color: var(--muted);
}
.pick.on {
  background: var(--lime);
  box-shadow: 3px 3px 0 var(--ink);
  transform: translate(-1px, -1px);
}
.tick {
  position: absolute;
  top: 6px;
  right: 6px;
}
.pw {
  position: relative;
}
.pw input {
  padding-right: 40px;
}
.eye {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.eye:hover {
  color: var(--ink);
  background: var(--surface-muted);
}
.go {
  justify-content: space-between;
  min-height: 46px;
  margin-top: 4px;
  padding: 0 16px;
  font-size: var(--t-m);
}
.error {
  margin: 0;
  padding: 7px 10px;
  border: 1.5px solid var(--ink);
  border-radius: 9px;
  background: var(--pink);
  color: var(--ink);
  font-size: var(--t-s);
  font-weight: 650;
}
.small {
  margin: 0;
  font-size: var(--t-xs);
}
@media (max-width: 900px) {
  .hello {
    display: none;
  }
  .card {
    right: 50%;
    transform: translate(50%, -50%);
  }
}
</style>

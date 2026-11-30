<template>
  <div v-if="!store.state.ready" class="boot"><span class="mark">雾</span>雾河镇</div>
  <LoginScreen v-else-if="!store.state.user" />
  <template v-else-if="store.world.value && store.map.value">
    <Companion v-if="compact" />
    <GameShell v-else />
  </template>
  <div v-else class="boot"><span class="mark">雾</span>正在进入小镇…</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { store } from "./state/store";
import GameShell from "./ui/GameShell.vue";
import LoginScreen from "./ui/LoginScreen.vue";
import Companion from "./ui/mobile/Companion.vue";

const compact = ref(false);
function measure(): void {
  compact.value = location.hash === "#/m" || window.innerWidth < 720;
}
onMounted(() => {
  measure();
  window.addEventListener("resize", measure);
  window.addEventListener("hashchange", measure);
  void store.init();
});
onBeforeUnmount(() => {
  window.removeEventListener("resize", measure);
  window.removeEventListener("hashchange", measure);
});
</script>

<style scoped>
.boot {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  font-size: 22px;
  font-weight: 800;
  color: var(--ink);
  background: var(--surface-soft);
}
.mark {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1.5px solid var(--ink);
  border-radius: 12px;
  background: var(--lime);
  box-shadow: 3px 3px 0 var(--ink);
  transform: rotate(-6deg);
  animation: bob 1.4s ease-in-out infinite;
}
@keyframes bob {
  50% {
    transform: rotate(4deg) translateY(-3px);
  }
}
</style>

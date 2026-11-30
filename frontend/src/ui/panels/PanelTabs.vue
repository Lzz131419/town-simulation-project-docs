<template>
  <div class="tabs" role="tablist">
    <button
      v-for="t in tabs"
      :key="t.id"
      role="tab"
      :aria-selected="modelValue === t.id"
      :class="{ on: modelValue === t.id }"
      @click="$emit('update:modelValue', t.id)"
    >
      {{ t.label }}<b v-if="t.badge" class="num">{{ t.badge }}</b>
    </button>
  </div>
</template>

<script setup lang="ts">
defineProps<{ modelValue: string; tabs: { id: string; label: string; badge?: number }[] }>();
defineEmits<{ "update:modelValue": [id: string] }>();
</script>

<style scoped>
.tabs {
  display: flex;
  gap: 4px;
  padding: 3px;
  margin: 0 0 16px;
  border: 1.5px solid var(--border);
  border-radius: 11px;
  background: var(--surface);
}
button {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 6px 8px;
  border: 1.5px solid transparent;
  border-radius: 8px;
  background: none;
  cursor: pointer;
  font-size: var(--t-m);
  font-weight: 650;
  color: var(--muted);
  white-space: nowrap;
}
button:hover {
  color: var(--ink);
}
button.on {
  background: var(--lime);
  border-color: var(--ink);
  color: var(--ink);
}
b {
  min-width: 18px;
  padding: 0 5px;
  border: 1.5px solid var(--ink);
  border-radius: 9px;
  background: var(--pink);
  color: var(--ink);
  font: 750 11px/15px var(--sans);
}
</style>

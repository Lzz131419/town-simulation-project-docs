<template>
  <span class="glyph" :style="{ background: tone }" aria-hidden="true">{{ name.slice(0, 1) }}</span>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { ITEM_TONES, itemName } from "./format";

const props = defineProps<{ id: string }>();
const name = computed(() => itemName(props.id));
const tone = computed(() => ITEM_TONES[props.id] ?? "#777");
</script>

<style scoped>
.glyph {
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 22px;
  height: 22px;
  margin-right: 7px;
  border: 1.5px solid var(--ink);
  border-radius: 7px;
  color: #fff;
  font: 800 12px/1 var(--sans);
  vertical-align: -5px;
  text-shadow: 0 1px 0 rgba(0, 0, 0, 0.25);
}
</style>

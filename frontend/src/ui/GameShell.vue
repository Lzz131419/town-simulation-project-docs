<template>
  <div class="game" :class="{ replaying: !!store.state.replay }">
    <div ref="stage" class="stage" />
    <div class="hud">
      <TopBar />
      <MeCard />
      <Purse />
      <Plaques />
      <Drawer />
      <Ticker />
      <ActionDock v-if="!store.state.replay" />
      <Timeline />
      <Inspect @follow="follow" />
      <p v-if="store.state.replay" class="replay-note">往日回看中，场景为当时的样子</p>
    </div>
    <NewspaperModal />
    <DigestModal />
    <ChronicleModal />
    <GodPanel />
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { ambience } from "../audio/ambience";
import { floatsFor, sceneState } from "../state/scene";
import { store } from "../state/store";
import { Town3D } from "../world3d/Town3D";
import { flyToPurse } from "./fly";
import { itemName } from "./format";
import ActionDock from "./hud/ActionDock.vue";
import ChronicleModal from "./modals/ChronicleModal.vue";
import GodPanel from "./modals/GodPanel.vue";
import Inspect from "./hud/Inspect.vue";
import MeCard from "./hud/MeCard.vue";
import Plaques from "./hud/Plaques.vue";
import Purse from "./hud/Purse.vue";
import Ticker from "./hud/Ticker.vue";
import Timeline from "./hud/Timeline.vue";
import TopBar from "./hud/TopBar.vue";
import DigestModal from "./modals/DigestModal.vue";
import NewspaperModal from "./modals/NewspaperModal.vue";
import Drawer from "./panels/Drawer.vue";

const stage = ref<HTMLDivElement | null>(null);
let town: Town3D | null = null;

const offs: (() => void)[] = [];

function pushWorld(): void {
  const w = store.state.replay?.world ?? store.world.value;
  if (!town || !w) return;
  const timing = store.state.catalog?.time;
  town.setState({
    ...sceneState(w, store.state.catalog, timing?.tick_seconds ?? 12.5),
    strideSeconds: timing?.stride_seconds ?? 0.5,
    tickProgress: w.tick_progress ?? 0,
    minutesPerTick: timing?.minutes_per_tick ?? 10,
    paused: !!store.state.replay,
  });
  ambience.set(w.minute < 360 || w.minute > 1170, w.weather);
}

function follow(id: string): void {
  town?.follow(id);
}

/** Goods and coins from my finished action fly from my figure into the purse. */
function harvestToPurse(d: Record<string, unknown>): void {
  const me = store.state.user?.id;
  const from = me ? town?.residentScreen(me) : null;
  if (!from) return;
  let delay = 250;
  const gains = (d.gains ?? {}) as Record<string, number>;
  for (const [item, n] of Object.entries(gains)) {
    if (n > 0) {
      flyToPurse(from, item, n, delay);
      delay += 260;
    }
  }
  if (typeof d.cash === "number" && d.cash > 0) flyToPurse(from, "cash", Math.ceil(d.cash / 5), delay);
}

function focusAgent(e: Event): void {
  const id = (e as CustomEvent<string>).detail;
  const a = store.world.value?.agents[id];
  if (a && town) {
    town.focusTile(a.x, a.z, 24);
    town.select(id);
    store.state.selection = { type: "agent", id, x: window.innerWidth / 2 + 40, y: window.innerHeight / 2 - 160 };
  }
}

onMounted(() => {
  const map = store.map.value;
  if (!stage.value || !map) return;
  town = new Town3D(stage.value, map, { me: store.state.user?.id, quality: store.state.quality ?? undefined });
  (window as unknown as { __town: Town3D }).__town = town;
  pushWorld();
  const me = store.myAgent;
  if (me) {
    town.intro();
    setTimeout(() => town?.focusTile(me.x, me.z, 46), 3800);
  }
  town.onPick = (hit) => {
    if (hit.type === "agent" && hit.id) {
      store.state.selection = { type: "agent", id: hit.id, x: hit.screen.x, y: hit.screen.y };
      town?.select(hit.id);
    } else if ((hit.type === "building" || hit.type === "place") && (hit.place || hit.id)) {
      const place = hit.place ?? null;
      if (place && store.state.catalog?.places[place])
        store.state.selection = { type: "place", id: place, x: hit.screen.x, y: hit.screen.y };
      else store.state.selection = null;
      town?.select(null);
    } else {
      store.state.selection = null;
      town?.select(null);
    }
  };
  offs.push(
    store.onEvents((events) => {
      const me = store.state.user?.id;
      for (const e of events) {
        for (const f of floatsFor(e, itemName)) {
          if (f.agent === me || f.agent === store.state.selection?.id) town?.float(f.agent, f.text, f.tone);
        }
        if (!e.actor || store.state.replay) continue;
        const d = (e.data ?? {}) as Record<string, unknown>;
        if (e.type === "action.done" && typeof d.kind === "string") {
          town?.celebrate(e.actor, d.kind, d);
          if (e.actor === me) harvestToPurse(d);
        } else if (e.type === "action.blocked") {
          town?.react(e.actor, "blocked");
        }
      }
    }),
  );
  window.addEventListener("town:focus-agent", focusAgent);
});

watch(() => store.world.value, pushWorld);
watch(
  () => store.state.quality,
  (q) => {
    if (q) town?.setQuality(q);
  },
);
watch(
  () => store.state.replay?.world,
  () => {
    town?.setReplay(!!store.state.replay);
    pushWorld();
  },
);
watch(
  () => !!store.state.replay,
  (on) => {
    town?.setReplay(on);
    if (!on) pushWorld();
  },
);
watch(
  () => store.state.selection,
  (s) => {
    if (!s) town?.select(null);
  },
);

onBeforeUnmount(() => {
  offs.forEach((f) => f());
  window.removeEventListener("town:focus-agent", focusAgent);
  town?.dispose();
  town = null;
});
</script>

<style scoped>
.game {
  position: fixed;
  inset: 0;
}
.stage {
  position: absolute;
  inset: 0;
}
.hud {
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
}
.replay-note {
  position: absolute;
  top: 72px;
  left: 50%;
  transform: translateX(-50%);
  margin: 0;
  padding: 7px 16px;
  background: var(--pink);
  border: 1.5px solid var(--ink);
  border-radius: 999px;
  box-shadow: var(--shadow);
  color: var(--ink);
  font-weight: 700;
}
</style>

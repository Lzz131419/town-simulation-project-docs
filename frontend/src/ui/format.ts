/** Display helpers shared by panels. */
import { store } from "../state/store";
import { qty } from "../state/types";
import type { Action, Inventory } from "../state/types";

/** Each good gets a colour from its material: grain gold, wood brown, fish water-blue … */
export const ITEM_TONES: Record<string, string> = {
  grain: "#b8913a",
  bread: "#a8743a",
  wood: "#7a5634",
  fruit: "#c8553d",
  fish: "#4f7f8c",
  ore: "#6b6e70",
  herb: "#5f8a4f",
  vegetable: "#6c9a3f",
  honey: "#c9952e",
  flax: "#5d7fb0",
  cloth: "#3e5c8a",
  furniture: "#6b4a33",
  soup: "#b0703a",
  meal: "#9e4a2f",
  tool: "#4a5056",
  spoiled: "#7d7a5a",
  cash: "#a87a2a",
};

export function itemName(id: string): string {
  if (id === "cash") return "镇币";
  return store.state.catalog?.items[id]?.name ?? id;
}

export function itemIcon(id: string): string {
  return store.state.catalog?.items[id]?.icon ?? "·";
}

export function actionName(kind: string): string {
  return store.state.catalog?.actions[kind]?.name ?? kind;
}

export function placeName(id: string): string {
  return store.state.catalog?.places[id]?.name ?? id;
}

export function agentName(id: string | null | undefined): string {
  if (!id) return "小镇";
  return store.world.value?.agents[id]?.name ?? id;
}

export function describeAction(a: Action): string {
  const base = actionName(a.type);
  if (a.type === "go" && a.place) return `前往${placeName(a.place)}`;
  if ((a.type === "buy" || a.type === "sell") && a.item) return `${base}${a.qty ?? 1}份${itemName(a.item)}`;
  if (a.type === "contribute" && a.item)
    return `为${store.state.catalog?.projects[a.project ?? ""]?.name ?? "工程"}捐${a.qty ?? 1}${a.item === "cash" ? "镇币" : "份" + itemName(a.item)}`;
  if (a.type === "deliver" && a.item) return `交付「${store.state.catalog?.requests[a.item]?.name ?? a.item}」`;
  if (a.target) return `${base}（${agentName(a.target)}）`;
  return base;
}

export function goods(g: Record<string, number> | undefined): string {
  if (!g) return "";
  return Object.entries(g)
    .filter(([, n]) => n)
    .map(([k, n]) => `${n}${itemName(k)}`)
    .join("、");
}

export function inventoryList(inv: Inventory): { id: string; n: number; fresh: number | null }[] {
  return Object.keys(inv)
    .map((id) => {
      const v = inv[id];
      const fresh = Array.isArray(v) && v.length ? Math.min(...v.map((b) => b.fresh)) : null;
      return { id, n: qty(inv, id), fresh };
    })
    .filter((x) => x.n > 0);
}

const SHICHEN = "子丑寅卯辰巳午未申酉戌亥";

export function shichen(minute: number): string {
  const idx = Math.floor(((minute + 60) % 1440) / 120);
  return SHICHEN[idx] + "时";
}

export function hhmm(minute: number): string {
  const m = ((Math.round(minute) % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

export function tickLabel(tick: number): string {
  const t = store.state.catalog?.time ?? { start_minute: 480, minutes_per_tick: 10 };
  const total = t.start_minute + tick * t.minutes_per_tick;
  const day = Math.floor(total / 1440) + 1;
  return `第${day}日 ${hhmm(total % 1440)}`;
}

export function relationWord(v: number): string {
  if (v >= 85) return "挚友";
  if (v >= 70) return "好朋友";
  if (v >= 50) return "熟人";
  if (v >= 25) return "点头之交";
  return "合不来";
}

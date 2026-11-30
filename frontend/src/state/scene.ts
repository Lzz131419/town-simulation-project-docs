/** Translate live (or replayed) world state into what the 3D scene needs. */
import type { SceneState } from "../world3d/Town3D";
import type { ResidentView } from "../world3d/characters";
import type { Catalog, FeedEvent, World } from "./types";

export function sceneState(w: World, catalog: Catalog | null, tickSeconds: number): Partial<SceneState> {
  const agents: Record<string, ResidentView> = {};
  for (const a of Object.values(w.agents)) {
    agents[a.id] = {
      id: a.id,
      name: a.name,
      kind: a.kind,
      color: a.color,
      job: a.job ?? null,
      x: a.x,
      z: a.z,
      path: a.path ?? [],
      task: a.task ?? null,
      work: a.work ?? null,
      activity: a.activity,
      bubble: a.bubble,
      sleeping: a.sleeping,
      away: a.away,
    };
  }
  const homeLevels: Record<string, number> = {};
  for (const [id, h] of Object.entries(w.homes ?? {})) homeLevels[id] = h.level;
  const projects: SceneState["projects"] = {};
  for (const [id, p] of Object.entries(w.projects ?? {})) {
    const needs = catalog?.projects[id]?.needs ?? {};
    const total = Object.values(needs).reduce((s, n) => s + n, 0) || 1;
    const have = Object.entries(needs).reduce((s, [k, n]) => s + Math.min(n, p.progress[k] ?? 0), 0);
    projects[id] = { done: p.done, progress: have / total };
  }
  const lanterns = !!w.projects?.lantern_street?.done;
  const d = w.director;
  const flood = d?.flood ?? null;
  const defending = !!flood && !flood.settled && w.tick < flood.deadline;
  const bridgesClosed = !!d && w.tick < d.bridge_closed_until;
  return {
    tick: w.tick,
    minute: w.minute,
    tickSeconds,
    weather: w.weather,
    season: w.season,
    agents,
    homeLevels,
    projects,
    marketDay: !!w.market_day?.active,
    firePlace: w.director?.fire?.place ?? null,
    festival: lanterns && w.director?.festival_day === w.day,
    highWater: defending || bridgesClosed || w.weather === "storm",
    bridgesClosed,
    // Sandbags stay on the bank for the rest of the day after a successful defence.
    levee: defending
      ? Math.min(1, flood!.donated / Math.max(1, flood!.goal))
      : flood?.outcome === "success" && w.tick - flood.deadline < (catalog?.time.ticks_per_day ?? 144)
        ? 1
        : -1,
    caravan: Object.keys(w.market?.mods ?? {}).length > 0,
    bees: !!d && w.tick < d.mods_until && "gather_honey" in (d.action_mods ?? {}),
  };
}

/** Short floating notes for events ("+3 谷物", "-8 镇币"). */
export function floatsFor(
  e: FeedEvent,
  itemName: (id: string) => string,
): { agent: string; text: string; tone: "gain" | "loss" | "info" }[] {
  const out: { agent: string; text: string; tone: "gain" | "loss" | "info" }[] = [];
  const d = e.data ?? {};
  if (e.type === "action.done" && e.actor) {
    const gains = d.gains as Record<string, number> | undefined;
    if (gains)
      for (const [k, n] of Object.entries(gains))
        if (n) out.push({ agent: e.actor, text: `+${n} ${itemName(k)}`, tone: "gain" });
    const cash = d.cash as number | undefined;
    if (typeof cash === "number" && cash)
      out.push({ agent: e.actor, text: `${cash > 0 ? "+" : ""}${cash} 镇币`, tone: cash > 0 ? "gain" : "loss" });
    if (typeof d.relation_change === "number" && d.relation_change > 0)
      out.push({ agent: e.actor, text: `关系 +${d.relation_change}`, tone: "info" });
  } else if ((e.type === "badge" || e.type === "level_up") && e.actor) {
    out.push({ agent: e.actor, text: e.type === "badge" ? "获得徽章" : "升级了", tone: "info" });
  } else if (e.type === "book.trade") {
    out.push({ agent: d.seller as string, text: `成交 ${(d.price as number) * (d.qty as number)} 镇币`, tone: "gain" });
  }
  return out;
}

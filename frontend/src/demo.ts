/**
 * Scene preview without the backend (dev only): /demo.html?minute=1170&weather=rain&season=autumn
 * Residents wander between places so animation, labels and lighting can be checked.
 */
import worldMap from "@shared/world-map.json";
import { WorldMap } from "./world3d/map";
import { Town3D } from "./world3d/Town3D";
import type { ResidentView } from "./world3d/characters";
import type { Weather } from "./world3d/lighting";
import type { Season } from "./world3d/palette";

const params = new URLSearchParams(location.search);
const map = worldMap as unknown as WorldMap;
const town = new Town3D(document.getElementById("stage")!, map, {
  me: "wangjue",
  quality: (params.get("quality") as "high" | "low") ?? "high",
});
(window as unknown as { __town: Town3D }).__town = town;

const NAMES = ["王崛", "张果", "林溪", "陈禾", "周木", "许宁", "苏晴", "陆川", "李展博", "孙祥"];
const COLORS = [
  "#C0392B",
  "#2E86AB",
  "#8A7E6B",
  "#7A6A4F",
  "#5E6E5A",
  "#8C6A5C",
  "#9B7E5E",
  "#6B7A80",
  "#E09F3E",
  "#6A4C93",
];
const places = Object.values(map.places);
const agents: Record<string, ResidentView> = {};
NAMES.forEach((name, i) => {
  const p = places[(i * 3) % places.length];
  agents[i === 0 ? "wangjue" : `a${i}`] = {
    id: i === 0 ? "wangjue" : `a${i}`,
    name,
    kind: i < 2 || i > 7 ? "player" : "npc",
    color: COLORS[i],
    job: ["farm", null, "gather", "chop", "harvest_veg", "harvest_flax", "gather_honey", "forage", null, null][i],
    x: p.x,
    z: p.z,
    path: [],
    task: i % 3 === 0 ? "farm" : null,
    activity: "",
    bubble: null,
    sleeping: null,
  };
});
agents.a5.bubble = { text: "今天河上的雾真好看。", until: 9999 };

const minute = Number(params.get("minute") ?? 450);
town.setState({
  tick: 0,
  minute,
  tickSeconds: 2,
  weather: (params.get("weather") as Weather) ?? "sunny",
  season: (params.get("season") as Season) ?? "spring",
  agents,
  homeLevels: { "home-1": 3, "home-2": 2, "home-5": 2, "home-8": 3 },
  projects: {
    warehouse: { done: params.has("built"), progress: 0.4 },
    stage: { done: params.has("built"), progress: 0.6 },
    lantern_street: { done: params.has("built"), progress: 0 },
    dock: { done: true, progress: 1 },
    bridge_repair: { done: false, progress: 0 },
  },
  marketDay: params.has("market"),
  firePlace: params.get("fire"),
  festival: params.has("festival"),
  // Town events: /demo.html?levee=0.6&closed&caravan&bees&fire=bakery
  highWater: params.has("levee") || params.has("closed"),
  bridgesClosed: params.has("closed"),
  levee: params.has("levee") ? Number(params.get("levee") || 1) : -1,
  caravan: params.has("caravan"),
  bees: params.has("bees"),
});

const view = params.get("view");
if (view === "street") town.focusTile(15, 15, 26);
else if (view === "river") town.focusTile(31, 20, 22);
else if (view === "harbor") town.focusTile(45, 40, 30);
else if (view === "close") town.focusTile(13, 17, 15);
else if (params.has("focus")) {
  const [fx, fz, fd] = params.get("focus")!.split(",").map(Number);
  town.focusTile(fx, fz, fd || 16);
} else if (!params.has("still") && !params.has("frozen")) town.intro();

// Simple wandering so walking animation can be observed.
if (params.has("work")) {
  // Everyone busy at a place: tools, poses, effects and the progress ring.
  // /demo.html?work=chop,mine,fish   (default: a sampler of every kind of work)
  const kinds = (params.get("work") || "farm,chop,fish,mine,bake,gather_honey,talk,gift,weave,watch_opera").split(",");
  const PLACE: Record<string, string> = {
    farm: "farm",
    harvest_veg: "garden",
    harvest_flax: "flax_field",
    gather: "orchard",
    gather_honey: "apiary",
    fish: "fishery",
    grill: "fishery",
    daydream: "fishery",
    chop: "forest",
    mine: "mine",
    forage: "herb_garden",
    brew: "herb_garden",
    craft: "workshop",
    forge: "workshop",
    bake: "bakery",
    weave: "loom",
    assemble: "carpentry",
    cook: "kitchen",
    honey_tea: "tea_house",
    picnic: "meadow",
    stroll: "meadow",
    buy: "market",
    sell: "market",
    browse: "market",
    work: "hall",
    contribute: "hall",
    reinforce: "hall",
    deliver: "depot",
    talk: "plaza",
    gift: "plaza",
    play: "plaza",
    watch_opera: "stage",
    boating: "dock",
  };
  const ids = Object.keys(agents);
  const span = 3;
  let tick = 10;
  // ?at=plaza lines everyone up on one open spot to compare poses side by side.
  const at = params.get("at");
  kinds.forEach((kind, i) => {
    // Fresh objects: the scene compares the previous view with the new one.
    const a = (agents[ids[i % ids.length]] = { ...agents[ids[i % ids.length]] });
    const p = map.places[at ?? PLACE[kind] ?? "plaza"];
    a.x = p.x + (at ? (i % 5) * 2 - 4 : 0);
    a.z = p.z + (at ? Math.floor(i / 5) * 2 : 0);
    a.path = [];
    a.task = kind;
    a.bubble = null;
    a.work = { kind, start: tick, until: tick + span, target: null };
  });
  // Conversations need a partner standing next to them.
  for (const a of Object.values(agents))
    if (a.work && (a.work.kind === "talk" || a.work.kind === "gift")) {
      const partner = Object.values(agents).find((o) => !o.work);
      if (partner) {
        agents[partner.id] = { ...partner, x: a.x + 1, z: a.z, path: [] };
        a.work.target = partner.id;
      }
    }
  const focus = at ? { x: map.places[at].x, z: map.places[at].z + 1 } : agents[ids[0]];
  // Rush everyone to their spot, then walk normally.
  town.setState({ tick, agents: { ...agents }, tickSeconds: 2, strideSeconds: 0.01 });
  setTimeout(() => town.setState({ strideSeconds: 0.5 }), 1500);
  town.focusTile(focus.x, focus.z, Number(params.get("distance") ?? 12));
  if (params.has("pitch")) setTimeout(() => town.rig.flyTo({ pitch: Number(params.get("pitch")) }, 0.5), 1600);
  setInterval(() => {
    tick++;
    for (const a of Object.values(agents)) {
      if (!a.work || tick < a.work.until) continue;
      town.celebrate(a.id, a.work.kind, { partner: a.work.target });
      a.work = { ...a.work, start: tick, until: tick + span };
    }
    town.setState({ tick, minute: minute + (tick - 10) * 10, agents: { ...agents } });
  }, 2000);
} else if (!params.has("still")) {
  let tick = 0;
  setInterval(() => {
    tick++;
    for (const a of Object.values(agents)) {
      const dx = Math.sign(places[(tick + a.name.length) % places.length].x - a.x);
      const dz = Math.sign(places[(tick + a.name.length) % places.length].z - a.z);
      a.x += dx;
      a.z += dz;
    }
    town.setState({ tick, minute: minute + tick * 10, agents: { ...agents } });
    if (tick % 3 === 0) town.float("wangjue", "+3 谷物");
  }, 2000);
}

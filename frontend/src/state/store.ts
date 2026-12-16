/** App state: session, catalogue, live world, my private state, feed, UI state, commands. */
import { reactive, shallowRef } from "vue";
import type { WorldMap } from "../world3d/map";
import { api, ApiError } from "./api";
import { Connection, ServerMessage, Status } from "./connection";
import type { Action, Agent, Catalog, Digest, FeedEvent, Letter, Me, Newspaper, World } from "./types";

export type Drawer = "market" | "hall" | "neighbors" | "letters" | "twin" | "handbook" | "archive" | "log" | null;

export interface Toast {
  id: number;
  text: string;
  tone: "info" | "good" | "bad";
}

export interface Selection {
  type: "agent" | "place";
  id: string;
  x: number;
  y: number;
}

type Listener = (events: FeedEvent[]) => void;

const state = reactive({
  ready: false,
  clockReceivedAt: performance.now(),
  user: null as null | { id: string; name: string; bio: string; goal: string; default_password?: boolean },
  catalog: null as Catalog | null,
  status: "offline" as Status,
  seq: 0,
  feed: [] as FeedEvent[],
  toasts: [] as Toast[],
  letters: [] as Letter[],
  unread: 0,
  paper: null as Newspaper | null,
  paperUnread: false,
  drawer: null as Drawer,
  letterTo: "",
  selection: null as Selection | null,
  showPaper: false,
  digest: null as Digest | null,
  replay: null as null | { tick: number; world: World | null; range: { first: number; last: number } },
  sound: false,
  quality: (localStorage.getItem("town.quality") as "high" | "medium" | "low" | null) ?? null,
  busy: false,
  fastForward: false,
  showChronicle: false,
  showGod: false,
  chronicle: null as null | FeedEvent[],
});

const world = shallowRef<World | null>(null);
const me = shallowRef<Me | null>(null);
const map = shallowRef<WorldMap | null>(null);
const listeners = new Set<Listener>();
let conn: Connection | null = null;
let letterTimer: ReturnType<typeof setInterval> | null = null;

async function refreshUnread(): Promise<void> {
  try {
    const r = await api.get<{ messages: Letter[] }>("/api/messages?peek=1");
    const known = new Set(state.letters.map((l) => l.id));
    const fresh = r.messages.filter((l) => !known.has(l.id));
    if (fresh.length) {
      state.letters = r.messages;
      const incoming = fresh.filter((l) => l.to === state.user?.id);
      state.unread += incoming.length;
      if (incoming.length) toast(`收到${incoming.length}封新信`, "info");
    }
  } catch {
    /* offline: the next poll will catch up */
  }
}
let toastId = 0;

function toast(text: string, tone: Toast["tone"] = "info", ms = 3600): void {
  if (state.toasts.some((t) => t.text === text && t.tone === tone)) return;
  const id = ++toastId;
  state.toasts.push({ id, text, tone });
  if (state.toasts.length > 4) state.toasts.shift();
  setTimeout(() => {
    const i = state.toasts.findIndex((t) => t.id === id);
    if (i >= 0) state.toasts.splice(i, 1);
  }, ms);
}

function onMessage(msg: ServerMessage): void {
  if (msg.type === "hello") {
    state.clockReceivedAt = performance.now();
    world.value = msg.world as World;
    me.value = msg.me as Me | null;
    state.seq = msg.seq;
    maybeDigest();
    return;
  }
  if (msg.type === "frame") {
    const w = world.value;
    if (!w) return;
    state.clockReceivedAt = performance.now();
    const agents = { ...w.agents };
    for (const [id, a] of Object.entries(msg.agents)) agents[id] = a as Agent;
    world.value = {
      ...w,
      ...(msg.sections as Partial<World>),
      agents,
      tick: msg.tick,
      clock: msg.clock.label,
      day: msg.clock.day,
      minute: msg.clock.minute,
      tick_progress: msg.clock.tick_progress ?? 0,
    };
    if (msg.me) me.value = msg.me as Me;
    state.seq = msg.seq;
    const events = msg.events as FeedEvent[];
    if (events.length) {
      state.feed.push(...events);
      if (state.feed.length > 160) state.feed.splice(0, state.feed.length - 160);
      for (const l of listeners) l(events);
      if (events.some((e) => e.type === "day")) setTimeout(() => void loadPaper(true), 2500);
      if (events.some((e) => e.type === "fast_forward.done")) state.fastForward = false;
    }
    return;
  }
  if (msg.type === "letter") {
    state.letters.unshift(msg.letter as Letter);
    state.unread++;
    const from = world.value?.agents[(msg.letter as Letter).from]?.name ?? "邻居";
    toast(`收到${from}的来信`, "info");
  }
}

function maybeDigest(): void {
  const m = me.value;
  const w = world.value;
  if (!m || !w || m.away_since == null || !state.user) return;
  const key = `town.digest.${state.user.id}`;
  if (localStorage.getItem(key) === String(m.away_since)) return;
  if (w.tick - m.away_since < 12) return;
  localStorage.setItem(key, String(m.away_since));
  api
    .get<Digest>(`/api/twin/digest?since=${m.away_since}`)
    .then((d) => (state.digest = d))
    .catch(() => undefined);
}

async function loadPaper(fresh = false): Promise<void> {
  try {
    const p = await api.get<Newspaper>("/api/newspapers/0");
    if (!state.paper || state.paper.day !== p.day) {
      state.paper = p;
      if (fresh) {
        state.paperUnread = true;
        toast(`第${p.issue}期《雾河日报》出版了：${p.headline}`, "info", 6000);
      }
    }
  } catch {
    /* no paper yet */
  }
}

async function loadChronicle(): Promise<void> {
  try {
    const r = await api.get<{ events: FeedEvent[] }>("/api/chronicle");
    state.chronicle = r.events;
  } catch (e) {
    toast((e as ApiError).message, "bad", 5000);
  }
}

async function boot(): Promise<void> {
  const [catalog, m] = await Promise.all([api.get<Catalog>("/api/catalog"), api.get<WorldMap>("/api/map")]);
  state.catalog = catalog;
  map.value = m;
  const snap = await api.get<{ seq: number; world: World; me: Me | null }>("/api/world");
  state.clockReceivedAt = performance.now();
  world.value = snap.world;
  me.value = snap.me;
  state.seq = snap.seq;
  const events = await api.get<{ events: FeedEvent[] }>("/api/events?limit=60");
  state.feed = events.events.reverse();
  conn?.close();
  conn = new Connection(onMessage, (s) => (state.status = s));
  conn.open();
  // Letters are pushed by the worker that received them; a slow poll covers the others.
  if (letterTimer) clearInterval(letterTimer);
  letterTimer = setInterval(() => void refreshUnread(), 60000);
  void loadPaper();
  void loadLetters();
  if (state.user?.default_password)
    toast("你还在用初始密码（和用户名相同），建议在「生活手册」最下方修改", "info", 9000);
}

async function loadLetters(): Promise<void> {
  try {
    const r = await api.get<{ messages: Letter[] }>("/api/messages");
    state.letters = r.messages;
    state.unread = 0;
  } catch {
    /* ignore */
  }
}

export const store = {
  state,
  world,
  me,
  map,
  toast,

  get myAgent(): Agent | null {
    const w = world.value;
    return w && state.user ? (w.agents[state.user.id] ?? null) : null;
  },

  onEvents(fn: Listener): () => void {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },

  async init(): Promise<void> {
    try {
      state.user = await api.get("/api/me");
      await boot();
    } catch {
      state.user = null;
    } finally {
      state.ready = true;
    }
  },

  async login(username: string, password: string): Promise<void> {
    state.user = await api.post("/api/auth/login", { username, password });
    await boot();
  },

  async logout(): Promise<void> {
    conn?.close();
    conn = null;
    if (letterTimer) clearInterval(letterTimer);
    letterTimer = null;
    await api.post("/api/auth/logout").catch(() => undefined);
    state.user = null;
    world.value = null;
    me.value = null;
  },

  /** Send a player command; shows a toast on failure and returns null. */
  async command(body: Record<string, unknown>, done?: string): Promise<unknown> {
    try {
      const r = await api.post<{ result: unknown }>("/api/command", body);
      if (done) toast(done, "good");
      return r.result ?? true;
    } catch (e) {
      toast((e as ApiError).message, "bad", 5000);
      return null;
    }
  },

  act(action: Action, done?: string): Promise<unknown> {
    return this.command({ type: "act", action }, done);
  },

  loadPaper,
  loadChronicle,
  loadLetters,

  async openReplay(): Promise<void> {
    const range = await api.get<{ first: number; last: number }>("/api/history/range");
    state.replay = { tick: range.last, world: null, range };
  },

  async scrub(tick: number): Promise<void> {
    if (!state.replay) return;
    state.replay.tick = tick;
    const r = await api.get<{ world: World }>(`/api/history/state?tick=${tick}`);
    if (state.replay && state.replay.tick === tick) state.replay.world = r.world;
  },

  closeReplay(): void {
    state.replay = null;
  },

  setQuality(q: "high" | "medium" | "low"): void {
    state.quality = q;
    localStorage.setItem("town.quality", q);
  },
};

export type Store = typeof store;

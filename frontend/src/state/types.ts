/**
 * Wire types come from the generated protocol (backend/app/protocol.py →
 * scripts/gen_types.py → protocol.gen.ts); only client-side shapes live here.
 */
import type { Batch } from "./protocol.gen";

export type {
  Action,
  Agent,
  Batch,
  Candle,
  Contract,
  FeedEvent,
  Letter,
  Me,
  Memory,
  Newspaper,
  Order,
  Pending,
  Proposal,
  ScheduleBlock,
  TwinEntry,
  World,
} from "./protocol.gen";
import type { Pending, TwinEntry, FeedEvent } from "./protocol.gen";

export type Inventory = Record<string, number | Batch[]>;

export interface Catalog {
  items: Record<string, { name: string; buy: number; sell: number; icon: string; food?: boolean }>;
  actions: Record<
    string,
    {
      name: string;
      place: string | null;
      energy: number;
      category: string;
      xp: number;
      requires?: string;
      recipe?: { inputs: Record<string, number>; outputs: Record<string, number> };
      effect?: { inputs: Record<string, number>; hunger: number; energy: number; mood: number };
    }
  >;
  places: Record<string, { name: string; x: number; z: number; district: string; building?: string; project?: string }>;
  projects: Record<string, { name: string; needs: Record<string, number>; effect: string }>;
  requests: Record<string, { name: string; inputs: Record<string, number>; reward: number }>;
  delivery_daily_limit: number;
  badges: { id: string; name: string; metric: string; target: number; description: string }[];
  personalities: Record<string, { name: string }>;
  params: Record<string, { name: string; unit: string; min: number; max: number; default: number }>;
  weather: Record<string, string>;
  seasons: Record<string, string>;
  focus: Record<string, string>;
  time: {
    ticks_per_day: number;
    minutes_per_tick: number;
    start_minute: number;
    days_per_season: number;
    tick_seconds?: number;
    day_minutes?: number;
    stride_seconds?: number;
  };
  book: { max_open_orders: number; ttl_ticks: number; min_price: number; max_price: number; max_quantity: number };
  level_divisor: number;
}

export interface Digest {
  since: number;
  hours: number;
  story: string;
  events: FeedEvent[];
  about_you: string[];
  pending: Pending[];
  decisions: (TwinEntry & { label: string; can_undo: boolean })[];
}

export function qty(inv: Inventory, item: string): number {
  const v = inv[item];
  if (Array.isArray(v)) return v.reduce((s, b) => s + b.qty, 0);
  return v ?? 0;
}

export function totalItems(inv: Inventory): number {
  return Object.keys(inv).reduce((s, k) => s + qty(inv, k), 0);
}

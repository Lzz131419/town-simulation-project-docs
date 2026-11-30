/** Shared types for the static map (shared/world-map.json). */

export interface Bridge {
  id: string;
  name: string;
  axis: "x" | "z";
  tiles: [number, number][];
  river: boolean;
}

export interface Building {
  id: string;
  kind: string;
  name: string;
  x: number;
  z: number;
  w: number;
  d: number;
  door: "n" | "s" | "e" | "w";
  door_tile: [number, number];
  place?: string;
  project?: string;
}

export interface Place {
  name: string;
  x: number;
  z: number;
  district: string;
  building?: string;
  project?: string;
}

export interface District {
  id: string;
  name: string;
  rect: [number, number, number, number];
  label: [number, number];
}

export interface Tree {
  x: number;
  z: number;
  kind: string;
  s: number;
}

export interface WorldMap {
  version: number;
  width: number;
  height: number;
  legend: Record<string, string>;
  costs: Record<string, number>;
  terrain: string[];
  river: { name: string; path: [number, number][]; canal_rows: number[] };
  bridges: Bridge[];
  districts: District[];
  buildings: Building[];
  places: Record<string, Place>;
  props: {
    trees: Tree[];
    lanterns: { x: number; z: number; street: string | null }[];
    boats: { x: number; z: number; heading: number }[];
  };
}

export class MapGrid {
  readonly w: number;
  readonly h: number;
  private blocked = new Set<number>();
  readonly bridgeSpans: { axis: "x" | "z"; a: number; b: number; cross: number; width: number; rise: number }[] = [];
  private placeTiles = new Map<number, string>();

  constructor(readonly map: WorldMap) {
    this.w = map.width;
    this.h = map.height;
    for (const bridge of map.bridges) {
      const along = bridge.tiles.map((p) => p[bridge.axis === "x" ? 0 : 1]);
      const across = bridge.tiles.map((p) => p[bridge.axis === "x" ? 1 : 0]);
      const pad = bridge.axis === "x" ? 0.25 : 0.3;
      const a = Math.min(...along) - pad,
        b = Math.max(...along) + 1 + pad;
      this.bridgeSpans.push({
        axis: bridge.axis,
        a,
        b,
        cross: Math.min(...across),
        width: Math.max(...across) - Math.min(...across) + 1,
        rise: bridge.axis === "z" ? 0.32 : b - a > 4 ? 1 : 0.6,
      });
    }
    for (const b of map.buildings) {
      for (let z = b.z; z < b.z + b.d; z++) for (let x = b.x; x < b.x + b.w; x++) this.blocked.add(z * this.w + x);
    }
    for (const [id, p] of Object.entries(map.places)) this.placeTiles.set(p.z * this.w + p.x, id);
  }

  t(x: number, z: number): string {
    if (x < 0 || z < 0 || x >= this.w || z >= this.h) return " ";
    return this.map.terrain[z][x];
  }

  isWater(x: number, z: number): boolean {
    const c = this.t(x, z);
    return c === "w" || c === "b" || c === "d";
  }

  isBlocked(x: number, z: number): boolean {
    return this.blocked.has(z * this.w + x);
  }

  /** Nearest place within `radius` tiles of a tile (used for picking open-air places). */
  placeNear(x: number, z: number, radius = 2.5): string | null {
    let best: string | null = null;
    let bestD = radius;
    for (const [id, p] of Object.entries(this.map.places)) {
      const d = Math.hypot(p.x - x, p.z - z);
      if (d <= bestD) {
        bestD = d;
        best = id;
      }
    }
    return best;
  }
}

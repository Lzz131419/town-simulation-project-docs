#!/usr/bin/env python3
"""Generate shared/world-map.json: the v3 Mist River water town.

The map is authored as code so that every tile, building and place is
reproducible and validated (no overlaps, every place reachable).  Both the
backend kernel (pathfinding, places) and the 3D client (rendering) read the
generated JSON; neither hand-edits it.

Coordinates: x grows east, z grows south; one tile is one world unit.
"""

from __future__ import annotations

import json
import math
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
W, H = 64, 48
VERSION = 4

# Terrain codes.  Walkable codes carry a movement cost; "w" (water) is not walkable.
LEGEND = {
    "g": "grass",
    "r": "road",
    "p": "plaza",
    "b": "bridge",
    "d": "boardwalk",
    "f": "field",
    "o": "orchard",
    "F": "forest",
    "h": "hill",
    "w": "water",
}
COSTS = {"r": 10, "p": 10, "b": 10, "d": 10, "g": 16, "f": 20, "o": 18, "F": 24, "h": 28}


def river_center(z: int) -> int:
    return 31 + round(1.4 * math.sin(z / 7))


def river_span(z: int) -> range:
    cx = river_center(z)
    return range(cx - 2, cx + 2)


grid = [["g"] * W for _ in range(H)]


def put(x: int, z: int, code: str) -> None:
    if 0 <= x < W and 0 <= z < H:
        grid[z][x] = code


def fill(x0: int, z0: int, x1: int, z1: int, code: str, *, over_water: bool = False) -> None:
    for z in range(z0, z1 + 1):
        for x in range(x0, x1 + 1):
            if over_water or grid[z][x] != "w":
                put(x, z, code)


# --- water -------------------------------------------------------------------
for z in range(H):
    for x in river_span(z):
        put(x, z, "w")
CANAL_Z = (23, 24)
for z in CANAL_Z:
    for x in range(0, river_center(z) - 2):
        put(x, z, "w")


def west_limit(z: int) -> int:
    """Last land column on the west bank for row z."""
    return river_center(z) - 3


def promenade_x(z: int) -> int:
    return river_center(z) + 2


# --- fields, orchards, forest, hill (painted before roads) -----------------------
fill(1, 9, 7, 14, "f")      # 晨光农场
fill(1, 38, 7, 45, "f")     # 南岸菜园
fill(37, 1, 43, 5, "f")     # 花田蜂场
fill(45, 1, 52, 5, "f")     # 蓝花亚麻田
fill(42, 28, 48, 32, "f")   # 草药园
fill(37, 18, 45, 25, "o")   # 河畔果园
fill(50, 18, 62, 29, "F")   # 迷雾森林
fill(54, 31, 62, 39, "h")   # 山脚
fill(10, 8, 19, 15, "p")    # 邻里广场
fill(21, 9, 26, 14, "p")    # 河畔集市地面

# --- roads -------------------------------------------------------------------
ROADS: list[tuple[str, list[tuple[int, int]]]] = []


def road_h(z: int, x0: int, x1: int) -> None:
    for x in range(x0, x1 + 1):
        if grid[z][x] != "w":
            put(x, z, "r")


def road_v(x: int, z0: int, z1: int) -> None:
    for z in range(z0, z1 + 1):
        if grid[z][x] != "w":
            put(x, z, "r")


# West bank: center district (north of the canal) and south bank.
for z in (7, 16, 17, 21):
    road_h(z, 1, west_limit(z))
for z in (26, 36, 44):
    road_h(z, 1, west_limit(z))
road_v(9, 1, 46)
road_v(20, 1, 46)
# East bank promenade follows the river.
for z in range(1, 47):
    put(promenade_x(z), z, "r")
for z, x1 in ((7, 62), (17, 62), (27, 48), (36, 58), (40, 62)):
    road_h(z, promenade_x(z), x1)

# --- bridges -----------------------------------------------------------------
BRIDGES = []


def bridge_x(bid: str, name: str, rows: tuple[int, ...]) -> None:
    """Bridge across the river (east-west) on the given rows."""
    tiles = []
    for z in rows:
        for x in range(west_limit(z) + 1, promenade_x(z)):
            put(x, z, "b")
            tiles.append([x, z])
    BRIDGES.append({"id": bid, "name": name, "axis": "x", "tiles": tiles, "river": True})


def bridge_z(bid: str, name: str, x: int) -> None:
    """Bridge across the canal (north-south) on column x."""
    tiles = []
    for z in CANAL_Z:
        put(x, z, "b")
        tiles.append([x, z])
    for z in (CANAL_Z[0] - 1, CANAL_Z[-1] + 1):
        put(x, z, "r")
    BRIDGES.append({"id": bid, "name": name, "axis": "z", "tiles": tiles, "river": False})


bridge_x("bridge-dawn", "迎晖桥", (7,))
bridge_x("bridge-main", "雾河大桥", (16, 17))
bridge_x("bridge-mist", "望雾桥", (36,))
bridge_x("bridge-ferry", "渡口桥", (44,))
bridge_z("bridge-willow", "柳荫桥", 9)
bridge_z("bridge-stone", "小石桥", 20)

# Fishing platform and dock pier stick out over the water from the promenade.
FISH_Z, DOCK_Z = 24, 41
for x in range(river_center(FISH_Z), promenade_x(FISH_Z)):
    put(x, FISH_Z, "d")
for x in range(river_center(DOCK_Z) - 1, promenade_x(DOCK_Z)):
    put(x, DOCK_Z, "d")

# --- districts ---------------------------------------------------------------
DISTRICTS = [
    {"id": "center", "name": "中心街区", "rect": [0, 0, 27, 22], "label": [14, 4]},
    {"id": "south", "name": "南岸", "rect": [0, 25, 27, 47], "label": [14, 46]},
    {"id": "craft", "name": "手作街区", "rect": [35, 0, 63, 13], "label": [56, 3]},
    {"id": "east", "name": "东岸原野", "rect": [35, 14, 63, 38], "label": [58, 15]},
    {"id": "harbor", "name": "渡口", "rect": [35, 39, 63, 47], "label": [58, 46]},
]

# --- buildings ---------------------------------------------------------------
# door: side of the footprint that faces the street (n/s/e/w).
BUILDINGS = [
    {"id": "bakery", "kind": "bakery", "name": "麦香面包房", "x": 2, "z": 2, "w": 5, "d": 4, "door": "s"},
    {"id": "hall", "kind": "hall", "name": "雾河议事厅", "x": 11, "z": 1, "w": 7, "d": 5, "door": "s"},
    {"id": "workshop", "kind": "workshop", "name": "木作工坊", "x": 22, "z": 2, "w": 5, "d": 4, "door": "s"},
    {"id": "pavilion", "kind": "pavilion", "name": "邻里亭", "x": 14, "z": 10, "w": 2, "d": 2, "door": "s"},
    {"id": "market", "kind": "market", "name": "河畔集市", "x": 22, "z": 10, "w": 4, "d": 3, "door": "w"},
    {"id": "kitchen", "kind": "kitchen", "name": "南岸公共厨房", "x": 22, "z": 30, "w": 4, "d": 4, "door": "w"},
    {"id": "stage", "kind": "stage", "name": "水乡戏台", "x": 12, "z": 39, "w": 5, "d": 4, "door": "n", "project": "stage"},
    {"id": "loom", "kind": "loom", "name": "蓝线织坊", "x": 38, "z": 9, "w": 5, "d": 4, "door": "n"},
    {"id": "carpentry", "kind": "carpentry", "name": "榫卯家具坊", "x": 46, "z": 9, "w": 5, "d": 4, "door": "n"},
    {"id": "mine", "kind": "mine", "name": "山脚矿洞", "x": 57, "z": 33, "w": 3, "d": 2, "door": "s"},
    {"id": "tea_house", "kind": "tea_house", "name": "渡口茶舍", "x": 37, "z": 41, "w": 5, "d": 4, "door": "n"},
    {"id": "depot", "kind": "depot", "name": "南岸交付站", "x": 48, "z": 41, "w": 7, "d": 5, "door": "n"},
    {"id": "warehouse", "kind": "warehouse", "name": "河畔共享仓库", "x": 56, "z": 41, "w": 6, "d": 5, "door": "n", "project": "warehouse"},
]
HOME_SLOTS = [
    # center district, doors to the main street (z=17)
    (1, 18, "n"), (5, 18, "n"), (11, 18, "n"), (15, 18, "n"), (22, 18, "n"),
    # south bank, doors to the canal lane (z=26)
    (1, 27, "n"), (5, 27, "n"), (11, 27, "n"), (15, 27, "n"), (22, 27, "n"),
    # east bank and harbor
    (37, 28, "n"), (37, 32, "w"), (43, 41, "n"),
]
HOME_NAMES = ["枕河", "听橹", "柳岸", "石埠", "望桥", "荷塘", "菜畦", "竹篱", "晚炊", "渔火", "橘香", "松风", "潮声"]
for i, (x, z, door) in enumerate(HOME_SLOTS):
    BUILDINGS.append({
        "id": f"home-{i + 1}", "kind": "home", "name": HOME_NAMES[i] + "居",
        "x": x, "z": z, "w": 3, "d": 3, "door": door,
    })


def door_tile(b: dict) -> tuple[int, int]:
    cx, cz = b["x"] + b["w"] // 2, b["z"] + b["d"] // 2
    return {
        "n": (cx, b["z"] - 1),
        "s": (cx, b["z"] + b["d"]),
        "w": (b["x"] - 1, cz),
        "e": (b["x"] + b["w"], cz),
    }[b["door"]]


for b in BUILDINGS:
    b["door_tile"] = list(door_tile(b))

# --- places ------------------------------------------------------------------
# Places are where actions happen.  "spot" is the walkable tile a resident
# stands on; buildings are rendered by the client from the building list.
PLACES = {
    "plaza": {"name": "邻里广场", "spot": (15, 13), "district": "center"},
    "market": {"name": "河畔集市", "building": "market", "district": "center"},
    "hall": {"name": "雾河议事厅", "building": "hall", "district": "center"},
    "bakery": {"name": "麦香面包房", "building": "bakery", "district": "center"},
    "workshop": {"name": "木作工坊", "building": "workshop", "district": "center"},
    "farm": {"name": "晨光农场", "spot": (8, 12), "district": "center"},
    "kitchen": {"name": "南岸公共厨房", "building": "kitchen", "district": "south"},
    "meadow": {"name": "南岸营地", "spot": (14, 33), "district": "south"},
    "garden": {"name": "南岸菜园", "spot": (8, 41), "district": "south"},
    "stage": {"name": "水乡戏台", "building": "stage", "district": "south", "project": "stage"},
    "apiary": {"name": "花田蜂场", "spot": (40, 6), "district": "craft"},
    "flax_field": {"name": "蓝花亚麻田", "spot": (48, 6), "district": "craft"},
    "loom": {"name": "蓝线织坊", "building": "loom", "district": "craft"},
    "carpentry": {"name": "榫卯家具坊", "building": "carpentry", "district": "craft"},
    "orchard": {"name": "河畔果园", "spot": (41, 17), "district": "east"},
    "forest": {"name": "迷雾森林", "spot": (52, 17), "district": "east"},
    "fishery": {"name": "钓鱼台", "spot": (river_center(FISH_Z), FISH_Z), "district": "east"},
    "herb_garden": {"name": "草药园", "spot": (45, 27), "district": "east"},
    "mine": {"name": "山脚矿洞", "building": "mine", "district": "east"},
    "tea_house": {"name": "渡口茶舍", "building": "tea_house", "district": "harbor"},
    "depot": {"name": "南岸交付站", "building": "depot", "district": "harbor"},
    "dock": {"name": "乌篷码头", "spot": (river_center(DOCK_Z) - 1, DOCK_Z), "district": "harbor", "project": "dock"},
    "warehouse": {"name": "河畔共享仓库", "building": "warehouse", "district": "harbor", "project": "warehouse"},
}
by_id = {b["id"]: b for b in BUILDINGS}
places_out = {}
for pid, p in PLACES.items():
    spot = p.get("spot") or tuple(by_id[p["building"]]["door_tile"])
    places_out[pid] = {
        "name": p["name"],
        "x": spot[0],
        "z": spot[1],
        "district": p["district"],
        **({"building": p["building"]} if "building" in p else {}),
        **({"project": p["project"]} if "project" in p else {}),
    }
for b in BUILDINGS:
    if b["kind"] == "home":
        b["place"] = b["id"]
    elif b["id"] in places_out:
        b["place"] = b["id"]

# --- blocked tiles and validation ---------------------------------------------
blocked = set()
for b in BUILDINGS:
    for z in range(b["z"], b["z"] + b["d"]):
        for x in range(b["x"], b["x"] + b["w"]):
            if (x, z) in blocked:
                sys.exit(f"overlapping buildings at {(x, z)} ({b['id']})")
            if grid[z][x] in "wbd":
                sys.exit(f"building {b['id']} on water/bridge at {(x, z)}")
            blocked.add((x, z))


def walkable(x: int, z: int) -> bool:
    return 0 <= x < W and 0 <= z < H and grid[z][x] != "w" and (x, z) not in blocked


targets = [(p["x"], p["z"], pid) for pid, p in places_out.items()]
targets += [(*b["door_tile"], b["id"]) for b in BUILDINGS]
for x, z, name in targets:
    if not walkable(x, z):
        sys.exit(f"spot for {name} is not walkable: {(x, z)} terrain={grid[z][x]}")
start = (places_out["plaza"]["x"], places_out["plaza"]["z"])
seen = {start}
queue = deque([start])
while queue:
    x, z = queue.popleft()
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nxt = (x + dx, z + dz)
        if nxt not in seen and walkable(*nxt):
            seen.add(nxt)
            queue.append(nxt)
for x, z, name in targets:
    if (x, z) not in seen:
        sys.exit(f"{name} is unreachable from the plaza")

# --- decorative props (deterministic) --------------------------------------------
class Lcg:
    def __init__(self, seed: int) -> None:
        self.state = seed

    def next(self) -> float:
        self.state = (self.state * 1103515245 + 12345) % 2**31
        return self.state / 2**31


rng = Lcg(20261130)
reserved = set(blocked) | {(x, z) for x, z, _ in targets}
for x, z, _ in targets:
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            reserved.add((x + dx, z + dz))

trees = []
for z in range(H):
    for x in range(W):
        code = grid[z][x]
        if (x, z) in reserved:
            continue
        roll = rng.next()
        near_water = any(
            0 <= x + dx < W and 0 <= z + dz < H and grid[z + dz][x + dx] == "w"
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
        )
        if code == "F" and roll < 0.55:
            trees.append({"x": x, "z": z, "kind": "pine" if rng.next() < 0.6 else "maple", "s": round(0.8 + rng.next() * 0.6, 2)})
        elif code == "o" and (x + z) % 2 == 0:
            trees.append({"x": x, "z": z, "kind": "fruit", "s": round(0.75 + rng.next() * 0.2, 2)})
        elif code == "g" and near_water and roll < 0.32:
            trees.append({"x": x, "z": z, "kind": "willow", "s": round(0.9 + rng.next() * 0.4, 2)})
        elif code == "g" and roll < 0.045:
            kind = ("ginkgo", "peach", "camphor")[int(rng.next() * 3)]
            trees.append({"x": x, "z": z, "kind": kind, "s": round(0.8 + rng.next() * 0.5, 2)})
        elif code == "h" and roll < 0.12:
            trees.append({"x": x, "z": z, "kind": "pine", "s": round(0.7 + rng.next() * 0.4, 2)})

lanterns = []
for x in range(2, west_limit(16) + 1, 3):
    lanterns.append({"x": x, "z": 15, "street": "lantern_street"})
for b in BUILDINGS:
    if b["kind"] in {"tea_house", "market", "hall", "stage", "bakery"}:
        lanterns.append({"x": b["door_tile"][0], "z": b["door_tile"][1], "street": None})
for bridge in BRIDGES:
    if bridge["river"]:
        first, last = bridge["tiles"][0], bridge["tiles"][-1]
        lanterns.append({"x": first[0], "z": first[1], "street": None})
        lanterns.append({"x": last[0], "z": last[1], "street": None})

boats = [
    {"x": river_center(12) - 0.5, "z": 12, "heading": 90},
    {"x": river_center(30), "z": 30, "heading": 270},
    {"x": river_center(DOCK_Z) + 0.6, "z": DOCK_Z + 1.4, "heading": 0},
    {"x": 4.5, "z": 23.5, "heading": 180},
]

river_path = [[round(river_center(z) - 0.5, 2), z] for z in range(H)]

world_map = {
    "version": VERSION,
    "width": W,
    "height": H,
    "legend": LEGEND,
    "costs": COSTS,
    "terrain": ["".join(row) for row in grid],
    "river": {"name": "雾河", "path": river_path, "canal_rows": list(CANAL_Z)},
    "bridges": BRIDGES,
    "districts": DISTRICTS,
    "buildings": BUILDINGS,
    "places": places_out,
    "props": {"trees": trees, "lanterns": lanterns, "boats": boats},
}

out = ROOT / "shared" / "world-map.json"
out.write_text(json.dumps(world_map, ensure_ascii=False, separators=(",", ":")) + "\n")
print(
    f"wrote {out.relative_to(ROOT)}: {len(BUILDINGS)} buildings, {len(places_out)} places, "
    f"{len(trees)} trees, {len(lanterns)} lanterns, {len(seen)} reachable tiles"
)

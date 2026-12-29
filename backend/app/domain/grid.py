"""Tile grid and A* routing over the shared water-town map."""

from __future__ import annotations

import heapq

from .content import WORLD_MAP
from .errors import RuleError

W, H = WORLD_MAP["width"], WORLD_MAP["height"]
TERRAIN = WORLD_MAP["terrain"]
COSTS = WORLD_MAP["costs"]
RIVER_BRIDGE_TILES = frozenset(
    (x, z) for b in WORLD_MAP["bridges"] if b["river"] for x, z in b["tiles"]
)
BLOCKED = frozenset(
    (x, z)
    for b in WORLD_MAP["buildings"]
    for z in range(b["z"], b["z"] + b["d"])
    for x in range(b["x"], b["x"] + b["w"])
)
_STEPS = ((1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14), (1, -1, 14), (-1, 1, 14), (-1, -1, 14))


def terrain(x: int, z: int) -> str:
    return TERRAIN[z][x]


def walkable(x: int, z: int, bridges_closed: bool = False) -> bool:
    if not (0 <= x < W and 0 <= z < H):
        return False
    if TERRAIN[z][x] == "w" or (x, z) in BLOCKED:
        return False
    return not (bridges_closed and (x, z) in RIVER_BRIDGE_TILES)


def side_of_river(x: int, z: int) -> str:
    """Which bank a tile is on: west of the river path or east."""
    center = WORLD_MAP["river"]["path"][z][0]
    return "west" if x < center else "east"


def route(sx: int, sz: int, tx: int, tz: int, bridges_closed: bool = False) -> list[list[int]]:
    """Calculate a fresh A* route against the supplied bridge state."""
    if not walkable(tx, tz, bridges_closed):
        raise RuleError("目的地无法到达")
    if (sx, sz) == (tx, tz):
        return []
    start, goal = (sx, sz), (tx, tz)
    frontier = [(0, 0, start)]
    came: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    cost = {start: 0}
    while frontier:
        _, g, cur = heapq.heappop(frontier)
        if cur == goal:
            break
        if g > cost[cur]:
            continue
        cx, cz = cur
        for dx, dz, base in _STEPS:
            nx, nz = cx + dx, cz + dz
            if not walkable(nx, nz, bridges_closed):
                continue
            # No corner cutting past water or walls.
            if dx and dz and not (walkable(cx + dx, cz, bridges_closed) and walkable(cx, cz + dz, bridges_closed)):
                continue
            step = base * COSTS[TERRAIN[nz][nx]] // 10
            ng = g + step
            if ng < cost.get((nx, nz), 1 << 30):
                cost[(nx, nz)] = ng
                came[(nx, nz)] = cur
                h = 10 * max(abs(tx - nx), abs(tz - nz))
                heapq.heappush(frontier, (ng + h, ng, (nx, nz)))
    if goal not in came:
        raise RuleError("桥已封闭，暂时过不去" if bridges_closed else "找不到可走的路")
    path = []
    node = goal
    while node != start:
        path.append([node[0], node[1]])
        node = came[node]
    path.reverse()
    return path


def distance(a: dict, b: dict) -> float:
    return max(abs(a["x"] - b["x"]), abs(a["z"] - b["z"]))

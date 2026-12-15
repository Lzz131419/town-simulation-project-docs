"""Wire protocol: the single source of truth for what the browser receives.

`scripts/gen_types.py` turns these models into frontend/src/state/protocol.gen.ts,
and tests validate the real projections against them (extra fields are
rejected), so the Python and TypeScript sides cannot silently drift apart.
"""

from __future__ import annotations

from typing import Literal, Union

from pydantic import BaseModel, ConfigDict


class _Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


Weather = Literal["sunny", "cloudy", "rain", "storm", "fog"]
Season = Literal["spring", "summer", "autumn", "winter"]


class Batch(_Wire):
    qty: int
    fresh: int


Inventory = dict[str, Union[int, list[Batch]]]


class Memory(_Wire):
    tick: int
    text: str
    topic: str
    about: list[str]
    importance: int


class ScheduleBlock(_Wire):
    to: int
    focus: str
    label: str
    # "from" is a Python keyword; the alias keeps the wire name.
    from_: int

    model_config = ConfigDict(extra="forbid", populate_by_name=True, alias_generator=lambda n: "from" if n == "from_" else n)


class Bubble(_Wire):
    text: str
    until: int


class Dest(_Wire):
    x: int
    z: int
    name: str


class Family(_Wire):
    group: str
    kin: str


class Intent(_Wire):
    focus: str
    note: str


class Work(_Wire):
    kind: str
    start: int
    until: int
    target: str | None


class Agent(_Wire):
    id: str
    name: str
    birth_tick: int
    spouse: str | None
    kind: Literal["player", "npc"]
    personality: str
    bio: str
    color: str
    job: str | None
    x: int
    z: int
    path: list[tuple[int, int]]
    dest: Dest | None
    task: str | None
    work: Work | None
    activity: str
    bubble: Bubble | None
    cash: int
    energy: int
    hunger: int
    mood: int
    inventory: Inventory
    capacity: int
    home: str | None
    sleeping: str | None
    fatigue: bool
    control: Literal["manual", "plan", "auto"]
    away: bool
    relations: dict[str, int]
    family: Family | None
    reputation: int
    xp: int
    level: int
    badges: list[str]
    memories: list[Memory] | None = None
    intent: Intent | None = None
    schedule: list[ScheduleBlock] | None = None


class Action(_Wire):
    type: str
    item: str | None = None
    qty: int | None = None
    target: str | None = None
    place: str | None = None
    project: str | None = None


class Contract(_Wire):
    reserve: int
    daily_budget: int
    allow: list[str]
    never_sell: list[str]
    min_sell_ratio: float
    ask_above: int
    vote: Literal["abstain", "with_friends", "yes", "no"]


class TwinEntry(_Wire):
    id: int
    tick: int
    day: int
    kind: str
    undone: bool
    text: str | None = None
    item: str | None = None
    qty: int | None = None
    unit: int | None = None
    reversible: bool | None = None
    side: str | None = None
    order: int | None = None
    paid: int | None = None
    batches: list[Batch] | None = None


class Pending(_Wire):
    id: int
    tick: int
    action: Action
    cost: int
    why: str


class Deliveries(_Wire):
    day: int
    items: list[str]


class Me(_Wire):
    id: str
    plan: list[Action]
    contract: Contract
    pending: list[Pending]
    twin_log: list[TwinEntry]
    style: dict[str, Union[int, dict[str, int]]]
    memories: list[Memory]
    spent_today: int
    deliveries: Deliveries
    metrics: dict[str, int]
    away_since: int | None
    schedule: list[ScheduleBlock]
    orders: list[int]


class Candle(_Wire):
    o: int
    h: int
    l: int  # noqa: E741 - candle field name on the wire
    c: int
    v: int


class Quote(_Wire):
    buy: int
    sell: int


class Depth(_Wire):
    bid: int | None
    ask: int | None


class Market(_Wire):
    stock: dict[str, int]
    quotes: dict[str, Quote]
    today: dict[str, Candle]
    yesterday: dict[str, Candle]
    mods: dict[str, float]
    liquidity: float
    depth: dict[str, Depth]


class Order(_Wire):
    id: int
    aid: str
    side: Literal["bid", "ask"]
    item: str
    price: int
    qty: int
    remaining: int
    created: int
    expires: int
    escrow_cash: int
    goods: list[Batch]
    source: str


class Book(_Wire):
    next_id: int
    orders: list[Order]


class ProjectState(_Wire):
    progress: dict[str, int]
    done: bool
    contributors: dict[str, int]


class Proposal(_Wire):
    id: int
    by: str
    kind: Literal["param", "fund", "festival"]
    opened: int
    closes: int
    votes: dict[str, Literal["yes", "no"]]
    status: Literal["open", "passed", "rejected"]
    result: str | None
    reason: str
    text: str
    param: str | None = None
    value: int | None = None
    project: str | None = None
    amount: int | None = None


class Proposals(_Wire):
    items: list[Proposal]
    available: int
    eligible: int


class Fire(_Wire):
    place: str
    until: int


class Flood(_Wire):
    goal: int
    donated: int
    deadline: int
    participants: list[str]
    settled: bool
    outcome: str | None


class Famine(_Wire):
    phase: str
    severity: int
    since: int
    dry_days: int
    plague_risk: int
    refugee_day: int | None
    relief_day: int | None
    recovery_since: int | None
    refugees: list[str]


class Disaster(_Wire):
    kind: str
    severity: int
    since: int
    phase: str
    days_in_phase: int
    risk: int
    recovery_since: int | None


class Director(_Wire):
    tension: int
    boredom: int
    card: str
    card_text: str
    bridge_closed_until: int
    action_mods: dict[str, float]
    mods_until: int
    fire: Fire | None
    drought: bool
    fog: bool
    festival_day: int
    newcomers: int
    flood: Flood | None
    famine: Famine | None = None
    disaster: Disaster | None = None
    climate_year: str = "normal"


class MarketDay(_Wire):
    next_day: int
    active: bool


class Home(_Wire):
    owner: str | None
    level: int


class Town(_Wire):
    trades: int
    deliveries: int
    festivals: int
    dinners: dict[str, int]


class World(_Wire):
    tick_progress: float = 0
    tick: int
    clock: str
    day: int
    minute: int
    agents: dict[str, Agent]
    weather: Weather
    season: Season
    treasury: int
    market: Market
    book: Book
    projects: dict[str, ProjectState]
    proposals: Proposals
    params: dict[str, int]
    director: Director
    market_day: MarketDay
    homes: dict[str, Home]
    town: Town


class FeedEvent(_Wire):
    seq: int
    tick: int
    type: str
    actor: str | None
    text: str
    data: dict


class Clock(_Wire):
    tick_progress: float = 0
    label: str
    day: int
    minute: int


class Hello(_Wire):
    type: Literal["hello"]
    seq: int
    world: World
    me: Me | None


class Frame(_Wire):
    type: Literal["frame"]
    seq: int
    tick: int
    clock: Clock
    agents: dict[str, Agent]
    sections: dict[str, object]
    me: Me | None
    events: list[FeedEvent]


class Letter(_Wire):
    id: int
    to: str
    text: str
    tick: int
    created: float
    read: bool
    from_: str

    model_config = ConfigDict(extra="forbid", populate_by_name=True, alias_generator=lambda n: "from" if n == "from_" else n)


class Article(_Wire):
    title: str
    body: str


class Newspaper(_Wire):
    day: int
    source: str
    issue: int
    headline: str
    articles: list[Article]


WIRE_MODELS = [Agent, Me, World, FeedEvent, Hello, Frame, Letter, Newspaper, Action, Contract, Order, Proposal]

"""Validated game numbers, loaded once from backend/config/balance.json.

Every field has a default so the JSON file only needs to contain overrides;
`scripts/dump_balance.py` writes the full file for editing.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

CONFIG = Path(__file__).resolve().parents[2] / "config" / "balance.json"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Time(_M):
    ticks_per_day: int = Field(144, ge=24)
    minutes_per_tick: int = Field(10, ge=1)
    start_minute: int = Field(480, ge=0, lt=1440)
    days_per_season: int = Field(30, ge=1)


class Movement(_M):
    tiles_per_tick: int = Field(4, ge=1, le=20)


class Needs(_M):
    hunger_interval_ticks: int = Field(6, ge=1)
    hunger_gain: int = Field(3, ge=0)
    summer_hunger_gain: int = Field(4, ge=0)
    auto_eat_hunger: int = Field(55, ge=1, le=100)
    starving_hunger: int = Field(90, ge=1, le=100)
    mood_interval_ticks: int = Field(6, ge=1)
    low_mood: int = Field(25, ge=0, le=100)
    low_mood_energy_extra: int = Field(2, ge=0)


class Sleep(_M):
    wake_hour: int = Field(6, ge=0, le=23)
    bed_hour: int = Field(21, ge=0, le=23)
    light_ticks: int = Field(12, ge=1)
    light_gain: int = Field(7, ge=1)
    deep_gain: int = Field(10, ge=1)
    wake_energy: int = Field(95, ge=1, le=100)
    max_ticks: int = Field(60, ge=1)
    minimum_daily_ticks: int = Field(30, ge=1)
    fatigue_energy_cap: int = Field(80, ge=1, le=100)
    fatigue_energy_extra: int = Field(2, ge=0)


class Homes(_M):
    upgrade_wood: tuple[int, int] = (15, 30)
    upgrade_cash: tuple[int, int] = (60, 150)
    capacity_per_level: int = Field(10, ge=0)
    sleep_multipliers: tuple[float, float, float] = (1.0, 1.3, 1.6)
    bench_sleep_multiplier: float = Field(0.5, gt=0, lt=1)
    dawn_hunger_relief: int = Field(5, ge=0)


class Economy(_M):
    treasury: int = Field(2000, ge=0)
    player_cash: int = Field(80, ge=0)
    npc_cash: int = Field(60, ge=0)
    protected_cash: int = Field(80, ge=0)
    work_pay: int = Field(6, ge=1)
    base_capacity: int = Field(30, ge=1)
    warehouse_capacity: int = Field(60, ge=1)


class Pricing(_M):
    basic_target_stock: int = Field(20, ge=1)
    processed_target_stock: int = Field(8, ge=1)
    basic_items: tuple[str, ...] = ("grain", "bread", "vegetable", "fruit", "fish", "wood")
    reputation_discount_at: int = Field(50, ge=0)
    reputation_buy_multiplier: float = Field(0.95, gt=0, le=1)
    healthy_treasury: int = Field(1500, ge=1)
    buying_stops_below: int = Field(300, ge=0)  # merchant keeps a reserve; below it, buying stops


class Book(_M):
    max_open_orders: int = Field(6, ge=1)
    ttl_ticks: int = Field(144, ge=6)
    min_price: int = Field(1, ge=1)
    max_price: int = Field(80, ge=2)
    max_quantity: int = Field(10, ge=1)


class Weather(_M):
    transitions: dict[str, dict[str, float]] = Field(default_factory=lambda: {
        "sunny": {"sunny": .5, "cloudy": .3, "rain": .15, "storm": .05},
        "cloudy": {"sunny": .35, "cloudy": .3, "rain": .25, "storm": .1},
        "rain": {"sunny": .3, "cloudy": .35, "rain": .25, "storm": .1},
        "storm": {"sunny": .25, "cloudy": .35, "rain": .3, "storm": .1},
    })
    rain_actions: tuple[str, ...] = ("farm", "harvest_veg", "harvest_flax", "gather")
    rain_yield_multiplier: float = Field(1.5, ge=1)
    rain_energy_extra: int = Field(3, ge=0)
    storm_fish_multiplier: float = Field(2, ge=1)
    fog_fish_multiplier: float = Field(1.5, ge=1)


class Season(_M):
    farm_actions: tuple[str, ...] = ("farm", "harvest_veg", "harvest_flax")
    summer_yield_multiplier: float = Field(1.3, ge=1)
    autumn_fruit_multiplier: float = Field(2, ge=1)
    winter_blocked_actions: tuple[str, ...] = (
        "farm", "harvest_veg", "harvest_flax", "gather", "gather_honey",
    )


class Director(_M):
    weights: dict[str, int] = Field(default_factory=lambda: {
        "peaceful": 20, "caravan": 18, "bees": 14, "flood": 10, "dispute": 12,
        "festival": 8, "newcomer": 6, "fog": 3, "fire": 5, "drought": 6,
    })
    fog_end_hour: int = Field(3, ge=1, le=6)
    caravan_items: tuple[str, ...] = ("tool", "cloth")
    caravan_factor: float = Field(0.8, gt=0, le=1)
    honey_factor: float = Field(3, ge=1)
    bridge_closed_ticks: int = Field(24, ge=1)
    dispute_loss: int = Field(20, ge=0, le=100)
    drought_multiplier: float = Field(0.5, gt=0, le=1)
    max_newcomers: int = Field(3, ge=0)
    tension_decay: int = Field(8, ge=0)
    boredom_gain: int = Field(10, ge=0)


class Famine(_M):
    """Famine event chain.  `enabled=False` restores the plain drought card.

    Phases advance at midnight: dry -> shortage -> crisis -> recovery -> end.
    `severity_levels` override the base values for the configured severity
    (1 轻微 / 2 显著 / 3 严重), so one knob tunes the whole chain.
    """

    enabled: bool = Field(True)
    severity: int = Field(1, ge=1, le=3)
    shortage_days: int = Field(3, ge=1)          # dry days before stocks thin
    crisis_days: int = Field(6, ge=2)            # dry days before the town panics
    shortage_stock: int = Field(10, ge=1)        # grain+bread stock that marks a shortage
    crisis_stock: int = Field(4, ge=0)           # stock that marks the crisis
    recover_stock: int = Field(12, ge=1)         # restocked markets end recovery early
    recovery_days: int = Field(2, ge=1)          # calm days needed to end recovery
    restart_cooldown_days: int = Field(2, ge=1)  # drought pause before the next famine
    hunger_extra: int = Field(1, ge=0)           # extra hunger per interval while starving
    food_pressure_items: tuple[str, ...] = ("grain", "bread")
    food_buy_multiplier: float = Field(1.5, gt=1, le=3)   # residents pay more for staples
    food_sell_multiplier: float = Field(1.2, ge=1, le=3)  # merchant pays more for staples
    yield_multipliers: dict[str, float] = Field(default_factory=lambda: {
        "dry": 0.5, "shortage": 0.35, "crisis": 0.2, "recovery": 0.6})
    tension_per_day: int = Field(6, ge=0)
    plague_gain_per_day: int = Field(15, ge=0, le=100)
    plague_threshold: int = Field(60, ge=1, le=100)
    relief_grain_per_person: int = Field(4, ge=1)
    relief_hunger_relief: int = Field(10, ge=0)
    relief_stock_cost: int = Field(40, ge=1)      # max grain drawn from merchant stock
    severity_levels: dict[int, dict] = Field(default_factory=lambda: {
        1: {},
        2: {"shortage_days": 2, "crisis_days": 4, "hunger_extra": 2, "tension_per_day": 9,
            "plague_gain_per_day": 25,
            "yield_multipliers": {"dry": 0.35, "shortage": 0.25, "crisis": 0.15, "recovery": 0.5}},
        3: {"shortage_days": 1, "crisis_days": 3, "hunger_extra": 3, "tension_per_day": 12,
            "plague_gain_per_day": 35,
            "yield_multipliers": {"dry": 0.25, "shortage": 0.15, "crisis": 0.1, "recovery": 0.4}},
    })


class Population(_M):
    """Life cycle: marriage, birth, ageing, death and migration.

    All chances are per midnight (or per season where noted); everything is
    driven through the deterministic Rand so replays match exactly.
    """

    enabled: bool = Field(True)
    max_residents: int = Field(50, ge=12)
    marriage_relation: int = Field(85, ge=1, le=100)
    marriage_chance: float = Field(0.02, ge=0, le=1)     # per eligible pair per midnight
    birth_chance: float = Field(0.02, ge=0, le=1)        # per married couple per midnight
    child_age_days: int = Field(30, ge=1)                # start working
    adult_age_days: int = Field(60, ge=2)                # start marrying
    elder_age_days: int = Field(300, ge=3)               # mortality starts
    elder_death_chance: float = Field(0.02, ge=0, le=1)  # per midnight past elder age
    famine_death_chance: float = Field(0.10, ge=0, le=1) # per crisis midnight, starving residents
    plague_death_chance: float = Field(0.08, ge=0, le=1) # per plague peak midnight, sick residents
    refugee_leave_chance: float = Field(0.15, ge=0, le=1)  # per crisis midnight for despairing leavers
    newcomer_max: int = Field(10, ge=0)


class Climate(_M):
    """Year tendency: one knob for crop yields and disaster card weights."""

    year: str = Field("normal")  # normal | good | bad
    yield_multipliers: dict[str, float] = Field(default_factory=lambda: {
        "normal": 1.0, "good": 1.15, "bad": 0.85})
    disaster_weight_shift: dict[str, int] = Field(default_factory=lambda: {
        # added to each disaster card's weight per tendency
        "normal": 0, "good": -2, "bad": 3})


class Disaster(_M):
    """Disaster chains (flood, plague, snow, locust) driven by the director.

    One chain can be active at a time in `director.disaster` (None when
    inactive).  Each template is a 3-phase machine: onset -> peak ->
    recovery -> end, evaluated at midnight; all effects are multipliers or
    per-day drains that stack with the famine chain.
    """

    enabled: bool = Field(True)
    severity: int = Field(1, ge=1, le=3)
    templates: dict[str, dict] = Field(default_factory=lambda: {
        "flood_chain": {"onset_days": 1, "peak_days": 2, "recovery_days": 2,
                        "market_loss_rate": 0.2, "mood_drain": 4, "bridge_days": 2},
        "plague": {"onset_days": 1, "peak_days": 3, "recovery_days": 2,
                   "energy_drain": 6, "mood_drain": 5, "risk_gain_per_day": 20, "risk_threshold": 60},
        "snow": {"onset_days": 1, "peak_days": 2, "recovery_days": 1,
                 "yield_multiplier": 0.6, "energy_extra": 2, "mood_drain": 3},
        "locust": {"onset_days": 1, "peak_days": 2, "recovery_days": 1,
                   "yield_multiplier": 0.15},
    })
    severity_days_shift: dict[int, int] = Field(default_factory=lambda: {1: 0, 2: 1, 3: 2})
    weights: dict[str, int] = Field(default_factory=lambda: {
        "flood_chain": 6, "plague": 4, "snow": 4, "locust": 5})


class Flood(_M):
    goal: int = Field(30, ge=1)
    deadline_ticks: int = Field(12, ge=1)
    wood_per_contribution: int = Field(2, ge=1)
    energy: int = Field(4, ge=0)
    failure_bridge_multiplier: int = Field(2, ge=1)
    market_loss_rate: float = Field(0.2, gt=0, le=1)


class MarketDay(_M):
    sell_multiplier: float = Field(1.1, ge=1)
    delivery_multiplier: int = Field(2, ge=1)
    progress_multiplier: int = Field(2, ge=1)
    social_bonus: int = Field(2, ge=0)


class Reputation(_M):
    delivery_gain: int = Field(2, ge=0)
    gift_gain: int = Field(5, ge=0)
    trade_gain: int = Field(1, ge=0)
    daily_limit: int = Field(10, ge=1)


class Social(_M):
    default_relation: int = Field(30, ge=0, le=100)
    talk_gain: int = Field(4, ge=0)
    talk_range: float = Field(3.5, gt=0)
    gift_range: float = Field(3.5, gt=0)
    gift_relation_gain: int = Field(6, ge=0)
    gossip_shift: int = Field(2, ge=0)
    memory_limit: int = Field(40, ge=5)
    family_baseline: int = Field(80, ge=0, le=100)
    family_meal_hour: int = Field(18, ge=0, le=23)
    family_meal_hunger_relief: int = Field(15, ge=0)
    family_meal_relation_gain: int = Field(2, ge=0)
    visit_min_relation: int = Field(40, ge=0, le=100)


class Work(_M):
    """How many ticks a resident spends doing an action after arriving.

    Leisure and visits use `leisure.stay_ticks`; travel and going to bed take none.
    Rewards are paid only when the work phase ends, so cancelling midway earns nothing.
    """

    by_category: dict[str, int] = Field(default_factory=lambda: {
        "production": 2, "food": 1, "trade": 1, "civic": 1, "social": 1, "rest": 0, "move": 0,
    })
    by_kind: dict[str, int] = Field(default_factory=lambda: {
        "assemble": 3, "forge": 3, "work": 2, "upgrade_home": 2,
    })


class Leisure(_M):
    stay_ticks: int = Field(2, ge=1, le=12)
    mood_gain: int = Field(8, ge=0)


class Governance(_M):
    vote_ticks: int = Field(144, ge=6)
    quorum: float = Field(0.5, gt=0, le=1)
    max_open_proposals: int = Field(3, ge=1)
    festival_cost: int = Field(120, ge=0)
    festival_mood: int = Field(20, ge=0)
    festival_relation_gain: int = Field(3, ge=0)
    params: dict[str, tuple[int, int, int]] = Field(default_factory=lambda: {
        # name: (min, max, default)
        "market_tax_pct": (0, 10, 2),
        "levy_pct": (0, 10, 8),
        "commission_reward_pct": (50, 200, 100),
        "market_day_interval": (3, 10, 7),
    })


class Progression(_M):
    level_divisor: int = Field(40, ge=1)
    badge_xp: int = Field(20, ge=0)


class Minds(_M):
    think_interval_ticks: int = Field(4, ge=1)
    retry_ticks: int = Field(12, ge=1)
    daily_deliberations: int = Field(2, ge=0)
    style_window: int = Field(60, ge=5)


class Balance(_M):
    time: Time = Field(default_factory=Time)
    movement: Movement = Field(default_factory=Movement)
    needs: Needs = Field(default_factory=Needs)
    sleep: Sleep = Field(default_factory=Sleep)
    homes: Homes = Field(default_factory=Homes)
    economy: Economy = Field(default_factory=Economy)
    pricing: Pricing = Field(default_factory=Pricing)
    book: Book = Field(default_factory=Book)
    weather: Weather = Field(default_factory=Weather)
    season: Season = Field(default_factory=Season)
    director: Director = Field(default_factory=Director)
    famine: Famine = Field(default_factory=Famine)
    climate: Climate = Field(default_factory=Climate)
    population: Population = Field(default_factory=Population)
    disaster: Disaster = Field(default_factory=Disaster)
    flood: Flood = Field(default_factory=Flood)
    market_day: MarketDay = Field(default_factory=MarketDay)
    reputation: Reputation = Field(default_factory=Reputation)
    social: Social = Field(default_factory=Social)
    work: Work = Field(default_factory=Work)
    leisure: Leisure = Field(default_factory=Leisure)
    governance: Governance = Field(default_factory=Governance)
    progression: Progression = Field(default_factory=Progression)
    minds: Minds = Field(default_factory=Minds)


def load(path: Path = CONFIG) -> Balance:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return Balance.model_validate(data)


balance = load()

"""Short fog windows, low event frequency and deterministic recovery of old saves."""
from app.kernel import copy_world, execute, new_world, replay
from app.kernel.balance import balance
from app.kernel.rand import Rand
from app.kernel.rules import director, weather
from app.kernel.tx import Tx


def at_minute(world, minute):
    world["tick"] = (1440 - balance.time.start_minute + minute) // balance.time.minutes_per_tick


def test_fog_ends_at_three_and_replays_without_duplicate_events():
    world = new_world(7)
    at_minute(world, 170)
    world["weather"] = "fog"
    world["director"]["fog"] = True
    before = copy_world(world)
    tx = Tx(world)
    weather.clear_fog(tx)
    assert world["weather"] == "fog" and not tx.events
    events = execute(world, {"type": "tick"}).events
    assert world["weather"] == "cloudy" and not world["director"]["fog"]
    clearing = [e for e in events if e["type"] == "weather"]
    assert len(clearing) == 1 and clearing[0]["data"]["previous"] == "fog"
    assert replay(before, events) == world
    assert not [e for e in execute(world, {"type": "tick"}).events if e["type"] == "weather"]


def test_existing_daytime_fog_clears_but_rain_is_preserved():
    for climate in ("fog", "rain"):
        world = new_world(7)
        world["weather"] = climate
        world["director"]["fog"] = True
        execute(world, {"type": "tick"})
        assert world["weather"] == ("cloudy" if climate == "fog" else "rain")
        assert not world["director"]["fog"]


def test_old_fog_flag_does_not_force_next_days_weather():
    foggy, clear = new_world(7), new_world(7)
    foggy["director"]["fog"] = True
    for world in (foggy, clear):
        at_minute(world, 0)
        weather.advance_climate(Tx(world), Rand(7, world["tick"]))
    assert foggy["weather"] == clear["weather"] != "fog"


def test_fog_card_is_rare_not_boredom_boosted_or_consecutive():
    world = new_world(7)
    assert director.weights(world)["fog"] == 3
    world["director"]["boredom"] = 90
    assert director.weights(world)["fog"] == 3
    world["director"]["card"] = "fog"
    assert director.weights(world)["fog"] == 0

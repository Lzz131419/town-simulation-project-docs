"""The projections the browser receives must match the declared wire protocol."""

from __future__ import annotations

from pathlib import Path

from app import protocol
from app.api.projection import feed_event, private_agent, public_world


def test_public_world_and_private_state_match_protocol(sim):
    sim.online("wangjue")
    sim.run({"type": "book.post", "agent": "wangjue", "side": "bid", "item": "wood", "price": 3, "qty": 2})
    sim.run({"type": "propose", "agent": "wangjue", "proposal": {"kind": "fund", "project": "dock", "amount": 50}})
    for _ in range(144 * 2):
        sim.run({"type": "tick"})
    w = sim.world
    protocol.World.model_validate(public_world(w))
    for a in w["agents"].values():
        protocol.Me.model_validate(private_agent(w, a))
    for e in sim.events[-300:]:
        f = feed_event({**e, "seq": 1})
        if f:
            protocol.FeedEvent.model_validate(f)


def test_generated_typescript_is_up_to_date():
    import importlib.util

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("gen_types", root / "scripts" / "gen_types.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (root / "frontend/src/state/protocol.gen.ts").read_text(encoding="utf-8") == mod.render(), \
        "run `npm run gen:types` after changing backend/app/protocol.py"

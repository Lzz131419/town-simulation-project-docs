"""Golden replay regression: the recorded scenario must reproduce exactly."""

from __future__ import annotations

import json

from tests.golden import EXPECTED, digest, run


def test_golden_scenario_is_stable():
    world, events, replayed = run()
    assert replayed == world, "replaying the log no longer rebuilds the live world"
    got = digest(world, events)
    want = json.loads(EXPECTED.read_text())
    if got != want:
        diff = {k: (want["counts"].get(k), got["counts"].get(k))
                for k in set(want["counts"]) | set(got["counts"]) if want["counts"].get(k) != got["counts"].get(k)}
        raise AssertionError(
            "golden scenario drifted; if the rule change is intended run "
            f"`python -m tests.golden update`. count changes: {diff}; "
            f"treasury {want['treasury']} -> {got['treasury']}")


def test_golden_scenario_contains_the_scripted_story():
    _, events, _ = run()
    texts = " ".join(e["text"] for e in events)
    assert "钓鱼" in texts and "挂单" in texts and "议事厅提议" in texts
    assert any(e["type"] == "presence" for e in events)
    assert not [e for e in events if e["type"] == "rejected" and "intent" not in json.dumps(e["data"])]

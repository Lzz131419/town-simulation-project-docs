"""The planner evaluation harness scores good, infeasible and nonsensical plans apart."""

from __future__ import annotations

from evals.planner_eval import SCENARIOS, run, score


def test_canned_answers_score_well_and_nonsense_scores_zero():
    rows = {r["scenario"]: r for r in run()}
    assert all(rows[s.id]["score"] >= 0.9 for s in SCENARIOS if s.id != "nonsense")
    assert rows["nonsense"]["score"] == 0 and rows["nonsense"]["valid"] == 0


def test_infeasible_plan_loses_feasibility():
    winter = next(s for s in SCENARIOS if s.id == "winter")
    bad = score(winter, {"summary": "冬天也种地", "steps": [{"type": "assemble"}, {"type": "farm"}]})
    assert bad["validity"] == 1.0
    assert bad["feasibility"] < 1.0 and bad["sense"] is False
    assert bad["score"] < 0.5

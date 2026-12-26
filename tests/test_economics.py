"""Checks on the revised costs, the bar choice and the stress tests."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import economics as E
import stress
from generate import ROOT

CFG, ECON = E.load_config(), E.Economy()
SPREAD = E.EvenSpread(*CFG["accuracy_range"])
SHARES = CFG["signature"]["costly_share_tests"]
FIELDS = ["patient_name", "date_of_birth", "member_id", "payer", "practitioner", "order_date", "item", "quantity",
          "diagnosis_code", "signature_present"]
# The 30 costs worked out by hand before the formula was corrected.
HAND_WORKED = {
    "optimistic": [1.68, 3.36, 3.86, 3.86, 3.86, 2.18, 4.36, 2.18, 4.86, 6.04],
    "baseline": [4.54, 7.90, 9.40, 7.72, 8.40, 8.40, 9.90, 8.40, 10.90, 17.80],
    "pessimistic": [9.58, 13.44, 21.66, 20.16, 19.30, 19.16, 27.70, 14.44, 27.70, 33.60],
}


def total(preset, field=E.SIGNATURE, **kw):
    return E.field_costs(E.load_preset(preset), ECON, CFG, **kw).set_index("field").total[field]


# ---------- Inputs and the first formula ----------
@pytest.mark.parametrize("name", HAND_WORKED)
def test_first_formula_reproduces_the_hand_worked_costs(name):
    got = E.field_costs(E.load_preset(name), ECON, CFG, formula="legacy")
    assert got.field.tolist() == FIELDS
    assert got.total.tolist() == pytest.approx(HAND_WORKED[name], abs=1e-9)


def test_original_inputs_and_results_are_unchanged():
    p = E.load_preset("original").set_index("field")
    assert p.minutes_to_fix.tolist() == [4, 4, 6, 8, 6, 6, 10, 5, 8, 10]
    assert p.chance_of_denial.tolist() == [0.0, 0.01, 0.08, 0.08, 0.03, 0.10, 0.10, 0.02, 0.20, 0.30]
    now, then = (json.loads((ROOT / d / "results.json").read_text()) for d in ("results", "original/results"))
    assert now == then


# ---------- The corrected formula ----------
def test_signature_costs_match_the_agreed_figures():
    fix, deny = E.revised_cost(12, 0.10, E.caught_share(0.10, CFG), ECON)
    assert (fix, deny) == (pytest.approx(4.80), pytest.approx(11.80))
    assert total("baseline", costly_share=1.0) == pytest.approx(16.60)
    assert total("baseline", costly_share=0.0) == pytest.approx(2.00)
    assert total("baseline", formula="legacy") == pytest.approx(17.80)


def test_only_caught_mistakes_get_correction_labor():
    fix, deny = E.revised_cost(10, 0.05, 0.90, ECON)
    assert fix == pytest.approx(4.50) and deny == pytest.approx(5.90)


def test_denial_chances_fit_the_caught_share():
    for n in E.PRESETS:
        for p in E.load_preset(n).chance_of_denial:
            caught = E.caught_share(p, CFG)
            assert p <= (1 - caught) * CFG["denial_chance_once_escaped_cap"] + 1e-12
    assert E.caught_share(0.05, CFG) == pytest.approx(0.90)
    assert E.caught_share(0.10, CFG) == pytest.approx(0.80)


def test_impossible_denial_chance_is_refused():
    with pytest.raises(ValueError):
        E.check_consistent(0.15, 0.90)


# ---------- Ranking ----------
def test_ties_share_a_rank_and_near_ties_are_flagged():
    c = pd.DataFrame({"field": list("abcd"), "total": [10.0, 8.0, 8.0, 6.5]})
    r = {x["field"]: x for x in E.rank(c)}
    assert [r[f]["rank"] for f in "abcd"] == [1, 2, 2, 4]
    assert r["b"]["near_ties"] == ["c"] and r["a"]["near_ties"] == [] == r["d"]["near_ties"]


def test_signature_leaves_the_top_three_at_the_simulated_mix():
    base = E.load_preset("baseline")
    assert E.top_three(E.field_costs(base, ECON, CFG)) == ["diagnosis_code", "item", "member_id"]
    edge = stress.signature_share_to_enter(ECON, CFG)
    assert E.SIGNATURE not in E.top_three(E.field_costs(base, ECON, CFG, edge - 0.001))
    assert E.SIGNATURE in E.top_three(E.field_costs(base, ECON, CFG, edge + 0.001))


# ---------- Choosing a bar ----------
def test_even_spread_matches_a_fine_grid():
    a = 0.90 + (np.arange(400_000) + 0.5) * 0.099 / 400_000
    for bar in ECON.bars:
        auto, wrong = SPREAD.parts(0, bar)
        assert auto == pytest.approx((a >= bar).mean(), abs=1e-5)
        assert wrong == pytest.approx(((1 - a) * (a >= bar)).mean(), abs=1e-6)


def test_a_higher_bar_never_automates_more():
    cover = [SPREAD.parts(0, b)[0] for b in ECON.bars]
    assert cover == sorted(cover, reverse=True) and cover[0] == pytest.approx(1)


def spreads():
    even = np.linspace(0.905, 0.994, 10)
    return [SPREAD, *(E.Listed(v) for v in CFG["accuracy_arrangements"].values()),
            E.Listed(even, per_field=True), E.Listed(even[::-1], per_field=True)]


@pytest.mark.parametrize("name", E.PRESETS)
def test_separate_bars_never_cost_more_than_one_bar(name):
    """The first version failed this: rounding a break-even up could pick a worse bar."""
    for share in SHARES:
        for formula in ("legacy", "revised"):
            for h in (0.0, 0.01, 0.05):
                for sec in (10, 20, 60):
                    econ = E.econ_with(ECON, person_error=h, review_seconds=sec)
                    cost = E.field_costs(E.load_preset(name), econ, CFG, share, formula).total.tolist()
                    for s in spreads():
                        rows = {r["policy"]: r["total"] for r in E.policies(cost, econ, s)}
                        best = rows.pop("Separate bars, lowest cost")
                        assert best <= min(rows.values()) + 1e-9


def test_old_rounding_rule_could_lose_to_one_bar():
    cost = E.field_costs(E.load_preset("baseline"), ECON, CFG, formula="legacy").total.tolist()
    rows = {r["policy"]: r["total"] for r in E.policies(cost, ECON, SPREAD)}
    assert rows["Separate bars, old rounding rule"] > rows["One 97% bar"]


def test_policy_parts_add_up():
    cost = E.field_costs(E.load_preset("baseline"), ECON, CFG).total.tolist()
    for r in E.policies(cost, ECON, SPREAD):
        assert r["total"] == pytest.approx(r["review"] + r["person_mistakes"] + r["ai_mistakes"])
        assert r["checks_per_referral"] == pytest.approx(10 * (1 - r["coverage"]))


# ---------- Stress tests ----------
def test_original_sensitivity_result_is_reproduced():
    r = stress.one_at_a_time(ECON, CFG, formula="legacy")
    assert (r["changed"], r["tests"]) == (16, 40)


def test_tipping_points_really_flip_the_ranking():
    base = E.load_preset("baseline")
    for t in stress.tipping_points(ECON, CFG):
        for col in stress.INPUTS:
            if t[col] is None:
                continue
            inside = [t["field"] in E.top_three(E.field_costs(E.with_value(base, t["field"], **{col: t[col] + d}), ECON, CFG))
                      for d in (-1e-4, 1e-4)]
            assert inside == [False, True]


def test_adverse_cases_change_only_the_named_input():
    base = E.load_preset("baseline")
    for a in CFG["adverse_cases"]:
        diff = E.with_value(base, a["field"], chance_of_denial=a["chance_of_denial"]).compare(base)
        assert len(diff) == 1 and list(diff.columns.levels[0]) == ["chance_of_denial"]

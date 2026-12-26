import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import binom

sys.path.insert(0, str(Path(__file__).parents[1]))
import analyze as A
import generate as G

settings, fields = G.load()
referrals, readings = G.build(settings, fields)


def test_scan_settings_keep_the_average_accuracy():
    q = settings["scan_quality"].values()
    assert sum(x["share"] for x in q) == pytest.approx(1)
    assert sum(x["share"] * x["error_multiplier"] for x in q) == pytest.approx(1)


def test_misread_is_always_wrong():
    rng = np.random.default_rng(1)
    truth = G.make_truth(500, rng)
    for f in truth:
        assert all(G.misread(f, v, rng) != v for v in truth[f])


def test_simulated_accuracy_matches_settings():
    got = (readings.actual_value == readings.ai_value).groupby(readings.field).mean()
    for f in fields.itertuples():
        assert got[f.field] == pytest.approx(f.true_accuracy, abs=0.007)


def test_same_seed_same_data():
    again = G.build(settings, fields)
    assert again[1].equals(readings) and again[0].equals(referrals)


def test_whole_referral_hand_check():
    assert A.clean_share_independent(0.95, 10) == pytest.approx(0.5987, abs=1e-4)
    # .7*(.98**10) + .22*(.92**10) + .08*(.77**10)
    assert A.clean_share_clustered(0.95, 10, settings["scan_quality"]) == pytest.approx(0.6734, abs=1e-4)


def test_clustered_formula_matches_a_simulation():
    rng = np.random.default_rng(3)
    q = list(settings["scan_quality"].values())
    m = np.array([x["error_multiplier"] for x in q])[rng.choice(3, 200000, p=[x["share"] for x in q])]
    clean = (rng.random((200000, 10)) >= (0.05 * m)[:, None]).all(1).mean()
    assert clean == pytest.approx(A.clean_share_clustered(0.95, 10, settings["scan_quality"]), abs=0.004)


def test_break_even_makes_both_choices_cost_the_same():
    review, h, c = 0.1667, 0.01, 12.0
    a = A.break_even_accuracy(c, review, h)
    assert (1 - a) * c == pytest.approx(review + h * c)
    assert A.break_even_accuracy(A.highest_cost_for_bar(0.95, review, h), review, h) == pytest.approx(0.95)


def test_bar_choice():
    bars = settings["bars"]
    assert A.lowest_safe_bar(0.93, bars) == 0.95
    assert A.lowest_safe_bar(0.97, bars) == 0.97
    assert A.lowest_safe_bar(0.995, bars) is None


@pytest.mark.parametrize("bar,n", [(0.90, 29), (0.95, 59), (0.97, 99), (0.99, 299)])
def test_perfect_checks(bar, n):
    assert A.checks_if_no_errors(bar, 0.95) == n
    assert A.max_errors_allowed(n, bar, 0.95) == 0
    assert A.max_errors_allowed(n - 1, bar, 0.95) == -1


def test_allowed_errors_agree_with_the_lower_bound():
    for n in (100, 434, 900):
        k = A.max_errors_allowed(n, 0.95, 0.95)
        assert A.lower_bound(n - k, n, 0.95) >= 0.95 > A.lower_bound(n - k - 1, n, 0.95)


def test_checks_needed_reaches_80_percent():
    n = A.checks_needed(0.975, 0.95, 0.95)
    k = A.max_errors_allowed(n, 0.95, 0.95)
    assert binom.cdf(k, n, 0.025) >= 0.8
    assert A.checks_needed(0.95, 0.95, 0.95) is None


def test_more_checks_notice_a_drop_sooner():
    m = dict(settings["monitoring"], runs=800)
    slow, fast = (A.monitor(m, k, np.random.default_rng(5)) for k in (5, 50))
    assert fast["median_days_to_notice"] < slow["median_days_to_notice"]


def test_field_by_field_is_never_worse_than_one_bar_on_average():
    review = A.review_cost(settings)
    p = A.compare_policies(A.cost_if_wrong(fields, settings), settings["bars"], review, 0.01,
                           settings["policy_test"], np.random.default_rng(9))
    assert p[-1]["cost_per_referral"] <= min(x["cost_per_referral"] for x in p) + 1e-9


def test_best_single_bar_falls_as_staff_make_more_mistakes():
    rows = A.run(settings, fields, referrals, readings)["best_bar_by_staff_error"]
    assert [r["best_single_bar"] for r in rows] == ["99%", "97%", "97%", "95%", "95%"]

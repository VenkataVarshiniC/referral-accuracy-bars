"""Answer three questions about a per-field accuracy bar.

1. What does the bar mean for a whole referral?
2. Which fields need a stricter bar?
3. How many checks prove a field meets its bar, and how fast is a drop noticed?
"""
import json
import math

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import beta, binom

from generate import ROOT, load


# ---------- 1. Whole referral ----------
def clean_share_independent(accuracy, n_fields):
    return accuracy ** n_fields


def clean_share_clustered(accuracy, n_fields, quality):
    """Same average accuracy, but bad scans cause errors in many fields at once."""
    return sum(q["share"] * (1 - min(1, (1 - accuracy) * q["error_multiplier"])) ** n_fields for q in quality.values())


# ---------- 2. The right bar for each field ----------
def review_cost(settings):
    return settings["review_seconds_per_field"] / 3600 * settings["staff_cost_per_hour_usd"]


def cost_if_wrong(fields, settings):
    """Staff time to fix a mistake, plus the chance it becomes a denied claim."""
    per_minute = settings["staff_cost_per_hour_usd"] / 60
    return fields.minutes_to_fix * per_minute + fields.chance_of_denial * settings["denial_rework_cost_usd"]


def highest_cost_for_bar(bar, review, person_error):
    """A bar only pays off while a mistake costs less than this. None means at any cost."""
    gap = 1 - person_error - bar
    return None if gap <= 1e-12 else review / gap


def compare_policies(costs, bars, review, person_error, test, rng):
    """Score each policy on many random sets of field accuracies, so no single made-up set decides."""
    c = np.asarray(costs, float)
    a = rng.uniform(test["lowest_accuracy"], test["highest_accuracy"], (test["draws"], len(c)))
    own = [lowest_safe_bar(x, bars) for x in break_even_accuracy(c, review, person_error)]
    own = np.array([np.inf if b is None else b for b in own])
    rules = {"People check everything": np.full(len(c), np.inf)}
    rules.update({f"{b:.0%} bar on every field": np.full(len(c), b) for b in bars})
    rules["Bar set field by field"] = own
    out = []
    for name, need in rules.items():
        auto = a >= need
        cost = np.where(auto, (1 - a) * c, review + person_error * c).sum(1)
        out.append({"policy": name, "cost_per_referral": float(cost.mean()),
                    "share_automated": float(auto.mean())})
    return out


def break_even_accuracy(cost_if_wrong, review, person_error):
    """Automating wins when (1 - a) * cost < review + person_error * cost."""
    return 1 - person_error - review / cost_if_wrong


def lowest_safe_bar(break_even, bars):
    """Lowest offered bar at or above break-even. None means keep a person on it."""
    return next((b for b in sorted(bars) if b >= break_even - 1e-12), None)


# ---------- 3. Proof and monitoring ----------
def lower_bound(correct, checks, confidence):
    """Exact (Clopper-Pearson) one-sided lower limit on true accuracy."""
    return 0.0 if correct == 0 else float(beta.ppf(1 - confidence, correct, checks - correct + 1))


def max_errors_allowed(checks, bar, confidence):
    """Most errors that still prove accuracy >= bar. -1 means this many checks can never prove it."""
    k = int(binom.ppf(1 - confidence, checks, 1 - bar))
    while k >= 0 and binom.cdf(k, checks, 1 - bar) > 1 - confidence:
        k -= 1
    return k


def checks_if_no_errors(bar, confidence):
    return math.ceil(math.log(1 - confidence) / math.log(bar) - 1e-12)


def checks_needed(true_accuracy, bar, confidence, power=0.8, limit=60000):
    """Fewest checks giving `power` chance of proving a field that truly beats the bar.

    The chance saw-tooths as checks rise, so require it to hold for the next 50 sizes too.
    """
    if true_accuracy <= bar:
        return None
    n, streak = checks_if_no_errors(bar, confidence), 0
    step = 1
    while n < limit:
        k = max_errors_allowed(n, bar, confidence)
        ok = k >= 0 and binom.cdf(k, n, 1 - true_accuracy) >= power
        streak = streak + 1 if ok else 0
        if streak == 50:
            return n - 49
        n += step
    return None


def monitor(m, checks_per_day, rng):
    """Rolling window of recent checks. Pause when observed accuracy falls below the bar."""
    days, w, runs = m["horizon_days"], m["window"], m["runs"]

    def pause_day(after):
        before = rng.random((runs, w)) < 1 - m["healthy_accuracy"]
        # Start from windows that are not already paused.
        bad = before.mean(1) > 1 - m["bar"] + 1e-12
        while bad.any():
            before[bad] = rng.random((bad.sum(), w)) < 1 - m["healthy_accuracy"]
            bad = before.mean(1) > 1 - m["bar"] + 1e-12
        new = rng.random((runs, days * checks_per_day)) < 1 - after
        total = np.cumsum(np.concatenate([np.zeros((runs, 1), int), before, new], 1), 1)
        ends = w + checks_per_day * np.arange(1, days + 1)
        rate = (total[:, ends] - total[:, ends - w]) / w
        hit = rate > 1 - m["bar"] + 1e-12
        return np.where(hit.any(1), hit.argmax(1) + 1, np.inf)

    dropped, healthy = pause_day(m["dropped_accuracy"]), pause_day(m["healthy_accuracy"])
    return {"checks_per_day": checks_per_day,
            "median_days_to_notice": float(np.median(dropped)),
            "slow_case_days": float(np.quantile(dropped, 0.9, method="higher")),
            "false_pause_share": float(np.isfinite(healthy).mean())}


def run(settings, fields, referrals, readings):
    q = lambda name: (ROOT / "sql" / name).read_text()
    con = duckdb.connect()
    con.register("referrals", referrals)
    con.register("field_readings", readings)
    by_field = con.execute(q("01_accuracy_by_field.sql")).df()
    by_scan = con.execute(q("02_accuracy_by_scan.sql")).df()
    whole = con.execute(q("03_whole_referral.sql")).df()

    bars, conf = settings["bars"], settings["confidence"]
    review, person = review_cost(settings), settings["person_error_rate"]
    n_fields = len(fields)
    quality = settings["scan_quality"]

    part1 = [{"bar": b, "independent": clean_share_independent(b, n_fields),
              "clustered": clean_share_clustered(b, n_fields, quality),
              "worst_scans": 1 - min(1, (1 - b) * quality["poor"]["error_multiplier"])} for b in bars]

    t = fields.merge(by_field[["field", "accuracy"]], on="field")
    t["cost_if_wrong_usd"] = cost_if_wrong(t, settings)
    t["break_even"] = break_even_accuracy(t.cost_if_wrong_usd, review, person)
    t["suggested_bar"] = [lowest_safe_bar(x, bars) for x in t.break_even]
    poor = by_scan[by_scan.scan_quality == "poor"].set_index("field").accuracy
    t["accuracy_on_poor_scans"] = t.field.map(poor)

    proof = [{"bar": b, "checks_if_perfect": checks_if_no_errors(b, conf),
              "true_accuracy": round(b + (1 - b) / 2, 4),
              "checks_if_half_the_errors": checks_needed(b + (1 - b) / 2, b, conf)} for b in bars]
    rng = np.random.default_rng(settings["seed"] + 1)
    policies = compare_policies(t.cost_if_wrong_usd, bars, review, person, settings["policy_test"], rng)
    by_staff = []
    for rate in (0.0, 0.01, 0.02, 0.03, 0.05):
        p = compare_policies(t.cost_if_wrong_usd, bars, review, rate, settings["policy_test"],
                             np.random.default_rng(settings["seed"] + 2))
        best = min(p[1:-1], key=lambda x: x["cost_per_referral"])
        by_staff.append({"person_error_rate": rate, "best_single_bar": best["policy"][:3],
                         "best_cost": best["cost_per_referral"], "check_everything_cost": p[0]["cost_per_referral"]})
    ceilings = [{"bar": b, "highest_cost_usd": highest_cost_for_bar(b, review, person)} for b in bars]
    mon = [monitor(settings["monitoring"], k, rng) for k in settings["monitoring"]["checks_per_day"]]

    return {"settings": settings, "review_cost_per_field": review, "n_fields": n_fields,
            "whole_referral": part1, "simulated_clean_by_scan": whole.to_dict("records"),
            "simulated_clean_overall": float((whole.fully_correct * whole.referrals).sum() / whole.referrals.sum()),
            "fields": t.astype(object).where(t.notna(), None).to_dict("records"),
            "bar_cost_ceilings": ceilings, "policies": policies, "best_bar_by_staff_error": by_staff, "proof": proof, "monitoring": mon}


if __name__ == "__main__":
    settings, fields = load()
    result = run(settings, fields, pd.read_csv(ROOT / "data/referrals.csv"),
                 pd.read_csv(ROOT / "data/field_readings.csv", dtype=str, keep_default_na=False).astype({"referral_id": int}))
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/results.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "settings"}, indent=1))

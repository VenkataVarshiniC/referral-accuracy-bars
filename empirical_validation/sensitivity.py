"""Checks on the registered hypothesis tests, written AFTER the results were known. Nothing here was preregistered.

It changes no prediction, score, policy or registered result. The registered tests stay in evaluate.py and
policies.py, and their results in summary.json and policy_summary.json.

1. H2 again, with a referral's three scans kept together.
2. Simulations of how often each test calls a difference significant at 5% when there is none. A sound test does
   so about 5% of the time.
3. How much of the H1 and H4 differences comes from each layout.
"""
import json
import sys

import numpy as np

from evaluate import CONDITIONS, CONFIG, FIELDS, HERE
from policies import all_policies, holm, load, picked_on_development, prices, referral_costs

SEED = CONFIG["seeds"]["statistics"]
SETS, SHUFFLES, RESAMPLES = 2000, 500, 2000  # simulated datasets, and shuffles or resamples inside each


# ---------- H2 ----------
def spread(mistakes, scans=3):
    """H2's registered statistic, the variance of the field error rates. mistakes is ... x referral x field, 0 to scans."""
    return (mistakes.mean(-2) / scans).var(-1)


def shuffle_fields_by_referral(right, seed=SEED, times=CONFIG["resamples"]):
    """(statistic, p-value). One shuffle of the field labels per referral, applied to all of its scans.

    right is referral x condition x field. evaluate.shuffle_fields shuffles every scan separately instead.
    """
    mistakes = (~right).sum(1)
    rng = np.random.default_rng(seed)
    real = spread(mistakes, right.shape[1])
    hits = sum(spread(rng.permuted(mistakes, axis=1), right.shape[1]) >= real - 1e-12 for _ in range(times))
    return float(real), (hits + 1) / (times + 1)


def shuffle_by_group(right, group, rng):
    """Data with no true field difference: one shuffle of the field labels for each group of referrals."""
    out = np.empty_like(right)
    for g in np.unique(group):
        out[group == g] = right[group == g][..., rng.permutation(right.shape[-1])]
    return out


def h2_false_alarms(right, group, by_referral, seed=SEED, sets=SETS, shuffles=SHUFFLES):
    """Share of no-difference datasets that the test calls significant at 5%."""
    rng, alarms = np.random.default_rng(seed), 0
    for _ in range(sets):
        wrong = (~shuffle_by_group(right, group, rng)).astype(np.int8)
        units = wrong.sum(1, dtype=np.int8) if by_referral else wrong.reshape(-1, wrong.shape[-1])
        scans = right.shape[1] if by_referral else 1
        many = rng.permuted(np.broadcast_to(units, (shuffles, *units.shape)), axis=2)
        hits = (spread(many, scans) >= spread(units, scans) - 1e-12).sum()
        alarms += (hits + 1) / (shuffles + 1) < 0.05
    return alarms / sets


# ---------- Bootstrap p-values ----------
def p_values(m):
    """evaluate.p_from_draws for many datasets at once. m is resample x dataset."""
    n = len(m)
    return np.minimum(1, 2 * np.minimum((m <= 0).mean(0) + 1 / n, (m >= 0).mean(0) + 1 / n))


def weights(n, rng, times=RESAMPLES):
    """How often each referral appears in each resample: resample x referral, summing to 1."""
    return rng.multinomial(n, np.full(n, 1 / n), times) / n


def mean_false_alarms(d, layout, by_layout, seed=SEED, sets=SETS):
    """H1 and H4: the true mean difference is set to zero, then new sets of referrals are drawn.

    by_layout draws whole layouts, four familiar and four new, so referrals keep sharing them.
    """
    rng, n = np.random.default_rng(seed), len(d)
    d = d - d.mean()
    if by_layout:
        members = {l: np.flatnonzero(layout == l) for l in np.unique(layout)}
        groups = [[l for l in members if (l in CONFIG["split"]["development"]) == seen] for seen in (True, False)]
        idx = np.stack([np.concatenate([members[l] for g in groups for l in rng.choice(g, len(g))]) for _ in range(sets)])
    else:
        idx = rng.integers(0, n, (sets, n))
    return float((p_values(weights(n, rng) @ d[idx].T) < 0.05).mean())


def h3_without_clustering(right, seed=SEED, sets=SETS):
    """H3: each field's results are shuffled across referrals, so fields really are unrelated within a scan condition.

    Returns the share of such datasets called significant, the share called significant for clustering rather than
    its opposite, and the largest gap that arose by chance.
    """
    rng, n = np.random.default_rng(seed), len(right)
    w, alarms, clustered, largest = weights(n, rng), 0, 0, 0.0
    for _ in range(sets):
        p, gaps = [], []
        for c in ("moderate", "poor"):
            x = rng.permuted(right[:, CONDITIONS.index(c)], axis=0)
            p.append(p_values((w @ x.all(1) - (w @ x).prod(1))[:, None])[0])
            gaps.append(x.all(1).mean() - x.mean(0).prod())
        alarm = min(1, 2 * min(p)) < 0.05
        alarms += alarm
        clustered += alarm and gaps[int(np.argmin(p))] > 0
        largest = max(largest, *gaps)
    return {"false_alarm_rate": alarms / sets, "false_alarm_rate_for_clustering": clustered / sets, "largest_gap": float(largest)}


def run(engine):
    dev, test = load("development", engine), load("held_out", engine)
    right = test["right"].astype(bool)
    t = test["scores"].drop_duplicates("referral").sort_values("referral")
    layout, referral = t.layout.to_numpy(), np.arange(len(t))
    tests = json.loads((HERE / f"results/held_out/{engine}/policy_summary.json").read_text())["hypotheses"]

    statistic, p = shuffle_fields_by_referral(right)
    wrong = (~right).sum(1)
    fields = test["scores"].drop_duplicates(["referral", "field"]).groupby("field").new_wording.sum()

    c, staff, _ = prices()
    auto, _ = all_policies((dev["right"], dev["confidence"]), (test["right"], test["confidence"]), c, staff)
    cost = lambda name: referral_costs(auto[name], test["right"], c, staff)
    differences = {"H1": right[:, 0].mean(1) - right[:, 2].mean(1),
                   "H4": cost(picked_on_development(dev["right"], c, staff)) - cost("Quality-aware")}
    out = {
        "note": "Post hoc. Not preregistered.",
        "h2": {
            "registered": {"statistic": tests["H2"]["estimate"], "p": tests["H2"]["p"], "adjusted_p": tests["H2"]["adjusted_p"]},
            "scans_kept_together": {
                "statistic": statistic, "p": p,
                "adjusted_p_if_it_replaced_the_registered_test": holm({k: p if k == "H2" else v["p"] for k, v in tests.items()})["H2"]},
            "field_readings_wrong_on": {f"{k} of 3 scans": int((wrong == k).sum()) for k in range(4)},
            "mistakes_and_unfamiliar_labels_by_field": {
                f: {"mistakes": int(wrong[:, i].sum()), "referrals_with_unfamiliar_label": int(fields[f])} for i, f in enumerate(FIELDS)},
            "false_alarm_rate_at_5_percent": {
                "registered test, no field difference": h2_false_alarms(right, referral, False),
                "scans kept together, no field difference": h2_false_alarms(right, referral, True),
                "scans kept together, no field difference, layouts have their own hard fields": h2_false_alarms(right, layout, True)}},
        "bootstrap_false_alarm_rate_at_5_percent": {
            "H1, referrals independent": mean_false_alarms(differences["H1"], layout, False),
            "H1, referrals share layouts": mean_false_alarms(differences["H1"], layout, True),
            "H4, referrals independent": mean_false_alarms(differences["H4"], layout, False),
            "H4, referrals share layouts": mean_false_alarms(differences["H4"], layout, True)},
        "h3_when_fields_are_unrelated": {"observed_gap": tests["H3"]["estimate"], **h3_without_clustering(right)},
        "difference_by_layout": {k: {l: float(d[layout == l].mean()) for l in np.unique(layout)} for k, d in differences.items()},
        "share_of_h4_total_from_each_layout": {l: float(differences["H4"][layout == l].sum() / differences["H4"].sum())
                                               for l in np.unique(layout)}}
    (HERE / f"results/held_out/{engine}/sensitivity.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    for e in sys.argv[1:] or ["tesseract", "rapidocr"]:
        print(e, json.dumps(run(e), indent=1))

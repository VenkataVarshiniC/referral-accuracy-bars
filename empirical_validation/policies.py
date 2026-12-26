"""What would each automation policy cost if the extractor made the mistakes we observed?

Prices and formulas come from Version 2 (economics.py), which is imported and not changed.
Fields are chosen with development data and costed with held-out data.
The results are conditional simulations, not observed savings.
"""
import json
import sys

import numpy as np
import pandas as pd

from evaluate import CONDITIONS, CONFIG, FIELDS, HERE, boot, cube, draws, main_tests, p_from_draws, score

sys.path.insert(0, str(HERE.parent))
from economics import (MANUAL, Economy, EvenSpread, cheapest_bar, field_costs, load_config, load_preset,  # noqa: E402
                       policy_cost)

BARS = CONFIG["bars"]
MIX = np.array([CONFIG["scan_mix"][c] for c in CONDITIONS])
V2_BARS = [CONFIG["version_2_separate_bars"].get(f, CONFIG["version_2_separate_bars"]["default"]) for f in FIELDS]


def prices(preset="baseline"):
    """(cost of one mistake per field, cost of a staff check per field, economy)."""
    econ = Economy()
    c = field_costs(load_preset(preset), econ, load_config()).set_index("field").total[FIELDS].to_numpy()
    return c, econ.review + econ.person_error * c, econ


class Measured:
    """Observed rates in the form economics.policy_cost expects: qualify on one set, count mistakes on another."""

    def __init__(self, development_accuracy, held_out_mistakes):
        self.accuracy, self.mistakes = development_accuracy, held_out_mistakes

    def parts(self, i, bar):
        ok = bar is not MANUAL and self.accuracy[i] >= bar - 1e-12
        return (1.0, float(self.mistakes[i])) if ok else (0.0, 0.0)


def field_accuracy(right, mix=MIX):
    """Accuracy per field, weighted to the scan mix. right is referral x condition x field."""
    return np.einsum("q,rqf->f", mix, right) / len(right) / mix.sum()


# ---------- Choosing with development data ----------
def fixed_choices(right, c, staff, mix=MIX):
    """{policy: which fields are automated}. The same fields on every document."""
    acc = field_accuracy(right, mix)
    out = {"Check everything": np.zeros(len(c), bool)}
    out.update({f"One {b:.0%} bar": acc >= b - 1e-12 for b in BARS})
    out["Version 2 separate bars"] = acc >= np.array(V2_BARS) - 1e-12
    out["One bar, chosen fields"] = (acc >= BARS[0] - 1e-12) & ((1 - acc) * c < staff)
    return out


def quality_choice(right, confidence, c, staff, mix=MIX):
    """(confidence cut-off, automated fields) with the lowest development cost."""
    best = None
    for cut in [0.0, *sorted(set(confidence.ravel()))]:
        weight = mix[None, :] * (confidence >= cut)
        total = weight.sum()
        if total == 0:
            continue
        acc = np.einsum("rq,rqf->f", weight, right) / total
        fields = (acc >= BARS[0] - 1e-12) & ((1 - acc) * c < staff)
        auto = (confidence >= cut)[:, :, None] & fields
        cost = referral_costs(auto, right, c, staff, mix).mean()
        if best is None or cost < best[0] - 1e-12:
            best = (cost, float(cut), fields)
    return best[1], best[2]


def known_quality_choice(right, c, staff):
    """Fields chosen separately for each true scan condition: condition x field."""
    acc = right.mean(0)
    return (acc >= BARS[0] - 1e-12) & ((1 - acc) * c < staff)


# ---------- Costing with held-out data ----------
def referral_costs(auto, right, c, staff, mix=MIX, blank=None):
    """Modeled cost of each referral. auto and right are referral x condition x field.

    If blank is given, an automated blank is sent to staff instead of counting as right or wrong.
    """
    machine = (1 - right) * c
    if blank is not None:
        machine = np.where(blank, staff, machine)
    return np.einsum("q,rqf->r", mix, np.where(auto, machine, staff))


def all_policies(dev, test, c, staff, mix=MIX):
    """{policy: held-out automation array}. dev and test are (right, document confidence)."""
    shape = test[0].shape
    out = {k: np.broadcast_to(v, shape) for k, v in fixed_choices(dev[0], c, staff, mix).items()}
    cut, fields = quality_choice(*dev, c, staff, mix)
    out["Quality-aware"] = (test[1] >= cut)[:, :, None] & fields
    out["Known scan quality"] = np.broadcast_to(known_quality_choice(dev[0], c, staff)[None], shape)
    return out, {"cut_off": cut, "fields": [f for f, a in zip(FIELDS, fields) if a]}


def picked_on_development(right, c, staff, mix=MIX):
    """Name of the cheapest policy on development data that ignores scan quality."""
    options = fixed_choices(right, c, staff, mix)
    cost = {k: referral_costs(np.broadcast_to(v, right.shape), right, c, staff, mix).mean() for k, v in options.items()}
    return min(cost, key=lambda k: round(cost[k], 10))


def table(auto, right, c, staff, idx, mix=MIX, blank=None):
    rows = []
    for name, a in auto.items():
        cost, low, high, _ = boot(referral_costs(a, right, c, staff, mix, blank), idx)
        share = np.einsum("q,rqf->", mix, a) / len(a) / a.shape[2]
        wrong = a & ~right.astype(bool)
        rows.append({"policy": name, "cost_per_referral": cost, "low": low, "high": high, "fields_automated": share,
                     "staff_checks_per_referral": a.shape[2] * (1 - share),
                     "machine_mistakes_per_referral": np.einsum("q,rqf->", mix, wrong) / len(a),
                     "automated_readings": int(a.sum()), "mistakes_in_automated_readings": int(wrong.sum())})
    return pd.DataFrame(rows)


def load(split, engine):
    t = score(split, engine)
    right, refs = cube(t)
    conf = t.drop_duplicates("image").pivot(index="referral", columns="condition", values="mean_confidence")
    blank, _ = cube(t.assign(blank=t.predicted == ""), "blank")
    return {"right": right.astype(float), "confidence": conf.loc[refs, CONDITIONS].to_numpy(), "blank": blank.astype(bool),
            "seen": t.drop_duplicates("referral").set_index("referral").seen_layout.loc[refs].to_numpy(), "scores": t}


def holm(p):
    """Holm's adjustment. {name: p} in, {name: adjusted p} out."""
    out, worst = {}, 0.0
    for i, k in enumerate(sorted(p, key=p.get)):
        worst = max(worst, min(1.0, (len(p) - i) * p[k]))
        out[k] = worst
    return out


def difference(auto, first, second, right, c, staff, idx, mix=MIX):
    """Cost of `first` minus cost of `second`, paired by referral."""
    d = referral_costs(auto[first], right, c, staff, mix) - referral_costs(auto[second], right, c, staff, mix)
    mean, low, high, m = boot(d, idx)
    return {"compared": f"{first} minus {second}", "estimate": mean, "low": low, "high": high, "p": p_from_draws(m)}


def stability(right, c, staff, times=2000):
    """How often does each field qualify when the development referrals are resampled?"""
    idx = draws(len(right), CONFIG["seeds"]["statistics"] + 1, times)
    acc = np.stack([field_accuracy(right[i]) for i in idx])
    return pd.DataFrame([{"field": f, "development_accuracy": a, **{f"qualifies_at_{b:.0%}": (acc[:, i] >= b - 1e-12).mean() for b in BARS}}
                         for i, (f, a) in enumerate(zip(FIELDS, field_accuracy(right)))])


def version_2_nine_fields(c, econ):
    """Version 2's own result, restricted to the nine fields tested here."""
    spread = EvenSpread(*load_config()["accuracy_range"])
    cost = lambda bars: policy_cost(c, bars, econ, spread)["total"]
    return {"Check everything": cost([MANUAL] * 9), **{f"One {b:.0%} bar": cost([b] * 9) for b in BARS},
            "Separate bars": cost([cheapest_bar(x, i, econ, spread) for i, x in enumerate(c)])}


def run(engine):
    dev, test = load("development", engine), load("held_out", engine)
    d, h = (dev["right"], dev["confidence"]), (test["right"], test["confidence"])
    c, staff, econ = prices()
    idx = draws(len(h[0]), CONFIG["seeds"]["statistics"])
    auto, rule = all_policies(d, h, c, staff)
    main = table(auto, h[0], c, staff, idx)
    pick = picked_on_development(d[0], c, staff)
    tests, _ = main_tests(test["scores"])
    tests["H4"] = difference(auto, pick, "Quality-aware", h[0], c, staff, idx)
    tests["H5"] = difference(auto, "One 97% bar", pick, h[0], c, staff, idx)
    for k, p in holm({k: v["p"] for k, v in tests.items()}).items():
        tests[k]["adjusted_p"] = p
        tests[k]["supported"] = bool(p < 0.05 and (k == "H2" or tests[k]["low"] > 0))
    if tests["H3"]["high"] < 0 and tests["H3"]["adjusted_p"] < 0.05:
        tests["H3"]["supported"] = True  # the frozen rule is two-sided for clustering

    side = []

    def add(case, right_test, conf_test, mix=MIX, cc=c, ss=staff, blank=None):
        a, _ = all_policies(d, (right_test, conf_test), cc, ss, mix)
        i = draws(len(right_test), CONFIG["seeds"]["statistics"])
        side.append(table(a, right_test, cc, ss, i, mix, blank).assign(case=case))
    for name, m in {"Equal mix of scans": (1 / 3, 1 / 3, 1 / 3), "Half clean, 30% moderate, 20% poor": (0.5, 0.3, 0.2),
                    "Only clean scans": (1, 0, 0), "Only moderate scans": (0, 1, 0), "Only poor scans": (0, 0, 1)}.items():
        add(name, *h, mix=np.array(m, float))
    add("Blanks go to staff", *h, blank=test["blank"])
    for preset in ("optimistic", "pessimistic"):
        cc, ss, _ = prices(preset)
        add(f"{preset.capitalize()} prices", *h, cc=cc, ss=ss)
    for name, mask in (("Seen layouts only", test["seen"]), ("Unseen layouts only", ~test["seen"])):
        add(name, h[0][mask], h[1][mask])

    out = HERE / "results/held_out" / engine
    save = lambda t, name: t.to_csv(out / name, index=False, float_format="%.6g", lineterminator="\n")
    save(main, "policies.csv")
    save(pd.concat(side)[["case", *main.columns]], "policies_side_checks.csv")
    save(stability(d[0], c, staff), "development_qualification.csv")
    (out / "policy_summary.json").write_text(json.dumps(
        {"hypotheses": tests, "picked_on_development": pick, "quality_rule": rule,
         "fields_automated": {k: [f for f, a in zip(FIELDS, v) if a] for k, v in fixed_choices(d[0], c, staff).items()},
         "held_out_accuracy_weighted": dict(zip(FIELDS, field_accuracy(h[0]).round(6))),
         "break_even_accuracy": dict(zip(FIELDS, (1 - staff / c).round(6))),
         "version_2_same_nine_fields": version_2_nine_fields(c, econ)}, indent=1))
    return main, tests


if __name__ == "__main__":
    for engine in sys.argv[1:] or ["tesseract", "rapidocr"]:
        main, tests = run(engine)
        print(f"\n{engine}\n{main.round(3).to_string(index=False)}")
        print(json.dumps(tests, indent=1))

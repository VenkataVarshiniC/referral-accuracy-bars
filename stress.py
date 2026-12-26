"""Fixed stress tests. Every case is a chosen "what if", so a count such as
"16 of 40" describes these cases only. It is not a real-world probability.
"""
import json

import numpy as np
import pandas as pd

from economics import (MANUAL, PRESETS, SIGNATURE, Economy, EvenSpread, Listed, caught_share, econ_with, field_costs,
                       load_config, load_preset, policies, policy_cost, rank, top_three, verdict, with_value)
from generate import ROOT

INPUTS = ("minutes_to_fix", "chance_of_denial")


def one_at_a_time(econ, cfg, share=None, formula="revised"):
    """Move one input of one field to its optimistic or pessimistic value: 10 fields x 2 inputs x 2 values."""
    base = load_preset("baseline")
    start = top_three(field_costs(base, econ, cfg, share, formula))
    ends = {n: load_preset(n).set_index("field") for n in ("optimistic", "pessimistic")}
    rows = []
    for field in base.field:
        for col in INPUTS:
            for end, table in ends.items():
                value = float(table.loc[field, col])
                now = top_three(field_costs(with_value(base, field, **{col: value}), econ, cfg, share, formula))
                rows.append({"field": field, "input": col, "value": value, "top_three": now, "changed": now != start})
    return {"start": start, "changed": sum(r["changed"] for r in rows), "tests": len(rows), "cases": rows}


def tipping_points(econ, cfg, share=None):
    """Value of each input at which a field enters or leaves the top three, everything else fixed."""
    base = load_preset("baseline")
    start = top_three(field_costs(base, econ, cfg, share))
    limits = {"minutes_to_fix": 120.0, "chance_of_denial": cfg["denial_chance_once_escaped_cap"]}
    out = []
    for f in base.itertuples():
        inside = f.field in start
        row = {"field": f.field, "in_top_three": inside}
        for col in INPUTS:
            now = float(getattr(f, col))
            is_in = lambda v: f.field in top_three(field_costs(with_value(base, f.field, **{col: v}), econ, cfg, share))
            lo, hi = (0.0, now) if inside else (now, limits[col])
            if is_in(lo) == is_in(hi):
                row[col] = None  # no value in range changes its place
            else:
                for _ in range(45):
                    mid = (lo + hi) / 2
                    lo, hi = (lo, mid) if is_in(mid) else (mid, hi)
                row[col] = round(hi, 6)
            row[col + "_now"] = now
        out.append(row)
    return out


def signature_share_to_enter(econ, cfg):
    """Share of signature mistakes that must be the costly kind for Signature to reach the top three."""
    base = load_preset("baseline")
    costly = field_costs(base, econ, cfg, 1.0).set_index("field").total
    cheap = field_costs(base, econ, cfg, 0.0).set_index("field").total[SIGNATURE]
    third = sorted(costly.drop(SIGNATURE), reverse=True)[2]
    return float((third - cheap) / (costly[SIGNATURE] - cheap))


def summary(preset, econ, cfg, spread, share=None, formula="revised"):
    costs = field_costs(preset, econ, cfg, share, formula)
    return {"top_three": top_three(costs), **verdict(policies(costs.total.tolist(), econ, spread))}


def arrangements(econ, cfg):
    """Does the advice survive other accuracy patterns? Advice is set under the even spread, then scored here."""
    low, high = cfg["accuracy_range"]
    costs = field_costs(load_preset("baseline"), econ, cfg).total.tolist()
    advice = verdict(policies(costs, econ, EvenSpread(low, high)))
    even = low + (np.arange(10) + 0.5) * (high - low) / 10
    order = np.argsort(np.argsort(costs, kind="stable"), kind="stable")  # 0 = cheapest field
    spreads = {"Even spread": EvenSpread(low, high)}
    spreads.update({k: Listed(v) for k, v in cfg["accuracy_arrangements"].items()})
    spreads["Costly fields less accurate"] = Listed(even[::-1][order], per_field=True)
    spreads["Costly fields more accurate"] = Listed(even[order], per_field=True)
    out = []
    for name, s in spreads.items():
        v = verdict(policies(costs, econ, s))
        kept_one = policy_cost(costs, [advice["best_single_bar"]] * 10, econ, s)["total"]
        kept_sep = policy_cost(costs, advice["separate_bars"], econ, s)["total"]
        out.append({"arrangement": name, **v, "kept_single_cost": kept_one, "kept_separate_cost": kept_sep,
                    "kept_saving": kept_one - kept_sep})
    return out


def costly_share_in_data(readings):
    """What the generator actually produced: signature mistakes on unsigned orders / all signature mistakes."""
    s = readings[readings.field == SIGNATURE]
    wrong = s[s.actual_value != s.ai_value]
    return {"orders": len(s), "unsigned_orders": int((s.actual_value == "no").sum()),
            "mistakes": len(wrong), "costly_mistakes": int((wrong.actual_value == "no").sum()),
            "error_rate_signed": float((s.ai_value != s.actual_value)[s.actual_value == "yes"].mean()),
            "error_rate_unsigned": float((s.ai_value != s.actual_value)[s.actual_value == "no"].mean()),
            "costly_share": float((wrong.actual_value == "no").mean())}


def run(readings):
    cfg, econ = load_config(), Economy()
    spread = EvenSpread(*cfg["accuracy_range"])
    base = load_preset("baseline")
    shares = cfg["signature"]["costly_share_tests"]
    S = lambda p, e=econ, **k: summary(p, e, cfg, spread, **k)

    presets = {}
    for n in PRESETS:
        p = load_preset(n)
        presets[n] = {"legacy": S(p, formula="legacy"), "revised": S(p),
                      "legacy_costs": field_costs(p, econ, cfg, formula="legacy").to_dict("records"),
                      "revised_costs": field_costs(p, econ, cfg).to_dict("records"),
                      "ranking": rank(field_costs(p, econ, cfg), cfg["near_tie_usd"]),
                      "policies": policies(field_costs(p, econ, cfg).total.tolist(), econ, spread)}

    mixture = []
    for x in shares:
        c = field_costs(base, econ, cfg, x)
        r = next(q for q in rank(c, cfg["near_tie_usd"]) if q["field"] == SIGNATURE)
        v = S(base, share=x)
        mixture.append({"costly_share": x, "signature_cost": r["total"], "signature_rank": r["rank"],
                        "signature_bar": v["separate_bars"][list(base.field).index(SIGNATURE)], **v})

    adverse = [{"name": "My baseline", **S(base)}]
    adverse += [{"name": a["name"], "caught_share": caught_share(a["chance_of_denial"], cfg),
                 **S(with_value(base, a["field"], chance_of_denial=a["chance_of_denial"]))} for a in cfg["adverse_cases"]]

    names = {"denial_rework_cost_usd": "denial_cost", "staff_cost_per_hour_usd": "wage",
             "review_seconds_per_field": "review_seconds", "person_error_rate": "person_error"}
    globals_ = {k: [{"value": v, **S(base, econ_with(econ, **{names[k]: v}))} for v in vals]
                for k, vals in cfg["global_tests"].items()}

    grid = []
    for n in PRESETS:
        for x in shares:
            for h in cfg["global_tests"]["person_error_rate"]:
                for r in cfg["global_tests"]["review_seconds_per_field"]:
                    v = S(load_preset(n), econ_with(econ, person_error=h, review_seconds=r), share=x)
                    grid.append({"preset": n, "costly_share": x, "person_error": h, "review_seconds": r,
                                 **{k: v[k] for k in ("best_single_bar", "single_cost", "saving", "saving_share", "saving_over_chosen_fields")}})
    return {"presets": presets, "signature_in_data": costly_share_in_data(readings),
            "signature_share_to_enter": signature_share_to_enter(econ, cfg), "signature_mixture": mixture,
            "one_at_a_time": {"legacy": one_at_a_time(econ, cfg, formula="legacy"),
                              **{f"revised_{x:.0%}": one_at_a_time(econ, cfg, x) for x in shares}},
            "tipping_points": tipping_points(econ, cfg), "adverse": adverse, "global_tests": globals_,
            "arrangements": arrangements(econ, cfg), "grid": grid}


if __name__ == "__main__":
    data = pd.read_csv(ROOT / "data/field_readings.csv", dtype=str, keep_default_na=False)
    out = run(data)
    (ROOT / "results/scenarios.json").write_text(json.dumps(out, indent=1))
    print("Wrote results/scenarios.json")

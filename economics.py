"""Costs, rankings and automation policies for the revised model.

Words used here:
  mistake   a field value that is wrong after the first decision (AI or person)
  caught    a later step finds the mistake before the claim is sent
  escaped   nobody finds it before the claim is sent
  bar       the accuracy a field must reach before AI fills it without a person
  coverage  the share of FIELDS that qualify for automation, not the share of documents

A higher bar never makes the AI more accurate. It only changes which fields qualify.
"""
import json
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from analyze import break_even_accuracy, lowest_safe_bar
from generate import ROOT

SIGNATURE = "signature_present"
PRESETS = ("original", "baseline", "optimistic", "pessimistic")
MANUAL = None  # "bar" that keeps a person on the field


@dataclass(frozen=True)
class Economy:
    wage: float = 30.0            # $ per hour
    denial_cost: float = 118.0    # $ per denied claim
    review_seconds: float = 20.0
    person_error: float = 0.01
    bars: tuple = (0.90, 0.95, 0.97, 0.99)

    @property
    def review(self):
        return self.review_seconds / 3600 * self.wage


def load_config():
    return json.loads((ROOT / "scenarios/settings.json").read_text())


def load_preset(name):
    path = ROOT / ("assumptions.csv" if name == "original" else f"scenarios/{name}.csv")
    return pd.read_csv(path)[["field", "minutes_to_fix", "chance_of_denial"]]


# ---------- Cost of one mistake ----------
def caught_share(denial, cfg):
    """90% of mistakes are caught, unless that would need more than half of escaped ones to be denied.

    overall denial chance = escaped share x denial chance once escaped
    """
    return min(cfg["highest_caught_share"], 1 - denial / cfg["denial_chance_once_escaped_cap"])


def check_consistent(denial, caught):
    if not 0 <= caught <= 1 or denial < 0 or denial > 1 - caught + 1e-12:
        raise ValueError(f"A {denial:.0%} denial chance is impossible when {caught:.0%} of mistakes are caught")


def legacy_cost(minutes, denial, econ):
    """First version: labor on every mistake, including the ones that escaped."""
    return minutes * econ.wage / 60, denial * econ.denial_cost


def revised_cost(minutes, denial, caught, econ):
    """Labor only on caught mistakes. Returns (correction, denial) so the parts stay separate."""
    check_consistent(denial, caught)
    return caught * minutes * econ.wage / 60, denial * econ.denial_cost


def field_costs(preset, econ, cfg, costly_share=None, formula="revised"):
    """One row per field with correction, denial and total cost per mistake."""
    share = cfg["signature"]["costly_share_default"] if costly_share is None else costly_share
    rows = []
    for f in preset.itertuples():
        caught = caught_share(f.chance_of_denial, cfg)
        if formula == "legacy":
            fix, deny = legacy_cost(f.minutes_to_fix, f.chance_of_denial, econ)
            caught = None
        else:
            fix, deny = revised_cost(f.minutes_to_fix, f.chance_of_denial, caught, econ)
            if f.field == SIGNATURE:  # the preset row describes the costly direction only
                s = cfg["signature"]["signed_read_as_unsigned"]
                fix2, deny2 = revised_cost(s["minutes_to_fix"], s["chance_of_denial"], s["caught_share"], econ)
                fix, deny = share * fix + (1 - share) * fix2, share * deny + (1 - share) * deny2
        rows.append({"field": f.field, "caught_share": caught, "correction": fix, "denial": deny, "total": fix + deny})
    return pd.DataFrame(rows)


# ---------- Ranking ----------
def rank(costs, near_tie=1.0, tol=1e-9):
    """Exact ranks (ties share a rank: 1, 2, 2, 4) plus the fields within `near_tie` dollars."""
    c = dict(zip(costs.field, costs.total))
    out = [{"field": f, "total": v, "rank": 1 + sum(o > v + tol for o in c.values()),
            "near_ties": [g for g, o in c.items() if g != f and abs(o - v) <= near_tie + tol]} for f, v in c.items()]
    return sorted(out, key=lambda r: r["rank"])


def top_three(costs):
    """Everything ranked 1 to 3. Can hold more than three fields when they tie for third."""
    return sorted(r["field"] for r in rank(costs) if r["rank"] <= 3)


# ---------- Automation policies ----------
class EvenSpread:
    """Field accuracy equally likely anywhere in a range. Solved exactly, with no random draws."""

    def __init__(self, low, high):
        self.low, self.high = low, high

    def parts(self, i, bar):
        """(share of the time field i qualifies, average AI mistake rate counted over all cases)"""
        if bar is MANUAL or bar >= self.high:
            return 0.0, 0.0
        b, width = max(bar, self.low), self.high - self.low
        return (self.high - b) / width, ((1 - b) ** 2 - (1 - self.high) ** 2) / 2 / width


class Listed:
    """A fixed list of accuracies. `per_field` gives field i only its own value.

    Otherwise every field is averaged over the whole list, which equals averaging
    over every way of handing the listed accuracies to the fields.
    """

    def __init__(self, values, per_field=False):
        self.values, self.per_field = np.asarray(values, float), per_field

    def parts(self, i, bar):
        v = self.values[[i]] if self.per_field else self.values
        ok = np.zeros(len(v), bool) if bar is MANUAL else v >= bar - 1e-12
        return float(ok.mean()), float(((1 - v) * ok).mean())


def field_policy_cost(cost, i, bar, econ, spread):
    auto, ai_mistakes = spread.parts(i, bar)
    review = (1 - auto) * econ.review
    person = (1 - auto) * econ.person_error * cost
    return {"review": review, "person_mistakes": person, "ai_mistakes": ai_mistakes * cost,
            "coverage": auto, "total": review + person + ai_mistakes * cost}


def policy_cost(costs, bars, econ, spread):
    """Cost per referral when field i uses bars[i]."""
    rows = [field_policy_cost(c, i, b, econ, spread) for i, (c, b) in enumerate(zip(costs, bars))]
    out = {k: float(sum(r[k] for r in rows)) for k in ("review", "person_mistakes", "ai_mistakes", "total")}
    out["coverage"] = sum(r["coverage"] for r in rows) / len(rows)
    out["checks_per_referral"] = len(rows) - sum(r["coverage"] for r in rows)
    return out


def cheapest_bar(cost, i, econ, spread, options=None):
    """Lowest expected cost. On an exact tie, keep the stricter choice."""
    options = [MANUAL, *sorted(econ.bars, reverse=True)] if options is None else options
    best = options[0]
    for b in options[1:]:
        if field_policy_cost(cost, i, b, econ, spread)["total"] < field_policy_cost(cost, i, best, econ, spread)["total"] - 1e-12:
            best = b
    return best


def rounded_up_bars(costs, econ):
    """The first version's rule, kept for comparison."""
    return [lowest_safe_bar(break_even_accuracy(c, econ.review, econ.person_error), econ.bars) for c in costs]


def policies(costs, econ, spread):
    n = len(costs)
    choices = {"Check every field": [MANUAL] * n}
    choices.update({f"One {b:.0%} bar": [b] * n for b in econ.bars})
    # One bar for all, but choose which fields may use it.
    picked = {b: [cheapest_bar(c, i, econ, spread, [MANUAL, b]) for i, c in enumerate(costs)] for b in econ.bars}
    best = min(econ.bars, key=lambda b: policy_cost(costs, picked[b], econ, spread)["total"])
    choices["One bar, chosen fields"] = picked[best]
    choices["Separate bars, old rounding rule"] = rounded_up_bars(costs, econ)
    choices["Separate bars, lowest cost"] = [cheapest_bar(c, i, econ, spread) for i, c in enumerate(costs)]
    return [{"policy": k, "bars": v, **policy_cost(costs, v, econ, spread)} for k, v in choices.items()]


def verdict(rows):
    """How much do separate bars add? The saving is also the most the extra work may cost."""
    by = {r["policy"]: r for r in rows}
    singles = [r for r in rows if r["policy"].startswith("One ") and r["policy"].endswith(" bar")]
    one, sep = min(singles, key=lambda r: r["total"]), by["Separate bars, lowest cost"]
    pick, old = by["One bar, chosen fields"], by["Separate bars, old rounding rule"]
    saving = one["total"] - sep["total"]
    return {"best_single_bar": one["bars"][0], "single_cost": one["total"], "separate_cost": sep["total"],
            "saving": saving, "saving_share": saving / one["total"],
            "saving_over_chosen_fields": pick["total"] - sep["total"],
            "old_rule_extra_cost": old["total"] - sep["total"],
            "manual_cost": by["Check every field"]["total"], "separate_bars": sep["bars"]}


def with_value(preset, field, **changes):
    out = preset.copy()
    for k, v in changes.items():
        out[k] = out[k].astype(float)
        out.loc[out.field == field, k] = float(v)
    return out


def econ_with(econ, **changes):
    return replace(econ, **changes)

"""Exploratory follow-up, written AFTER seeing the held-out results. Nothing here was preregistered.

It asks why mistakes happened. It changes no prediction, score or policy.
"""
import json
import re

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

from evaluate import CONDITIONS, CONFIG, FIELDS, HERE, clustering, cube, draws, normalise
from policies import all_policies, load, prices, referral_costs

squash = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def causes(t, engine):
    """One cause for each mistake."""
    pages = {}
    for line in open(HERE / f"outputs/held_out/{engine}/ocr_words.jsonl"):
        r = json.loads(line)
        pages[r["image"]] = squash("".join(w[0] for w in r["words"]))
    rows = []
    for r in t[~t.right].itertuples():
        close = r.predicted and r.printed and fuzz.ratio(squash(r.predicted), squash(r.printed)) >= 60
        if r.predicted == "":
            cause = "Label wording not known, left blank" if r.new_wording else "Label or value not found, left blank"
        elif close:
            same = squash(r.predicted) == squash(r.printed)
            cause = "Space lost between words" if same else "Characters misread or value cut short"
        else:
            cause = "Text taken from the wrong place"
        rows.append({"cause": cause, "condition": r.condition, "blank": r.predicted == "",
                     "value_was_read_by_ocr": bool(r.printed) and squash(r.printed) in pages[r.image]})
    return pd.DataFrame(rows)


def run(engine):
    dev, test = load("development", engine), load("held_out", engine)
    t, right = test["scores"], test["right"].astype(bool)
    d = causes(t, engine)
    out = {"mistakes": len(d), "blank": int(d.blank.sum()),
           "causes": d.groupby("cause").agg(mistakes=("cause", "size"), value_was_read=("value_was_read_by_ocr", "sum"))
           .sort_values("mistakes", ascending=False).reset_index().to_dict("records")}
    printed = t[(t.answer != "") & t.new_wording]
    out["new_wording_printed_values"] = {"right": int(printed.right.sum()), "readings": len(printed)}
    blanks = t[t.answer == ""]
    out["nothing_printed"] = {"correct_blank": int(blanks.right.sum()), "readings": len(blanks)}
    seed = CONFIG["seeds"]["statistics"]
    out["clustering_by_layout_group"] = {
        name: {c: clustering(right[mask][:, i], draws(int(mask.sum()), seed)) for i, c in enumerate(CONDITIONS)}
        for name, mask in (("seen layouts", test["seen"]), ("unseen layouts", ~test["seen"]))}

    c, staff, _ = prices()
    auto, rule = all_policies((dev["right"], dev["confidence"]), (test["right"], test["confidence"]), c, staff)
    docs = t.drop_duplicates("image").assign(to_staff=lambda x: x.mean_confidence < rule["cut_off"])
    out["quality_rule_sends_to_staff"] = {
        "by_condition": docs.groupby("condition").to_staff.agg(["sum", "size"]).loc[CONDITIONS].to_dict("index"),
        "by_layout": docs.groupby("layout").to_staff.agg(["sum", "size"]).to_dict("index")}
    idx = draws(len(right), seed)
    gap = lambda a, b: a - b
    cost = {k: referral_costs(v, test["right"], c, staff, blank=test["blank"]) for k, v in auto.items()}
    out["blanks_to_staff_differences"] = {}
    for a, b in (("Check everything", "One 97% bar"), ("One 97% bar", "Quality-aware"), ("One 97% bar", "Version 2 separate bars")):
        x = gap(cost[a], cost[b])
        m = x[idx].mean(1)
        out["blanks_to_staff_differences"][f"{a} minus {b}"] = {
            "estimate": float(x.mean()), "low": float(np.quantile(m, 0.025)), "high": float(np.quantile(m, 0.975))}
    # Undetected wrong values per referral once blanks go to staff.
    mix = np.array([CONFIG["scan_mix"][q] for q in CONDITIONS])
    silent = auto["One 97% bar"] & ~right & ~test["blank"]
    blank = auto["One 97% bar"] & test["blank"]
    out["one_97_bar_per_referral"] = {"wrong_values_nobody_sees": float(np.einsum("q,rqf->", mix, silent) / len(right)),
                                      "blanks_sent_to_staff": float(np.einsum("q,rqf->", mix, blank) / len(right))}
    (HERE / f"results/held_out/{engine}/exploratory.json").write_text(json.dumps(out, indent=1, default=int))
    return out


if __name__ == "__main__":
    for e in ("tesseract", "rapidocr"):
        print(e, json.dumps(run(e), default=int))

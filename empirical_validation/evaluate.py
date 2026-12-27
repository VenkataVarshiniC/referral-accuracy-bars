"""Score predictions against the answers, using the rules frozen in PREREGISTRATION.md."""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta

HERE = Path(__file__).parent
CONFIG = json.loads((HERE / "config.json").read_text())
FIELDS = CONFIG["fields"]
CONDITIONS = list(CONFIG["conditions"])
TITLES = {"dr", "md", "np", "do", "pa"}


# ---------- Matching ----------
def parse_date(text):
    t = re.sub(r"\s+", " ", re.sub(r"[/\-.,]", " ", re.sub(r"(?<=[A-Za-z])(?=\d)", " ", text))).strip()
    for fmt in ("%m %d %Y", "%b %d %Y", "%B %d %Y", "%Y %m %d"):
        try:
            return datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def normalise(field, text):
    """Comparable form of a value. '' means blank."""
    text = text.strip()
    if not text:
        return ""
    if field in ("date_of_birth", "order_date"):
        return parse_date(text) or "unreadable:" + text
    if field == "member_id":
        return re.sub(r"[\s\-]", "", text).upper()
    if field == "diagnosis_code":
        return re.sub(r"[\s.]", "", text).upper()
    if field == "quantity":
        return str(int(text)) if re.fullmatch(r"[0-9]+", text) else "unreadable:" + text
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    if field in ("patient_name", "practitioner"):
        words = sorted(w for w in words if w not in TITLES)
    return " ".join(words) or "unreadable:" + text


def outcome(field, answer, predicted):
    a, p = normalise(field, answer), normalise(field, predicted)
    if not a:
        return "false value" if p else "correct blank"
    if not p:
        return "missed value"
    return "correct value" if a == p else "wrong value"


RIGHT = ("correct value", "correct blank")


def score(split, engine):
    """One row per image and field, joined to the answers."""
    text = dict(dtype=str, keep_default_na=False)
    manifest = pd.read_csv(HERE / f"data/manifest_{split}.csv", **text)
    answers = pd.read_csv(HERE / f"data/answers_{split}.csv", **text)
    folder = HERE / "outputs" / split / engine
    preds = pd.read_csv(folder / "predictions.csv", **text)
    docs = pd.read_csv(folder / "documents.csv", **text)
    grid = manifest.merge(answers[answers.field.isin(FIELDS)], on="referral")
    t = grid.merge(preds, on=["image", "field"], how="left", validate="one_to_one")
    t["predicted"] = t.predicted.fillna("")  # an image with no output counts as nine blanks
    t = t.merge(docs, on="image", how="left")
    t["outcome"] = [outcome(f, a, p) for f, a, p in zip(t.field, t.answer, t.predicted)]
    t["right"] = t.outcome.isin(RIGHT)
    t["exact"] = t.predicted == t.printed
    loose = lambda f, s: normalise(f, s).replace(" ", "")
    t["right_ignoring_spaces"] = t.right.to_numpy(bool) | np.array(
        [bool(a) and loose(f, a) == loose(f, p) for f, a, p in zip(t.field, t.answer, t.predicted)])
    t["mean_confidence"] = pd.to_numeric(t.mean_confidence).fillna(0.0)
    t["confidence"] = pd.to_numeric(t.confidence, errors="coerce")
    t["new_wording"] = t.new_wording == "1"
    t["seen_layout"] = t.layout.isin(list(CONFIG["split"]["development"]))
    return t


# ---------- Tables ----------
def exact_interval(right, n, level=0.95):
    """Clopper-Pearson interval. Used only where each referral appears once."""
    tail = (1 - level) / 2
    low = 0.0 if right == 0 else float(beta.ppf(tail, right, n - right + 1))
    return low, 1.0 if right == n else float(beta.ppf(1 - tail, right + 1, n - right))


def cube(t, value="right"):
    """Array of referral x scan condition x field, plus the referral order."""
    wide = t.pivot(index="referral", columns=["condition", "field"], values=value)
    refs = list(wide.index)
    return np.stack([wide[c][FIELDS].to_numpy() for c in CONDITIONS], 1), refs


def draws(n, seed, times=CONFIG["resamples"]):
    return np.random.default_rng(seed).integers(0, n, (times, n))


def boot(per_referral, idx):
    """Mean and 95% interval from resampling whole referrals (all their scans and fields together)."""
    x = np.asarray(per_referral, float)
    m = x[idx].mean(1)
    return float(x.mean()), float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975)), m


def p_from_draws(m):
    """Two-sided bootstrap p-value for a difference of zero."""
    return float(min(1.0, 2 * min((m <= 0).mean() + 1 / len(m), (m >= 0).mean() + 1 / len(m))))


def accuracy_table(t):
    rows = []
    for (c, f), g in t.groupby(["condition", "field"]):
        n, k = len(g), int(g.right.sum())
        low, high = exact_interval(k, n)
        rows.append({"condition": c, "field": f, "right": k, "readings": n, "accuracy": k / n, "low": low, "high": high,
                     "exact_match": int(g.exact.sum()), "right_ignoring_spaces": int(g.right_ignoring_spaces.sum()),
                     **{o.replace(" ", "_"): int((g.outcome == o).sum()) for o in
                        ("correct value", "correct blank", "wrong value", "missed value", "false value")}})
    order = {(c, f): i for i, (c, f) in enumerate((c, f) for c in CONDITIONS for f in FIELDS)}
    return pd.DataFrame(sorted(rows, key=lambda r: order[r["condition"], r["field"]]))


def group_table(t, seed):
    """Accuracy by condition, layout group and label wording, with intervals that respect the pairing."""
    rows = []
    groups = {"all": t.index == t.index, "seen layouts": t.seen_layout, "unseen layouts": ~t.seen_layout,
              "unseen layouts, known wording": ~t.seen_layout & ~t.new_wording,
              "unseen layouts, new wording": ~t.seen_layout & t.new_wording}
    for name, mask in groups.items():
        for c in [*CONDITIONS, "all scans"]:
            g = t[mask & ((t.condition == c) | (c == "all scans"))]
            if g.empty:
                continue
            by = g.groupby("referral").right.agg(["sum", "count"]).to_numpy(float)
            idx = draws(len(by), seed)
            s = by[idx].sum(1)
            q = np.quantile(s[:, 0] / s[:, 1], [0.025, 0.975])
            rows.append({"group": name, "condition": c, "referrals": len(by), "right": int(by[:, 0].sum()),
                         "readings": int(by[:, 1].sum()), "accuracy": by[:, 0].sum() / by[:, 1].sum(),
                         "low": q[0], "high": q[1]})
    return pd.DataFrame(rows)


def clustering(x, idx):
    """Complete referrals against what independent field errors would give. x is referral x field."""
    observed, expected = x.all(1).mean(), x.mean(0).prod()
    gap = x[idx].all(2).mean(1) - x[idx].mean(1).prod(1)
    return {"complete": int(x.all(1).sum()), "referrals": len(x), "observed": float(observed),
            "expected_if_independent": float(expected), "gap": float(observed - expected),
            "low": float(np.quantile(gap, 0.025)), "high": float(np.quantile(gap, 0.975)), "p": p_from_draws(gap)}


def shuffle_fields(x, seed, times=CONFIG["resamples"]):
    """p-value for 'every field is equally hard', shuffling field labels within each image."""
    images = (~x.reshape(-1, x.shape[-1])).astype(np.int8)
    rng = np.random.default_rng(seed)
    real = images.mean(0).var()
    hits = sum(rng.permuted(images, axis=1).mean(0).var() >= real - 1e-15 for _ in range(times))
    return float(real), (hits + 1) / (times + 1)


def calibration(t):
    """Does OCR confidence match how often a filled-in value is right?"""
    g = t[t.confidence.notna()].copy()
    g["band"] = pd.cut(g.confidence, [0, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0], include_lowest=True).astype(str)
    out = g.groupby("band").agg(readings=("right", "size"), right=("right", "sum"), mean_confidence=("confidence", "mean"))
    out["accuracy"] = out.right / out.readings
    return out.reset_index()


def signature_table(t):
    """Both error directions, never mixed into the nine-field accuracy."""
    split = t.split.iloc[0]
    a = pd.read_csv(HERE / f"data/answers_{split}.csv", dtype=str, keep_default_na=False)
    truth = a[a.field == "signature"].set_index("referral").answer
    d = t.drop_duplicates("image")[["condition", "referral", "signature"]]
    d = d.assign(truth=d.referral.map(truth), signature=d.signature.fillna("not found"))
    return d.groupby(["condition", "truth", "signature"]).size().rename("images").reset_index()


def main_tests(t):
    """H1, H2 and H3 as frozen in PREREGISTRATION.md."""
    seed = CONFIG["seeds"]["statistics"]
    x, refs = cube(t)
    x = x.astype(bool)
    idx = draws(len(refs), seed)
    drop = x[:, 0].mean(1) - x[:, 2].mean(1)
    mean, low, high, m = boot(drop, idx)
    layout = t.drop_duplicates("referral").set_index("referral").layout.reindex(refs)
    by_layout = pd.Series(drop, refs).groupby(layout).mean().to_numpy()
    _, l_low, l_high, _ = boot(by_layout, draws(len(by_layout), seed))
    spread, p2 = shuffle_fields(x, seed)
    within = {c: clustering(x[:, i], idx) for i, c in enumerate(CONDITIONS)}
    pooled = clustering(x.reshape(-1, x.shape[-1]), np.stack([idx * 3 + k for k in range(3)], 2).reshape(len(idx), -1))
    best = min(("moderate", "poor"), key=lambda c: within[c]["p"])
    return {"H1": {"estimate": mean, "low": low, "high": high, "p": p_from_draws(m),
                   "low_by_layout": l_low, "high_by_layout": l_high},
            "H2": {"estimate": spread, "p": p2},
            "H3": {"condition": best, "estimate": within[best]["gap"], "low": within[best]["low"],
                   "high": within[best]["high"], "p": min(1.0, 2 * within[best]["p"])}}, {**within, "pooled": pooled}


def report(split, engine):
    t = score(split, engine)
    out = HERE / "results" / split / engine
    out.mkdir(parents=True, exist_ok=True)
    seed = CONFIG["seeds"]["statistics"]
    save = lambda d, name: d.to_csv(out / name, index=False, float_format="%.6g", lineterminator="\n")
    save(t[["referral", "layout", "condition", "image", "field", "label", "new_wording", "printed", "predicted",
            "outcome", "confidence"]], "readings.csv")
    save(accuracy_table(t), "accuracy_by_field.csv")
    save(group_table(t, seed), "accuracy_by_group.csv")
    save(calibration(t), "confidence.csv")
    save(signature_table(t), "signature.csv")
    wrong = t.assign(wrong=~t.right).groupby(["condition", "image"]).wrong.sum().reset_index()
    save(wrong.groupby(["condition", "wrong"]).size().rename("images").reset_index(), "mistakes_per_referral.csv")
    docs = t.drop_duplicates("image")
    tests, cluster = main_tests(t)
    timing = docs.assign(seconds=pd.to_numeric(docs.seconds)).groupby("condition").seconds.median()
    (out / "summary.json").write_text(json.dumps(
        {"images": len(docs), "failed_images": int((docs.failure.fillna("no output") != "").sum()),
         "median_seconds": timing.round(2).to_dict(), "tests": tests, "complete_referrals": cluster}, indent=1))
    return t


if __name__ == "__main__":
    split = sys.argv[1]
    for engine in sys.argv[2:] or ["tesseract", "rapidocr"]:
        t = report(split, engine)
        print(f"\n{engine}, {split}")
        print(t.pivot_table(index="field", columns="condition", values="right").reindex(FIELDS)[CONDITIONS].round(3))

"""Make fake referrals, then a fake AI reading of each one with known mistakes.

No real patient, clinic or insurer data is used. Scan quality drives errors:
a poor scan is more likely to be misread in every field at once.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
FIRST = "Ana Ben Cara Dev Elena Farid Grace Hugo Iris Jamal Kira Leo Maya Noor Omar Priya Quinn Rosa Sam Tess".split()
LAST = "Adams Brown Chen Diaz Evans Flores Gupta Hughes Ito Jones Khan Lopez Miller Nguyen Owens Patel Reed Silva Turner Young".split()
PAYERS = ["Payer A", "Payer B", "Payer C", "Payer D", "Payer E"]
ITEMS = ["Walker", "Wheelchair", "Hospital bed", "CPAP device", "Oxygen concentrator", "Nebulizer"]
DIAGNOSES = ["DX-101", "DX-117", "DX-204", "DX-240", "DX-318", "DX-381"]  # invented codes


def load():
    return (json.loads((ROOT / "settings.json").read_text()),
            pd.read_csv(ROOT / "assumptions.csv"))


def make_truth(n, rng):
    days = lambda start, span: (pd.Timestamp(start) + pd.to_timedelta(rng.integers(0, span, n), "D")).strftime("%Y-%m-%d")
    return pd.DataFrame({
        "patient_name": [f"{a} {b}" for a, b in zip(rng.choice(FIRST, n), rng.choice(LAST, n))],
        "date_of_birth": days("1935-01-01", 25000),
        "member_id": [f"M{x}" for x in rng.integers(10**8, 10**9, n)],
        "payer": rng.choice(PAYERS, n),
        "practitioner": [f"Dr. {b} {x}" for b, x in zip(rng.choice(LAST, n), rng.integers(1000, 10000, n))],
        "order_date": days("2026-09-01", 110),
        "item": rng.choice(ITEMS, n),
        "quantity": rng.integers(1, 13, n).astype(str),
        "diagnosis_code": rng.choice(DIAGNOSES, n),
        "signature_present": rng.choice(["yes", "no"], n, p=[0.92, 0.08]),
    })


def misread(field, value, rng):
    """Return a wrong value of the kind a poor scan could produce. Never equals `value`."""
    if field == "signature_present":
        return "no" if value == "yes" else "yes"
    if rng.random() < 0.3:
        return ""  # field missed completely
    pool = {"payer": PAYERS, "item": ITEMS, "diagnosis_code": DIAGNOSES}.get(field)
    if pool:
        return str(rng.choice([p for p in pool if p != value]))
    digits = [i for i, c in enumerate(value) if c.isdigit()]
    if digits:
        i = int(rng.choice(digits))
        return value[:i] + str((int(value[i]) + int(rng.integers(1, 10))) % 10) + value[i + 1:]
    return value[:-1]


def build(settings, fields):
    rng = np.random.default_rng(settings["seed"])
    n = settings["referrals"]
    quality = settings["scan_quality"]
    names = list(quality)
    scan = rng.choice(names, n, p=[quality[q]["share"] for q in names])
    multiplier = np.array([quality[q]["error_multiplier"] for q in scan])
    truth = make_truth(n, rng)
    rows = []
    for f in fields.itertuples():
        wrong = rng.random(n) < np.minimum(1, (1 - f.true_accuracy) * multiplier)
        actual = truth[f.field].to_numpy()
        read = [misread(f.field, v, rng) if w else v for v, w in zip(actual, wrong)]
        rows.append(pd.DataFrame({"referral_id": np.arange(1, n + 1), "field": f.field,
                                  "actual_value": actual, "ai_value": read}))
    referrals = pd.DataFrame({"referral_id": np.arange(1, n + 1), "scan_quality": scan})
    return referrals, pd.concat(rows, ignore_index=True)


if __name__ == "__main__":
    settings, fields = load()
    referrals, readings = build(settings, fields)
    (ROOT / "data").mkdir(exist_ok=True)
    referrals.to_csv(ROOT / "data/referrals.csv", index=False)
    readings.to_csv(ROOT / "data/field_readings.csv", index=False)
    print(f"{len(referrals):,} referrals, {len(readings):,} field readings")

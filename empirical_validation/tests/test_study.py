import ast
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

HERE = Path(__file__).parent.parent
sys.path.insert(0, str(HERE))
import evaluate as ev  # noqa: E402
import extract as ex  # noqa: E402
import make_dataset as md  # noqa: E402
import policies as po  # noqa: E402
import sensitivity as se  # noqa: E402

READY = [s for s in ("development", "held_out") if (HERE / f"data/manifest_{s}.csv").exists()]


def rows(name):
    with open(HERE / "data" / name) as f:
        return list(csv.DictReader(f))


# ---------- Dataset ----------
@pytest.mark.parametrize("split", READY)
def test_dataset_regenerates_identically(split, tmp_path):
    answers, manifest = md.build(split, tmp_path)
    assert [{k: str(v) for k, v in a.items()} for a in answers] == rows(f"answers_{split}.csv")
    assert manifest == rows(f"manifest_{split}.csv")


@pytest.mark.parametrize("split", READY)
def test_every_form_has_three_scans_and_matches_its_hash(split):
    m = pd.DataFrame(rows(f"manifest_{split}.csv"))
    assert (m.groupby("referral").condition.nunique() == 3).all()
    assert m.groupby("referral").layout.nunique().max() == 1
    assert m.groupby("layout").referral.nunique().to_dict() == md.CONFIG["split"][split]
    folder = HERE / "data/images" / split
    assert {p.name for p in folder.iterdir()} == set(m.image)
    assert all(hashlib.sha256((folder / r.image).read_bytes()).hexdigest() == r.sha256 for r in m.itertuples())


@pytest.mark.parametrize("split", READY)
def test_printed_values_agree_with_answers(split):
    for a in rows(f"answers_{split}.csv"):
        if a["field"] != "signature":
            assert ev.outcome(a["field"], a["answer"], a["printed"]) in ev.RIGHT


# ---------- Leakage ----------
def test_layouts_held_back():
    s = md.CONFIG["split"]
    assert set(s["held_out"]) - set(s["development"]) == set("EFGH")


def test_extractor_knows_only_development_wording():
    assert ex.LABELS == md.KNOWN
    new = {w for words in md.NEW.values() for w in words}
    source = (HERE / "extract.py").read_text()
    assert not [w for w in new if f'"{w}"' in source]


def test_extractor_does_not_import_or_open_answers():
    source = (HERE / "extract.py").read_text()
    imported = {a.name for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Import) for a in n.names} \
        | {n.module for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ImportFrom)}
    assert not imported & {"make_dataset", "evaluate", "policies"}
    assert "answers_" not in source and "manifest" not in source


def test_extractor_works_alone_and_ignores_the_file_name(tmp_path):
    """Copies one image and extract.py to an empty folder, with no answers anywhere near."""
    row = next(r for r in rows("manifest_development.csv") if r["condition"] == "clean")
    shutil.copy(HERE / "extract.py", tmp_path)
    shutil.copy(HERE / "data/images/development" / row["image"], tmp_path / "x.png")
    code = "import extract, json; print(json.dumps(extract.read_form(('x.png', 'tesseract'))['values']))"
    out = json.loads(subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, check=True).stdout)
    saved = pd.read_csv(HERE / "outputs/development/tesseract/predictions.csv", dtype=str, keep_default_na=False)
    saved = saved[saved.image == row["image"]].set_index("field").predicted
    assert {f: v[0] for f, v in out.items()} == saved.to_dict()


@pytest.mark.parametrize("split", READY)
def test_images_carry_no_clues(split):
    for p in (HERE / "data/images" / split).iterdir():
        assert re.fullmatch(r"[0-9a-f]{12}\.(png|jpg)", p.name)
        with Image.open(p) as im:
            assert not set(im.info) - {"jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi"}


# ---------- Matching ----------
@pytest.mark.parametrize("field,answer,predicted,expected", [
    ("patient_name", "Ana Adams", "ADAMS, Ana", "correct value"),
    ("practitioner", "Leo Owens", "Dr. Leo Owens, MD", "correct value"),
    ("practitioner", "Leo Owens", "LeoOwens, NP", "wrong value"),
    ("date_of_birth", "1952-02-27", "Feb 27, 1952", "correct value"),
    ("date_of_birth", "1952-02-03", "03/02/1952", "wrong value"),
    ("order_date", "2026-02-27", "02 27 2026", "correct value"),
    ("member_id", "ABC-1234567", "abc 1234567", "correct value"),
    ("member_id", "M100", "M1O0", "wrong value"),
    ("diagnosis_code", "S02.5", "s025", "correct value"),
    ("quantity", "7", "07", "correct value"),
    ("quantity", "7", "l", "wrong value"),
    ("payer", "", "", "correct blank"),
    ("payer", "", "Member", "false value"),
    ("payer", "Red Mesa", " ", "missed value"),
])
def test_matching(field, answer, predicted, expected):
    assert ev.outcome(field, answer, predicted) == expected


# ---------- Parser ----------
def words(*lines):
    """Lines of (x, text) cells on a grid, 24 pixels tall."""
    return [w for y, line in enumerate(lines) for x, text in line
            for w in ex.cut(text, x, 80 * y, x + 14 * len(text), 80 * y + 24, 0.9, r"\s+")]


def test_value_beside_label():
    out = ex.parse(words([(0, "Patient name:"), (400, "Ana Adams")], [(0, "Qty:"), (400, "3")]))
    assert out["patient_name"][0] == "Ana Adams" and out["quantity"][0] == "3"


def test_value_below_column_heading():
    out = ex.parse(words([(0, "Item"), (500, "Qty"), (700, "Dx code")], [(0, "Quad cane"), (500, "2"), (700, "E11.9")]))
    assert (out["item"][0], out["quantity"][0], out["diagnosis_code"][0]) == ("Quad cane", "2", "E11.9")


def test_blank_field_stays_blank():
    out = ex.parse(words([(0, "Member ID:")], [(0, "Order date:"), (400, "03/04/2026")]))
    assert out["member_id"] == ("", None) and out["order_date"][0] == "03/04/2026"


def test_unreadable_image_is_recorded_as_a_failure(tmp_path):
    (tmp_path / "bad.png").write_bytes(b"not an image")
    r = ex.read_form((tmp_path / "bad.png", "tesseract"))
    assert r["failure"] and all(v == ("", None) for v in r["values"].values())


# ---------- Metrics ----------
@pytest.mark.parametrize("split", [s for s in READY if (HERE / "outputs" / s).exists()])
def test_every_reading_is_counted_once(split):
    t = ev.score(split, "tesseract")
    referrals = sum(md.CONFIG["split"][split].values())
    assert len(t) == referrals * 3 * 9
    table = ev.accuracy_table(t)
    assert (table.readings == referrals).all()
    kinds = ["correct_value", "correct_blank", "wrong_value", "missed_value", "false_value"]
    assert (table[kinds].sum(axis=1) == table.readings).all()
    assert (table.correct_value + table.correct_blank == table.right).all()


def test_clustering_measure():
    idx = ev.draws(4, 0, 100)
    together = np.array([[0, 0], [0, 0], [1, 1], [1, 1]], bool)
    apart = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], bool)
    assert ev.clustering(together, idx)["gap"] == pytest.approx(0.25)
    assert ev.clustering(apart, idx)["gap"] == pytest.approx(0)


def test_shuffle_test_finds_a_hard_field_and_not_a_fair_one():
    hard = np.ones((40, 1, 4), bool)
    hard[:20, 0, 0] = False
    even = np.ones((40, 1, 4), bool)
    even[np.arange(20), 0, np.arange(20) % 4] = False
    assert ev.shuffle_fields(hard, 1, 300)[1] < 0.01 and ev.shuffle_fields(even, 1, 300)[1] > 0.9


# ---------- Checks on the registered tests ----------
def one_scan(seed=3, n=36):
    """Referral x 1 scan x 9 fields, where some referrals are hard but no field is."""
    r = np.random.default_rng(seed)
    return r.random((n, 1, 9)) < r.choice([0.95, 0.5], (n, 1, 1))


def test_copying_a_scan_adds_no_evidence_when_scans_stay_together():
    """Three identical scans hold the same information as one. The registered test treats them as more."""
    once = one_scan()
    thrice = np.repeat(once, 3, axis=1)
    assert se.shuffle_fields_by_referral(thrice, 1, 500) == pytest.approx(se.shuffle_fields_by_referral(once, 1, 500))
    assert ev.shuffle_fields(thrice, 1, 500)[1] < ev.shuffle_fields(once, 1, 500)[1] / 3


def test_corrected_shuffle_uses_the_registered_statistic():
    x = np.random.default_rng(4).random((36, 3, 9)) < 0.7
    assert se.shuffle_fields_by_referral(x, 1, 10)[0] == pytest.approx(ev.shuffle_fields(x, 1, 10)[0])


def test_corrected_shuffle_finds_a_hard_field_and_not_a_fair_one():
    hard = np.ones((40, 3, 4), bool)
    hard[:20, :, 0] = False
    even = np.ones((40, 3, 4), bool)
    even[np.arange(20), :, np.arange(20) % 4] = False
    assert se.shuffle_fields_by_referral(hard, 1, 300)[1] < 0.01 and se.shuffle_fields_by_referral(even, 1, 300)[1] > 0.9


def test_false_alarm_rates():
    """With no field difference, the corrected test should be wrong about 1 time in 20. The registered one is not."""
    x, each = np.repeat(one_scan(), 3, axis=1), np.arange(36)
    assert 0.02 < se.h2_false_alarms(x, each, True, sets=300, shuffles=200) < 0.09
    assert se.h2_false_alarms(x, each, False, sets=300, shuffles=200) > 0.3


def test_group_shuffle_moves_whole_fields_together():
    x = np.arange(4 * 3 * 9).reshape(4, 3, 9)
    out = se.shuffle_by_group(x, np.array([0, 0, 1, 1]), np.random.default_rng(0))
    order = out % 9
    assert (np.sort(out, axis=2) == x).all()
    assert (order[:2] == order[0, 0]).all() and (order[2:] == order[2, 0]).all()


def test_many_p_values_match_the_registered_one():
    m = np.random.default_rng(5).normal(0.5, 1, (400, 3))
    assert se.p_values(m) == pytest.approx([ev.p_from_draws(m[:, i]) for i in range(3)])


@pytest.mark.parametrize("engine", ["tesseract", "rapidocr"])
def test_registered_and_corrected_h2_are_both_kept(engine):
    folder = HERE / "results/held_out" / engine
    registered = json.loads((folder / "policy_summary.json").read_text())["hypotheses"]["H2"]
    saved = json.loads((folder / "sensitivity.json").read_text())["h2"]
    right = po.load("held_out", engine)["right"].astype(bool)
    assert (registered["estimate"], registered["p"]) == pytest.approx(ev.shuffle_fields(right, se.SEED))
    assert {k: saved["registered"][k] for k in ("statistic", "p")} == {"statistic": registered["estimate"], "p": registered["p"]}
    assert (saved["scans_kept_together"]["statistic"], saved["scans_kept_together"]["p"]) == pytest.approx(
        se.shuffle_fields_by_referral(right))


def test_frozen_files_are_unchanged():
    frozen = json.loads((HERE / "FROZEN.json").read_text())["sha256"]
    assert {k: hashlib.sha256((HERE / k).read_bytes()).hexdigest() for k in frozen} == frozen


def test_holm():
    assert po.holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


# ---------- Policies ----------
def fake(seed, n=20):
    r = np.random.default_rng(seed)
    return (r.random((n, 3, 9)) < np.array([0.99, 0.95, 0.8])[None, :, None]).astype(float), r.random((n, 3))


def test_costs_agree_with_version_2():
    """The study's own costing and Version 2's policy_cost must give the same answer."""
    dev, test = fake(1), fake(2)
    c, staff, econ = po.prices()
    measured = po.Measured(po.field_accuracy(dev[0]), 1 - po.field_accuracy(test[0]))
    auto, _ = po.all_policies(dev, test, c, staff)
    bars = {"Check everything": [None] * 9, "Version 2 separate bars": po.V2_BARS, **{f"One {b:.0%} bar": [b] * 9 for b in po.BARS}}
    for name, b in bars.items():
        assert po.referral_costs(auto[name], test[0], c, staff).mean() == pytest.approx(
            po.policy_cost(c, b, econ, measured)["total"])


def test_automating_perfect_readings_is_free_and_wrong_ones_cost_the_mistake():
    c, staff, _ = po.prices()
    yes = np.ones((2, 3, 9), bool)
    assert po.referral_costs(yes, np.ones((2, 3, 9)), c, staff) == pytest.approx([0, 0])
    assert po.referral_costs(yes, np.zeros((2, 3, 9)), c, staff) == pytest.approx([c.sum()] * 2)


def test_policies_never_see_held_out_answers():
    dev, test = fake(1), fake(2)
    c, staff, _ = po.prices()
    a, _ = po.all_policies(dev, test, c, staff)
    b, _ = po.all_policies(dev, (1 - test[0], test[1]), c, staff)
    assert all((a[k] == b[k]).all() for k in a)


def test_version_2_model_is_unchanged():
    """The cost model, its inputs and its saved results still match the commit this study started from."""
    model = ["economics.py", "stress.py", "model.js", "generate.py", "analyze.py", "assumptions.csv", "settings.json",
             "scenarios", "sql", "results/results.json", "results/scenarios.json", "original"]
    changed = subprocess.run(["git", "diff", "--name-only", "8ceba0d", "--", *model],
                             cwd=HERE.parent, capture_output=True, text=True)
    if changed.returncode:
        pytest.skip("no git history here")
    assert changed.stdout == ""

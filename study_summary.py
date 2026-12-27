"""Copy the numbers and two example forms the dashboard shows from the extraction study.

    pip install pillow
    python study_summary.py
"""
import csv
import json

from generate import ROOT

EXAMPLES = {"familiar": "T04", "new": "T31"}  # clean scans, 9 of 9 and 5 of 9 fields right
CROP = (60, 30, 1300, 1520)  # left, top, right, bottom in page pixels
GROUPS = {
    ("seen layouts", "all scans"): "Familiar layouts",
    ("unseen layouts", "all scans"): "New layouts",
    ("unseen layouts, known wording", "all scans"): "New layouts, familiar labels",
    ("unseen layouts, new wording", "all scans"): "New layouts, unfamiliar labels",
    ("all", "clean"): "Clean scan", ("all", "moderate"): "Moderate scan", ("all", "poor"): "Poor scan",
}
POLICIES = ("One 90% bar", "One 95% bar", "One 97% bar", "One 99% bar", "Quality-aware")


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find(words, text):
    """Box around the consecutive OCR words that spell `text`."""
    same = lambda w: w.strip(";,").replace("I", "1")  # the OCR can read a capital I as 1
    want = text.split()
    for i in range(len(words) - len(want) + 1):
        run = words[i:i + len(want)]
        if [same(w[0]) for w in run] == [same(w) for w in want]:
            return min(w[1] for w in run), min(w[2] for w in run), max(w[3] for w in run), max(w[4] for w in run)
    raise ValueError(f"{text!r} was not found on the form")


def example(study, referral):
    from PIL import Image
    reads = [r for r in rows(study / "results/held_out/tesseract/readings.csv")
             if r["referral"] == referral and r["condition"] == "clean"]
    image = reads[0]["image"]
    lines = (study / "outputs/held_out/tesseract/ocr_words.jsonl").read_text().splitlines()
    words = next(d["words"] for d in map(json.loads, lines) if d["image"] == image)
    left, top, right, bottom = CROP
    marks = []
    for r in reads:
        # Look only after the label, so a short value such as a quantity is not matched elsewhere.
        x0, y0, x1, y1 = find_value(words, r["label"], r["printed"])
        marks.append({"field": r["field"], "label": r["label"], "ok": r["outcome"].startswith("correct"),
                      "box": [round(100 * v, 2) for v in ((x0 - left) / (right - left), (y0 - top) / (bottom - top),
                                                          (x1 - x0) / (right - left), (y1 - y0) / (bottom - top))]})
    page = Image.open(study / "data/images/held_out" / image).convert("L").crop(CROP).resize((930, 1118))
    return page, marks


def find_value(words, label, value):
    first = label.split()[0]
    for i, w in enumerate(words):
        if w[0].rstrip(":") == first.rstrip(":") and " ".join(x[0] for x in words[i:i + len(label.split())]).rstrip(":") == label:
            return find(words[i + len(label.split()):], value)
    raise ValueError(f"The label {label!r} was not found on the form")


def main(study):
    held = study / "results/held_out/tesseract"
    groups = {(r["group"], r["condition"]): r for r in rows(held / "accuracy_by_group.csv")}
    costs = {"hidden": {r["policy"]: r for r in rows(held / "policies.csv")},
             "staff": {r["policy"]: r for r in rows(held / "policies_side_checks.csv") if r["case"] == "Blanks go to staff"}}
    causes = json.loads((held / "exploratory.json").read_text())
    out = {"accuracy": [{"name": n, "right": int(groups[k]["right"]), "readings": int(groups[k]["readings"]),
                         "low": float(groups[k]["low"]), "high": float(groups[k]["high"])} for k, n in GROUPS.items()],
           "costs": {rule: [{"policy": p, **{c: float(t[p][k]) for c, k in
                                            (("cost", "cost_per_referral"), ("low", "low"), ("high", "high"))}}
                            for p in POLICIES] for rule, t in costs.items()},
           "check_everything": float(costs["hidden"]["Check everything"]["cost_per_referral"]),
           "mistakes": causes["mistakes"], "blank": causes["blank"],
           "unfamiliar_label": causes["causes"][0]["mistakes"], "examples": {}}
    (ROOT / "images").mkdir(exist_ok=True)
    for name, referral in EXAMPLES.items():
        page, marks = example(study, referral)
        page.quantize(8).save(ROOT / f"images/{name}_form.png")
        out["examples"][name] = marks
    (ROOT / "results/extraction_study.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(ROOT / "empirical_validation")

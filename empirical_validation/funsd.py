"""Outside check on FUNSD: real scanned forms that this project did not design.

    python funsd.py          # downloads FUNSD, reads the 50 official test forms, saves totals only

FUNSD: G. Jaume, H. K. Ekenel, J.-P. Thiran, "FUNSD: A Dataset for Form Understanding in Noisy Scanned
Documents", 2019. https://guillaumejaume.github.io/FUNSD/ (non-commercial, research and educational use).
Images, annotations and per-form text are never saved in this repository. These scores never enter the cost model.
"""
import io
import json
import re
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from rapidfuzz import fuzz

import extract as ex

HERE = Path(__file__).parent
URL = "https://guillaumejaume.github.io/FUNSD/dataset.zip"
CLOSE = 80  # similarity (0 to 100) for the looser score

norm = lambda s: " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())


def download(folder):
    if not (folder / "dataset").exists():
        folder.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=120) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extractall(folder)
    return folder / "dataset"


def pairs(form):
    """(question text, answer text) where one question links to one answer and nothing else."""
    items = {e["id"]: e for e in form}
    answers, questions = defaultdict(set), defaultdict(set)
    for a, b in {tuple(l) for e in form for l in e["linking"]}:
        if items.get(a, {}).get("label") == "question" and items.get(b, {}).get("label") == "answer":
            answers[a].add(b)
            questions[b].add(a)
    out = []
    for q, a in answers.items():
        only = next(iter(a))
        if len(a) == 1 and len(questions[only]) == 1 and norm(items[q]["text"]) and norm(items[only]["text"]):
            out.append((items[q]["text"], items[only]["text"]))
    return out


def ask(raw, question):
    """The frozen label search and value search, given one question. No type check, because answers can be anything.

    None means the question was not found.
    """
    rows, size = ex.make_rows(raw)
    for _, spots in ex.find_labels(rows, size, {"question": [question]}):
        (r0, first), (r, last) = spots[0], spots[-1]
        label = rows[r][last]
        right, closed = ex.stop_at(rows[r][last + 1:], size, label)
        if not closed:
            right = ex.carry_on(rows, size, r, right, label)
        below = ex.value_below(rows, size, r0, first) if r0 == r else []
        far = right and right[0].x0 - label.x1 > 2.5 * size and not label.text.endswith(":")
        return ex.join((below or right) if far else (right or below))
    return None


def one_form(job):
    path, engine = job
    form = json.loads(path.read_text(encoding="utf8"))["form"]
    raw = ex.ENGINES[engine](ex.straighten(ex.load(path.parents[1] / "images" / (path.stem + ".png"))))
    truth = Counter(w for e in form for t in e["words"] for w in norm(t["text"]).split())
    read = Counter(w for t in raw for w in norm(t[0]).split())
    out = {"words": sum(truth.values()), "words_read": sum((truth & read).values()), "questions": 0,
           "question_found": 0, "answer_exact": 0, "answer_close": 0}
    for q, a in pairs(form):
        got = ask(raw, q)
        out["questions"] += 1
        out["question_found"] += got is not None
        out["answer_exact"] += got is not None and norm(got) == norm(a)
        out["answer_close"] += got is not None and fuzz.ratio(norm(got), norm(a)) >= CLOSE
    return out


def share(rows, top, bottom, times=10000):
    """Share with a 95% interval from resampling whole forms."""
    x = np.array([[r[top], r[bottom]] for r in rows], float)
    s = x[np.random.default_rng(77).integers(0, len(x), (times, len(x)))].sum(1)
    low, high = np.quantile(s[:, 0] / s[:, 1], [0.025, 0.975])
    return {"count": int(x[:, 0].sum()), "of": int(x[:, 1].sum()), "share": x[:, 0].sum() / x[:, 1].sum(),
            "low": low, "high": high}


def run(engine, part="testing_data", limit=None):
    data = download(HERE / "funsd_download")
    forms = sorted((data / part / "annotations").glob("*.json"))[:limit]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(one_form, [(p, engine) for p in forms]))
    return {"forms": len(rows), "words_read": share(rows, "words_read", "words"),
            **{k: share(rows, k, "questions") for k in ("question_found", "answer_exact", "answer_close")}}


if __name__ == "__main__":
    if sys.argv[1:] == ["--training-check"]:  # to test this script without touching the test forms
        print(json.dumps({e: run(e, "training_data", 8) for e in ex.ENGINES}, indent=1))
    else:
        out = {e: run(e) for e in ex.ENGINES}
        (HERE / "results/funsd.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out, indent=1))

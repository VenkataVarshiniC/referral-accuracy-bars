"""Read a form image: straighten, OCR, find labels, take the value beside or below each label.

    python extract.py development tesseract

This file must never import make_dataset.py or open the answers. It is given image paths only.
"""
import csv
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")
import cv2
import numpy as np
from rapidfuzz import fuzz

HERE = Path(__file__).parent
FIELDS = ["patient_name", "date_of_birth", "member_id", "payer", "practitioner", "order_date", "item", "quantity",
          "diagnosis_code"]

# Only wording seen on development layouts. The last three are not answers, but knowing them stops
# a signature date from being read as the order date.
LABELS = {
    "patient_name": ["Patient name", "Patient", "Name of patient"],
    "date_of_birth": ["Date of birth", "DOB", "Birth date"],
    "member_id": ["Member ID", "Subscriber ID", "Policy number"],
    "payer": ["Payer", "Insurance", "Insurance plan"],
    "practitioner": ["Ordering practitioner", "Referring provider", "Ordering physician"],
    "order_date": ["Order date", "Date ordered", "Date of order"],
    "item": ["Item ordered", "Equipment", "Item"],
    "quantity": ["Quantity", "Qty"],
    "diagnosis_code": ["Diagnosis code", "ICD-10 code", "Dx code"],
    "second_clinician": ["Primary care physician", "Reviewed by"],
    "signature_date": ["Date signed", "Signature date"],
    "signature": ["Signature", "Practitioner signature"],
}
LABEL_MATCH = 82       # lowest similarity (0 to 100) that counts as a label
SHORT_LABEL_MATCH = 99  # labels of five letters or fewer must match exactly
INK_THRESHOLD = 0.01   # share of dark pixels beside the signature label; set on development forms


# ---------- Image ----------
def load(path):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("unreadable image")
    if len(np.unique(image)) <= 2:  # pure black and white, such as a fax: remove single dots
        image = cv2.medianBlur(image, 3)
    return image


def straighten(image):
    """Enlarge small scans, then rotate by the angle that makes text rows sharpest."""
    k = max(1.0, 1700 / image.shape[1])
    if k > 1:
        image = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    small = cv2.resize(cv2.medianBlur(image, 3), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    dark = (small < cv2.threshold(small, 0, 255, cv2.THRESH_OTSU)[0]).astype(np.uint8) * 255
    h, w = dark.shape

    def sharpness(angle):
        turned = cv2.warpAffine(dark, cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h))
        return float(np.square(np.diff(turned.sum(1, dtype=np.float64))).sum())

    best = max(np.arange(-2, 2.01, 0.25), key=sharpness)
    best = max(np.arange(best - 0.2, best + 0.21, 0.05), key=sharpness)
    h, w = image.shape
    return cv2.warpAffine(image, cv2.getRotationMatrix2D((w / 2, h / 2), best, 1), (w, h), flags=cv2.INTER_CUBIC,
                          borderValue=255)


# ---------- OCR engines. Both return words: text, x0, y0, x1, y1, confidence 0 to 1 ----------
def ocr_tesseract(image):
    import pytesseract
    d = pytesseract.image_to_data(image, config="--psm 4 --dpi 200",
                                  output_type=pytesseract.Output.DICT)
    return [(t, x, y, x + w, y + h, c / 100) for t, x, y, w, h, c in
            zip(d["text"], d["left"], d["top"], d["width"], d["height"], map(float, d["conf"])) if t.strip() and c >= 0]


_rapid = None


def ocr_rapidocr(image):
    global _rapid
    if _rapid is None:
        import logging
        from rapidocr import RapidOCR
        logging.disable(logging.INFO)
        _rapid = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 1})
    r = _rapid(cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
    words = []
    for box, text, conf in zip(r.boxes if r.boxes is not None else [], r.txts or [], r.scores or []):
        x0, y0, x1, y1 = box[:, 0].min(), box[:, 1].min(), box[:, 0].max(), box[:, 1].max()
        words += cut(text, x0, y0, x1, y1, float(conf), r"\s+")
    return words


ENGINES = {"tesseract": ocr_tesseract, "rapidocr": ocr_rapidocr}


def cut(text, x0, y0, x1, y1, conf, pattern):
    """Split one box of text into words, sharing its width by character count."""
    per, out, at = (x1 - x0) / max(1, len(text)), [], 0
    for part in re.split(f"({pattern})", text):
        if part.strip():
            out.append((part.strip(), float(x0 + at * per), float(y0), float(x0 + (at + len(part)) * per), float(y1), conf))
        at += len(part)
    return out


# ---------- Page structure ----------
class Word:
    __slots__ = ("text", "x0", "y0", "x1", "y1", "conf", "label")

    def __init__(self, text, x0, y0, x1, y1, conf):
        self.text, self.x0, self.y0, self.x1, self.y1, self.conf, self.label = text, x0, y0, x1, y1, conf, None

    @property
    def mid(self):
        return (self.y0 + self.y1) / 2


def make_rows(raw):
    """Words grouped into rows, left to right. Splits 'DOB:03/04/1950' after the colon."""
    words = []
    for w in raw:
        for part in cut(*w[:5], w[5], r"(?<=[:;])(?=\S)") if re.search(r"[:;]\S", w[0]) else [w]:
            if re.search(r"[A-Za-z0-9]", part[0]):
                words.append(Word(*part))
    if not words:
        return [], 30.0
    size = float(np.median([w.y1 - w.y0 for w in words]))
    rows = []
    for w in sorted(words, key=lambda w: w.mid):
        if rows and abs(w.mid - np.mean([v.mid for v in rows[-1]])) < 0.5 * size:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w.x0) for r in rows], size


squash = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def gap(row, k, size):
    """Is there a cell break before word k? Row ends count."""
    return k <= 0 or k >= len(row) or row[k].x0 - row[k - 1].x1 > 1.2 * size


def best_label(text, labels):
    """(score, name, option) of the closest known label, or None."""
    best = None
    alike = lambda s: s.translate(str.maketrans("01", "oi"))  # OCR often reads ICD-10 as 1CD-1O
    for name, options in labels.items():
        for option in options:
            want = squash(option)
            score = fuzz.ratio(alike(text), alike(want))
            if score >= (SHORT_LABEL_MATCH if len(want) <= 5 else LABEL_MATCH):
                best = max(best or (0,), (score + 2 * len(want), name, option))
    return best


def find_labels(rows, size, labels):
    """Finds labels and marks their words. Best and longest matches are taken first.

    A label starts a cell or follows a separator, and ends with a colon or a cell break. Without this
    rule, "Insurance" inside "Summit Valley Insurance" would be taken for a label.
    Returns (name, spots), where spots are the (row, word) positions of the label.
    """
    runs = []
    for r, row in enumerate(rows):
        starts = [i for i in range(len(row)) if gap(row, i, size) or re.search(r"[;:.,]$", row[i - 1].text)]
        for i in starts:
            for j in range(i + 1, min(i + 5, len(row)) + 1):
                if j - i > 1 and (gap(row, j - 1, size) or re.search(r"[:;]$", row[j - 2].text)):
                    break
                closed = row[j - 1].text.endswith(":") or gap(row, j, size)
                after_comma = not gap(row, i, size) and re.search(r"[.,]$", row[i - 1].text)
                if row[j - 1].text.endswith(";") or (after_comma and not row[j - 1].text.endswith(":")):
                    continue
                runs.append(([(r, k) for k in range(i, j)], closed))
            if r + 1 < len(rows) and len(row) - i <= 3 and i > 0:  # label split over two lines of running text
                for m in range(1, min(3, len(rows[r + 1])) + 1):
                    if rows[r + 1][m - 1].text.endswith(":"):
                        runs.append(([(r, k) for k in range(i, len(row))] + [(r + 1, k) for k in range(m)], True))
                        break
    found = []
    for spots, closed in runs:
        hit = best_label(squash("".join(rows[r][k].text for r, k in spots)), labels)
        if hit and (closed or (" " in hit[2] and hit[0] - 2 * len(squash(hit[2])) >= 95)):
            found.append((hit[0], hit[1], spots))
    taken, out = set(), []
    for _, name, spots in sorted(found, key=lambda f: -f[0]):
        if not taken & set(spots):
            taken |= set(spots)
            for r, k in spots:
                rows[r][k].label = name
            out.append((name, spots))
    return out


def stop_at(words, size, after=None):
    """Words up to the next label, a semicolon or a wide gap. Second result: did a semicolon end it?

    Words ending in a colon are usually a label, even one that is not in the list. The exception is a
    semicolon misread as a colon: then a known label follows, or the line ends close to the last label.
    """
    out = []
    for k, w in enumerate(words):
        if w.label or (out and w.x0 - out[-1].x1 > 2.5 * size):
            break
        if w.text.endswith(":"):
            near = after is None or words[0].x0 - after.x1 < 1.5 * size
            if near and (words[k + 1].label if k + 1 < len(words) else True):
                return out + [w], True
            return [], False
        out.append(w)
        if w.text.endswith(";"):
            return out, True
    return out, False


def carry_on(rows, size, r, out, label):
    """Follow a value that wraps: to a line under itself in a column, or to the next line of running text."""
    right_edge = max(w.x1 for q in rows for w in q)
    while r + 1 < len(rows):
        row, below = rows[r], rows[r + 1]
        last = out[-1] if out else label
        if below[0].mid - row[0].mid > 2.2 * size:
            break
        running = not any(gap(row, k, 2 * size) for k in range(1, len(row))) and last is row[-1] \
            and last.x1 > 0.7 * right_edge and abs(below[0].x0 - row[0].x0) < size
        under = [k for k, w in enumerate(below) if out and abs(w.x0 - out[0].x0) < 0.6 * size and gap(below, k, size)]
        if running:
            start = 0
        elif under and out[0].x0 > label.x1 and not any(w.label for w in below):
            start = under[0]
        else:
            break
        more, closed = stop_at(below[start:], size)
        if not more:
            break
        out, r = out + more, r + 1
        if closed or len(more) < len(below) - start:
            break
    return out


def value_below(rows, size, r, first):
    """The nearest row under the label that starts near the label's left edge."""
    base = rows[r][first]
    for row in rows[r + 1:]:
        if row[0].mid - base.mid > 4 * size:
            break
        near = [k for k, w in enumerate(row) if abs(w.x0 - base.x0) < 1.2 * size and gap(row, k, size)]
        if near:
            return stop_at(row[near[0]:], size)[0]
    return []


# ---------- Value checks ----------
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DATE = re.compile(r"\d{1,2}[\s/\-.]+\d{1,2}[\s/\-.]+\d{4}|[A-Za-z]{3,9}\.?\s*\d{1,2}\s*[,.]?\s*\d{4}")


def clean(field, text):
    """The part of the text that has the right shape for the field, or '' if there is none."""
    text = text.strip(" ;:|_—-'\"“”‘’").strip()
    if field in ("date_of_birth", "order_date", "signature_date"):
        m = DATE.search(text)
        return m.group(0) if m else ""
    if field == "quantity":
        m = re.match(r"\D{0,2}(\d{1,3})\b", text)
        return m.group(1) if m else ""
    if field == "diagnosis_code":
        m = re.search(r"(?<![A-Za-z0-9])([A-Z$£1235])\s?([0-9OIlSB]{2})\s?[.,]?\s?([0-9OIlSB]{0,2})(?![A-Za-z0-9])", text)
        digits = lambda s: s.translate(str.maketrans("OIlSB", "01158"))  # these places hold only digits,
        first = lambda s: s.translate(str.maketrans("$£1235", "SEIZJS"))  # and the first holds only a letter
        return f"{first(m.group(1))}{digits(m.group(2))}.{digits(m.group(3))}".rstrip(".") if m else ""
    if field == "member_id":
        m = re.search(r"[A-Z0-9][A-Z0-9\- ]*\d[A-Z0-9\- ]*", text)
        return m.group(0).strip() if m and len(squash(m.group(0))) >= 6 else ""
    return text if len(re.findall(r"[A-Za-z]", text)) >= 3 else ""


def join(words):
    return " ".join(w.text for w in words)


def find_value(rows, size, name, spots):
    """(value, mean OCR confidence of its words). Tries beside the label and below it."""
    (r0, first), (r, last) = spots[0], spots[-1]
    label, row = rows[r][last], rows[r]
    right, closed = stop_at(row[last + 1:], size, label)
    if not closed:
        right = carry_on(rows, size, r, right, label)
    below = value_below(rows, size, r0, first) if r0 == r else []
    far = right and right[0].x0 - label.x1 > 2.5 * size and not label.text.endswith(":")
    for words in ((below, right) if far else (right, below)):  # a column heading has its value below
        value = clean(name, join(words)) if words else ""
        if value:
            return value, float(np.mean([w.conf for w in words]))
    return "", None


def parse(raw, labels=LABELS):
    """{field: (value, confidence)} for every field. Blank means ('', None)."""
    rows, size = make_rows(raw)
    out = {f: ("", None) for f in labels}
    for name, spots in find_labels(rows, size, labels):  # best label first
        if not out[name][0]:
            out[name] = find_value(rows, size, name, spots)
    return out


# ---------- Signature ----------
def signature_ink(image, raw):
    """Share of dark pixels in the space beside the signature label, or None if the label is not found.

    This detects ink. It says nothing about whether a signature is genuine.
    """
    rows, size = make_rows(raw)
    for name, spots in find_labels(rows, size, LABELS):
        if name == "signature":
            w = rows[spots[-1][0]][spots[-1][1]]
            x, y0, y1 = int(w.x1 + 1.5 * size), int(max(0, w.y0 - size)), int(w.y1 - 0.1 * size)
            patch = image[y0:y1, x:x + int(16 * size)]
            return float((patch < 140).mean()) if patch.size else None
    return None


# ---------- One image ----------
def read_form(job):
    path, engine = job
    start, raw, failure, values, ink = time.perf_counter(), [], "", {f: ("", None) for f in FIELDS}, None
    try:
        image = straighten(load(path))
        raw = ENGINES[engine](image)
        if raw:
            values = parse(raw)
            ink = signature_ink(image, raw)
        else:
            failure = "no text found"
    except Exception as e:  # a crash on one form is a result, not a reason to drop the form
        failure = f"{type(e).__name__}: {e}"
    seconds = time.perf_counter() - start
    return {"image": Path(path).name, "engine": engine, "seconds": round(seconds, 3), "failure": failure,
            "mean_confidence": round(float(np.mean([w[5] for w in raw])), 4) if raw else 0.0,
            "ink": None if ink is None else round(ink, 4),
            "signature": "not found" if ink is None else ("signed" if ink >= INK_THRESHOLD else "unsigned"),
            "values": {f: values[f] for f in FIELDS},
            "words": [[w[0], *(round(float(v), 1) for v in w[1:5]), round(float(w[5]), 3)] for w in raw]}


def run(paths, engine, workers=4):
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(read_form, [(str(p), engine) for p in sorted(paths)], chunksize=4))


def save(results, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "ocr_words.jsonl", "w") as f:
        for r in results:
            f.write(json.dumps({"image": r["image"], "words": r["words"]}, ensure_ascii=False) + "\n")
    with open(folder / "predictions.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["image", "field", "predicted", "confidence"])
        for r in results:
            for field, (value, conf) in r["values"].items():
                w.writerow([r["image"], field, value, "" if conf is None else round(conf, 4)])
    keys = ["image", "seconds", "failure", "mean_confidence", "ink", "signature"]
    with open(folder / "documents.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(keys)
        w.writerows([[("" if r[k] is None else r[k]) for k in keys] for r in results])


if __name__ == "__main__":
    split, engine = sys.argv[1], sys.argv[2]
    images = [p for p in (HERE / "data/images" / split).iterdir()]
    save(run(images, engine), HERE / "outputs" / split / engine)
    print(f"{split}, {engine}: {len(images)} images read")

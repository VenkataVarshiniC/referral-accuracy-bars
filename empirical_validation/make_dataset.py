"""Draw fictional referral forms with known answers, then make a clean, moderate and poor scan of each.

    python make_dataset.py development
    python make_dataset.py held_out      # only after extract.py is frozen

Every person, clinic, payer and number is invented. Diagnosis codes have the shape of real codes
but are random, so one may happen to match a real code. No layout copies a real company's form.
"""
import csv
import hashlib
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
CONFIG = json.loads((HERE / "config.json").read_text())
FIELDS = CONFIG["fields"]
W, H = CONFIG["page"]["width"], CONFIG["page"]["height"]
FONT_DIR = Path("/usr/share/fonts/truetype")
FONTS = ["liberation/LiberationSans-Regular.ttf", "liberation/LiberationSerif-Regular.ttf",
         "liberation/LiberationMono-Regular.ttf", "dejavu/DejaVuSans.ttf", "freefont/FreeSerif.ttf"]

FIRST = ("Ana Ben Cara Dev Elena Farid Grace Hugo Iris Jamal Kira Leo Maya Noor Omar Priya Quinn Rosa Sam Tess "
         "Uma Victor Wendy Yusuf Zoe Marcus Lillian Desmond Harriet Anselm").split()
LAST = ("Adams Brown Chen Diaz Evans Flores Gupta Hughes Ito Jones Khan Lopez Miller Nguyen Owens Patel Reed Silva "
        "Turner Young Whitfield Okafor Lindqvist Marchetti Abernathy Kowalski Delacroix Fitzgerald Ramirez Oyelaran").split()
PAYERS = ["Northfield Health", "Bluestone Mutual", "Harbor Life Plan", "Crestline Care", "Summit Valley Insurance",
          "Pinewood Benefit Trust", "Lakeshore Community Plan", "Evergreen Assurance", "Red Mesa Health Partners",
          "Copper River Mutual", "Atlas Family Coverage", "Silver Birch Senior Plan"]
ITEMS = ["Walker", "Standard wheelchair", "Hospital bed", "CPAP device", "Oxygen concentrator", "Nebulizer",
         "Knee brace", "Folding commode chair", "Heated humidifier", "Patient lift with sling",
         "Lightweight manual wheelchair", "Pressure relief mattress", "Quad cane", "Insulin pump supplies"]
CLINICS = ["Maple Street Clinic", "Fairview Family Practice", "Old Mill Medical Group", "Riverbend Primary Care"]

# Wording used on development layouts. extract.py may only know these.
KNOWN = {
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
# Wording that appears only on the unseen layouts E to H, on about half of the labels.
NEW = {
    "patient_name": ["Client name", "Full name"],
    "date_of_birth": ["Born", "D.O.B."],
    "member_id": ["Insurance ID no.", "Beneficiary number"],
    "payer": ["Health plan", "Carrier"],
    "practitioner": ["Prescriber", "Requesting clinician"],
    "order_date": ["Rx date", "Date written"],
    "item": ["Product requested", "Description of equipment"],
    "quantity": ["No. of units", "Units"],
    "diagnosis_code": ["ICD code", "Primary diagnosis"],
    "second_clinician": ["Attending of record", "Copy to"],
    "signature_date": ["Signed on"],
    "signature": ["Physician signature", "Authorized signature"],
}


def pick(rng, options):
    return options[int(rng.integers(len(options)))]


# ---------- Values ----------
def make_values(rng, missing):
    """Returns (answers, printed). Answers are canonical, printed is the text on the page."""
    person = lambda: (pick(rng, FIRST), pick(rng, LAST))
    date_format = pick(rng, ["%m/%d/%Y", "%m-%d-%Y", "%b %d, %Y"])
    (f, l), (pf, pl), (sf, sl) = person(), person(), person()
    born = date(1935, 1, 1) + timedelta(int(rng.integers(0, 25000)))
    ordered = date(2026, 1, 5) + timedelta(int(rng.integers(0, 330)))
    digits = lambda n: "".join(str(d) for d in rng.integers(0, 10, n))
    member = pick(rng, ["M" + digits(9), "".join(pick(rng, "ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3)) + "-" + digits(7),
                        digits(4) + "-" + digits(5)])
    code = pick(rng, "CEGIJLMNRSZ") + digits(2) + "." + digits(int(rng.integers(1, 3)))
    payer, item, quantity = pick(rng, PAYERS), pick(rng, ITEMS), str(int(rng.integers(1, 13)))
    answers = {"patient_name": f"{f} {l}", "date_of_birth": born.isoformat(), "member_id": member, "payer": payer,
               "practitioner": f"{pf} {pl}", "order_date": ordered.isoformat(), "item": item, "quantity": quantity,
               "diagnosis_code": code}
    printed = dict(answers)
    printed["patient_name"] = f"{l}, {f}" if rng.random() < 0.3 else f"{f} {l}"
    printed["practitioner"] = pick(rng, [f"Dr. {pf} {pl}", f"{pf} {pl}, MD", f"{pf} {pl}, NP"])
    printed["date_of_birth"], printed["order_date"] = born.strftime(date_format), ordered.strftime(date_format)
    if missing:
        answers[missing] = printed[missing] = ""
    extra = {"second_clinician": f"Dr. {sf} {sl}",
             "signature_date": (ordered + timedelta(int(rng.integers(1, 9)))).strftime(date_format),
             "clinic": pick(rng, CLINICS), "phone": f"555-01{digits(2)}"}
    return answers, printed, extra


# ---------- Drawing ----------
class Page:
    def __init__(self, rng, size):
        self.image = Image.new("L", (W, H), 255)
        self.draw = ImageDraw.Draw(self.image)
        self.rng, self.size, self.face = rng, size, pick(rng, FONTS)
        self.line = int(size * 1.35)

    def font(self, scale=1.0):
        return ImageFont.truetype(str(FONT_DIR / self.face), int(self.size * scale))

    def width(self, s, scale=1.0):
        return self.draw.textlength(s, font=self.font(scale))

    def text(self, x, y, s, scale=1.0, right=False):
        self.draw.text((x - self.width(s, scale) if right else x, y), s, font=self.font(scale), fill=0)

    def wrap(self, x, y, s, limit):
        """Writes s in lines no wider than limit. Returns the y after the last line."""
        row = ""
        for word in s.split():
            if row and self.width(row + " " + word) > limit:
                self.text(x, y, row)
                y, row = y + self.line, word
            else:
                row = (row + " " + word).strip()
        self.text(x, y, row)
        return y + self.line

    def box(self, *xyxy):
        self.draw.rectangle(xyxy, outline=0, width=3)

    def sign(self, x, y, label, signed, signature_date_label, signature_date):
        """Signature line. A signature is a few smooth random pen strokes, not a scan of a real one."""
        self.text(x, y, label + ":")
        x0 = x + self.width(label + ":") + 30
        base = y + self.size + 8
        self.draw.line((x0, base, x0 + 560, base), fill=0, width=2)
        if signed:
            n = int(self.rng.integers(70, 130))
            t = np.linspace(0, 1, n)
            sx = x0 + 20 + t * self.rng.uniform(260, 480) + 14 * np.sin(t * self.rng.uniform(20, 60))
            sy = base - 26 + 22 * np.sin(t * self.rng.uniform(25, 70)) * self.rng.uniform(0.5, 1, n) \
                + 10 * np.sin(t * self.rng.uniform(3, 9))
            self.draw.line(list(zip(sx, sy)), fill=int(self.rng.integers(0, 60)), width=int(self.rng.integers(3, 6)))
        self.text(x, y + 2 * self.line, f"{signature_date_label}: {signature_date}")


def shown(field, printed, drop_label):
    """A missing field is either a label with nothing beside it or no label at all."""
    return not (printed[field] == "" and drop_label)


def layout_a(p, lab, v, e, drop):
    """One column, label left of value."""
    p.text(140, 90, "Equipment Referral", 1.4)
    p.text(140, 170, f"{e['clinic']}  {e['phone']}", 0.9)
    y, gap, x_value = 300, int(p.rng.integers(85, 115)), int(p.rng.integers(620, 740))
    for f in FIELDS:
        if shown(f, v, drop):
            p.text(140, y, lab[f] + ":")
            p.text(x_value, y, v[f])
            y += gap
    p.text(140, y, lab["second_clinician"] + ":")
    p.text(x_value, y, e["second_clinician"])
    return 140, y + 160


def layout_b(p, lab, v, e, drop):
    """Two columns of boxes, label above value."""
    p.text(120, 90, e["clinic"], 1.3)
    cells = [(lab[f], v[f]) for f in FIELDS if shown(f, v, drop)] + [(lab["second_clinician"], e["second_clinician"])]
    tall = int(p.rng.integers(140, 175))
    for i, (label, value) in enumerate(cells):
        x, y = 120 + (i % 2) * 740, 240 + (i // 2) * tall
        p.box(x, y, x + 740, y + tall)
        p.text(x + 16, y + 10, label, 0.8)
        p.text(x + 16, y + 20 + p.line, value)
    return 120, 240 + ((len(cells) + 1) // 2) * tall + 90


def layout_c(p, lab, v, e, drop):
    """Order table with item, quantity and code under column headings."""
    p.text(120, 90, "Order Form", 1.4)
    p.text(1000, 100, e["clinic"], 0.9)
    left = ["patient_name", "date_of_birth", "member_id"]
    right = ["payer", "practitioner", "order_date"]
    for x, names in ((120, left), (880, right)):
        y = 260
        for f in names:
            if shown(f, v, drop):
                p.text(x, y, lab[f] + ":", 0.85)
                p.text(x, y + p.line, v[f])
            y += int(3.1 * p.line)
    y = 260 + int(9.8 * p.line)
    edges = [120, 900, 1130, 1580]
    for f, x0, x1 in zip(["item", "quantity", "diagnosis_code"], edges, edges[1:]):
        p.box(x0, y, x1, y + 70)
        p.box(x0, y + 70, x1, y + 160)
        if shown(f, v, drop):
            p.text(x0 + 14, y + 14, lab[f], 0.85)
            p.text(x0 + 14, y + 92, v[f])
    p.text(120, y + 230, f"{lab['second_clinician']}: {e['second_clinician']}")
    return 120, y + 380


def layout_d(p, lab, v, e, drop):
    """Letter with labels inside running text."""
    p.text(150, 100, e["clinic"], 1.3)
    p.text(150, 190, e["phone"], 0.9)
    part = lambda f: f"{lab[f]}: {v[f]};" if shown(f, v, drop) else ""
    y = p.wrap(150, 320, "To the equipment supplier. Please see the details below for this referral.", 1400) + p.line
    y = p.wrap(150, y, " ".join(part(f) for f in FIELDS[:4]), 1400) + p.line
    y = p.wrap(150, y, " ".join(part(f) for f in FIELDS[4:]), 1400) + p.line
    y = p.wrap(150, y, f"{lab['second_clinician']}: {e['second_clinician']}; Thank you for your help with this order.", 1400)
    return 150, y + 160


def layout_e(p, lab, v, e, drop):
    """Three narrow columns of small type, no boxes."""
    p.text(110, 80, "REFERRAL", 1.5)
    p.text(1100, 95, e["clinic"], 0.9)
    cells = [(lab[f], v[f]) for f in FIELDS if shown(f, v, drop)] + [(lab["second_clinician"], e["second_clinician"])]
    y = 220
    for i in range(0, len(cells), 3):
        low = y
        for k, (label, value) in enumerate(cells[i:i + 3]):
            p.text(110 + k * 500, y, label, 0.85)
            low = max(low, p.wrap(110 + k * 500, y + p.line, value, 450))
        y = low + int(0.9 * p.line)
    return 110, y + 120


def layout_f(p, lab, v, e, drop):
    """Patient table beside an order table."""
    p.text(100, 90, f"{e['clinic']} - Durable Equipment", 1.2)
    sides = [(100, "PATIENT", ["patient_name", "date_of_birth", "payer", "member_id"]),
             (870, "ORDER", ["order_date", "practitioner", "item", "quantity", "diagnosis_code"])]
    low = 0
    for x, title, names in sides:
        y = 230
        p.box(x, y, x + 730, y + 60)
        p.text(x + 14, y + 12, title, 0.9)
        y += 60
        for f in names:
            if not shown(f, v, drop):
                continue
            tall = 100
            p.box(x, y, x + 300, y + tall)
            p.box(x + 300, y, x + 730, y + tall)
            p.wrap(x + 12, y + 12, lab[f], 280)
            p.wrap(x + 312, y + 12, v[f], 405)
            y += tall
        low = max(low, y)
    p.text(100, low + 60, f"{lab['second_clinician']}: {e['second_clinician']}")
    return 100, low + 200


def layout_g(p, lab, v, e, drop):
    """Fax cover block above the order, which adds names and dates that are not answers."""
    p.text(140, 60, "FAX", 2.0)
    y = 180
    sender = f"{pick(p.rng, FIRST)} {pick(p.rng, LAST)}"
    sent = date(2026, 12, 1) + timedelta(int(p.rng.integers(0, 25)))
    for a, b in (("To", "Equipment intake team"), ("From", f"{sender}, {e['clinic']}"),
                 ("Date", sent.strftime("%m/%d/%Y")), ("Pages", str(int(p.rng.integers(2, 9)))), ("Phone", e["phone"])):
        p.text(140, y, a + ":")
        p.text(360, y, b)
        y += int(1.25 * p.line)
    p.draw.line((140, y + 20, 1560, y + 20), fill=0, width=5)
    y += 80
    for f in ["order_date", "practitioner", "second_clinician", "patient_name", "date_of_birth", "payer", "member_id",
              "diagnosis_code", "item", "quantity"]:
        if f == "second_clinician":
            p.text(140, y, f"{lab[f]}: {e[f]}")
        elif shown(f, v, drop):
            p.text(140, y, f"{lab[f]}: {v[f]}")
        else:
            continue
        y += int(1.7 * p.line)
    return 140, y + 110


def layout_h(p, lab, v, e, drop):
    """Right-aligned labels and a narrow value column, so long values wrap."""
    p.text(850, 80, e["clinic"], 1.2)
    y = 240
    order = ["practitioner", "order_date", "patient_name", "date_of_birth", "member_id", "payer", "diagnosis_code",
             "quantity", "item"]
    for f in order:
        if shown(f, v, drop):
            p.text(760, y, lab[f], right=True)
            y = p.wrap(800, y, v[f], 300) + int(0.9 * p.line)
    p.text(760, y, lab["second_clinician"], right=True)
    y = p.wrap(800, y, e["second_clinician"], 300)
    return 300, y + 140


LAYOUTS = {"A": (layout_a, 30, 36), "B": (layout_b, 30, 36), "C": (layout_c, 30, 36), "D": (layout_d, 30, 35),
           "E": (layout_e, 24, 28), "F": (layout_f, 27, 32), "G": (layout_g, 30, 36), "H": (layout_h, 30, 36)}


def draw_form(rng, layout, printed, extra, signed):
    fn, small, large = LAYOUTS[layout]
    unseen = layout not in CONFIG["split"]["development"]
    labels, new = {}, {}
    for f in KNOWN:
        new[f] = bool(unseen and rng.random() < CONFIG["new_wording_share_on_unseen_layouts"])
        labels[f] = pick(rng, (NEW if new[f] else KNOWN)[f])
    page = Page(rng, int(rng.integers(small, large + 1)))
    x, y = fn(page, labels, printed, extra, bool(rng.random() < 0.5))
    page.sign(x, y, labels["signature"], signed, labels["signature_date"], extra["signature_date"])
    return np.array(page.image), labels, new


# ---------- Scan conditions ----------
def tilt(image, degrees):
    h, w = image.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), degrees, 1)
    return cv2.warpAffine(image, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)


def scan(image, condition, rng):
    s = CONFIG["conditions"][condition]
    if condition == "clean":
        return image
    image = tilt(image, rng.uniform(-1, 1) * s["max_tilt_deg"])
    if condition == "moderate":
        k = s["dpi"] / CONFIG["page"]["dpi"]
        image = cv2.GaussianBlur(cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), (0, 0), s["blur"])
        grey = 255 - (255 - image.astype(np.float32)) * s["contrast"] + rng.normal(0, s["noise"], image.shape)
        return np.clip(grey, 0, 255).astype(np.uint8)  # JPEG damage is added when the file is saved
    image = cv2.resize(cv2.GaussianBlur(image, (0, 0), s["blur"]), tuple(s["fax_size"]), interpolation=cv2.INTER_AREA)
    black = image.astype(np.float32) + rng.normal(0, s["noise"], image.shape) <= s["threshold"]
    out = np.where(black, 0, 255).astype(np.uint8)
    dots = rng.random(image.shape)
    out[dots < s["speckle"] / 2] = 0
    out[dots > 1 - s["speckle"] / 2] = 255
    return out


def save(image, condition, stem):
    """Random name, no metadata."""
    if condition == "moderate":
        path = stem.with_suffix(".jpg")
        cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, CONFIG["conditions"]["moderate"]["jpeg_quality"]])
    else:
        path = stem.with_suffix(".png")
        cv2.imwrite(str(path), image, [cv2.IMWRITE_PNG_BILEVEL, 1] if condition == "poor" else [])
    return path


# ---------- Dataset ----------
def plan(split, rng):
    """(layout, missing field or None, signed) for every referral in the split."""
    rows = []
    for layout, n in CONFIG["split"][split].items():
        gaps = CONFIG["referrals_missing_one_field"][split][layout]
        for i in range(n):
            rows.append([layout, pick(rng, CONFIG["optional_fields"]) if i < gaps else None])
    signed = rng.permutation([i % 2 == 0 for i in range(len(rows))])
    return [(a, b, bool(s)) for (a, b), s in zip(rows, signed)]


def build(split, out):
    """Writes images/<split>/ and returns (answer rows, manifest rows)."""
    rng = np.random.default_rng(CONFIG["seeds"][split])
    folder = out / "images" / split
    folder.mkdir(parents=True, exist_ok=True)
    answers, manifest = [], []
    prefix = {"development": "D", "held_out": "T"}[split]
    for i, (layout, missing, signed) in enumerate(plan(split, rng), 1):
        referral = f"{prefix}{i:02d}"
        truth, printed, extra = make_values(rng, missing)
        image, labels, new = draw_form(rng, layout, printed, extra, signed)
        for f in FIELDS:
            answers.append({"referral": referral, "field": f, "answer": truth[f], "printed": printed[f],
                            "label": labels[f], "new_wording": int(new[f])})
        answers.append({"referral": referral, "field": "signature", "answer": "signed" if signed else "unsigned",
                        "printed": "", "label": labels["signature"], "new_wording": int(new["signature"])})
        for condition in CONFIG["conditions"]:
            name = "".join(pick(rng, "0123456789abcdef") for _ in range(12))
            path = save(scan(image, condition, rng), condition, folder / name)
            manifest.append({"image": path.name, "split": split, "referral": referral, "layout": layout,
                             "condition": condition, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return answers, manifest


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    split = sys.argv[1]
    data = HERE / "data"
    answers, manifest = build(split, data)
    write_csv(data / f"answers_{split}.csv", answers)
    write_csv(data / f"manifest_{split}.csv", manifest)
    print(f"{split}: {len(manifest) // 3} referrals, {len(manifest)} images")

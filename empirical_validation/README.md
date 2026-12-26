# Empirical validation

Tests Version 2's automation advice against the mistakes of a real extraction pipeline. Read [REPORT.md](REPORT.md) for the findings and [PREREGISTRATION.md](PREREGISTRATION.md) for the rules set in advance. Version 2 in the parent folder is unchanged.

Everything on the forms is fictional. Dollar figures are simulations. This project is not affiliated with Tennr.

## Reproduce

Developed on Ubuntu 24.04 with Python 3.13. `FROZEN.json` lists the versions, and hashes of the fonts, OCR model and code.

```
sudo apt-get install tesseract-ocr fonts-liberation fonts-dejavu-core fonts-freefont-ttf   # Tesseract 5.3.4
pip install -r requirements.txt
cd empirical_validation
python make_dataset.py development          # the images are already saved; this rebuilds the same files
python make_dataset.py held_out
python extract.py development tesseract     # repeat with rapidocr
python extract.py held_out tesseract        # repeat with rapidocr
python evaluate.py development
python evaluate.py held_out
python policies.py
python explore.py                           # follow-up written after seeing the results
python funsd.py                             # optional: downloads FUNSD, which has its own license
python charts.py
python -m pytest -q tests                   # from the parent folder, `pytest tests` runs the original 40
```

I reread 24 held-out images and Tesseract gave identical predictions. Another version may read some characters differently.

## Files

| Path | What it holds |
|---|---|
| `config.json` | Seeds, split, scan settings and scan mix |
| `make_dataset.py` | Layouts, answers and scan damage |
| `extract.py` | Straightening, OCR, label and value search, ink check |
| `evaluate.py` | Matching rules, accuracy, intervals, H1 to H3 |
| `policies.py` | Costs using Version 2's `economics.py`, H4 and H5 |
| `explore.py` | Causes of mistakes and other unregistered checks |
| `funsd.py` | Outside check on public forms |
| `FROZEN.json` | Hashes recorded before the held-out forms existed |
| `data/` | Images, answers and manifests |
| `outputs/` | Raw OCR words and predictions for each engine |
| `results/` | Tables, summaries and charts |

FUNSD images and annotations are not included. Dataset: G. Jaume, H. K. Ekenel and J.-P. Thiran, "FUNSD: A Dataset for Form Understanding in Noisy Scanned Documents", 2019.

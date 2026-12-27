# Empirical validation

Tests Version 2's automation advice against the mistakes of a real extraction pipeline. Read [REPORT.md](REPORT.md) for the findings and [PREREGISTRATION.md](PREREGISTRATION.md) for the rules set in advance. Version 2 is the cost model in the parent folder, and this study didn't change it. For a short summary of the whole project, see the [main README](../README.md).

Everything on the forms is fictional. Dollar figures are simulations. Findings describe the simple extraction pipeline tested here. This project is not affiliated with Tennr.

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
python sensitivity.py                       # post hoc review of the hypothesis tests
python funsd.py                             # optional: downloads FUNSD, which has its own license
python charts.py
python -m pytest -q tests                   # from the parent folder, `pytest tests` runs the cost model's 42
```

I rebuilt everything from a fresh copy in a new Python environment on the same system. Predictions, results and charts matched exactly for both engines. Only processing times differed. Another version may read some characters differently.

## Corrections before release

- The saved tables in `results/development/` came from an earlier run than the saved development predictions. They were regenerated. For RapidOCR this changed 609 of 648 right readings to 630. For Tesseract only the rounding of confidence scores changed. Policies were always computed from the final predictions, so no held-out result, cost or hypothesis changed.
- The registered H2 test treated a form's three scans as independent. The report keeps that result, adds a post hoc sensitivity analysis, and classifies H2 as inconclusive.
- The same review found that H3's p-value is unreliable, so H3 is reported as descriptive evidence of clustering in this sample. It also found that H4's lower modeled cost came mostly from one layout, so H4 is not reported as an established saving.
- One policy cost in the report was rounded wrongly, $16.95 instead of $16.94.

## Files

| Path | What it holds |
|---|---|
| `config.json` | Seeds, split, scan settings and scan mix |
| `make_dataset.py` | Layouts, answers and scan damage |
| `extract.py` | Straightening, OCR, label and value search, ink check |
| `evaluate.py` | Matching rules, accuracy, intervals, H1 to H3 |
| `policies.py` | Costs using Version 2's `economics.py`, H4 and H5 |
| `explore.py` | Patterns in the mistakes and other unregistered checks |
| `sensitivity.py` | Post hoc review of the hypothesis tests, including the H2 sensitivity analysis |
| `funsd.py` | Outside check on public forms |
| `FROZEN.json` | Hashes recorded before the held-out forms existed |
| `data/` | Images, answers and manifests |
| `outputs/` | Raw OCR words and predictions for each engine |
| `results/` | Tables, summaries and charts |

FUNSD is licensed for non-commercial, research and educational use, and its images remain under copyright. No FUNSD images, annotations or text are included, only total scores. The MIT license in the parent folder does not cover FUNSD. Dataset: G. Jaume, H. K. Ekenel and J.-P. Thiran, "FUNSD: A Dataset for Form Understanding in Noisy Scanned Documents", 2019.

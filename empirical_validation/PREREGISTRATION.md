# Preregistration

Written on December 26, 2026, before the extractor and before any held-out form existed. Git history shows the order. The design was approved by the project owner the same day.

## Setup

- 60 fictional referrals: 24 for development (layouts A to D) and 36 held out (16 on A to D, 20 on unseen layouts E to H).
- Each referral has a clean, moderate and poor scan. All settings are in `config.json`.
- The nine text fields count towards accuracy. Signature status is separate and exploratory.
- Main engine: Tesseract. Comparison engine: RapidOCR, feeding the same parser.
- The extractor may only know label wording listed as `KNOWN` in `make_dataset.py`. About half of the labels on unseen layouts use wording it has never seen. That share is my choice, so results on unseen layouts are also split by known and new wording.

## Matching rules

| Field | A prediction is right when |
|---|---|
| Patient name, Practitioner | the words match, ignoring case, punctuation, titles (Dr, MD, NP, DO, PA) and "Last, First" order |
| Date of birth, Order date | it is the same calendar date, read month first |
| Member ID | it matches after removing spaces and hyphens and ignoring case |
| Payer, Item ordered | the words match, ignoring case, punctuation and extra spaces |
| Quantity | it is the same whole number |
| Diagnosis code | it matches after removing dots and spaces and ignoring case |

- Character swaps such as O for 0 are never forgiven. A missing space between words is a mistake. A result that ignores all spaces is reported as a side check.
- Exact match also requires the same characters as printed.
- Each reading is one of: correct value, wrong value, missed value (blank but a value was printed), correct blank, or false value (filled in but nothing was printed). The first and fourth are right.
- A failed extraction counts as nine blanks and is also reported as a failure.
- A referral is complete when all nine readings are right.

## Hypotheses

Main tests use held-out referrals and Tesseract. Intervals resample whole referrals 10,000 times. The five p-values are adjusted with Holm's method, and a hypothesis is supported only if its interval excludes zero (H1, H3, H4, H5) and its adjusted p-value is under 0.05.

| | Hypothesis | Test |
|---|---|---|
| H1 | Poor scans are read less accurately than clean ones | Paired clean minus poor accuracy. Expected by design, so the size matters more than the result |
| H2 | Errors differ by field | Variance of field error rates, compared with shuffling field labels within each image |
| H3 | Errors cluster in documents | Complete-referral accuracy minus the product of the nine field accuracies, within moderate and within poor. The smaller p-value is doubled |
| H4 | Quality-aware review is cheaper | Cost of the best non-quality policy chosen on development data, minus the quality-aware policy |
| H5 | Version 2's advice changes | Cost of the single 97% bar, minus the best non-quality policy chosen on development data |

Anything short of support is called inconclusive. All other results are exploratory.

## Policies

Costs use Version 2's corrected formula and baseline prices, unchanged. Accuracy and costs are weighted to a 70/22/8 clean, moderate and poor mix, which is an assumption.

- **Check everything.** Staff check all nine fields.
- **One bar** at 90%, 95%, 97% or 99%. A field is automated when its development accuracy meets the bar.
- **Version 2's separate bars.** 95% for Patient name and 97% for the rest.
- **One bar with chosen fields.** A 90% bar, automating only fields that cost less that way on development data.
- **Quality-aware.** If a referral's mean OCR confidence is below a cut-off, staff check all of it. Otherwise fields follow the chosen-fields rule, using accuracy among development referrals above the cut-off. The cut-off is the one with the lowest development cost.
- **Known scan quality.** Fields are chosen separately for each true scan condition. An upper limit, not a usable policy.

A mistake costs the same whether it is a wrong value or a blank, as in Version 2. A side check sends blanks to staff instead.

## Stopping rules

- At most two rounds of parser fixes on development forms after the first working version. Stop if clean development accuracy is still below 80%.
- Stop if every development field is above 99% or below 50% in every condition.
- After the freeze, the held-out set is run once. If a bug forces another run, both are kept and reported.
- FUNSD test forms are run once, after the freeze. Their scores never enter the cost comparison.

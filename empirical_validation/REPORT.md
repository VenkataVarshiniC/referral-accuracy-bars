# What happens to the policy advice when real extraction errors replace assumed ones?

**Short answer.** Version 2 assumed every field is read right 90% to 99.9% of the time. A real extraction pipeline did reach 95% on form layouts it had been built on. On layouts it had never seen, accuracy fell to 49%. The cause was unfamiliar label wording, not poor scans.

Every policy that automated fields passed its accuracy check on development forms, then failed on new ones. Under Version 2's cost rules, one 97% bar would cost **$18.41** per referral (95% interval $12.55 to $24.62), against **$2.23** for staff checking everything.

The result turns on how blanks are handled. 89% of the mistakes were blanks, which staff can see. If blanks go to staff instead of counting as hidden mistakes, the same 97% bar costs **$1.71** ($1.19 to $2.30).

These costs are simulations. They combine measured extraction errors with made-up prices, and they depend on how many unfamiliar forms I chose to include.

## Three kinds of evidence

| Evidence | Source | What it supports |
|---|---|---|
| Public product facts | [Tennr's December 2026 post](https://www.tennr.com/resources/tennr-product-updates-december-2026) | Customers choose fields to automate and a 90%, 95%, 97% or 99% accuracy bar |
| Measured here | Tesseract and RapidOCR on 60 fictional referrals, plus 50 public scanned forms | How this small pipeline fails |
| Assumed | Version 2's prices, fix times, denial chances, staff errors and scan mix | Every dollar figure |

This is an independent project. It is not affiliated with or endorsed by Tennr. The pipeline is a simple one I built. It is not Tennr's technology, and nothing here measures Tennr's accuracy, denials, costs or savings.

## What was tested

- 60 fictional referrals, each with a clean, moderate and poor (fax) scan: 180 images and nine text fields.
- 24 referrals on four layouts were used to build the extractor.
- 36 were held out: 16 on those same four layouts, and 20 on four new layouts. About half the labels on the new layouts used wording the extractor had never seen, such as "Prescriber" for "Ordering physician".
- The hypotheses, scoring rules, extractor and policies were committed before the held-out forms were generated. The held-out forms were run once. No image failed to process.

Results below are for Tesseract, the main engine. RapidOCR gave the same overall picture.

## Accuracy

![Accuracy by layout, wording and scan](results/charts/accuracy.png)

| Held-out readings | Right | Accuracy | 95% interval |
|---|---|---|---|
| All | 674 of 972 | 69.3% | 59.9% to 78.3% |
| Layouts used in development | 410 of 432 | 94.9% | 92.1% to 97.5% |
| New layouts | 264 of 540 | 48.9% | 39.4% to 58.7% |
| New layouts, familiar wording | 234 of 255 | 91.8% | 85.6% to 96.4% |
| New layouts, unfamiliar wording | 30 of 285 | 10.5% | 5.4% to 16.9% |

- **The new layouts themselves were not the main problem.** With familiar wording, accuracy on them was 92%.
- **Scan quality mattered less.** Accuracy was 71.3% on clean, 71.9% on moderate and 64.8% on poor scans (324 readings each).
- **RapidOCR** got 656 of 972 right (67.5%), with 416 of 432 on familiar layouts and 240 of 540 on new ones.
- **Exact matches** were 671 of 972, so the matching rules changed little.

**By field, all held-out scans (108 readings each)**

| Field | Right | Accuracy | Referrals with unfamiliar wording, of 20 on new layouts |
|---|---|---|---|
| Date of birth | 87 | 80.6% | 11 |
| Diagnosis code | 84 | 77.8% | 11 |
| Payer | 80 | 74.1% | 10 |
| Member ID | 77 | 71.3% | 10 |
| Order date | 76 | 70.4% | 10 |
| Item ordered | 73 | 67.6% | 8 |
| Patient name | 71 | 65.7% | 9 |
| Quantity | 67 | 62.0% | 12 |
| Practitioner | 59 | 54.6% | 14 |

Practitioner is last partly because it happened to draw unfamiliar wording most often. This table should not be read as a ranking of which fields are hard. Results for each field and scan are in `results/held_out/`.

## Whole referrals

| Scan | All nine fields right | Expected if errors were unrelated |
|---|---|---|
| Clean | 12 of 36 (33%) | 4.5% |
| Moderate | 14 of 36 (39%) | 4.9% |
| Poor | 6 of 36 (17%) | 1.8% |

Errors look heavily clustered, but a follow-up check shows why. Every complete referral was on a familiar layout, and none of the 60 scans on new layouts was complete. Within familiar layouts, observed and expected results were close: 75% against 67% on clean scans, 88% against 88% on moderate, and 38% against 39% on poor.

So errors gathered in **unfamiliar forms**, not in **poor scans**. This matters for Version 2's finding that ten fields at 95% leave about 40 in 100 referrals with a mistake. That figure assumes unrelated errors. It held up roughly for familiar forms, but an average taken over familiar and unfamiliar forms together describes neither.

## Why mistakes happened

298 of 972 held-out readings were wrong.

| Cause | Mistakes | Printed value was in the OCR text |
|---|---|---|
| Label wording not known, left blank | 243 | 222 |
| Label or value not found, left blank | 21 | 18 |
| Text taken from the wrong place | 19 | 16 |
| Characters misread or value cut short | 15 | 0 |

In 256 of 298 mistakes, OCR had read the value correctly. The pipeline could not tell what the value was for. All 36 readings where nothing was printed were correctly left blank.

![Three failure examples](results/charts/failure_examples.png)

**OCR confidence** did not work as a probability of being right. Among values Tesseract filled in, those with confidence under 0.60 were right 16 times in 18, and those above 0.95 were right 385 times in 401. It says nothing about a label the extractor failed to recognise.

**Signature check (exploratory).** The check looks for ink beside a signature label. Where it found the label, it was right on all 75 scans. It could not find the label on 33 of 108 scans, 21 signed and 12 unsigned, all because of unfamiliar wording. No signed form was called unsigned and no unsigned form was called signed. The marks were drawn by my own code, so this says little about real signatures and nothing about whether one is genuine.

## Policies

Fields were chosen using development forms, then costed on held-out forms. Prices are Version 2's baseline. Scans are weighted 70% clean, 22% moderate and 8% poor, which is also an assumption.

| Policy | Cost per referral | 95% interval | Fields automated | Staff checks per referral | Mistakes in automated readings |
|---|---|---|---|---|---|
| Check everything | $2.23 | fixed | 0% | 9.0 | none automated |
| One 90% bar | $21.02 | $14.53 to $27.93 | 100% | 0.0 | 298 of 972 |
| One 95% bar | $21.02 | $14.53 to $27.93 | 100% | 0.0 | 298 of 972 |
| One 97% bar | $18.41 | $12.55 to $24.62 | 89% | 1.0 | 263 of 864 |
| One 99% bar | $16.37 | $11.32 to $21.68 | 78% | 2.0 | 239 of 756 |
| Version 2's separate bars | $18.41 | $12.55 to $24.62 | 89% | 1.0 | 263 of 864 |
| One bar, chosen fields | $18.41 | $12.55 to $24.62 | 89% | 1.0 | 263 of 864 |
| Quality-aware | $14.38 | $8.94 to $20.32 | 76% | 2.2 | 171 of 656 |
| Known scan quality (upper limit) | $16.95 | $11.61 to $22.60 | 82% | 1.6 | 194 of 648 |

![Policy costs under two rules for blanks](results/charts/policy_costs.png)

- **A high bar did not help.** On development forms, eight of nine fields met 97% and seven met 99%. None reached 90% on the held-out forms. The bar was checked on forms like the ones the extractor was built on.
- **Separate bars made no difference.** Version 2's separate bars and the single 97% bar automated the same eight fields, so the saving was zero.
- **Blanks decide the outcome.** With blanks sent to staff, the 97% bar cost $0.52 less than checking everything, but the interval runs from $0.07 more to $1.04 less. That is not settled.
- **On familiar layouts alone,** the 97% bar cost $1.98 ($0.63 to $3.92), too uncertain to separate from $2.23.
- **Other prices and scan mixes** did not change the order. Under the main rule, checking everything stayed cheapest in all seven alternatives. RapidOCR agreed.

**Assumed and measured, on the same nine fields**

| | Version 2 assumption | Development forms | Held out, familiar layouts | Held out, all |
|---|---|---|---|---|
| Typical field accuracy | 90% to 99.9% | 95% to 100% | about 96% | 57% to 84% |
| Cost of one 97% bar | $1.91 | not used | $1.98 | $18.41 |
| Gain from separate bars | 0.7 cents | not used | none | none |

Accuracies here are weighted to the 70/22/8 scan mix.

## Hypotheses

| Hypothesis | Result | Estimate | What it really means |
|---|---|---|---|
| H1 Poor scans are less accurate | Supported | 6.5 points lower than clean (3.4 to 9.9) | Expected, and small next to the wording effect |
| H2 Errors differ by field | Supported | adjusted p = 0.0005 | Partly due to which fields drew unfamiliar wording |
| H3 Errors cluster in documents | Passed its test, but not for the reason stated | 34 points above independence on moderate scans (21 to 44) | They cluster in unfamiliar forms. Within familiar layouts there was no clear clustering |
| H4 Quality-aware review is cheaper | Passed with Tesseract, not RapidOCR | $4.04 saved ($1.34 to $7.54) | Still cost over six times as much as checking everything, and the gain disappears if blanks go to staff |
| H5 Version 2's advice changes | Inconclusive | $0.00 | Development data also picked the 97% bar, so the test compared that policy with itself |

H5 was badly designed. I should have compared the 97% bar with checking everything. That comparison is clear in the policy table, but it was not the registered test.

H4 also needs care. The confidence cut-off sent 16 of 36 poor scans to staff, but also 12 of the 15 scans on one new layout. Some of its gain came from catching an unfamiliar form by luck.

## Outside check: FUNSD

[FUNSD](https://guillaumejaume.github.io/FUNSD/) is a public set of real scanned forms. I ran both engines once on its 50 official test forms, and gave the pipeline the exact question wording. These scores are separate from the referral study and never enter the costs.

| | Tesseract | RapidOCR |
|---|---|---|
| Words read | 7,187 of 8,726 (82%) | 7,793 of 8,726 (89%) |
| Question found on the page | 410 of 489 (84%) | 406 of 489 (83%) |
| Right answer returned, exact | 143 of 489 (29%) | 162 of 489 (33%) |
| Right answer returned, close | 195 of 489 (40%) | 190 of 489 (39%) |

It points the same way on forms I did not design: reading words was easier than connecting them. It also shows that knowing the wording is not enough on real layouts, so the 92% above is probably optimistic. FUNSD's forms are old tobacco industry documents, and its annotations [contain known errors](https://arxiv.org/pdf/2010.05322).

## What this changes

1. **Version 2's advice depends on where accuracy was measured.** One 97% bar may still be reasonable, but only if the accuracy comes from the kinds of forms that will arrive.
2. **Check accuracy by sender or form type, not only by field.** A field average hid the difference between 95% and 49%.
3. **Send blanks to staff.** In this study that mattered far more than which bar was chosen.
4. **Unfamiliar forms are a better reason for review than poor scans.** A useful next rule would flag forms with labels the system does not recognise.

These are suggestions from a small experiment, not advice about any company's product.

## Limits

- **I chose the share of unfamiliar wording.** Half the labels on new layouts were new, and over half the held-out forms were new layouts. A different share would move the $18.41 a lot. The direction is informative, but the size is not a forecast.
- **One author made the forms and the extractor.** I wrote the layouts first and held four back, but I knew what they looked like.
- **The extractor is basic.** It uses a fixed list of label wording. A modern document model would probably handle "Prescriber" without trouble.
- **The sample is small.** There are 36 held-out referrals and eight layouts. No field can be shown to meet 97% or 99% from this.
- **The forms are tidy.** They have no handwriting, stamps, multiple pages or crossed-out text.
- **Prices are still assumptions.** The study tested none of them.

## Testing this with real operations

1. Take a random sample of real incoming documents, grouped by sender and form type.
2. Have two people record the right values without seeing the system's output.
3. Report accuracy by field within each group, and count blanks and wrong values separately.
4. Set bars on one period and check them on the next, including senders not seen before.
5. Measure check time, fix time and denials directly to replace the assumed prices.

## How the project got here

Version 1 costed ten fields and set bars from made-up accuracies. Version 2 corrected the cost formula and found that separate bars saved only 2.1 cents. Its largest limit was that nothing had been measured. This study measured one part, extraction errors, and found that the choice between bars matters less than whether the accuracy behind the bar applies to the next form.

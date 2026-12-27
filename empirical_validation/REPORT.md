# What happens to the policy advice when real extraction errors replace assumed ones?

**Short answer.** Version 2 assumed every field is read right 90% to 99.9% of the time. A real extraction pipeline did reach 95% on form layouts it had been built on. On layouts it had never seen, accuracy fell to 49%. Most of the lost accuracy was on labels whose wording the extractor had not seen. Poor scans were associated with a smaller drop.

Fields were automated when their observed accuracy on 24 development referrals met the bar. That is not statistical proof that they meet it. On held-out forms, none of those fields reached 90%. Under Version 2's cost rules, one 97% bar would cost **$18.41** per referral (95% interval $12.55 to $24.62), against **$2.23** for staff checking everything.

The modeled cost depends heavily on how blanks are handled. 89% of the mistakes were blanks, which staff can see. If blanks go to staff instead of counting as hidden mistakes, the same 97% bar costs **$1.71** ($1.19 to $2.30).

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
- The hypotheses, scoring rules, extractor and policies were committed before the held-out forms were generated. The held-out forms were run once for the results. A later rebuild, to check that the results could be reproduced, gave the same predictions. No image failed to process.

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

Wording was assigned at random for each label on the new layouts, but only this extractor, with its fixed list of wording, was tested. The gap describes this pipeline. It is not an estimate for other systems.

- **Familiar wording on new layouts:** accuracy was 92%, close to the 95% on development layouts.
- **Unfamiliar wording:** accuracy was 11%. Of the 30 right readings, 6 were fields with nothing printed that were correctly left blank.
- **Scan quality:** the difference was smaller. Accuracy was 71.3% on clean, 71.9% on moderate and 64.8% on poor scans (324 readings each).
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

Practitioner had the lowest accuracy and also drew unfamiliar wording most often. The study cannot separate the two, so this is not a ranking of which fields are hard. Results for each field and scan are in `results/held_out/`.

## Whole referrals

| Scan | All nine fields right | Expected if errors were unrelated |
|---|---|---|
| Clean | 12 of 36 (33%) | 4.5% |
| Moderate | 14 of 36 (39%) | 4.9% |
| Poor | 6 of 36 (17%) | 1.8% |

Errors look heavily clustered. A follow-up check, not registered in advance, shows where. Every complete referral was on a familiar layout, and none of the 60 scans on new layouts was complete. Within familiar layouts, observed and expected results were close: 75% against 67% on clean scans, 88% against 88% on moderate, and 38% against 39% on poor.

In this study, errors were concentrated in **forms from new layouts**, with no clear clustering within familiar layouts, including on poor scans. With 16 familiar-layout referrals, modest clustering could be missed. This matters for Version 2's finding that ten fields at 95% leave about 40 in 100 referrals with a mistake. That figure assumes unrelated errors. It held up roughly for familiar forms, but an average taken over familiar and unfamiliar forms together describes neither.

## What the mistakes looked like

298 of 972 held-out readings were wrong. Each was sorted by what was observed, using fixed rules in `explore.py`.

| Pattern | Mistakes | Printed value appeared in the OCR text |
|---|---|---|
| Label wording not in the extractor's list, left blank | 243 | 222 |
| Label or value not found, left blank | 21 | 18 |
| Text taken from the wrong place | 19 | 16 |
| Characters misread or value cut short | 15 | 0 |

In 256 of 298 mistakes, the printed value appeared somewhere in the OCR text. This suggests that finding the right value was the more common difficulty, not reading it. The check ignores position, so a short value such as a quantity could match by chance. 41 of the 256 are quantities. All 36 readings where nothing was printed were correctly left blank.

![Three failure examples](results/charts/failure_examples.png)

**OCR confidence** did not work as a probability of being right. Among values Tesseract filled in, those with confidence under 0.60 were right 16 times in 18, and those above 0.95 were right 385 times in 401. A blank has no confidence score, so this check does not cover values the extractor failed to find.

**Signature check (exploratory).** The check looks for ink beside a signature label. Where it found the label, it was right on all 75 scans. It did not find the label on 33 of 108 scans, 21 signed and 12 unsigned. All 33 used wording that was not in its list. No signed form was called unsigned and no unsigned form was called signed. The marks were drawn by my own code, so this says little about real signatures and nothing about whether one is genuine.

## Policies

Fields were chosen using development forms, then costed on held-out forms. A field met a bar when its **observed** development accuracy, weighted to the scan mix, was at or above it. No lower confidence bound was required. With only 24 development referrals, even a field that was right every time would have a one-sided 95% lower bound of about 88%, so no field was shown to meet 90% or higher. Prices are Version 2's baseline. Scans are weighted 70% clean, 22% moderate and 8% poor, which is also an assumption.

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
| Known scan quality (upper limit) | $16.94 | $11.61 to $22.60 | 82% | 1.6 | 194 of 648 |

![Policy costs under two rules for blanks](results/charts/policy_costs.png)

- **Passing a bar on development forms did not carry over.** Eight of nine fields had observed development accuracy of at least 97%, and seven had at least 99%. None reached 90% on the held-out forms. The bars were checked on the same forms the extractor was built on.
- **Separate bars made no difference.** Version 2's separate bars and the single 97% bar automated the same eight fields, so the saving was zero.
- **The treatment of blanks changed the ranking.** With blanks sent to staff, the 97% bar cost $0.52 less than checking everything, but the interval runs from $0.07 more to $1.04 less. That is not settled.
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

The registered results come from the tests fixed before the held-out forms existed. The last column comes from a **post hoc** review of those tests, done after the results were known.

| Hypothesis | Registered result | Estimate | After review |
|---|---|---|---|
| H1 Poor scans are less accurate | Supported | 6.5 points lower than clean (3.4 to 9.9) | Unchanged. Expected by design, and smaller than the gap between familiar and unfamiliar wording |
| H2 Errors differ by field | Supported, adjusted p = 0.0005 | 55% to 81% accuracy across fields | **Inconclusive.** The registered test is not valid for repeated scans |
| H3 Errors cluster in documents | Supported | 34 points above independence on moderate scans (21 to 44) | **Descriptive evidence of clustering in the tested sample.** The registered p-value is unreliable. Complete forms were concentrated on familiar layouts, with no clear clustering within them, so this does not show that poor scans were the source |
| H4 Quality-aware review is cheaper | Supported with Tesseract, the main engine. Not with RapidOCR | $4.04 lower modeled cost in this sample ($1.34 to $7.54) | **Not a statistically established saving.** The registered p-value is too optimistic, and one new layout supplied 82% of the difference. The policy still cost over six times as much as checking everything, and the difference disappears if blanks go to staff |
| H5 Version 2's advice changes | Inconclusive | $0.00 | Unchanged. Development data also picked the 97% bar, so the test compared that policy with itself |

### H2: why the registered result does not stand

**The flaw.** The test measures how much error rates vary across the nine fields, then shuffles the field labels to see how much variation chance would give. It shuffled each scan separately, which treats a form's three scans as unrelated. They are not. Of the 119 field values misread on any scan, 87 were misread on all three. In simulated data with no field difference, the registered test found one 66% of the time, instead of 5%.

**Post hoc sensitivity analysis.** The statistic is the same, but each referral gets one shuffle, applied to all three of its scans.

| | Registered test | Scans kept together (post hoc) |
|---|---|---|
| Statistic, variance of field error rates | 0.00567 | 0.00567 |
| Tesseract p-value | 0.0001 | 0.062 |
| Adjusted for five hypotheses | 0.0005 | 0.125, if it replaced the registered test |
| RapidOCR p-value, unadjusted | 0.0001 | 0.020 |
| False alarms at 5%, Tesseract data | 66% | 5% |

**What it assumes, and where that is weak.** The shuffle is fair only if, with no field difference, the nine labels in a referral could be swapped freely.

- **Unfamiliar wording.** Each label on a new layout had the same 50% chance of new wording, so no field was favoured by design. The draw was still uneven, from 8 referrals for Item ordered to 14 for Practitioner. The test cannot separate a hard field from an unlucky draw.
- **Shared layouts.** Referrals on one layout put a field in the same place, so they are not fully independent. In a simulation where each layout has its own hard fields, false alarms rose to 9%. The 0.062 may therefore be too low.
- **Field characteristics.** Fields differ in format and length. Only five could be blank, and all 36 blank readings were scored right. A small p-value would show that fields are not interchangeable, not that one is harder to read.

**Classification: inconclusive.** The registered result is invalid, the corrected one does not reach 0.05, and its assumptions are only partly met. The field table above is descriptive. This study does not show that some fields are harder than others, or that they are equal.

### Review of the other tests

The other p-values come from resampling the observed data, not from data in which the hypothesis is false. I simulated such data to see how often each test gives a false alarm at 5%.

| Test, Tesseract | Referrals independent | Referrals share layouts |
|---|---|---|
| H1 | 7% | 10% |
| H3 | 56%, but 0.05% in the direction of clustering | not simulated |
| H4 | 9% | 36% |

- **H1.** Slightly too many false alarms, and 29% for RapidOCR when layouts are shared. The interval resampled by layout, 3.2 to 10.3 points, also excludes zero.
- **H3.** The p-value is unreliable. When few forms are complete, it often reports the opposite of clustering. What remains is descriptive: the observed gap was 34 points, and the largest in 2,000 simulated datasets with unrelated fields was 12. The simulation was run after the results were known and reuses this sample, so it does not show that clustering would appear on other forms or layouts.
- **H4.** The p-value and interval are too optimistic, because the difference is so uneven across layouts. The registered result is kept as a record. It does not establish a saving, here or on other forms.
- **H5.** Every difference is exactly zero, so there is nothing to test.

These checks are in `sensitivity.py` and `sensitivity.json`. They change no registered result.

### Reading H5 and H4

H5 stays as registered, and its result is inconclusive. The test could only find a change if development data picked a different policy, and it did not. The policy table shows how the 97% bar compares with checking everything, but that comparison was not registered and does not change the H5 result.

H4 also needs care. The confidence cut-off sent 16 of 36 poor scans to staff, but also 12 of the 15 scans on one new layout. So the lower modeled cost cannot be credited to scan quality alone.

## How uncertainty was measured

| Item | Method |
|---|---|
| Accuracy, whole-referral, cost and cost-difference intervals | Percentile bootstrap: the 2.5th and 97.5th percentiles of 10,000 resamples |
| What is resampled | Whole referrals. A referral's three scans and nine fields always stay together, so its 27 readings are never treated as independent |
| Random seed | 77 (`seeds.statistics` in `config.json`), NumPy's default generator |
| Comparisons (H1, H4, H5) | Paired within each referral |
| p-values for H1, H3, H4 and H5 | Twice the smaller share of resamples on either side of zero. The smallest possible value is 0.0002. See the review of these tests above |
| H2 as registered | 10,000 shuffles of the field labels, done separately within each scan. This wrongly treats a form's three scans as independent |
| H2 sensitivity analysis (post hoc) | 10,000 shuffles of the field labels, one per referral, applied to all three of its scans. Seed 77 |
| False alarm rates (post hoc) | 2,000 simulated datasets with no true difference, built from the held-out results. 500 shuffles or 2,000 resamples in each. Seed 77 |
| Five hypotheses | Holm's adjustment |
| One field in one scan condition (`accuracy_by_field.csv`) | Exact Clopper-Pearson interval. Each referral appears once |
| Development qualification rates | 2,000 resamples of the 24 development referrals, seed 78 |
| FUNSD | 10,000 resamples of whole forms, seed 77 |

**Shared layouts.** The registered unit is the referral. Several referrals share each layout and tend to succeed or fail together, so these intervals are likely too narrow for claims about other layouts. H1 was also resampled by layout, giving 3.2 to 10.3 points.

**Development choices.** The automated fields and the confidence cut-off are held fixed. The intervals do not include the uncertainty in choosing them from 24 referrals.

## Outside check: FUNSD

[FUNSD](https://guillaumejaume.github.io/FUNSD/) is a public set of real scanned forms. I ran both engines once on its 50 official test forms, and gave the pipeline the exact question wording. These scores are separate from the referral study and never enter the costs.

| | Tesseract | RapidOCR |
|---|---|---|
| Words read | 7,187 of 8,726 (82%) | 7,793 of 8,726 (89%) |
| Question found on the page | 410 of 489 (84%) | 406 of 489 (83%) |
| Right answer returned, exact | 143 of 489 (29%) | 162 of 489 (33%) |
| Right answer returned, close | 195 of 489 (40%) | 190 of 489 (39%) |

On these forms too, this pipeline read most words but returned far fewer correct answers. Exact answers were scarce even when it was given the question's wording, so the 92% above should not be expected to carry over to real layouts. FUNSD's forms are old tobacco industry documents, and its annotations [contain known errors](https://arxiv.org/pdf/2010.05322).

## What this suggests

These points apply to the pipeline and forms tested here. They are not advice about any company's product.

1. **For this pipeline, accuracy on development forms was a poor guide to new forms.** Version 2's 97% bar depends on accuracy measured on the kinds of forms that will arrive.
2. **Accuracy by form type was more informative than accuracy by field alone.** The overall average hid the difference between 95% and 49%.
3. **The rule for blanks changed the modeled cost more than the choice of bar did.** Sending blanks to staff is worth testing before fine-tuning bars.
4. **For this pipeline, unfamiliar wording went with more mistakes than poor scans did.** A different extractor, or worse scans, could reverse that.

## Limits

- **I chose the share of unfamiliar wording.** Half the labels on new layouts were new, and over half the held-out forms were new layouts. A different share would move the $18.41 a lot. The direction is informative, but the size is not a forecast.
- **One author made the forms and the extractor.** I wrote the layouts first and held four back, but I knew what they looked like.
- **The extractor is basic.** It uses a fixed list of label wording. Other kinds of extraction system were not tested, so nothing here says how they would perform.
- **The sample is small.** There are 36 held-out referrals and eight layouts. The intervals do not fully reflect that referrals share layouts. No field can be shown to meet 97% or 99% from this.
- **The forms are tidy.** They have no handwriting, stamps, multiple pages or crossed-out text.
- **Prices are still assumptions.** The study tested none of them.

## Testing this with real operations

1. Take a random sample of real incoming documents, grouped by sender and form type.
2. Have two people record the right values without seeing the system's output.
3. Report accuracy by field within each group, and count blanks and wrong values separately.
4. Set bars on one period and check them on the next, including senders not seen before.
5. Measure check time, fix time and denials directly to replace the assumed prices.

## How the project got here

Version 1 costed ten fields and set bars from made-up accuracies. Version 2 corrected the cost formula and found that separate bars saved only 2.1 cents. Its largest limit was that nothing had been measured. This study measured one part, extraction errors, and found that, for this pipeline, accuracy measured on familiar forms did not carry over to new ones.

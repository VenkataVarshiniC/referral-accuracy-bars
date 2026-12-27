# When are separate accuracy bars worth the trouble?

**Research question:** Under what conditions does risk-based, field-specific automation deliver enough incremental economic benefit over a simpler uniform accuracy policy to justify additional operational complexity?

**Answer from the cost model, for the synthetic scenarios tested here:** separate bars saved 1.0% to 5.1% per referral across the four sets of assumptions, using the corrected formula. With my baseline, one 97% bar for every field costs $2.06 per referral and separate bars cost $2.04. That 2.1 cent saving may not justify the extra complexity, and it disappears if separate bars cost more than 2.1 cents per referral to run. These results don't show what would happen with real referrals.

**Then I tested it.** I built a small extraction pipeline and ran it on 36 fictional referrals it hadn't seen. It read 95% of fields correctly on familiar layouts and 49% on new ones. Fields that met a bar on the forms used for development did not reach 90% on the held-out forms, so for this pipeline the 97% bar can't be relied on without testing it on new layouts. [Read the full report](empirical_validation/REPORT.md).

![The top of the dashboard, with two test forms marked up field by field](images/dashboard.png)

This is an independent project. It is not affiliated with or endorsed by Tennr, and it uses no Tennr data. All referrals, accuracy rates and field costs are made up.

## Background

AI can fill in fields on a medical referral without a person checking each one, once a field meets an accuracy bar.

| Known from [Tennr's December 2026 post](https://www.tennr.com/resources/tennr-product-updates-december-2026) | Assumed for this project |
|---|---|
| Customers choose which fields to automate | Every field accuracy, fix time and denial chance |
| The bar can be 90%, 95%, 97% or 99% | How accuracy is spread across fields |
| Tennr suggests starting with low-risk fields | Staff cost, check time and staff mistakes |
| A field pauses if it falls below the chosen level | The pause rule used here (latest 200 checks) |

The post does not confirm that each field can have a different bar. Separate bars are treated here as a hypothetical strategy that extends the "start with low-risk fields" advice.

## How my view changed

1. **First guess:** Payer, Member ID and Practitioner mistakes would cost the most, because the rest of the referral depends on them.
2. **After costing each field:** Signature ($17.80), Diagnosis code ($10.90) and Item ordered ($9.90). A field can matter a lot and still be cheap to fix.
3. **After correcting the model:** Diagnosis code ($10.40), Item ordered ($9.50) and Member ID ($9.05). Signature drops to last, at $3.17, because most of its simulated mistakes are the cheap kind.

The third ranking is fragile too. The gap between second and third is 45 cents.

## The extraction test

| Test readings | Read correctly | 95% interval |
|---|---|---|
| Familiar layouts | 410 of 432 (95%) | 92% to 97% |
| New layouts | 264 of 540 (49%) | 39% to 59% |
| New layouts, familiar labels | 234 of 255 (92%) | 86% to 96% |
| New layouts, unfamiliar labels | 30 of 285 (11%) | 5% to 17% |

**The modeled cost depends on how blanks are handled.** 89% of the mistakes were blank fields. One 97% bar costs $18.41 per referral ($12.55 to $24.62) if nobody notices blanks, and $1.71 ($1.19 to $2.30) if blanks go to staff. Checking everything costs $2.23. These figures combine measured extraction errors with my assumed prices.

**What the test doesn't settle**
- Whether some fields are harder to read than others is inconclusive.
- So is whether the policy advice changes. Development forms also picked the 97% bar, so that test compared the policy with itself.
- Mistakes were clustered in this sample, mainly on new layouts. The p-value for that test is unreliable, so it is reported as a description only.
- Sending low-confidence scans to staff had a lower modeled cost in this sample. It is not an established saving.

The findings apply only to this pipeline and these forms. The code, data and pre-registered hypotheses are in [`empirical_validation/`](empirical_validation/README.md).

## Cost model findings

**Cost per referral**

| Assumptions | Formula | Best single bar | One bar | Separate bars | Saving |
|---|---|---|---|---|---|
| First draft | First | 97% | $2.83 | $2.70 | 12.9¢ (4.6%) |
| First draft | Corrected | 97% | $2.35 | $2.26 | 9.2¢ (3.9%) |
| My baseline | First | 97% | $2.26 | $2.25 | 0.8¢ (0.4%) |
| **My baseline** | **Corrected** | **97%** | **$2.06** | **$2.04** | **2.1¢ (1.0%)** |
| Optimistic | First | 95% | $1.48 | $1.42 | 5.7¢ (3.9%) |
| Optimistic | Corrected | 95% | $1.39 | $1.32 | 7.1¢ (5.1%) |
| Pessimistic | First | 99% | $3.50 | $3.47 | 2.5¢ (0.7%) |
| Pessimistic | Corrected | 97% | $3.08 | $3.02 | 5.6¢ (1.8%) |

The saving is also the most that running separate bars can cost, per referral, before one bar is the better choice.

**Separate bars for my baseline:** 95% for Patient name and Signature, 97% for the other eight.

**In these scenarios, one bar looked like the better choice when**
- mistakes in most fields cost a similar amount, as in my baseline
- checks were quick. At 10 to 20 seconds a check, the baseline saving is 1.0% or less.
- the extra setup, monitoring and explaining would cost more than the saving in the table

**Separate bars looked worth a closer look when**
- mistake costs differed widely between fields. The first-draft inputs range from $1.80 to $26.00.
- checks were slow. At 60 seconds a check, the baseline saving is 23.8¢ (6.2%).

I also ran a grid of 400 fixed cases. Separate bars saved 5% or more in 56 of them, and 47 of those used the first-draft inputs. These counts describe the cases I chose, not how often this happens in practice.

**Did correcting the model change the conclusion?** The ranking changed, but the policy advice did not. One 97% bar is still nearly as good for my baseline, within the model. The extraction test shows how much that depends on accuracy holding up on new forms.

### Two earlier findings that still hold

- **A field bar is not a referral bar.** Ten fields that each just meet 95% leave about 40 in 100 referrals with a mistake, if mistakes are unrelated.
- **A good average can hide bad scans.** In the simulation, date of birth is right 97.4% of the time overall but 87.6% on poor scans.

## Run it

```
pip install -r requirements.txt
python generate.py     # makes 20,000 fake referrals
python analyze.py      # first version's results: results/results.json
python stress.py       # revised model: results/scenarios.json
python build_page.py   # writes index.html
python -m pytest -q tests   # 42 tests; the browser check needs Node.js
```

## Check it yourself

1. Open `index.html` in a browser. "My baseline" with an 8% costly share and the corrected formula should show 2.1 cents, or 1.0%.
2. Work out one cost by hand. Diagnosis code: 90% x 10 minutes x $0.50 = $4.50, plus 5% x $118 = $5.90, which makes $10.40.
3. Set the cost formula to "First version". Signature should show $17.80.
4. Set the costly share to 100% with the corrected formula. Signature should show $16.60 and rank first.
5. Pick each set of assumptions and compare it with the table above.
6. Move "Seconds to check a field" to 60. The saving should rise to 23.8 cents.
7. Change any number, then press Reset.

## Files

| File | What it holds |
|---|---|
| `METHODOLOGY.md` | Formulas, assumptions, stress tests and limits |
| `scenarios/` | Baseline, optimistic and pessimistic inputs, plus the stress-test settings |
| `economics.py` | Costs, ranking and bar choice |
| `stress.py` | Sensitivity tests and tipping points |
| `model.js` | The same calculations for the dashboard |
| `page.template.html`, `build_page.py`, `index.html` | The dashboard |
| `assumptions.csv`, `settings.json`, `generate.py`, `analyze.py`, `sql/` | The first version's inputs and code, unchanged |
| `study_summary.py`, `results/extraction_study.json`, `images/` | The extraction test's figures and two example forms, copied for the dashboard |
| `empirical_validation/` | The extraction test, with its own setup steps and tests |
| `original/` | A frozen copy of the first version's page, README, code and results |
| `tests/` | 17 original tests, plus 25 for the revised model and dashboard |

## Main limits

- Nothing in the cost model is measured. It shows how the trade-off works, not what a real company would save. Only the extraction test measured anything, and only for a small pipeline on fictional forms.
- The $118 denial cost comes from a 2017 study of hospitals. It is not a current figure for Tennr or equipment suppliers.
- Mistakes that escape but don't cause a denial count as free. Lost revenue, wrong deliveries, patient delays and compliance problems are left out because I had no defensible numbers.

`METHODOLOGY.md` has the full list.

---

**Project done by Venkata Varshini Chilukamarri**

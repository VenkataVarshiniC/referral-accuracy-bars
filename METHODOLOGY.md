# Methodology

This page explains the cost model, which the study calls Version 2. Its accuracies are assumed. [The extraction test](empirical_validation/REPORT.md) measured accuracy instead, for one small pipeline on fictional forms, and has its own methods and limits.

## Cost of one mistake

**First version**, kept so the original 30 costs can be reproduced:

`minutes to fix x $0.50 + chance of denial x $118`

It charged correction time on every mistake, even those nobody caught.

**Corrected version:**

`caught share x minutes to fix x $0.50 + escaped share x chance an escaped mistake is denied x $118`

- **Correction** is work done before the claim is sent.
- **Denial rework** is office work after a claim is denied. No work is counted in both.
- **Caught** means a later step found the mistake, such as an eligibility or document check. It does not mean the first staff check of the field, which has its own time and mistake rate.

### Costs under both formulas

| Field | Optimistic, first | Corrected | Baseline, first | Corrected | Pessimistic, first | Corrected |
|---|---|---|---|---|---|---|
| Patient name | $1.68 | $1.63 | $4.54 | $4.44 | $9.58 | $9.28 |
| Date of birth | $3.36 | $3.26 | $7.90 | $7.70 | $13.44 | $12.80 |
| Member ID | $3.86 | $3.71 | $9.40 | $9.05 | $21.66 | $19.86 |
| Payer | $3.86 | $3.71 | $7.72 | $7.42 | $20.16 | $18.72 |
| Practitioner | $3.86 | $3.71 | $8.40 | $8.15 | $19.30 | $17.80 |
| Order date | $2.18 | $2.08 | $8.40 | $8.15 | $19.16 | $17.96 |
| Item ordered | $4.36 | $4.16 | $9.90 | $9.50 | $27.70 | $24.70 |
| Quantity | $2.18 | $2.08 | $8.40 | $8.15 | $14.44 | $13.64 |
| Diagnosis code | $4.86 | $4.61 | $10.90 | $10.40 | $27.70 | $24.70 |
| Signature | $6.04 | $2.30 | $17.80 | $3.17 | $33.60 | $4.21 |

Signature's corrected cost uses the 8% costly share explained below.

## Caught share

The overall denial chance must equal `escaped share x chance an escaped mistake is denied`. My baseline assumes 90% are caught and half of the rest are denied, which gives 5%. That can't produce a denial chance above 5% unless fewer mistakes are caught or more escaped ones are denied.

I used one rule everywhere: **at most 90% are caught, and at most half of escaped mistakes are denied.** So:

`caught share = the smaller of 90% and (1 - 2 x chance of denial)`

This lowers the caught share for the higher denial chances:

| Chance of denial | Up to 5% | 6% | 8% | 10% | 12% | 15% | 20% | 30% |
|---|---|---|---|---|---|---|---|---|
| Caught share | 90% | 88% | 84% | 80% | 76% | 70% | 60% | 40% |

All the pessimistic inputs are above 5%, so all of them are adjusted. The 30% case is only in the first-draft inputs. The code refuses a denial chance larger than the escaped share.

## Signature has two kinds of mistake

| Mistake | Minutes | Caught | Chance of denial | Cost |
|---|---|---|---|---|
| Signed order read as unsigned | 4 | 100% | 0% | $2.00 |
| Unsigned order read as signed | 12 | 80% | 10% | $16.60 |

**Can the 8% of unsigned orders stand in for the share of costly mistakes?** Only under one assumption. The generator misreads signed and unsigned orders at the same rate, so the two shares match by design. The simulated data shows 89 costly mistakes out of 1,030, or 8.6%. A real system could miss missing signatures far more often, so I tested other shares:

| Costly share | Average cost | Rank | Lowest-cost bar | Separate bars save |
|---|---|---|---|---|
| 8% | $3.17 | 10 | 95% | 2.1¢ (1.0%) |
| 25% | $5.65 | 9 | 97% | 0.7¢ (0.3%) |
| 50% | $9.30 | 3 | 97% | 0.7¢ (0.3%) |
| 75% | $12.95 | 1 | 97% | 0.7¢ (0.3%) |
| 100% | $16.60 | 1 | 97% | 0.7¢ (0.3%) |

Signature reaches the top three at about 48%. The best single bar is 97% in every row.

## Choosing a bar

For each field and bar, the model adds three costs: staff checks, staff mistakes, and AI mistakes on automated fields.

- **A bar only decides which fields qualify.** A higher bar does not make the AI more accurate.
- **Coverage is an expected share of fields.** It is the proportion of fields expected to qualify for automation under the synthetic accuracy distribution below. It was not observed, and it is not a proportion of referrals or documents. For example, 29% means that a field with accuracy drawn from that distribution has a 29% chance of meeting the 97% bar. A field is fully automated or fully checked.
- **Field accuracy is assumed to spread evenly from 90% to 99.9%.** The averages are solved exactly, with no random draws.
- Staff cost $30 an hour, take 20 seconds a check and get 1% of fields wrong.

**The bug this replaces.** The first version found each field's break-even accuracy and rounded it up to the next bar. Rounding up can send too many fields to staff. With my baseline and the first formula it cost $2.35 per referral, more than the $2.26 of one 97% bar. The model now prices every bar, and full checking, and takes the cheapest. A test checks that separate bars never cost more than the best single bar.

**Baseline, corrected formula**

| Policy | Cost per referral | Expected share of fields automated |
|---|---|---|
| Check every field | $2.43 | 0% |
| One 90% bar | $3.84 | 100% |
| One 95% bar | $2.19 | 49% |
| One 97% bar | $2.06 | 29% |
| One 99% bar | $2.25 | 9% |
| One bar, chosen fields | $2.06 | 29% |
| Separate bars, old rounding rule | $2.09 | 25% |
| Separate bars, lowest cost | $2.04 | 33% |

"One bar, chosen fields" is closest to what Tennr's post describes. It gives the same result as one 97% bar here because every field is worth automating at 97%.

Separate bars can't lose on these costs because they include the single-bar option. The useful question is how much they save.

## Stress tests

These are fixed "what if" cases. Counts such as 16 of 40 describe the cases I picked and are not probabilities.

**One input at a time.** Moving one field's minutes or denial chance to its optimistic or pessimistic value makes 40 tests. The top three changed in 16 of 40 with the first formula, matching the earlier review. With the corrected formula it is 16 at 8% and 25% costly shares, 18 at 50%, and 17 at 75% and 100%.

**Tipping points.** Value at which a field enters or leaves the top three, with everything else fixed:

| Field | Now | Changes at this denial chance | Or at these minutes |
|---|---|---|---|
| Diagnosis code | in | 3.1% | 5 |
| Item ordered | in | 3.9% | 5 |
| Member ID | in | 4.2% | 5 |
| Payer | out | 5.4% | 9.6 |
| Practitioner, Order date, Quantity | out | 5.8% | 7 |
| Date of birth | out | 6.2% | 7 |
| Patient name | out | 6.9% | 12.2 |
| Signature, 8% costly share | out | never | never |

"Never" covers denial chances up to 50% and times up to 120 minutes for the costly kind of mistake.

**Named cases.** In all five, the best single bar stays at 97% and separate bars save 2.1¢.

| Change | Caught share | Top three |
|---|---|---|
| Member ID denial 5% to 6% | 88% | same fields |
| Payer denial 4% to 6% | 88% | Payer replaces Member ID |
| Diagnosis code denial 5% to 2% | 90% | Item ordered and Member ID, then Practitioner, Order date and Quantity tied |
| Diagnosis code denial 5% to 10% | 80% | same fields |
| Item ordered denial 5% to 8% | 84% | same fields |

**General costs**

| Input | Best single bar | Separate bars save |
|---|---|---|
| Denial cost $25 / $50 | 95% | 3.6¢ (2.4%) / 1.8¢ (1.1%) |
| Denial cost $70 / $118 / $150 / $200 / $300 | 97% | 3.4¢ / 2.1¢ / 1.4¢ / 1.0¢ / 2.2¢ (0.4% to 1.9%) |
| Staff cost $20 / $30 / $40 an hour | 97% | 0.8¢ / 2.1¢ / 3.7¢ (0.5% to 1.5%) |
| Staff cost $60 an hour | 95% | 4.2¢ (1.2%) |
| 10 / 20 seconds a check | 97% | 0.8¢ (0.5%) / 2.1¢ (1.0%) |
| 40 seconds a check | 95% | 8.7¢ (2.9%) |
| 60 seconds a check | 90% | 23.8¢ (6.2%) |
| Staff get 0% / 1% wrong | 97% | 2.4¢ (1.6%) / 2.1¢ (1.0%) |
| Staff get 2% / 3% / 5% wrong | 95% | 1.6¢ / 1.2¢ / 7.2¢ (0.4% to 1.9%) |

**Other accuracy patterns.** Each pattern is a fixed list of ten accuracies in `scenarios/settings.json`.

| Pattern | Best single bar | Separate bars save |
|---|---|---|
| Even spread | 97% | 2.1¢ (1.0%) |
| Most fields near 95% | 97% | 3.1¢ (1.3%) |
| Most fields near 97% | 97% | 5.8¢ (2.8%) |
| Most fields near 99% | 97% | 1.1¢ (1.1%) |
| Costly fields less accurate | 97% | nothing |
| Costly fields more accurate | 97% | nothing |

**Near ties.** Ranks are exact, and equal costs share a rank. Fields within $1 of another are marked "Close" because my inputs aren't precise enough to separate them.

## Example: which signature fix comes first?

This uses the **first formula** and made-up fixes with equal cost and volume.

- Option A cuts correction from 12 minutes to 5: `$2.50 + 10% x denial cost`
- Option B cuts the denial chance from 10% to 5%: `$6.00 + 5% x denial cost`

They break even at a **$70** denial cost. At $118, B is better ($11.90 against $14.30). At $50, A is better ($7.50 against $8.50). Under the corrected formula, with B's caught share rising to 90%, they break even at $68.

## Limits

**Inputs**
- All field inputs are estimates. Seven fields share a 5% denial chance, so fix time alone decides their order.
- The scenarios were built by hand and do not validate the ranking on their own.
- **The $118 denial cost is a historical, illustrative input.** It comes from [coverage of a 2017 Change Healthcare analysis](https://www.healthcarefinancenews.com/news/change-healthcare-analysis-shows-262-billion-medical-claims-initially-denied-meaning-billions) of 724 hospitals and 2016 claims. It is old, covers hospitals rather than equipment suppliers, and the article doesn't make clear whether it applies to each denied claim or each appealed one.

**Costs left out**
- Mistakes that escape without causing a denial are counted as free, which is probably too kind.
- Denied claims that are never paid, wrong or missing deliveries, patient delays and compliance problems have no cost here. I had no defensible numbers. Including them could favor higher bars.
- The cost of running separate bars is not estimated. The model only shows the most it could be.

**Structure**
- Real field accuracy won't follow these patterns, and it changes over time and by scan quality. In the extraction test, accuracy was 95% on familiar layouts and 49% on new ones, far from the 90% to 99.9% assumed here.
- Real systems may automate some documents for a field and not others. This model can't show that.
- Every field appears once per referral, so the ranking is cost per mistake, not total cost.
- Proving a field meets a bar takes many checks. That cost is not in the policy comparison.
- Six of the ten fields follow [Medicare's written order requirements](https://med.noridianmedicare.com/web/jadme/topics/documentation/standard-written-order). The others were added for this project.

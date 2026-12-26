# What an accuracy bar means for a whole referral

AI can fill in fields on a medical referral without a person checking each one, once a field meets an accuracy bar. Tennr's [December 2026 product update](https://www.tennr.com/resources/tennr-product-updates-december-2026) describes bars of 90%, 95%, 97% and 99%. This independent project asks what those numbers mean for the person choosing one. It uses made-up data and does not measure Tennr's product.

## Findings

1. **A field bar is not a referral bar.** Ten fields that each just meet 95% leave about 40 in 100 referrals with a mistake, if mistakes are unrelated. In the bad-scan model it is about 33.
2. **A good average can hide bad scans.** In the simulation, date of birth is right 97.4% of the time overall but 87.6% on poor scans.
3. **The right bar depends on staff accuracy.** With the starting costs, the best single bar falls from 99% when staff make no mistakes to 95% when they get 3% of fields wrong.
4. **High bars take many checks to prove.** A 99% bar needs 299 checks with no mistakes, or about 2,064 if the field is truly 99.5% accurate and you want an 80% chance of proving it.

## Run it

```
pip install -r requirements.txt
python generate.py     # makes 20,000 fake referrals
python analyze.py      # writes results/results.json
python build_page.py   # writes index.html
python -m pytest -q
```

## Files

| File | What it holds |
|---|---|
| `assumptions.csv` | Each field's accuracy, minutes to fix and chance of denial. Change these first. |
| `settings.json` | Bars, scan quality, wages and check rules |
| `generate.py` | Fake referrals and fake AI readings |
| `sql/` | Accuracy by field, by scan quality, and for whole referrals |
| `analyze.py` | The cost, proof and monitoring calculations |
| `tests/` | Checks on the maths and the simulation |

## The one formula to know

Letting AI fill a field wins when its expected mistakes cost less than a person's check plus the person's own mistakes:

`accuracy > 1 - staff mistake rate - (cost of a check / cost of a mistake)`

## Limits

- Every accuracy rate, scan share, fix time and denial chance is an estimate made for this project, not measured data.
- The policy comparison draws field accuracy evenly between 90% and 99.9%. Real fields will differ.
- Proof counts assume each check is independent. Checking many fields from the same bad scan gives less evidence.
- The pause rule (latest 200 checks below the bar) is a guess.
- The $118 denial rework cost comes from a [Becker's headline](https://www.beckershospitalreview.com/finance/denial-rework-costs-providers-roughly-118-per-claim-4-takeaways.html). The full article has not been read yet.
- Six fields follow [Medicare's written order requirements](https://med.noridianmedicare.com/web/jadme/topics/documentation/standard-written-order).

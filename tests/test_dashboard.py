"""The dashboard recalculates in the browser. These checks compare it with Python."""
import itertools
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import build_page
import economics as E
from generate import ROOT

CFG = E.load_config()
RANGE = CFG["accuracy_range"]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")

RUNNER = """
const M = require(process.argv[1]), {cases, cfg} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(c => {
  const cs = M.costs(c.rows, c.econ, cfg, c.share, c.formula);
  return {costs: cs, rank: M.rank(cs, cfg.near_tie_usd), policies: M.policies(cs.map(x => x.total), c.econ, cfg.accuracy_range)};
})));
"""


def cases():
    econs = [E.Economy(), E.Economy(wage=60, denial_cost=50), E.Economy(person_error=0.0, review_seconds=60),
             E.Economy(denial_cost=300, person_error=0.05, review_seconds=10), E.Economy(denial_cost=0, wage=20)]
    return list(itertools.product(E.PRESETS, CFG["signature"]["costly_share_tests"], ("revised", "legacy"), econs))


@needs_node
def test_dashboard_and_python_agree():
    todo = cases()
    payload = {"cfg": CFG, "cases": [{
        "rows": [{"field": f.field, "minutes": f.minutes_to_fix, "denial": f.chance_of_denial}
                 for f in E.load_preset(p).itertuples()],
        "econ": {"wage": e.wage, "denialCost": e.denial_cost, "reviewSeconds": e.review_seconds,
                 "personError": e.person_error, "bars": e.bars}, "share": s, "formula": m} for p, s, m, e in todo]}
    done = subprocess.run(["node", "-e", RUNNER, str(ROOT / "model.js")], input=json.dumps(payload),
                          capture_output=True, text=True, check=True)
    for (preset, share, formula, econ), js in zip(todo, json.loads(done.stdout), strict=True):
        py = E.field_costs(E.load_preset(preset), econ, CFG, share, formula)
        for col in ("correction", "denial", "total"):
            assert [c[col] for c in js["costs"]] == pytest.approx(py[col].tolist(), abs=1e-9)
        ranks = E.rank(py, CFG["near_tie_usd"])
        assert [(r["field"], r["rank"], r["near"]) for r in js["rank"]] == [(r["field"], r["rank"], r["near_ties"]) for r in ranks]
        rows = E.policies(py.total.tolist(), econ, E.EvenSpread(*RANGE))
        assert [(r["policy"], r["bars"]) for r in js["policies"]] == [(r["policy"], r["bars"]) for r in rows]
        for a, b in zip(js["policies"], rows, strict=True):
            for j, p in {"total": "total", "review": "review", "person": "person_mistakes", "ai": "ai_mistakes",
                         "coverage": "coverage", "checks": "checks_per_referral"}.items():
                assert a[j] == pytest.approx(b[p], abs=1e-9)


def test_page_holds_the_current_model_and_results():
    html = (ROOT / "index.html").read_text()
    assert (ROOT / "model.js").read_text() in html
    assert json.dumps(build_page.page_data()) in html


def test_figures_written_into_the_page_text_are_current():
    html = (ROOT / "index.html").read_text()
    econ = E.Economy()
    v = E.verdict(E.policies(E.field_costs(E.load_preset("baseline"), econ, CFG).total.tolist(), econ, E.EvenSpread(*RANGE)))
    assert f"<b>${v['single_cost']:.2f} or ${v['separate_cost']:.2f}</b>" in html
    shares = [E.verdict(E.policies(E.field_costs(E.load_preset(p), econ, CFG).total.tolist(), econ,
                                   E.EvenSpread(*RANGE)))["saving_share"] for p in E.PRESETS]
    assert f"separate bars saved {min(shares):.1%} to {max(shares):.1%}" in html


def test_extraction_study_figures_are_consistent():
    s = json.loads((ROOT / "results/extraction_study.json").read_text())
    by = {a["name"]: a for a in s["accuracy"]}
    for whole, parts in {"New layouts": ("New layouts, familiar labels", "New layouts, unfamiliar labels")}.items():
        for k in ("right", "readings"):
            assert by[whole][k] == sum(by[p][k] for p in parts)
    wrong = sum(by[n]["readings"] - by[n]["right"] for n in ("Familiar layouts", "New layouts"))
    assert wrong == s["mistakes"] == sum(by[n]["readings"] - by[n]["right"] for n in ("Clean scan", "Moderate scan", "Poor scan"))
    assert [sum(m["ok"] for m in s["examples"][n]) for n in ("familiar", "new")] == [9, 5]
    readme = (ROOT / "README.md").read_text()
    for rule in ("hidden", "staff"):
        assert f"${s['costs'][rule][2]['cost']:.2f}" in readme

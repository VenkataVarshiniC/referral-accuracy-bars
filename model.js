// The same calculations as economics.py, for the dashboard. tests/test_dashboard.py checks that they agree.
const Model = (() => {
  const SIG = 'signature_present', MANUAL = null;
  const review = e => e.reviewSeconds / 3600 * e.wage;
  const caughtShare = (p, cfg) => Math.min(cfg.highest_caught_share, 1 - p / cfg.denial_chance_once_escaped_cap);

  // rows: [{field, minutes, denial}] -> adds caught share, correction, denial cost and total per mistake
  function costs(rows, e, cfg, share, formula) {
    return rows.map(r => {
      const caught = caughtShare(r.denial, cfg), perMin = e.wage / 60;
      let fix = (formula === 'legacy' ? 1 : caught) * r.minutes * perMin, deny = r.denial * e.denialCost;
      if (formula !== 'legacy' && r.field === SIG) {
        const s = cfg.signature.signed_read_as_unsigned;
        fix = share * fix + (1 - share) * s.caught_share * s.minutes_to_fix * perMin;
        deny = share * deny + (1 - share) * s.chance_of_denial * e.denialCost;
      }
      return {field: r.field, caught: formula === 'legacy' ? null : caught, correction: fix, denial: deny, total: fix + deny};
    });
  }

  function rank(cs, near) {
    return cs.map(c => ({...c, rank: 1 + cs.filter(o => o.total > c.total + 1e-9).length,
      near: cs.filter(o => o.field !== c.field && Math.abs(o.total - c.total) <= near + 1e-9).map(o => o.field)}))
      .sort((a, b) => a.rank - b.rank);
  }

  // Field accuracy spread evenly between low and high
  function fieldCost(c, bar, e, [low, high]) {
    let auto = 0, wrong = 0;
    if (bar !== MANUAL && bar < high) {
      const b = Math.max(bar, low);
      auto = (high - b) / (high - low);
      wrong = ((1 - b) ** 2 - (1 - high) ** 2) / 2 / (high - low);
    }
    const rev = (1 - auto) * review(e), person = (1 - auto) * e.personError * c, ai = wrong * c;
    return {review: rev, person, ai, coverage: auto, total: rev + person + ai};
  }
  const policyCost = (cs, bars, e, range) => {
    const r = cs.map((c, i) => fieldCost(c, bars[i], e, range)), sum = k => r.reduce((t, x) => t + x[k], 0);
    return {review: sum('review'), person: sum('person'), ai: sum('ai'), total: sum('total'),
      coverage: sum('coverage') / cs.length, checks: cs.length - sum('coverage')};
  };
  function cheapestBar(c, e, range, options) {
    let best = options[0];
    for (const b of options.slice(1))
      if (fieldCost(c, b, e, range).total < fieldCost(c, best, e, range).total - 1e-12) best = b;
    return best;
  }
  function roundedUp(c, e) {
    const need = 1 - e.personError - review(e) / c;
    return e.bars.find(b => b >= need - 1e-12) ?? MANUAL;
  }

  function policies(cs, e, range) {
    const strict = [...e.bars].reverse(), all = b => cs.map(() => b);
    const out = [['Check every field', all(MANUAL)], ...e.bars.map(b => [`One ${Math.round(b * 100)}% bar`, all(b)])];
    const picks = e.bars.map(b => cs.map(c => cheapestBar(c, e, range, [MANUAL, b])));
    out.push(['One bar, chosen fields', picks.reduce((a, b) => policyCost(cs, b, e, range).total < policyCost(cs, a, e, range).total ? b : a)]);
    out.push(['Separate bars, old rounding rule', cs.map(c => roundedUp(c, e))]);
    out.push(['Separate bars, lowest cost', cs.map(c => cheapestBar(c, e, range, [MANUAL, ...strict]))]);
    return out.map(([policy, bars]) => ({policy, bars, ...policyCost(cs, bars, e, range)}));
  }
  return {costs, rank, policies, caughtShare};
})();
if (typeof module !== 'undefined') module.exports = Model;

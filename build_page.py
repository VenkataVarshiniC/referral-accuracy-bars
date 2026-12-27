"""Put the saved results and the calculation code into the dashboard page."""
import base64
import json

from economics import PRESETS, load_config, load_preset
from generate import ROOT


def page_data():
    r = json.loads((ROOT / "results/results.json").read_text())
    s = json.loads((ROOT / "results/scenarios.json").read_text())
    study = json.loads((ROOT / "results/extraction_study.json").read_text())
    dob = next(f for f in r["fields"] if f["field"] == "date_of_birth")
    oat = s["one_at_a_time"]
    short = ("name", "arrangement", "top_three", "best_single_bar", "saving", "saving_share")
    keep = lambda rows: [{k: x[k] for k in short if k in x} for x in rows]
    return {
        "bars": r["settings"]["bars"], "cfg": load_config(),
        "presets": {n: [{"field": f.field, "minutes": float(f.minutes_to_fix), "denial": float(f.chance_of_denial)}
                        for f in load_preset(n).itertuples()] for n in PRESETS},
        "scan": [{"name": x["scan_quality"].title(), "v": x["fully_correct"]} for x in r["simulated_clean_by_scan"]],
        "dob": [dob["accuracy"], dob["accuracy_on_poor_scans"]],
        "study": study, "proof": r["proof"], "monitoring": r["monitoring"],
        "stress": {"mix": [{k: m[k] for k in ("costly_share", "signature_cost", "signature_rank", "signature_bar")}
                           for m in s["signature_mixture"]],
                   "enter": s["signature_share_to_enter"], "data": s["signature_in_data"],
                   "adverse": keep(s["adverse"]), "arr": keep(s["arrangements"]), "tips": s["tipping_points"],
                   "oat": [oat["legacy"]["changed"], oat["revised_8%"]["changed"], oat["legacy"]["tests"]]},
    }


if __name__ == "__main__":
    html = (ROOT / "page.template.html").read_text()
    for name in ("familiar", "new"):
        png = base64.b64encode((ROOT / f"images/{name}_form.png").read_bytes()).decode()
        html = html.replace(f"{{{{{name}_form}}}}", "data:image/png;base64," + png)
    html = html.replace("/*MODEL*/", (ROOT / "model.js").read_text()).replace("/*DATA*/", json.dumps(page_data()))
    (ROOT / "index.html").write_text(html)

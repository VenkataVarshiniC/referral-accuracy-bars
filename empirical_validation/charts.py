"""Charts and failure examples for REPORT.md. Reads saved results only."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import extract as ex
from evaluate import CONDITIONS, HERE

R = HERE / "results/held_out/tesseract"
OUT = HERE / "results/charts"
INK, SOFT, GRID = "#191919", "#666666", "#e6e6e6"
BLUES = {"clean": "#9cc6f5", "moderate": "#257de0", "poor": "#0f4585"}
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": SOFT,
                     "xtick.color": SOFT, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.edgecolor": GRID, "svg.hashsalt": "study"})


def accuracy():
    t = pd.read_csv(R / "accuracy_by_group.csv").set_index(["group", "condition"])
    groups = [("seen layouts", "Layouts used in\ndevelopment"),
              ("unseen layouts, known wording", "New layouts,\nfamiliar label wording"),
              ("unseen layouts, new wording", "New layouts,\nunfamiliar label wording")]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for k, c in enumerate(CONDITIONS):
        v = t.loc[[(g, c) for g, _ in groups]]
        x = np.arange(3) + (k - 1) * 0.24
        ax.bar(x, v.accuracy * 100, 0.21, color=BLUES[c], label={"poor": "Poor (fax)"}.get(c, c.capitalize()))
        ax.errorbar(x, v.accuracy * 100, [(v.accuracy - v.low) * 100, (v.high - v.accuracy) * 100], fmt="none", ecolor=INK,
                    elinewidth=1)
        for a, acc, high in zip(x, v.accuracy, v.high):
            ax.text(a, high * 100 + 1.5, f"{acc:.0%}", ha="center", fontsize=10)
    ax.set_xticks(range(3), [n for _, n in groups])
    ax.tick_params(length=0)
    ax.set_yticks([])
    ax.set_ylim(0, 125)
    ax.legend(ncol=3, frameon=False, loc="lower right", bbox_to_anchor=(1, 0.93))
    fig.text(0.02, 0.95, "Unfamiliar label wording hurt far more than poor scans", fontsize=14, weight="bold")
    fig.text(0.02, 0.895, "Share of field readings that were right, held-out forms, Tesseract. Lines show 95% intervals.", color=SOFT)
    fig.subplots_adjust(top=0.86, left=0.02, right=0.98, bottom=0.13)
    fig.savefig(OUT / "accuracy.png", dpi=160)


def costs():
    main = pd.read_csv(R / "policies.csv").set_index("policy")
    side = pd.read_csv(R / "policies_side_checks.csv")
    side = side[side.case == "Blanks go to staff"].set_index("policy")
    names = ["One 90% bar", "One 95% bar", "One 97% bar", "One 99% bar", "Quality-aware"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.9), sharey=True)
    for ax, t, title, top in ((axes[0], main, "A blank counts as a hidden mistake\n(main rule, from Version 2)", 32),
                              (axes[1], side, "A blank goes to staff\n(side check)", 4)):
        t = t.loc[names]
        y = np.arange(len(names))[::-1]
        ax.hlines(y, t.low, t.high, color=BLUES["moderate"], lw=2)
        ax.plot(t.cost_per_referral, y, "o", color=BLUES["moderate"], ms=8, mec="white", mew=1.5)
        for a, b in zip(t.cost_per_referral, y):
            ax.text(a, b + 0.2, f"${a:.2f}", ha="center", fontsize=10,
                    bbox={"fc": "white", "ec": "none", "pad": 0.5})
        ax.axvline(2.23, color=SOFT, lw=1.5, ls=(0, (4, 3)))
        ax.text(2.23 + top * 0.015, 4.72, "Staff check everything: $2.23", color=SOFT, fontsize=9.5)
        ax.set_xlim(0, top)
        ax.set_ylim(-0.5, 5.1)
        ax.set_yticks(y, names)
        ax.tick_params(length=0)
        ax.set_title(title, loc="left", fontsize=11.5)
        ax.xaxis.set_major_formatter(lambda v, _: f"${v:g}")
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
    fig.text(0.02, 0.94, "Automation only looks affordable if blanks are caught", fontsize=14, weight="bold")
    fig.text(0.02, 0.88, "Modeled cost per referral, 95% intervals. The two panels use different scales.", color=SOFT)
    fig.subplots_adjust(top=0.72, left=0.13, right=0.98, bottom=0.09, wspace=0.07)
    fig.savefig(OUT / "policy_costs.png", dpi=160)


def examples():
    m = pd.read_csv(HERE / "data/manifest_held_out.csv").set_index(["referral", "condition"]).image
    r = pd.read_csv(R / "readings.csv", dtype=str, keep_default_na=False).set_index(["referral", "condition", "field"])
    cases = [("T22", "clean", "practitioner", (850, 180, 1640, 720), "Unfamiliar wording: the value is legible but its label is not known"),
             ("T01", "clean", "item", (100, 60, 1200, 812), "Wrong place: the title was mistaken for a label"),
             ("T23", "poor", "order_date", (850, 180, 1640, 720), "Misread character: 2026 became 2626 on a fax")]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.4))
    for ax, (ref, cond, field, (x0, y0, x1, y1), title) in zip(axes, cases):
        image = ex.straighten(ex.load(HERE / "data/images/held_out" / m[ref, cond]))
        row = r.loc[(ref, cond, field)]
        ax.imshow(image[y0:y1, x0:x1], cmap="gray", vmin=0, vmax=255)
        ax.set_xticks([]), ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(True)
        ax.set_title(title.replace(": ", ":\n", 1), loc="left", fontsize=10.5, wrap=True)
        ax.set_xlabel(f"Label: {row.label}\nPrinted: {row.printed}\nExtracted: {row.predicted or '(blank)'}", loc="left",
                      color=INK, fontsize=10.5)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.85, bottom=0.2, wspace=0.05)
    fig.savefig(OUT / "failure_examples.png", dpi=150)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    accuracy(), costs(), examples()

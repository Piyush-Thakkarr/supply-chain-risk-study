"""Draw the two figures in REPORT.md.
Run: python3 scripts/04_figures.py
"""
import collections, csv, math, os, statistics as st, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
COL = {"npm": "#2E6FB7", "pypi": "#C7641B", "go": "#3F8F4F"}
WEAK = 5.0

plt.rcParams.update({
    "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9,
    "legend.fontsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlelocation": "left", "axes.titleweight": "regular",
    "xtick.direction": "out", "ytick.direction": "out",
    "legend.frameon": False, "savefig.dpi": 400, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def pearson(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den


def main():
    rows = list(csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))))
    for r in rows:
        for k in ("parent_score", "dep_score"):
            r[k] = float(r[k]) if r[k] not in ("", "None") else None

    by_parent = collections.defaultdict(list)
    for r in rows:
        by_parent[r["parent_repo"]].append(r)
    per = []
    for repo, rs in by_parent.items():
        ds = [r for r in rs if r["dep_score"] is not None]
        if rs[0]["parent_score"] is None or len(ds) < 3:
            continue
        per.append({"sys": rs[0]["parent_system"], "ps": rs[0]["parent_score"],
                    "pct_weak": 100 * sum(1 for d in ds if d["dep_score"] < WEAK) / len(ds)})
    r_weak = pearson([p["ps"] for p in per], [p["pct_weak"] for p in per])

    # Figure 1: project score against the share of its dependencies scoring below 5.
    med_all = st.median([p["pct_weak"] for p in per])
    bands = [(lo, hi, st.median([p["pct_weak"] for p in per if lo <= p["ps"] < hi]),
              len([p for p in per if lo <= p["ps"] < hi])) for lo, hi in ((0, 5), (5, 7), (7, 11))]
    fig, ax = plt.subplots(figsize=(7.2, 3.7))
    for lo, hi, m, n in bands:
        x0, x1 = lo + 0.06, min(hi, 9.6) - 0.06
        ax.plot([x0, x1], [m, m], color="#4A4A4A", lw=2.2, solid_capstyle="butt", zorder=2)
        ax.text((x0 + x1) / 2, 113, f"median {m:.0f}%  (n={n})", fontsize=7,
                color="#4A4A4A", ha="center", va="center")
    for s, m in (("npm", "o"), ("pypi", "s"), ("go", "^")):
        pts = [p for p in per if p["sys"] == s]
        ax.scatter([p["ps"] for p in pts], [p["pct_weak"] for p in pts], s=34, marker=m,
                   facecolor=COL[s], edgecolor="white", linewidth=.6, alpha=.9,
                   label=f"{s} (n={len(pts)})", zorder=3)
    for b in (5, 7):
        ax.axvline(b, color="#C8C8C8", lw=.7, ls="--", zorder=1)
    ax.set_xlabel("OpenSSF Scorecard score of the project")
    ax.set_ylabel("dependencies scoring below 5.0 (%)")
    ax.set_title("Weak dependencies fall as a project's score rises,\n"
                 f"but the median project is still {med_all:.0f}% weak "
                 f"(r = {r_weak:+.2f}, n = {len(per)})")
    ax.margins(0.05); ax.set_ylim(-4, 122); ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.legend(loc="lower left", fontsize=7)
    fig.savefig(os.path.join(ROOT, "fig1_parent_vs_weak_deps.png"))
    plt.close(fig)

    # Figure 2: weak packages reached by the most of the 90 sampled projects.
    seen = collections.defaultdict(set)
    for r in rows:
        if r["dep_score"] is not None and r["dep_score"] < WEAK:
            seen[(r["dep_system"], r["dep_name"], round(r["dep_score"], 1))].add(r["parent_repo"])
    top = sorted(seen.items(), key=lambda kv: -len(kv[1]))[:12][::-1]

    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    vals = [len(v) for _, v in top]
    ax.barh(range(len(top)), vals, color=[COL[k[0]] for k, _ in top], height=.68, zorder=3)
    for i, ((_, _, sc), _) in enumerate(top):
        ax.text(vals[i] + 0.25, i, f"score {sc}", va="center", fontsize=7, color="#6B6B6B")
    ax.set_yticks(range(len(top))); ax.set_yticklabels([k[1] for k, _ in top])
    ax.set_xlabel("sampled projects reaching this package (of 90)")
    ax.set_title("A handful of low-scoring utility packages sit under many unrelated projects")
    ax.set_xlim(0, max(vals) + 5)
    ax.legend(handles=[plt.Line2D([0], [0], marker="s", ls="", color=COL[s], label=s)
                       for s in ("npm", "pypi")], loc="lower right", fontsize=7)
    fig.savefig(os.path.join(ROOT, "fig2_shared_weak_packages.png"))
    plt.close(fig)
    print("wrote fig1_parent_vs_weak_deps.png and fig2_shared_weak_packages.png")


if __name__ == "__main__":
    main()

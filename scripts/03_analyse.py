"""Answer the three questions, then try to break the answer.

Prints every number that appears in REPORT.md.
Run: python3 scripts/03_analyse.py
"""
import collections, csv, json, math, os, random, statistics as st, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, CACHE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
WEAK, GOOD = 5.0, 7.0


def pearson(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else float("nan")


def load():
    rows = list(csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))))
    for r in rows:
        for k in ("parent_score", "dep_score"):
            r[k] = float(r[k]) if r[k] not in ("", "None") else None
        r["dep_vulns"] = int(r["dep_vulns"]) if r["dep_vulns"] not in ("", "None") else None
    parents = list(csv.DictReader(open(os.path.join(DATA, "projects.csv"))))
    for p in parents:
        p["scorecard"] = float(p["scorecard"]) if p["scorecard"] else None
    proj = json.load(open(os.path.join(DATA, "project_scorecards.json")))
    return rows, parents, proj


def per_project(rows, parents):
    """One record per project that has a score and at least 3 scored dependencies."""
    by_parent = collections.defaultdict(list)
    for r in rows:
        by_parent[r["parent_repo"]].append(r)
    out = []
    for p in parents:
        if p["scorecard"] is None:
            continue
        ds = [r for r in by_parent[p["repo"]] if r["dep_score"] is not None]
        if len(ds) < 3:
            continue
        out.append({"repo": p["repo"], "system": p["system"], "pscore": p["scorecard"],
                    "n": len(ds), "mean_dep": st.mean(r["dep_score"] for r in ds),
                    "pct_weak": 100 * sum(1 for r in ds if r["dep_score"] < WEAK) / len(ds)})
    return out


def main():
    rows, parents, PROJ = load()

    print("=== parent score distribution, the reason not to split into good and bad ===")
    sc = [p["scorecard"] for p in parents if p["scorecard"] is not None]
    print(f"  scored {len(sc)}/{len(parents)}, unscored {len(parents)-len(sc)}")
    print(f"  min {min(sc)}  median {st.median(sc):.1f}  mean {st.mean(sc):.2f}  max {max(sc)}")
    for lo, hi in [(0, 3), (3, 5), (5, 7), (7, 8), (8, 10.1)]:
        n = sum(1 for s in sc if lo <= s < hi)
        print(f"   {lo}-{hi}: {n:3} {'#'*n}")
    print(f"  projects scoring >= {GOOD}: {sum(1 for s in sc if s >= GOOD)} "
          f"(too few to split by ecosystem)")

    print("\n=== Q1: which Scorecard checks fail most (check score < 5) ===")
    pid_sys = {"github.com/" + p["repo"]: p["system"] for p in parents}
    fails, tot = collections.defaultdict(collections.Counter), collections.Counter()
    for pid, system in pid_sys.items():
        ch = (PROJ.get(pid) or {}).get("checks") or {}
        if not ch:
            continue
        tot[system] += 1
        for name, v in ch.items():
            if v is not None and v < 5:
                fails[name][system] += 1
    print(f"  parents with checks: npm={tot['npm']} pypi={tot['pypi']} go={tot['go']}")
    print(f"  {'check':26}{'npm':>9}{'pypi':>9}{'go':>9}")
    for n in sorted(fails, key=lambda n: -sum(fails[n].values()))[:10]:
        print(f"  {n:26}" + "".join(f"{fails[n][s]}/{tot[s]}".rjust(9) for s in ("npm", "pypi", "go")))
    print("  note: CII-Best-Practices and Signed-Releases are opt-in, so near-universal")
    print("        failure says more about the check than about the projects.")

    print("\n=== Q2: do higher-scoring projects carry better dependencies? ===")
    per = per_project(rows, parents)
    X = [d["pscore"] for d in per]
    r_mean = pearson(X, [d["mean_dep"] for d in per])
    r_weak = pearson(X, [d["pct_weak"] for d in per])
    print(f"  projects usable                      : {len(per)}")
    print(f"  project score vs mean dependency score: r = {r_mean:+.3f}")
    print(f"  project score vs % weak dependencies  : r = {r_weak:+.3f}")
    print(f"  overall mean dependency score         : {st.mean([d['mean_dep'] for d in per]):.2f}")
    print(f"  median % weak dependencies per project: {st.median([d['pct_weak'] for d in per]):.0f}%")
    print("  median weak share by score band:")
    for lo, hi, label in [(0, 5, "below 5.0"), (5, 7, "5.0 to 7.0"), (7, 11, "7.0 and above")]:
        g = [d["pct_weak"] for d in per if lo <= d["pscore"] < hi]
        print(f"    {label:14} n={len(g):2}  median {st.median(g):.0f}%")
    print(f"  projects reaching 0% weak: {sum(1 for d in per if d['pct_weak'] == 0)}")

    print("\n=== Q3: weak packages reached by the most projects ===")
    seen = collections.defaultdict(set)
    for r in rows:
        if r["dep_score"] is not None and r["dep_score"] < WEAK:
            seen[(r["dep_system"], r["dep_name"], round(r["dep_score"], 1))].add(r["parent_repo"])
    top = sorted(seen.items(), key=lambda kv: -len(kv[1]))[:12]
    for (system, name, s), ps in top:
        print(f"  {system:5} {name:30} score={s:4}  reached by {len(ps):2} of {len(parents)}")

    print("\n=== check: is the finding an artefact of the 5.0 threshold? ===")
    ds = [r["dep_score"] for r in rows if r["dep_score"] is not None]
    for t in (3.0, 4.0, 5.0, 6.0, 7.0):
        print(f"  deps below {t}: {sum(1 for s in ds if s < t)/len(ds):.0%}")

    print("\n=== check: monorepo siblings inheriting the parent's own score ===")
    self_ref = [r for r in rows if r["dep_project"] == "github.com/" + r["parent_repo"]]
    print(f"  self-referential edges: {len(self_ref)}")
    kept = [r for r in rows if r["dep_project"] != "github.com/" + r["parent_repo"]]
    per2 = per_project(kept, parents)
    X2 = [d["pscore"] for d in per2]
    print(f"  with all edges     n={len(per):3} r(mean)={r_mean:+.3f} r(%weak)={r_weak:+.3f} "
          f"mean dep={st.mean([d['mean_dep'] for d in per]):.2f} "
          f"median %weak={st.median([d['pct_weak'] for d in per]):.0f}%")
    print(f"  without self-refs  n={len(per2):3} "
          f"r(mean)={pearson(X2,[d['mean_dep'] for d in per2]):+.3f} "
          f"r(%weak)={pearson(X2,[d['pct_weak'] for d in per2]):+.3f} "
          f"mean dep={st.mean([d['mean_dep'] for d in per2]):.2f} "
          f"median %weak={st.median([d['pct_weak'] for d in per2]):.0f}%")

    print("\n=== check: do the two official Scorecard sources agree? ===")
    # A 60-project sample was tried first and gave an unstable answer: which cutoff
    # looked safest changed completely when the draw changed. Sorted + seeded, 400.
    scored_pids = sorted(p for p, v in PROJ.items() if v.get("score") is not None)
    random.seed(0)
    picks = random.sample(scored_pids, min(400, len(scored_pids)))

    def live(pid):
        s, d = get(f"https://api.securityscorecards.dev/projects/{pid}")
        return pid, ((d or {}).get("score") if s == 200 else None)

    with ThreadPoolExecutor(12) as ex:
        live_scores = dict(ex.map(live, picks))
    both = [(p, PROJ[p]["score"], live_scores[p]) for p in picks if live_scores.get(p) is not None]
    diffs = [abs(a - b) for _, a, b in both]
    print(f"  sampled {len(picks)}, answered by both {len(both)}")
    print(f"  exactly equal {sum(1 for d in diffs if d == 0)}, within 0.5 {sum(1 for d in diffs if d <= 0.5)}")
    print(f"  mean absolute difference {st.mean(diffs):.3f}, largest {max(diffs):.1f}")
    for pid, a, b in sorted(both, key=lambda t: -abs(t[1] - t[2]))[:3]:
        print(f"    {pid:45} {a} vs {b}")
    print("  share that change side of each cutoff because of that disagreement:")
    for cut in (3.0, 4.0, 5.0, 6.0, 7.0):
        flip = sum(1 for _, a, b in both if (a < cut) != (b < cut))
        print(f"    cutoff {cut}: {flip}/{len(both)} flip ({flip/len(both):.0%})")

    json.dump(per, open(os.path.join(CACHE, "per_project.json"), "w"))


if __name__ == "__main__":
    main()

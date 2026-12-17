"""BEAR's Sampling question: does ranking by dependents instead of stars change the answer?

OpenSSF Criticality Score was the suggested route. Its Google Cloud hosting ended on 2026-08-29
(ossf/criticality_score#833) and the old bucket answers 403; the last snapshot, 2025-07-25, now
lives in that repository's data/ directory, found after this was written. This ranks by the
strongest input to it that deps.dev serves openly: how many packages depend on a package. deps.dev has
no dependents counts for Go, so this covers npm and PyPI only.

Frame: the same 500 most-starred repos per language as the star sample, kept if they publish a
package that resolves back to the repo with >=1 dependency; then the top 30 by dependents.
Uses data/frame_resolved.json if present, so the committed snapshot reproduces exactly.
Run: python3 scripts/06_resample_by_dependents.py
"""
import collections, csv, json, math, os, statistics as st, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q, default_version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
WEAK = 5.0


def build_frame():
    frames = {}
    for system, lang in {"npm": "javascript", "pypi": "python"}.items():
        out = []
        for p in range(1, 6):
            s, d = get(f"https://api.github.com/search/repositories?q=language:{lang}+stars:%3E5000"
                       f"&sort=stars&order=desc&per_page=100&page={p}")
            if s != 200:
                break
            out += [(r["full_name"], r["stargazers_count"]) for r in d["items"]]
            time.sleep(1)
        frames[system] = out
    return frames


def resolve(arg):
    system, repo, stars = arg
    for c in dict.fromkeys([repo.split("/")[-1], repo.split("/")[-1].lower()]):
        ver = default_version(system, c)
        if not ver:
            continue
        base = f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(c, safe='')}/versions/{q(ver, safe='')}"
        s, d = get(base)
        if s != 200 or not d:
            continue
        if ("github.com/" + repo).lower() not in [p["projectKey"]["id"].lower() for p in d.get("relatedProjects", [])]:
            continue
        s, g = get(base + ":dependencies")
        if s != 200 or not g or len(g.get("nodes", [])) < 2:
            continue
        s, dp = get(base + ":dependents")
        return {"system": system, "repo": repo, "stars": stars, "package": c, "version": ver,
                "n_dep_nodes": len(g["nodes"]) - 1, "dependents": (dp or {}).get("dependentCount"),
                "direct_dependents": (dp or {}).get("directDependentCount")}
    return None


def pearson(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / math.sqrt(
        sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))


def headline(rows, label):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["parent_repo"]].append(r)
    per = []
    for rs in by.values():
        ps = rs[0]["parent_score"]
        ps = float(ps) if ps not in (None, "", "None") else None
        ds = [float(r["dep_score"]) for r in rs if r["dep_score"] not in (None, "", "None")]
        if ps is None or len(ds) < 3:
            continue
        per.append((ps, 100 * sum(1 for d in ds if d < WEAK) / len(ds), st.mean(ds)))
    scored = sum(1 for r in rows if r["dep_score"] not in (None, "", "None"))
    print(f"  {label:30} usable {len(per):2}  r(score, %weak) {pearson([p[0] for p in per], [p[1] for p in per]):+.3f}"
          f"  median %weak {st.median([p[1] for p in per]):.0f}%  mean dep score {st.mean([p[2] for p in per]):.2f}"
          f"  edges unscored {1 - scored / len(rows):.0%}")
    for lo, hi in ((0, 5), (5, 7), (7, 11)):
        g = [p[1] for p in per if lo <= p[0] < hi]
        print(f"      score {lo}-{hi}: n={len(g):2}  median %weak {st.median(g):.0f}%")


def main():
    fr = os.path.join(DATA, "frame_resolved.json")
    if os.path.exists(fr):
        resolved = json.load(open(fr))
    else:
        frames = build_frame()
        json.dump(frames, open(os.path.join(DATA, "frame.json"), "w"))
        with ThreadPoolExecutor(16) as ex:
            resolved = [x for x in ex.map(resolve, [(s, r, n) for s, v in frames.items() for r, n in v]) if x]
        json.dump(resolved, open(fr, "w"))

    star = list(csv.DictReader(open(os.path.join(DATA, "projects.csv"))))
    by_repo = {(x["system"], x["repo"]): x for x in resolved}
    sample = []
    for system in ("npm", "pypi"):
        g = sorted([x for x in resolved if x["system"] == system and x["dependents"] is not None],
                   key=lambda x: -x["dependents"])[:30]
        sample += g
        star30 = [p["repo"] for p in star if p["system"] == system]
        sd = [by_repo[(system, r)]["dependents"] for r in star30 if (system, r) in by_repo]
        print(f"{system}: frame repos with a resolvable package {sum(1 for x in resolved if x['system'] == system)};"
              f" overlap with star sample {len(set(x['repo'] for x in g) & set(star30))}/30;"
              f" median dependents: by-dependents {st.median([x['dependents'] for x in g]):,.0f},"
              f" by-stars {st.median(sd):,.0f} (under 100: {sum(1 for v in sd if v < 100)}/{len(sd)})")

    proj = json.load(open(os.path.join(DATA, "project_scorecards.json")))
    extra_f = os.path.join(DATA, "project_scorecards_extra.json")
    if os.path.exists(extra_f):
        proj.update(json.load(open(extra_f)))

    def deps_of(x):
        s, g = get(f"https://api.deps.dev/v3alpha/systems/{x['system']}/packages/{q(x['package'], safe='')}"
                   f"/versions/{q(x['version'], safe='')}:dependencies")
        return x, [(n["versionKey"]["system"].lower(), n["versionKey"]["name"], n["versionKey"]["version"], n.get("relation", ""))
                   for n in (g or {}).get("nodes", []) if n.get("relation") != "SELF"]

    with ThreadPoolExecutor(16) as ex:
        dl = list(ex.map(deps_of, sample))
    uniq = {(a, b, c) for _, ds in dl for a, b, c, _ in ds}

    def dep_proj(k):
        s, d = get(f"https://api.deps.dev/v3alpha/systems/{k[0]}/packages/{q(k[1], safe='')}/versions/{q(k[2], safe='')}")
        ps = [p["projectKey"]["id"] for p in (d or {}).get("relatedProjects", [])] if s == 200 else []
        return k, (ps[0] if ps else None)

    with ThreadPoolExecutor(16) as ex:
        dp = dict(ex.map(dep_proj, uniq))
    need = sorted(p for p in ({v for v in dp.values() if v} | {"github.com/" + x["repo"] for x in sample}) if p not in proj)

    def sc(pid):
        s, d = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
        c = (d or {}).get("scorecard") or {}
        return pid, {"project": pid, "score": c.get("overallScore"), "stars": (d or {}).get("starsCount"),
                     "checks": {x["name"]: x["score"] for x in c.get("checks", [])} if c else {}}

    with ThreadPoolExecutor(16) as ex:
        new = dict(ex.map(sc, need))
    proj.update(new)
    if new and not os.path.exists(extra_f):
        json.dump(new, open(extra_f, "w"))
    score = lambda pid: (proj.get(pid) or {}).get("score")

    rows = []
    for x, ds in dl:
        for a, b, c, rel in ds:
            pid = dp.get((a, b, c))
            rows.append({"parent_repo": x["repo"], "parent_system": x["system"], "parent_score": score("github.com/" + x["repo"]),
                         "dependents": x["dependents"], "dep_system": a, "dep_name": b, "dep_version": c, "relation": rel,
                         "dep_project": pid or "", "dep_score": score(pid)})
    with open(os.path.join(DATA, "dependencies_by_dependents.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(os.path.join(DATA, "projects_by_dependents.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["repo", "system", "package", "version", "stars", "dependents", "direct_dependents", "scorecard"])
        for x in sample:
            w.writerow([x["repo"], x["system"], x["package"], x["version"], x["stars"], x["dependents"],
                        x["direct_dependents"], score("github.com/" + x["repo"])])

    print("\n=== npm + PyPI, the two samples ===")
    old = [r for r in csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))) if r["parent_system"] in ("npm", "pypi")]
    headline(old, "ranked by stars")
    headline(rows, "ranked by dependents")

    seen = collections.defaultdict(set)
    for r in rows:
        if r["dep_score"] is not None and r["dep_score"] < WEAK:
            seen[(r["dep_system"], r["dep_name"], round(r["dep_score"], 1))].add(r["parent_repo"])
    print("\n=== by-dependents sample: weak packages reached by the most of its 60 projects ===")
    for (s, n, scr), ps in sorted(seen.items(), key=lambda kv: (-len(kv[1]), kv[0][1]))[:12]:
        print(f"  {s:5} {n:28} score {scr:4}  {len(ps):2}/60")


if __name__ == "__main__":
    main()

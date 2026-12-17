"""BEAR's Sampling question with OpenSSF Criticality Score itself.

Criticality Score's Google Cloud hosting ended on 2026-08-29 (ossf/criticality_score#833); its
last snapshot, 2025-07-25, is in that repository's data/ directory. This fetches it with git,
checks its SHA-256, and per ecosystem walks the repos in descending default_score (npm:
JavaScript or TypeScript; pypi: Python; go: Go), keeping each that publishes a package deps.dev
resolves back to the repo at its isDefault version with at least one dependency, until 30.
Then it pulls their dependencies and compares the headline with the star and dependents samples.
Go is direct-only here too. A pick whose sampled version was published before 2024-07-01 is
flagged as stale, and the headline is given with and without them.
Run: python3 scripts/09_resample_by_criticality.py
"""
import collections, csv, gzip, hashlib, json, math, os, statistics as st, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q, default_version, CACHE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SNAP = "20250725_all.csv.gz"
SHA256 = "86f635183dfdbf023af3d48f499c3f5cb574cc5902d966b20fa38cb35dad61f4"
STALE_BEFORE = "2024-07-01"
LANG = {"npm": {"JavaScript", "TypeScript"}, "pypi": {"Python"}, "go": {"Go"}}


def snapshot():
    path = os.environ.get("CRITICALITY_CSV") or os.path.join(CACHE, SNAP)
    if not os.path.exists(path):
        repo = os.path.join(CACHE, "criticality_score")
        if not os.path.isdir(repo):
            subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth", "1",
                            "https://github.com/ossf/criticality_score.git", repo], check=True)
        subprocess.run(["git", "-C", repo, "checkout", "-q", "HEAD", "--", f"data/{SNAP}"], check=True)
        os.replace(os.path.join(repo, "data", SNAP), path)
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    if digest != SHA256:
        sys.exit(f"snapshot checksum {digest} does not match {SHA256}")
    return path


def maps_back(system, pkg, ver, repo):
    s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(pkg, safe='')}/versions/{q(ver, safe='')}")
    return s == 200 and d and ("github.com/" + repo).lower() in [p["projectKey"]["id"].lower() for p in d.get("relatedProjects", [])]


def resolve(arg):
    system, repo, crit = arg
    if system == "go":
        pkg = "github.com/" + repo
        ver = default_version("go", pkg)
        if not ver or not maps_back("go", pkg, ver, repo):
            return None
        s, d = get(f"https://api.deps.dev/v3alpha/systems/go/packages/{q(pkg, safe='')}/versions/{q(ver, safe='')}:requirements")
        n = len(((d or {}).get("go") or {}).get("directDependencies") or [])
        return {"system": "go", "repo": repo, "criticality": crit, "package": pkg, "version": ver, "n_dep": n} if n else None
    for c in dict.fromkeys([repo.split("/")[-1], repo.split("/")[-1].lower()]):
        ver = default_version(system, c)
        if not ver or not maps_back(system, c, ver, repo):
            continue
        s, g = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(c, safe='')}/versions/{q(ver, safe='')}:dependencies")
        if s == 200 and g and len(g.get("nodes", [])) >= 2:
            return {"system": system, "repo": repo, "criticality": crit, "package": c, "version": ver, "n_dep": len(g["nodes"]) - 1}
    return None


def pick(path):
    cand = {k: [] for k in LANG}
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            url = row["repo.url"]
            if not url.startswith("https://github.com/") or not row["default_score"]:
                continue
            for k, langs in LANG.items():
                if row["repo.language"] in langs:
                    cand[k].append((float(row["default_score"]), url[len("https://github.com/"):]))
    sample, stats = {}, {}
    for system in LANG:
        cand[system].sort(reverse=True)
        picked, tried, i = [], 0, 0
        with ThreadPoolExecutor(16) as ex:
            while len(picked) < 30 and i < len(cand[system]):
                batch = [(system, repo, s) for s, repo in cand[system][i:i + 48]]
                i += len(batch)
                for res in ex.map(resolve, batch):
                    tried += 1
                    if res and len(picked) < 30:
                        picked.append(res)
        sample[system], stats[system] = picked, {"candidates": len(cand[system]), "tried": tried, "kept": len(picked)}
        print(f"{system}: {len(cand[system])} candidate repos; tried {tried}, kept {len(picked)}")
    return sample, stats


def pearson(xs, ys):
    mx, my = st.mean(xs), st.mean(ys)
    return sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))


def headline(rows, label, drop=()):
    by = collections.defaultdict(list)
    for r in rows:
        if r["parent_repo"] not in drop:
            by[r["parent_repo"]].append(r)
    per = []
    for g in by.values():
        ps = g[0]["parent_score"]
        ps = float(ps) if ps not in (None, "", "None") else None
        ds = [float(r["dep_score"]) for r in g if r["dep_score"] not in (None, "", "None")]
        if ps is None or len(ds) < 3:
            continue
        per.append((ps, 100 * sum(1 for d in ds if d < 5) / len(ds)))
    out = f"  {label:44} n={len(per):2} r={pearson([p[0] for p in per], [p[1] for p in per]):+.3f} median %weak {st.median([p[1] for p in per]):3.0f}%"
    for lo, hi in ((0, 5), (5, 7), (7, 11)):
        g = [p[1] for p in per if lo <= p[0] < hi]
        out += f"  {lo}-{hi}: " + (f"{st.median(g):3.0f}% (n={len(g)})" if g else "  - (n=0)")
    print(out)


def main():
    sample, stats = pick(snapshot())
    parents = [p for v in sample.values() for p in v]
    proj = json.load(open(os.path.join(DATA, "project_scorecards.json")))
    extra_f = os.path.join(DATA, "project_scorecards_extra.json")
    extra = json.load(open(extra_f)) if os.path.exists(extra_f) else {}
    proj.update(extra)

    def info(p):
        base = f"https://api.deps.dev/v3alpha/systems/{p['system']}/packages/{q(p['package'], safe='')}/versions/{q(p['version'], safe='')}"
        s, v = get(base)
        p["published"] = ((v or {}).get("publishedAt") or "")[:10]
        if p["system"] == "go":
            s, d = get(base + ":requirements")
            return p, [("go", r["name"], r.get("requirement", ""), "DIRECT") for r in ((d or {}).get("go") or {}).get("directDependencies", [])]
        s, g = get(base + ":dependencies")
        return p, [(n["versionKey"]["system"].lower(), n["versionKey"]["name"], n["versionKey"]["version"], n.get("relation", ""))
                   for n in (g or {}).get("nodes", []) if n.get("relation") != "SELF"]

    with ThreadPoolExecutor(16) as ex:
        dl = list(ex.map(info, parents))
    uniq = {(a, b, c) for _, ds in dl for a, b, c, _ in ds if c}

    def dep_proj(k):
        s, d = get(f"https://api.deps.dev/v3alpha/systems/{k[0]}/packages/{q(k[1], safe='')}/versions/{q(k[2], safe='')}")
        ps = [x["projectKey"]["id"] for x in (d or {}).get("relatedProjects", [])] if s == 200 else []
        return k, (ps[0] if ps else None)

    with ThreadPoolExecutor(16) as ex:
        dp = dict(ex.map(dep_proj, uniq))
    need = sorted(p for p in ({v for v in dp.values() if v} | {"github.com/" + x["repo"] for x in parents}) if p not in proj)

    def sc(pid):
        s, d = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
        c = (d or {}).get("scorecard") or {}
        return pid, {"project": pid, "score": c.get("overallScore"), "stars": (d or {}).get("starsCount"),
                     "checks": {x["name"]: x["score"] for x in c.get("checks", [])} if c else {}}

    with ThreadPoolExecutor(16) as ex:
        new = dict(ex.map(sc, need))
    proj.update(new)
    if new:
        extra.update(new)
        json.dump(extra, open(extra_f, "w"))
    score = lambda pid: (proj.get(pid) or {}).get("score")

    rows = [{"parent_repo": p["repo"], "parent_system": p["system"], "parent_score": score("github.com/" + p["repo"]),
             "criticality": p["criticality"], "dep_system": a, "dep_name": b, "dep_version": c, "relation": rel,
             "dep_project": dp.get((a, b, c)) or "", "dep_score": score(dp.get((a, b, c)))}
            for p, ds in dl for a, b, c, rel in ds]
    with open(os.path.join(DATA, "dependencies_by_criticality.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(os.path.join(DATA, "projects_by_criticality.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["repo", "system", "package", "version", "published", "criticality", "scorecard"])
        for p in parents:
            w.writerow([p["repo"], p["system"], p["package"], p["version"], p["published"], p["criticality"], score("github.com/" + p["repo"])])
    json.dump({"snapshot": f"ossf/criticality_score data/{SNAP}", "sha256": SHA256,
               "pulled_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "selection_stats": stats, "sample": sample},
              open(os.path.join(DATA, "sample_by_criticality.json"), "w"), indent=1)

    stale = {p["repo"] for p in parents if p["published"] and p["published"] < STALE_BEFORE}
    print(f"\nedges {len(rows)}; with no Scorecard {sum(1 for r in rows if r['dep_score'] is None) / len(rows):.0%}")
    print(f"stale picks (version published before {STALE_BEFORE}): {len(stale)} of {len(parents)}")
    for p in parents:
        if p["repo"] in stale:
            print(f"    {p['package']}@{p['version']} ({p['published']})")
    star = list(csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))))
    depn = list(csv.DictReader(open(os.path.join(DATA, "dependencies_by_dependents.csv"))))
    print("\n=== headline by sample (Go direct-only throughout) ===")
    for label, ecos in (("all three", ("npm", "pypi", "go")), ("npm + pypi", ("npm", "pypi")), ("go", ("go",))):
        print(f" {label}:")
        headline([r for r in star if r["parent_system"] in ecos], "ranked by stars")
        if label == "npm + pypi":
            headline(depn, "ranked by dependents")
        headline([r for r in rows if r["parent_system"] in ecos], "ranked by Criticality Score")
        headline([r for r in rows if r["parent_system"] in ecos], "ranked by Criticality Score, stale picks out", drop=stale)
    print("\noverlap with the star sample:",
          {e: len({p["repo"] for p in sample[e]} & {r["parent_repo"] for r in star if r["parent_system"] == e}) for e in sample})


if __name__ == "__main__":
    main()

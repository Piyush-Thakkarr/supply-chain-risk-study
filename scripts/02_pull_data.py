"""Pull dependency graphs, Scorecard scores and OSV vulnerabilities for the sample.

Writes data/projects.csv and data/dependencies.csv, and prints the coverage table.
Run: python3 scripts/02_pull_data.py
"""
import csv, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q, version_projects, proj_scorecard, _proj_cache, CACHE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OSV_ECO = {"npm": "npm", "pypi": "PyPI", "go": "Go"}


def deps_of(p):
    """All dependency edges of one sampled package."""
    system, name, ver = p["system"], p["package"], p["version"]
    out = []
    if system == "go":
        # resolved graphs 404 for Go, so these are declared go.mod requirements
        s, d = get(f"https://api.deps.dev/v3alpha/systems/go/packages/"
                   f"{q(name, safe='')}/versions/{q(ver, safe='')}:requirements")
        for r in ((d or {}).get("go") or {}).get("directDependencies", []):
            out.append({"system": "go", "name": r["name"],
                        "version": r.get("requirement", ""), "relation": "DIRECT"})
    else:
        s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/"
                   f"{q(name, safe='')}/versions/{q(ver, safe='')}:dependencies")
        for n in (d or {}).get("nodes", []):
            if n.get("relation") == "SELF":
                continue
            vk = n["versionKey"]
            out.append({"system": vk["system"].lower(), "name": vk["name"],
                        "version": vk["version"], "relation": n.get("relation", "")})
    return p, out


def dep_project(key):
    system, name, version = key
    if not version:
        return key, None
    projs = version_projects(system, name, version)
    return key, (projs[0] if projs else None)


def osv_batch(chunk):
    qs = [{"package": {"name": k[1], "ecosystem": OSV_ECO[k[0]]}, "version": k[2]} for k in chunk]
    s, d = get("https://api.osv.dev/v1/querybatch", {"queries": qs}, timeout=60)
    res = (d or {}).get("results", [])
    if s != 200:
        return [(k, None) for k in chunk]
    return [(k, len((r or {}).get("vulns") or [])) for k, r in zip(chunk, res)]


def main():
    sample = json.load(open(os.path.join(DATA, "sample.json")))["sample"]
    parents = [p for v in sample.values() for p in v]

    t0 = time.time()
    with ThreadPoolExecutor(16) as ex:
        dep_lists = list(ex.map(deps_of, parents))
    uniq = {(d["system"], d["name"], d["version"]): d for _, ds in dep_lists for d in ds}
    print(f"parents {len(parents)}  edges {sum(len(d) for _, d in dep_lists)}  "
          f"unique versions {len(uniq)}  ({time.time()-t0:.0f}s)")

    with ThreadPoolExecutor(16) as ex:
        dep_proj = dict(ex.map(dep_project, uniq.keys()))
    mapped = sum(1 for v in dep_proj.values() if v)
    print(f"dep -> project: {mapped}/{len(uniq)} ({mapped/len(uniq):.0%})")

    pids = sorted({"github.com/" + p["repo"] for p in parents} |
                  {v for v in dep_proj.values() if v})
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(proj_scorecard, pids))
    scored = sum(1 for p in pids if _proj_cache[p]["score"] is not None)
    print(f"scorecards: {scored}/{len(pids)} ({scored/len(pids):.0%})")

    keys = [k for k in uniq if k[2]]
    chunks = [keys[i:i + 500] for i in range(0, len(keys), 500)]   # OSV caps a batch at 500
    with ThreadPoolExecutor(8) as ex:
        vuln = {k: n for part in ex.map(osv_batch, chunks) for k, n in part}
    print(f"osv: {sum(1 for v in vuln.values() if v is not None)}/{len(keys)} answered, "
          f"{sum(1 for v in vuln.values() if v)} with >=1 vulnerability")

    score_of = lambda pid: (_proj_cache.get(pid) or {}).get("score")
    rows = []
    for p, ds in dep_lists:
        pscore = score_of("github.com/" + p["repo"])
        for d in ds:
            k = (d["system"], d["name"], d["version"])
            pid = dep_proj.get(k)
            rows.append({"parent_repo": p["repo"], "parent_system": p["system"],
                         "parent_score": pscore, "dep_system": d["system"],
                         "dep_name": d["name"], "dep_version": d["version"],
                         "relation": d["relation"], "dep_project": pid or "",
                         "dep_score": score_of(pid), "dep_vulns": vuln.get(k)})

    with open(os.path.join(DATA, "dependencies.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(os.path.join(DATA, "projects.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["repo", "system", "package", "version", "stars", "scorecard"])
        for p, _ in dep_lists:
            w.writerow([p["repo"], p["system"], p["package"], p["version"], p["stars"],
                        score_of("github.com/" + p["repo"])])
    json.dump(_proj_cache, open(os.path.join(CACHE, "proj_cache.json"), "w"))

    print("\n=== COVERAGE, before any headline ===")
    has_proj = sum(1 for r in rows if r["dep_project"])
    has_score = sum(1 for r in rows if r["dep_score"] is not None)
    print(f"  parents with a score : {sum(1 for p,_ in dep_lists if score_of('github.com/'+p['repo']) is not None)}/{len(dep_lists)}")
    print(f"  edges                : {len(rows)}")
    print(f"    with a project     : {has_proj:5} ({has_proj/len(rows):.0%})")
    print(f"    with a scorecard   : {has_score:5} ({has_score/len(rows):.0%})")
    print(f"    UNKNOWN            : {len(rows)-has_score:5} ({(len(rows)-has_score)/len(rows):.0%})")


if __name__ == "__main__":
    main()

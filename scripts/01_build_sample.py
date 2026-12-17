"""Pick the sample and write data/sample.json BEFORE any score is fetched.

The rule is fixed here so that it cannot be tuned once the results are visible.
Run: python3 scripts/01_build_sample.py
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, default_version, q

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = 30
ECO = {"npm": "javascript", "pypi": "python", "go": "go"}

RULE = ("most-starred GitHub repos per language (stars>5000) that publish a package deps.dev "
        "resolves back to that repo, taking the registry default version (isDefault), and whose "
        "default version has >=1 resolved dependency; first 30 per ecosystem in star order")

DEPTH_NOTE = ("deps.dev serves resolved transitive graphs (:dependencies) for npm and pypi but "
              "404s for go, which only has declared requirements (:requirements). So go is "
              "direct-dependency only; npm and pypi are compared on both direct and transitive.")


def frame_for(lang, pages=5):
    """The 500 most-starred repos for a language, in star order."""
    out = []
    for p in range(1, pages + 1):
        s, d = get(f"https://api.github.com/search/repositories?q=language:{lang}+stars:%3E5000"
                   f"&sort=stars&order=desc&per_page=100&page={p}")
        if s != 200 or not d:
            break
        out += [(r["full_name"], r["stargazers_count"]) for r in d.get("items", [])]
        if len(d.get("items", [])) < 100:
            break
    return out


def resolve_npm_pypi(system, repo):
    """Repo -> published package with a resolved dependency graph, or None."""
    for cand in (repo.split("/")[-1], repo.split("/")[-1].lower()):
        ver = default_version(system, cand)
        if not ver:
            continue
        s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/"
                   f"{q(cand, safe='')}/versions/{q(ver, safe='')}")
        if s != 200 or not d:
            continue
        projs = [p["projectKey"]["id"].lower() for p in d.get("relatedProjects", [])]
        if ("github.com/" + repo).lower() not in projs:
            continue
        s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/"
                   f"{q(cand, safe='')}/versions/{q(ver, safe='')}:dependencies")
        if s != 200 or not d:
            continue
        n = max(0, len(d.get("nodes", [])) - 1)   # minus the SELF node
        if n >= 1:
            return {"package": cand, "version": ver, "n_dep_nodes": n}
    return None


def resolve_go(repo):
    """Go has no resolved graph on deps.dev, so go by declared go.mod requirements."""
    pkg = "github.com/" + repo
    ver = default_version("go", pkg)
    if not ver:
        return None
    s, d = get(f"https://api.deps.dev/v3alpha/systems/go/packages/"
               f"{q(pkg, safe='')}/versions/{q(ver, safe='')}")
    if s != 200 or not d:
        return None
    projs = [p["projectKey"]["id"].lower() for p in d.get("relatedProjects", [])]
    if ("github.com/" + repo).lower() not in projs:
        return None
    s, d = get(f"https://api.deps.dev/v3alpha/systems/go/packages/"
               f"{q(pkg, safe='')}/versions/{q(ver, safe='')}:requirements")
    if s != 200 or not d:
        return None
    direct = (d.get("go") or {}).get("directDependencies") or []
    if len(direct) < 1:
        return None
    return {"package": pkg, "version": ver, "n_direct_req": len(direct)}


def main():
    sample, stats = {}, {}
    for system, lang in ECO.items():
        frame = frame_for(lang)
        picked, tried = [], 0
        for repo, stars in frame:
            tried += 1
            r = resolve_go(repo) if system == "go" else resolve_npm_pypi(system, repo)
            if r:
                r.update(repo=repo, stars=stars, system=system)
                picked.append(r)
            if len(picked) >= TARGET:
                break
        sample[system] = picked
        stats[system] = {"frame": len(frame), "tried": tried, "kept": len(picked)}
        print(f"{system:5} frame={len(frame):4} tried={tried:4} kept={len(picked):3} "
              f"hit={len(picked)/max(tried,1):.0%}")

    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    doc = {"rule": RULE, "depth_note": DEPTH_NOTE,
           "pulled_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "sample": sample, "selection_stats": stats}
    with open(os.path.join(ROOT, "data", "sample.json"), "w") as f:
        json.dump(doc, f, indent=1)
    print("total parents:", sum(len(v) for v in sample.values()))


if __name__ == "__main__":
    main()

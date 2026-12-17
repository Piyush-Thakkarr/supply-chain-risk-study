"""Check the deps.dev dependency lists against Syft SBOMs of the same releases.

For 10 projects per ecosystem: clone the repo at the tag of the sampled release (dependency
files only), run Syft on it, and compare with what deps.dev reported. For Go, also redo the
weak-share numbers with the indirect dependencies Syft finds in go.mod.

Needs git and Syft. Set SYFT to the binary, for example SYFT=~/bin/syft. Tested with v1.58.0.
Run: SYFT=/path/to/syft python3 scripts/05_syft_check.py
"""
import csv, json, math, os, re, statistics as st, subprocess, sys, collections
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q, CACHE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SYFT = os.environ.get("SYFT", "syft")
WORK = os.path.join(CACHE, "syft_check")
PER_ECO = 10
# thin or mirror packages, see REPORT.md Limits: left out here because their tag is not the real project
SUSPECT = {"louislam/uptime-kuma", "xtekky/gpt4free", "microsoft/VibeVoice", "ryanmcdermott/clean-code-javascript",
           "serhii-londar/open-source-mac-os-apps", "Asabeneh/30-Days-Of-JavaScript",
           "yangshun/front-end-interview-handbook", "sudheerj/reactjs-interview-questions", "mrdoob/three.js",
           "pathwaycom/serviette", "NousResearch/hermes-agent", "hiyouga/LlamaFactory"}
PATTERNS = ["package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
            "requirements*.txt", "pyproject.toml", "poetry.lock", "uv.lock", "Pipfile", "Pipfile.lock",
            "setup.py", "setup.cfg", "go.mod", "go.sum"]
TYPE = {"npm": "npm", "pypi": "python", "go": "go-module"}
ROOTFILES = {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "package.json",
             "pyproject.toml", "poetry.lock", "uv.lock", "pdm.lock", "Pipfile.lock", "Pipfile", "setup.py",
             "setup.cfg", "go.mod", "go.sum"}
LOCKS = {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock",
         "pdm.lock", "Pipfile.lock"}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600, **kw)


def norm(eco, n):
    return re.sub(r"[-_.]+", "-", n).lower() if eco == "pypi" else n


def is_root(path):
    p = path.lstrip("/")
    return "/" not in p and (p in ROOTFILES or re.fullmatch(r"requirements.*\.txt", p))


def find_tag(repo, pkg, version):
    out = run(["git", "ls-remote", "--tags", "--refs", f"https://github.com/{repo}.git"]).stdout
    tags = {l.split("refs/tags/")[-1] for l in out.splitlines() if "refs/tags/" in l}
    for t in (version, f"v{version}", f"{pkg}@{version}", f"{pkg}-{version}", f"{pkg}-v{version}", f"release-{version}"):
        if t in tags:
            return t
    return None


def scan(p):
    """Clone at the release tag (dependency files only) and run Syft. Returns a record."""
    repo, pkg, ver = p["repo"], p["package"], p["version"]
    slug = repo.replace("/", "__")
    dest, out = os.path.join(WORK, "clones", slug), os.path.join(WORK, "sbom", slug + ".json")
    rec = {"repo": repo, "system": p["system"], "package": pkg, "version": ver,
           "tag": find_tag(repo, pkg.split("/")[-1], ver)}
    if not rec["tag"]:
        rec["status"] = "no matching tag"
        return rec
    if not os.path.isdir(dest):
        r = run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", "--branch",
                 rec["tag"], f"https://github.com/{repo}.git", dest])
        if r.returncode:
            rec["status"] = "clone failed"
            return rec
        run(["git", "-C", dest, "sparse-checkout", "set", "--no-cone"] + [f"**/{x}" for x in PATTERNS])
        run(["git", "-C", dest, "checkout", "-q"])
    r = run([SYFT, "-q", f"dir:{dest}", "-o", f"syft-json={out}"],
            env={**os.environ, "SYFT_CHECK_FOR_APP_UPDATE": "false"})
    rec["status"] = "ok" if r.returncode == 0 else "syft failed"
    return rec


def main():
    os.makedirs(os.path.join(WORK, "clones"), exist_ok=True)
    os.makedirs(os.path.join(WORK, "sbom"), exist_ok=True)
    print("syft:", run([SYFT, "version"]).stdout.split("\n")[1].strip())

    projects = list(csv.DictReader(open(os.path.join(DATA, "projects.csv"))))
    picks = []
    for eco in ("npm", "pypi", "go"):
        picks += [r for r in projects if r["system"] == eco and r["repo"] not in SUSPECT and r["scorecard"]][:PER_ECO]
    with ThreadPoolExecutor(4) as ex:
        recs = list(ex.map(scan, picks))
    print(f"picked {len(picks)}, scanned {sum(r['status'] == 'ok' for r in recs)}; not scanned: "
          + ", ".join(f"{r['repo']} ({r['status']})" for r in recs if r["status"] != "ok"))

    rows = list(csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))))
    dd = collections.defaultdict(set)
    for r in rows:
        if r["dep_system"] == r["parent_system"]:
            dd[r["parent_repo"]].add(norm(r["dep_system"], r["dep_name"]))

    out, rootp_by = [], {}
    for rec in recs:
        if rec["status"] != "ok":
            continue
        eco, repo = rec["system"], rec["repo"]
        sbom = json.load(open(os.path.join(WORK, "sbom", repo.replace("/", "__") + ".json")))
        arts = [x for x in sbom["artifacts"] if x["type"] == TYPE[eco]]
        selfn = {norm(eco, rec["package"]), norm(eco, rec["package"].split("/")[-1])}
        allp, rootp, rootf = {}, {}, set()
        for x in arts:
            n = norm(eco, x["name"])
            if n in selfn:
                continue
            allp.setdefault(n, x["version"])
            rp = [l["path"] for l in x["locations"] if is_root(l["path"])]
            if rp:
                rootp.setdefault(n, x["version"])
                rootf |= {os.path.basename(p) for p in rp}
        rootp_by[repo] = rootp
        D = dd[repo]
        out.append({"repo": repo, "system": eco, "tag": rec["tag"], "deps_dev": len(D),
                    "syft_whole_repo": len(allp), "syft_root": len(rootp),
                    "deps_dev_found_at_root": len(D & set(rootp)), "root_lockfile": bool(rootf & LOCKS),
                    "root_files": " ".join(sorted(rootf))})
    with open(os.path.join(DATA, "syft_comparison.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    with open(os.path.join(DATA, "syft_root_packages.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["repo", "system", "name", "version"])
        for r in out:
            for n, v in sorted(rootp_by[r["repo"]].items()):
                w.writerow([r["repo"], r["system"], n, v])

    print("\n=== Syft at the repo root vs deps.dev, by ecosystem ===")
    for eco in ("npm", "pypi", "go"):
        g = [r for r in out if r["system"] == eco and r["deps_dev"]]
        print(f"  {eco:5} n={len(g):2}  empty at root: {sum(1 for r in g if r['syft_root'] == 0)}"
              f"  median share of deps.dev deps found: {st.median([r['deps_dev_found_at_root']/r['deps_dev'] for r in g]):.0%}"
              f"  root lockfile: {sum(r['root_lockfile'] for r in g)}/{len(g)}")

    # Go: deps.dev gave direct only; go.mod also lists indirect. Redo the weak share on both.
    proj = json.load(open(os.path.join(DATA, "project_scorecards.json")))
    go = [r for r in out if r["system"] == "go"]
    mods = {(n, v) for r in go for n, v in rootp_by[r["repo"]].items()}

    def proj_of(nv):
        n, v = nv
        s, d = get(f"https://api.deps.dev/v3alpha/systems/go/packages/{q(n, safe='')}/versions/{q(v, safe='')}")
        ps = [p["projectKey"]["id"] for p in (d or {}).get("relatedProjects", [])] if s == 200 else []
        return nv, (ps[0] if ps else None)

    with ThreadPoolExecutor(16) as ex:
        m2p = dict(ex.map(proj_of, mods))

    def score(pid):
        s, d = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
        return pid, ((d or {}).get("scorecard") or {}).get("overallScore")

    need = sorted({p for p in m2p.values() if p and p not in proj})
    with ThreadPoolExecutor(16) as ex:
        extra = dict(ex.map(score, need))
    score_of = lambda pid: extra[pid] if pid in extra else (proj.get(pid) or {}).get("score")

    go_rows = []
    for r in go:
        rp = rootp_by[r["repo"]]

        def view(names):
            s = [score_of(m2p.get((n, rp[n]))) for n in names]
            k = [x for x in s if x is not None]
            return (100 * sum(1 for x in k if x < 5) / len(k) if k else float("nan")), len(k), len(s)

        wd, kd, nd = view([n for n in rp if n in dd[r["repo"]]])
        wa, ka, na = view(list(rp))
        go_rows.append({"repo": r["repo"], "direct": nd, "direct_and_indirect": na,
                        "pct_weak_direct": wd, "pct_weak_all": wa,
                        "scored_direct": kd, "scored_all": ka})
    with open(os.path.join(DATA, "go_indirect.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(go_rows[0])); w.writeheader()
        w.writerows([{k: (round(v, 1) if isinstance(v, float) else v) for k, v in x.items()} for x in go_rows])

    ok = [x for x in go_rows if not math.isnan(x["pct_weak_direct"]) and not math.isnan(x["pct_weak_all"])]
    print("\n=== Go with indirect dependencies from go.mod ===")
    print(f"  modules: direct {sum(x['direct'] for x in go_rows)}, with indirect {sum(x['direct_and_indirect'] for x in go_rows)}")
    print(f"  median % weak: direct {st.median([x['pct_weak_direct'] for x in ok]):.1f}%, with indirect {st.median([x['pct_weak_all'] for x in ok]):.1f}%")
    print(f"  projects whose weak share rises: {sum(1 for x in ok if x['pct_weak_all'] > x['pct_weak_direct'])}/{len(ok)}")
    print(f"  modules with no Scorecard, with indirect: {1 - sum(x['scored_all'] for x in go_rows)/sum(x['direct_and_indirect'] for x in go_rows):.0%}")


if __name__ == "__main__":
    main()

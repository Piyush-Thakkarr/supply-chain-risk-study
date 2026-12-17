"""Known vulnerabilities in what Syft finds, against what deps.dev lists.

Reads data/syft_root_packages.csv (written by scripts/05_syft_check.py) and asks OSV about
every package version in the repositories' root dependency files. These include development
and build tools, which reach a project's own build machines rather than the people who
install it, so this is a different question from deps.dev's published-package view.
Run: python3 scripts/08_syft_vulns.py
"""
import collections, csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ECO = {"npm": "npm", "pypi": "PyPI", "go": "Go"}


def norm(eco, n):
    return re.sub(r"[-_.]+", "-", n).lower() if eco == "pypi" else n


def main():
    syft = collections.defaultdict(dict)
    for r in csv.DictReader(open(os.path.join(DATA, "syft_root_packages.csv"))):
        syft[r["repo"]][r["name"]] = (r["system"], r["version"])
    scanned = [r for r in csv.DictReader(open(os.path.join(DATA, "syft_comparison.csv")))]
    dd = collections.defaultdict(dict)
    for r in csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))):
        if r["dep_system"] == r["parent_system"]:
            dd[r["parent_repo"]][norm(r["dep_system"], r["dep_name"])] = r["dep_vulns"]

    keys = sorted({(e, n, v) for pk in syft.values() for n, (e, v) in pk.items() if v})
    vul = {}
    for i in range(0, len(keys), 500):
        chunk = keys[i:i + 500]
        s, d = get("https://api.osv.dev/v1/querybatch",
                   {"queries": [{"package": {"name": n, "ecosystem": ECO[e]}, "version": v} for e, n, v in chunk]}, timeout=120)
        vul.update({k: len((x or {}).get("vulns") or []) for k, x in zip(chunk, d["results"])})
    print(f"package versions in root dependency files: {len(keys)}; with a known vulnerability: {sum(1 for v in vul.values() if v)}")

    tot = collections.Counter()
    print(f"\n{'repo':28}{'syft root':>10}{'vulnerable':>11}{'not in deps.dev list':>22}{'deps.dev vulnerable':>21}")
    for row in scanned:
        repo, e = row["repo"], row["system"]
        vs = {n for n, (_, v) in syft[repo].items() if v and vul.get((e, n, v))}
        only = {n for n in vs if n not in dd[repo]}
        ddv = sum(1 for c in dd[repo].values() if c not in ("", "None") and int(c) > 0)
        tot[e, "syft"] += len(vs); tot[e, "only"] += len(only); tot[e, "dd"] += ddv
        tot[e, "proj_only"] += bool(only); tot[e, "proj_dd0_syft_vuln"] += bool(vs) and ddv == 0
        if vs or ddv:
            print(f"{repo[:27]:28}{row['syft_root']:>10}{len(vs):11}{len(only):22}{ddv:21}")
    print()
    for e in ("npm", "pypi", "go"):
        n = sum(1 for r in scanned if r["system"] == e)
        print(f"  {e:5} n={n:2}  vulnerable in Syft view {tot[e,'syft']:3}, absent from deps.dev's list {tot[e,'only']:3};"
              f" vulnerable in deps.dev view {tot[e,'dd']:2}; projects clean in deps.dev but not in Syft {tot[e,'proj_dd0_syft_vuln']}")


if __name__ == "__main__":
    main()

"""Are the 15 'stale' Criticality picks stand-ins for a newer package, or genuine last releases?

A pick is stale when its sampled version was published before 2024-07-01 (scripts/09). For Go,
every newer major-version path (/v2 to /v5) is checked. For npm, the successor names below were
written down by hand and each one is checked against deps.dev: it counts only if its default
version resolves back to the same repository. Nothing here is found automatically: deps.dev's
project-to-packages listing also returns third-party copies, so it cannot tell a successor from a fork.
Run: python3 scripts/10_check_stale_picks.py
"""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
NPM_CANDIDATES = {"jupyterlab/jupyterlab": ["@jupyterlab/application"], "ueberdosis/tiptap": ["@tiptap/core"],
                  "request/request": [], "angular/angular-cli": ["@angular/cli"], "apollographql/apollo-client": ["@apollo/client"],
                  "mrdoob/three.js": ["three"], "apollographql/apollo-server": ["@apollo/server"]}


def default(system, pkg):
    s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(pkg, safe='')}")
    v = next((x for x in (d or {}).get("versions", []) if x.get("isDefault")), None) if s == 200 else None
    return (v["versionKey"]["version"], (v.get("publishedAt") or "")[:10]) if v else (None, None)


def maps_back(system, pkg, ver, repo):
    s, d = get(f"https://api.deps.dev/v3alpha/systems/{system}/packages/{q(pkg, safe='')}/versions/{q(ver, safe='')}")
    return ("github.com/" + repo).lower() in [p["projectKey"]["id"].lower() for p in (d or {}).get("relatedProjects", [])]


def main():
    with open(os.path.join(DATA, "projects_by_criticality.csv"), newline="") as f:
        stale = [p for p in csv.DictReader(f) if p["published"] and p["published"] < "2024-07-01"]
    standin, genuine, unclear = [], [], []
    for p in stale:
        repo, system = p["repo"], p["system"]
        if system == "go":
            newer = [(f"{p['package']}{s}", *default("go", f"{p['package']}{s}")) for s in ("/v2", "/v3", "/v4", "/v5")]
            newer = [n for n in newer if n[1] and maps_back("go", n[0], n[1], repo)]
        else:
            newer = [(c, *default("npm", c)) for c in NPM_CANDIDATES.get(repo, [])]
            newer = [n for n in newer if n[1] and maps_back("npm", n[0], n[1], repo)]
        s, reg = get(f"https://registry.npmjs.org/{q(p['package'], safe='@')}") if system == "npm" else (None, None)
        latest = (reg or {}).get("dist-tags", {}).get("latest")
        deprecated = bool((reg or {}).get("versions", {}).get(latest, {}).get("deprecated")) if reg else None
        label = f"{p['package'].split('/')[-1]}@{p['version']} ({p['published']})"
        if newer:
            standin.append(label)
            print(f"  stand-in  {label:52} newer: " + ", ".join(f"{n}@{v} ({d})" for n, v, d in newer))
        elif system == "npm" and latest == p["version"]:
            genuine.append(label)
            print(f"  genuine   {label:52} is the package's own latest release; deprecated={deprecated}")
        else:
            unclear.append(label)
            print(f"  unclear   {label:52} no newer package or path found")
    print(f"\nstale picks {len(stale)}: stand-ins {len(standin)}, genuine last releases {len(genuine)}, unclear {len(unclear)}")


if __name__ == "__main__":
    main()

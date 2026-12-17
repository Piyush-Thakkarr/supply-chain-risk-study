"""BEAR's Fair reporting question: are the shared weak packages neglected, or small and finished?

For the 12 weak packages reached by the most projects (scripts/03_analyse.py, Q3): release
history from npm and PyPI, listed maintainers, known vulnerabilities in the latest release
(OSV), and the Scorecard result date and reason for its Maintained check (deps.dev).
Then: how fresh is the Scorecard data, and does the date gap explain why the two official
sources disagree?
Run: python3 scripts/07_fair_reporting.py
"""
import collections, csv, datetime as dt, json, os, random, statistics as st, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get, q

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TODAY = dt.date(2026, 12, 17)          # the pull date of this study
PKGS = [("npm", "function-bind"), ("npm", "hasown"), ("pypi", "annotated-types"), ("pypi", "h11"),
        ("pypi", "mdurl"), ("pypi", "pyyaml"), ("npm", "gopd"), ("npm", "graceful-fs"),
        ("npm", "generator-function"), ("npm", "get-intrinsic"), ("npm", "has-symbols"), ("npm", "color-convert")]


def profile(sp, proj_of, proj):
    system, name = sp
    out = {"system": system, "package": name}
    if system == "npm":
        s, d = get(f"https://registry.npmjs.org/{q(name, safe='@')}")
        lat = d["dist-tags"]["latest"]
        out.update(latest=lat, releases=len(d["versions"]), last_release=d["time"][lat][:10],
                   maintainers=len(d.get("maintainers", [])))
        dates = [v[:10] for k, v in d["time"].items() if k not in ("created", "modified")]
    else:
        s, d = get(f"https://pypi.org/pypi/{q(name)}/json")
        lat = d["info"]["version"]
        out.update(latest=lat, releases=sum(1 for f in d["releases"].values() if f),
                   last_release=min(x["upload_time_iso_8601"] for x in d["releases"][lat])[:10], maintainers="")
        dates = [min(x["upload_time_iso_8601"] for x in f)[:10] for f in d["releases"].values() if f]
    out["_release_dates"] = sorted(dates)
    out["days_since_release"] = (TODAY - dt.date.fromisoformat(out["last_release"])).days
    pid = proj_of.get((system, name.lower()))
    s, pd = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
    sc = (pd or {}).get("scorecard") or {}
    checks = {c["name"]: c for c in sc.get("checks", [])}
    out.update(repo=pid, scorecard=sc.get("overallScore"), scorecard_date=(sc.get("date") or "")[:10],
               maintained=checks.get("Maintained", {}).get("score"),
               maintained_reason=checks.get("Maintained", {}).get("reason"),
               checks_below_5=" ".join(sorted(k for k, c in checks.items() if c.get("score") is not None and 0 <= c["score"] < 5)))
    return out


def main():
    proj_of = {}
    for r in csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))):
        if r["dep_project"]:
            proj_of.setdefault((r["dep_system"], r["dep_name"].lower()), r["dep_project"])
    proj = json.load(open(os.path.join(DATA, "project_scorecards.json")))
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda sp: profile(sp, proj_of, proj), PKGS))
    s, osv = get("https://api.osv.dev/v1/querybatch", {"queries": [
        {"package": {"name": r["package"], "ecosystem": {"npm": "npm", "pypi": "PyPI"}[r["system"]]}, "version": r["latest"]}
        for r in res]}, timeout=60)
    for r, o in zip(res, osv["results"]):
        r["vulns_in_latest"] = len((o or {}).get("vulns") or [])
    with open(os.path.join(DATA, "weak_packages.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in res[0] if not k.startswith("_")], extrasaction="ignore")
        w.writeheader(); w.writerows(res)

    print("=== the 12 shared weak packages ===")
    for r in res:
        print(f"  {r['package']:20} score {r['scorecard']}  last release {r['last_release']} ({r['days_since_release']} days)"
              f"  releases {r['releases']}  Maintained {r['maintained']}  vulns {r['vulns_in_latest']}")
    print(f"  released in the last year: {sum(1 for r in res if r['days_since_release'] <= 365)};"
          f" last release over two years ago: {sum(1 for r in res if r['days_since_release'] > 730)};"
          f" known vulnerabilities in latest releases: {sum(r['vulns_in_latest'] for r in res)}")
    npm = [r for r in res if r["system"] == "npm"]
    print(f"  npm with one listed maintainer: {sum(1 for r in npm if r['maintainers'] == 1)}/{len(npm)};"
          f" repo owners with more than one: {[(o, n) for o, n in collections.Counter(r['repo'].split('/')[1] for r in res).items() if n > 1]}")
    fails = collections.Counter(c for r in res for c in r["checks_below_5"].split())
    print("  checks below 5:", ", ".join(f"{c} {n}" for c, n in fails.most_common()))
    sdate = {r["scorecard_date"] for r in res}
    print(f"  Scorecard result dates: {sorted(sdate)}")
    for r in res:
        d0 = dt.date.fromisoformat(r["scorecard_date"])
        # any release in the window, not only the latest one
        r["released_90d_before_scorecard"] = any(0 <= (d0 - dt.date.fromisoformat(x)).days <= 90 for x in r["_release_dates"])
    print("  any release in the 90 days before its Scorecard date:",
          ", ".join(f"{r['package']} (Maintained {r['maintained']})" for r in res if r["released_90d_before_scorecard"]))

    print("\n=== does the date gap explain the two sources disagreeing? (same 400 as scripts/03) ===")
    scored = sorted(p for p, v in proj.items() if v.get("score") is not None)
    random.seed(0)
    picks = random.sample(scored, min(400, len(scored)))

    def both(pid):
        s1, d1 = get(f"https://api.deps.dev/v3alpha/projects/{q(pid, safe='')}")
        s2, d2 = get(f"https://api.securityscorecards.dev/projects/{pid}")
        a, b = (d1 or {}).get("scorecard") or {}, d2 or {}
        return a.get("overallScore"), (a.get("date") or "")[:10], b.get("score"), (b.get("date") or "")[:10]

    with ThreadPoolExecutor(12) as ex:
        out = [x for x in ex.map(both, picks) if x[0] is not None and x[2] is not None]
    print(f"  answered by both {len(out)}; deps.dev dates {collections.Counter(x[1] for x in out).most_common(2)};"
          f" securityscorecards.dev dates from {min(x[3] for x in out)} to {max(x[3] for x in out)}")
    gap = [(abs((dt.date.fromisoformat(x[3]) - dt.date.fromisoformat(x[1])).days), abs(x[0] - x[2])) for x in out]
    for lo, hi, lbl in ((0, 30, "within 30 days"), (31, 90, "31 to 90 days"), (91, 10 ** 6, "over 90 days")):
        g = [d for a, d in gap if lo <= a <= hi]
        if g:
            print(f"    date gap {lbl:15} n={len(g):3}  exactly equal {sum(1 for v in g if v == 0) / len(g):.0%}  mean abs diff {st.mean(g):.3f}")
    xs, ys = [a for a, _ in gap], [d for _, d in gap]
    mx, my = st.mean(xs), st.mean(ys)
    r = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / (st.pstdev(xs) * st.pstdev(ys) * len(xs))
    print(f"    correlation of date gap with score difference: r = {r:+.2f}")


if __name__ == "__main__":
    main()

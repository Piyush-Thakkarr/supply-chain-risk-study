"""Answer the inherited-risk question from inside GUAC, then check GUAC against OSV directly.

Needs the GUAC server that scripts/11_guac_pipeline.sh started, on localhost:8080, and the
CycloneDX SBOMs it wrote to .cache/guac/sboms. Writes data/guac_by_project.csv.
Run: python3 scripts/12_guac_query.py
"""
import collections, csv, glob, json, os, statistics as st, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import get

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SBOMS = os.path.join(ROOT, ".cache", "guac", "sboms")
GQL = os.environ.get("GUAC_GQL", "http://localhost:8080/query")
PKG = "type namespaces { namespace names { name versions { id version } } }"
SRC = "type namespaces { namespace names { name } }"


def gql(query):
    req = urllib.request.Request(GQL, data=json.dumps({"query": query}).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    if d.get("errors"):
        sys.exit("GUAC query failed: " + json.dumps(d["errors"])[:500])
    return d["data"]


def versions(p):
    return [(p["type"], ns["namespace"], n["name"], v["version"], v["id"])
            for ns in p.get("namespaces", []) for n in ns.get("names", []) for v in n.get("versions", [])]


def src_keys(s):
    return [f"{ns['namespace']}/{n['name']}".lower() for ns in s["namespaces"] for n in ns["names"]]


def main():
    uuid2name, libs = {}, {}
    for f in glob.glob(os.path.join(SBOMS, "*.cdx.json")):
        d = json.load(open(f))
        name = os.path.basename(f).replace(".cdx.json", "")
        uuid2name[d["serialNumber"]] = name
        libs[name] = {c["purl"] for c in d.get("components", []) if c.get("type") == "library" and "@" in (c.get("purl") or "")}

    sboms = {}
    for h in gql("{ HasSBOM(hasSBOMSpec: {}) { uri includedSoftware { __typename ... on Package { " + PKG + " } } } }")["HasSBOM"]:
        name = uuid2name.get(h["uri"].rsplit("/", 1)[-1], h["uri"])
        sboms[name] = [x for s in h["includedSoftware"] if s["__typename"] == "Package" for x in versions(s)]
    vuln, checked = set(), set()
    for c in gql("{ CertifyVuln(certifyVulnSpec: {}) { package { " + PKG + " } vulnerability { type } } }")["CertifyVuln"]:
        for x in versions(c["package"]):
            checked.add(x[4])
            if c["vulnerability"]["type"] != "novuln":
                vuln.add(x[4])
    # GUAC can link one package to several source repos and returns them in no fixed order,
    # so collect every link and take the alphabetically first, to make the result repeatable.
    ver_links, name_links = collections.defaultdict(set), collections.defaultdict(set)
    for h in gql("{ HasSourceAt(hasSourceAtSpec: {}) { package { type namespaces { namespace names { name versions { id } } } } source { " + SRC + " } } }")["HasSourceAt"]:
        key = src_keys(h["source"])[0]
        for ns in h["package"]["namespaces"]:
            for n in ns["names"]:
                if n["versions"]:
                    for v in n["versions"]:
                        ver_links[v["id"]].add(key)
                else:
                    name_links[(h["package"]["type"], ns["namespace"], n["name"])].add(key)
    by_ver = {k: sorted(v)[0] for k, v in ver_links.items()}
    by_name = {k: sorted(v)[0] for k, v in name_links.items()}
    multi = sum(1 for v in ver_links.values() if len(v) > 1) + sum(1 for v in name_links.values() if len(v) > 1)
    print(f"packages GUAC links to more than one source repo: {multi}")
    score, dates = {}, collections.Counter()
    for s in gql("{ scorecards(scorecardSpec: {}) { source { " + SRC + " } scorecard { aggregateScore timeScanned } } }")["scorecards"]:
        for k in src_keys(s["source"]):
            score[k] = s["scorecard"]["aggregateScore"]
        dates[s["scorecard"]["timeScanned"][:10]] += 1
    print(f"GUAC: {len(sboms)} SBOMs, {len(checked)} package versions OSV-checked, {len(vuln)} vulnerable; "
          f"Scorecard dates {dates.most_common(2)}")

    allp = sorted({p for v in libs.values() for p in v})
    osv = {}
    for i in range(0, len(allp), 500):
        s, d = get("https://api.osv.dev/v1/querybatch", {"queries": [{"package": {"purl": p.split("?")[0]}} for p in allp[i:i + 500]]}, timeout=120)
        osv.update({p: bool((x or {}).get("vulns")) for p, x in zip(allp[i:i + 500], d["results"])})

    out = []
    for name, pk in sorted(sboms.items()):
        src = [by_ver.get(vid) or by_name.get((t, ns, nm)) for t, ns, nm, ver, vid in pk]
        sc = [score.get(s) for s in src if s and score.get(s) is not None]
        out.append({"project": name.replace("__", "/", 1), "guac_packages": len(pk), "with_source": sum(1 for s in src if s),
                    "with_scorecard": len(sc), "weak": sum(1 for v in sc if v < 5),
                    "guac_vulnerable": sum(1 for x in pk if x[4] in vuln),
                    "osv_direct_vulnerable": sum(1 for p in libs.get(name, ()) if osv.get(p))})
    with open(os.path.join(DATA, "guac_by_project.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

    T = {k: sum(o[k] for o in out) for k in ("guac_packages", "with_source", "with_scorecard", "weak", "guac_vulnerable")}
    print(f"packages {T['guac_packages']}; with a source link {T['with_source'] / T['guac_packages']:.0%}; "
          f"with a Scorecard {T['with_scorecard'] / T['guac_packages']:.0%}; weak {T['weak'] / T['with_scorecard']:.0%} of scored; "
          f"vulnerable occurrences {T['guac_vulnerable']}")
    same = [o for o in out if o["guac_vulnerable"] == o["osv_direct_vulnerable"]]
    print(f"GUAC and a direct OSV query agree on the vulnerable count for {len(same)}/{len(out)} projects; differ: "
          + ", ".join(f"{o['project']} {o['guac_vulnerable']} vs {o['osv_direct_vulnerable']}" for o in out if o not in same))

    dd = collections.defaultdict(list)
    for r in csv.DictReader(open(os.path.join(DATA, "dependencies.csv"))):
        if r["dep_score"] not in ("", "None"):
            dd[r["parent_repo"]].append(float(r["dep_score"]))
    pairs = [(o, 100 * o["weak"] / o["with_scorecard"], 100 * sum(1 for d in dd[o["project"]] if d < 5) / len(dd[o["project"]]))
             for o in out if o["with_scorecard"] >= 3 and len(dd[o["project"]]) >= 3]
    print(f"\nsame projects, both views with >=3 scored dependencies: {len(pairs)}")
    print(f"  median weak share: GUAC view {st.median(p[1] for p in pairs):.0f}%, deps.dev view {st.median(p[2] for p in pairs):.0f}%;"
          f" GUAC higher for {sum(1 for p in pairs if p[1] > p[2])}, lower for {sum(1 for p in pairs if p[1] < p[2])}")
    for o, g, d in sorted(pairs, key=lambda t: t[1] - t[2])[:3] + sorted(pairs, key=lambda t: t[1] - t[2])[-3:]:
        print(f"    {o['project']:28} GUAC {g:3.0f}% (n={o['with_scorecard']})  deps.dev {d:3.0f}% (n={len(dd[o['project']])})")


if __name__ == "__main__":
    main()

"""The headline numbers in REPORT.md come out of the committed data."""
import collections, csv, os, statistics as st, unittest
from helpers import DATA, load

analyse = load("03_analyse.py")


def by_band(per, key="pscore", val="pct_weak"):
    return [round(st.median([d[val] for d in per if lo <= d[key] < hi])) for lo, hi in ((0, 5), (5, 7), (7, 11))]


class TestStarSampleHeadline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows, parents, _ = analyse.load()
        cls.rows, cls.per = rows, analyse.per_project(rows, parents)

    def test_usable_projects(self):
        self.assertEqual(len(self.per), 59)

    def test_correlations(self):
        x = [d["pscore"] for d in self.per]
        self.assertEqual(round(analyse.pearson(x, [d["mean_dep"] for d in self.per]), 3), 0.434)
        self.assertEqual(round(analyse.pearson(x, [d["pct_weak"] for d in self.per]), 3), -0.464)

    def test_medians(self):
        self.assertEqual(round(st.median(d["pct_weak"] for d in self.per)), 60)
        self.assertEqual(by_band(self.per), [72, 54, 37])
        self.assertEqual(sum(1 for d in self.per if d["pct_weak"] == 0), 3)

    def test_threshold_sensitivity(self):
        s = [r["dep_score"] for r in self.rows if r["dep_score"] is not None]
        self.assertEqual([round(100 * sum(1 for v in s if v < t) / len(s)) for t in (3, 4, 5, 6, 7)], [19, 46, 61, 74, 86])

    def test_self_referential_edges(self):
        self.assertEqual(sum(1 for r in self.rows if r["dep_project"] == "github.com/" + r["parent_repo"]), 38)

    def test_shared_weak_packages(self):
        seen = collections.defaultdict(set)
        for r in self.rows:
            if r["dep_score"] is not None and r["dep_score"] < 5:
                seen[r["dep_name"]].add(r["parent_repo"])
        for name in ("function-bind", "hasown", "annotated-types", "h11"):
            self.assertEqual(len(seen[name]), 16, name)


class TestDependentsSample(unittest.TestCase):
    def test_headline(self):
        by = collections.defaultdict(list)
        with open(os.path.join(DATA, "dependencies_by_dependents.csv"), newline="") as f:
            for r in csv.DictReader(f):
                by[r["parent_repo"]].append(r)
        per = []
        for g in by.values():
            if g[0]["parent_score"] in ("", "None"):
                continue
            ds = [float(r["dep_score"]) for r in g if r["dep_score"] not in ("", "None")]
            if len(ds) >= 3:
                per.append({"pscore": float(g[0]["parent_score"]), "pct_weak": 100 * sum(1 for d in ds if d < 5) / len(ds)})
        self.assertEqual(len(per), 48)
        self.assertEqual(round(analyse.pearson([d["pscore"] for d in per], [d["pct_weak"] for d in per]), 3), -0.642)
        self.assertEqual(round(st.median(d["pct_weak"] for d in per)), 40)
        self.assertEqual(by_band(per), [80, 35, 11])


if __name__ == "__main__":
    unittest.main()


class TestCriticalitySample(unittest.TestCase):
    def test_headline(self):
        with open(os.path.join(DATA, "projects_by_criticality.csv"), newline="") as f:
            projects = list(csv.DictReader(f))
        self.assertEqual(len(projects), 90)
        stale = {p["repo"] for p in projects if p["published"] and p["published"] < "2024-07-01"}
        self.assertEqual(len(stale), 15)
        by = collections.defaultdict(list)
        with open(os.path.join(DATA, "dependencies_by_criticality.csv"), newline="") as f:
            for r in csv.DictReader(f):
                by[r["parent_repo"]].append(r)

        def per(drop=()):
            out = []
            for repo, g in by.items():
                if repo in drop or g[0]["parent_score"] in ("", "None"):
                    continue
                ds = [float(r["dep_score"]) for r in g if r["dep_score"] not in ("", "None")]
                if len(ds) >= 3:
                    out.append({"pscore": float(g[0]["parent_score"]), "pct_weak": 100 * sum(1 for d in ds if d < 5) / len(ds)})
            return out
        allp, kept = per(), per(stale)
        self.assertEqual((len(allp), len(kept)), (70, 57))
        self.assertEqual(round(st.median(d["pct_weak"] for d in allp)), 44)
        self.assertEqual(round(st.median(d["pct_weak"] for d in kept)), 34)
        self.assertEqual(round(analyse.pearson([d["pscore"] for d in allp], [d["pct_weak"] for d in allp]), 3), -0.426)
        self.assertEqual(by_band(allp), [88, 50, 33])


class TestQuestionOneChecks(unittest.TestCase):
    def test_most_failed_checks(self):
        rows, parents, proj = analyse.load()
        fails, tot = collections.defaultdict(collections.Counter), collections.Counter()
        for p in parents:
            ch = (proj.get("github.com/" + p["repo"]) or {}).get("checks") or {}
            if ch:
                tot[p["system"]] += 1
                for name, v in ch.items():
                    if v is not None and v < 5:
                        fails[name][p["system"]] += 1
        self.assertEqual((tot["npm"], tot["pypi"], tot["go"]), (26, 15, 23))
        self.assertEqual([fails["CII-Best-Practices"][e] for e in ("npm", "pypi", "go")], [26, 15, 21])
        self.assertEqual([fails["Fuzzing"][e] for e in ("npm", "pypi", "go")], [25, 8, 16])
        self.assertEqual([fails["Packaging"][e] for e in ("npm", "pypi", "go")], [22, 7, 12])


class TestSyftAndGo(unittest.TestCase):
    def test_syft_against_depsdev(self):
        with open(os.path.join(DATA, "syft_comparison.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        for eco, empty, found in (("npm", 3, 70), ("pypi", 4, 0), ("go", 0, 100)):
            g = [r for r in rows if r["system"] == eco and int(r["deps_dev"])]
            self.assertEqual(sum(1 for r in g if r["syft_root"] == "0"), empty, eco)
            self.assertEqual(round(100 * st.median(int(r["deps_dev_found_at_root"]) / int(r["deps_dev"]) for r in g)), found, eco)

    def test_go_indirect(self):
        with open(os.path.join(DATA, "go_indirect.csv"), newline="") as f:
            g = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["direct"]) for r in g), 403)
        self.assertEqual(sum(int(r["direct_and_indirect"]) for r in g), 828)
        self.assertEqual(st.median(float(r["pct_weak_direct"]) for r in g), 54.5)
        self.assertEqual(st.median(float(r["pct_weak_all"]) for r in g), 61.5)
        self.assertEqual(sum(1 for r in g if float(r["pct_weak_all"]) > float(r["pct_weak_direct"])), 7)


class TestFairReporting(unittest.TestCase):
    def test_weak_package_profile(self):
        with open(os.path.join(DATA, "weak_packages.csv"), newline="") as f:
            w = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["vulns_in_latest"]) for r in w), 0)
        self.assertEqual(sum(1 for r in w if int(r["days_since_release"]) <= 365), 4)
        self.assertEqual(sum(1 for r in w if int(r["days_since_release"]) > 730), 4)
        self.assertEqual(sum(1 for r in w if "Code-Review" in r["checks_below_5"].split()), 10)
        npm = [r for r in w if r["system"] == "npm"]
        self.assertEqual(sum(1 for r in npm if r["maintainers"] == "1"), 7)


class TestSharedWeakInCriticalitySample(unittest.TestCase):
    def test_counts(self):
        seen = collections.defaultdict(set)
        with open(os.path.join(DATA, "dependencies_by_criticality.csv"), newline="") as f:
            for r in csv.DictReader(f):
                if r["dep_score"] not in ("", "None") and float(r["dep_score"]) < 5:
                    seen[r["dep_name"].lower()].add(r["parent_repo"])
        got = {n: len(seen[n]) for n in ("function-bind", "hasown", "pyyaml", "h11", "mdurl", "annotated-types",
                                         "github.com/davecgh/go-spew", "debug")}
        self.assertEqual(got, {"function-bind": 9, "hasown": 9, "pyyaml": 6, "h11": 4, "mdurl": 3,
                               "annotated-types": 3, "github.com/davecgh/go-spew": 12, "debug": 11})


class TestSyftVersions(unittest.TestCase):
    def test_counts_that_changed(self):
        with open(os.path.join(DATA, "syft_versions.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        changed = {r["repo"]: (int(r["syft_1_18_1_root"]), int(r["syft_1_58_0_root"]))
                   for r in rows if r["syft_1_18_1_root"] != r["syft_1_58_0_root"]}
        self.assertEqual(changed, {"chartjs/Chart.js": (16, 1909), "webpack/webpack": (1215, 82),
                                   "gatsbyjs/gatsby": (2727, 1666), "pallets/flask": (0, 80),
                                   "jesseduffield/lazygit": (0, 66)})


class TestQuestionOneFullTable(unittest.TestCase):
    def test_all_ten_rows(self):
        rows, parents, proj = analyse.load()
        fails = collections.defaultdict(collections.Counter)
        for p in parents:
            for name, v in ((proj.get("github.com/" + p["repo"]) or {}).get("checks") or {}).items():
                if v is not None and v < 5:
                    fails[name][p["system"]] += 1
        want = {"CII-Best-Practices": [26, 15, 21], "Signed-Releases": [26, 13, 21], "Branch-Protection": [22, 13, 19],
                "Fuzzing": [25, 8, 16], "Pinned-Dependencies": [21, 11, 15], "Token-Permissions": [18, 10, 19],
                "SAST": [18, 10, 16], "Packaging": [22, 7, 12], "Code-Review": [15, 5, 10], "Security-Policy": [12, 5, 7]}
        self.assertEqual({k: [fails[k][e] for e in ("npm", "pypi", "go")] for k in want}, want)

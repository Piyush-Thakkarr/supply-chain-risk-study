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

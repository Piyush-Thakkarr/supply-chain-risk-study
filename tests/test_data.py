"""The committed data is what the report describes."""
import csv, json, os, unittest
from helpers import DATA


def rows(name):
    with open(os.path.join(DATA, name), newline="") as f:
        return list(csv.DictReader(f))


class TestStarSample(unittest.TestCase):
    def test_ninety_projects_thirty_per_ecosystem(self):
        p = rows("projects.csv")
        self.assertEqual(len(p), 90)
        for eco in ("npm", "pypi", "go"):
            self.assertEqual(sum(1 for r in p if r["system"] == eco), 30)

    def test_dependency_edges(self):
        self.assertEqual(len(rows("dependencies.csv")), 10661)

    def test_every_edge_belongs_to_a_sampled_project(self):
        parents = {r["repo"] for r in rows("projects.csv")}
        self.assertTrue({r["parent_repo"] for r in rows("dependencies.csv")} <= parents)

    def test_go_is_direct_only(self):
        rels = {r["relation"] for r in rows("dependencies.csv") if r["parent_system"] == "go"}
        self.assertEqual(rels, {"DIRECT"})

    def test_sample_rule_written_down(self):
        with open(os.path.join(DATA, "sample.json")) as f:
            doc = json.load(f)
        self.assertIn("isDefault", doc["rule"])
        self.assertEqual(sum(len(v) for v in doc["sample"].values()), 90)


class TestOtherSamples(unittest.TestCase):
    def test_dependents_sample(self):
        p = rows("projects_by_dependents.csv")
        self.assertEqual(len(p), 60)
        self.assertEqual({r["system"] for r in p}, {"npm", "pypi"})

    def test_syft_outputs(self):
        self.assertEqual(len(rows("syft_comparison.csv")), 27)
        self.assertEqual(len(rows("go_indirect.csv")), 9)
        self.assertEqual(len(rows("syft_versions.csv")), 27)

    def test_weak_packages(self):
        self.assertEqual(len(rows("weak_packages.csv")), 12)


if __name__ == "__main__":
    unittest.main()


class TestGuac(unittest.TestCase):
    def test_guac_results(self):
        g = rows("guac_by_project.csv")
        self.assertEqual(len(g), 27)
        self.assertEqual(sum(1 for r in g if r["guac_vulnerable"] == r["osv_direct_vulnerable"]), 26)
        total = sum(int(r["guac_packages"]) for r in g)
        scored = sum(int(r["with_scorecard"]) for r in g)
        self.assertEqual(total, 11218)
        self.assertEqual(round(100 * sum(int(r["weak"]) for r in g) / scored), 59)

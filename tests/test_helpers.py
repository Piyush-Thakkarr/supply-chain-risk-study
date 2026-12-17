"""Small helpers that the results depend on, tested without the network."""
import unittest
from unittest import mock
from helpers import load
import common

syft = load("05_syft_check.py")


class TestDefaultVersion(unittest.TestCase):
    def test_takes_isdefault_not_last_in_list(self):
        # deps.dev lists versions out of release order; the last entry is not the current release
        fake = {"versions": [{"versionKey": {"version": "0.187.0"}, "isDefault": True},
                             {"versionKey": {"version": "0.99.0"}}]}
        with mock.patch.object(common, "get", return_value=(200, fake)):
            self.assertEqual(common.default_version("npm", "three"), "0.187.0")

    def test_no_default_gives_none(self):
        with mock.patch.object(common, "get", return_value=(404, None)):
            self.assertIsNone(common.default_version("npm", "missing"))


class TestSyftHelpers(unittest.TestCase):
    def test_pypi_names_normalised(self):
        self.assertEqual(syft.norm("pypi", "Zope.Interface"), "zope-interface")
        self.assertEqual(syft.norm("pypi", "typing_extensions"), "typing-extensions")
        self.assertEqual(syft.norm("npm", "@Scope/Pkg"), "@Scope/Pkg")

    def test_only_root_dependency_files_count(self):
        self.assertTrue(syft.is_root("/package-lock.json"))
        self.assertTrue(syft.is_root("/go.mod"))
        self.assertTrue(syft.is_root("/requirements-dev.txt"))
        self.assertFalse(syft.is_root("/docs/package-lock.json"))
        self.assertFalse(syft.is_root("/examples/celery/requirements.txt"))
        self.assertFalse(syft.is_root("/README.md"))


class TestPearson(unittest.TestCase):
    def test_known_values(self):
        analyse = load("03_analyse.py")
        self.assertAlmostEqual(analyse.pearson([1, 2, 3], [2, 4, 6]), 1.0)
        self.assertAlmostEqual(analyse.pearson([1, 2, 3], [3, 2, 1]), -1.0)


if __name__ == "__main__":
    unittest.main()

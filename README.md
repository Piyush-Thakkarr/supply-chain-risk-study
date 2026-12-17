# Inherited supply chain risk across open source ecosystems

A one-day study of whether well-maintained open source projects still depend on
poorly-maintained packages, across npm, PyPI and Go.

Written for the OpenSSF BEAR project (LFX Mentorship, Winter 2027) to work through its
three questions on a real sample before applying.

**[Read the report](REPORT.md)** for the numbers, the figures and the limits.

## What it found

- Higher-scoring projects do carry better dependencies, but only moderately: r = -0.46 between
  a project's Scorecard score and the share of its dependencies scoring below 5.0.
- That is not much comfort. Median weak share falls from 72% for projects scoring below 5.0,
  to 54% in the middle, to **37% for projects scoring 7.0 and above**. Better, but not clean,
  and the median project across the sample is still at 60%.
- Twelve tiny utility packages, all scoring under 5, are each reached by between 13 and 16 of
  a sample of 90 unrelated projects.
- The most-failed Scorecard checks are the two projects have to opt into, so a plain ranking of
  "most failed checks" mostly measures participation.
- 16% of dependency edges have no Scorecard at all. They are excluded, not counted as good.
- The two official sources for a Scorecard score disagree by 0.28 on average, so roughly one
  classification in 14 flips depending on which API you asked.
- Checked against **Syft** SBOMs of the same releases for 27 projects: Syft never read a
  `pyproject.toml`, so 4 of 8 Python projects came out empty; 3 of 10 npm libraries commit no
  lockfile, so they came out empty too; and moving from Syft v1.18.1 to v1.58.0 changed the
  package count for 5 of 27.
- For Go, Syft recovers the indirect dependencies deps.dev leaves out. The tree doubles and the
  median weak share rises from 54.5% to 61.5%, worse for 7 of 9 projects.

![project score against weak dependency share](fig1_parent_vs_weak_deps.png)

## Reproducing

No API keys needed. All four APIs used (deps.dev, OSV, securityscorecards.dev, the GitHub
search API) are public and unauthenticated.

```
python3 scripts/01_build_sample.py   # picks 90 projects, writes data/sample.json
python3 scripts/02_pull_data.py      # dependency graphs, scores, vulnerabilities
python3 scripts/03_analyse.py        # every number in the report
python3 scripts/04_figures.py        # the two figures
SYFT=/path/to/syft python3 scripts/05_syft_check.py   # the Syft comparison, needs git and Syft
```

Step 1 writes the sample rule to `data/sample.json` before a single score is fetched, so the
rule cannot be tuned once the results are visible. Steps 3 and 4 run on the committed `data/`
alone, with one exception: the source-agreement check at the end of step 3 re-pulls 400 scores
from `api.securityscorecards.dev`, which takes a few seconds.

Re-running step 1 will not reproduce this exact sample: GitHub star counts move, and packages
publish new default versions. The committed `data/` is the snapshot of 2026-12-17 that the
report describes.

`scripts/04_figures.py` needs matplotlib, and `scripts/05_syft_check.py` needs git and Syft
(tested with v1.58.0). Nothing else needs a third-party package.

## Data

| file | what it holds |
|---|---|
| `data/sample.json` | the sample rule, the pull timestamp, the 90 projects, selection hit rates |
| `data/projects.csv` | 90 rows: repo, ecosystem, package, version, stars, Scorecard score |
| `data/dependencies.csv` | 10,661 rows, one per dependency edge, with the dependency's repository, score and vulnerability count |
| `data/syft_comparison.csv` | per project: deps.dev count, Syft count at the root and repo-wide, root files, lockfile |
| `data/go_indirect.csv` | per Go project: direct and indirect module counts and weak share on each |
| `data/syft_versions.csv` | root package counts from Syft v1.18.1 and v1.58.0 for the same checkouts |
| `data/project_scorecards.json` | Scorecard overall score and per-check breakdown for all 3,345 projects touched, parents and dependencies |

## Notes on the APIs

Three things cost time here and are not in the documentation, so they are written down:

- **deps.dev version lists are not in release order.** Taking `versions[-1]` gives Go
  pseudo-versions and, quietly, the wrong npm release: for `three` it returns 0.99.0 when the
  current release is 0.187.0. The current one is flagged `isDefault`.
- **Matching a repo to a package by name picks mirrors and placeholders.** This sample contains
  the npm package `three.js`, an abandoned mirror stuck at 0.77.1, rather than `three`, the real
  three.js package. Both resolve back to `mrdoob/three.js`, so nothing in the data flags it.
  Twelve of the 60 npm and PyPI projects here have twelve or fewer published versions, which is
  the tell. Dropping all twelve barely moves the result, and the report shows by how much, but
  a real study should match on published metadata instead.
- **deps.dev has no resolved dependency graphs for Go.** `:dependencies` returns 404 for every
  Go module on both `v3` and `v3alpha`. Only `:requirements`, the declared `go.mod` direct
  dependencies, is available. So Go is direct-only in this study and npm and PyPI are compared
  on both direct and transitive, which the report states wherever it matters.
- **Scorecard does not need running.** `/v3alpha/projects/<id>` returns `scorecard.overallScore`
  and every per-check score directly.

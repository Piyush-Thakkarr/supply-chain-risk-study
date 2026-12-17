# Inherited supply chain risk across open source ecosystems

A one-day study of whether well-maintained open source projects still depend on
poorly-maintained packages, across npm, PyPI and Go.

Written for the OpenSSF BEAR project (LFX Mentorship, Winter 2027) to work through its
three questions on a real sample before applying.

**[Read the report](REPORT.md)** for the numbers, the figures and the limits.

## What it found

- Higher-scoring projects do carry better dependencies, but only moderately: r = -0.46 between
  a project's Scorecard score and the share of its dependencies scoring below 5.0.
- That is not much comfort. The median project has **60% of its scored dependencies below 5.0**,
  at every point on the score range.
- A handful of tiny utility packages, all scoring under 5, are reached by a sixth or more of a
  sample of 90 unrelated projects.
- The most-failed Scorecard checks are the two projects have to opt into, so a plain ranking of
  "most failed checks" mostly measures participation.
- 16% of dependency edges have no Scorecard at all. They are excluded, not counted as good.
- The two official sources for a Scorecard score disagree by 0.28 on average, so roughly one
  classification in 14 flips depending on which API you asked.

![project score against weak dependency share](fig1_parent_vs_weak_deps.png)

## Reproducing

No API keys needed. All four APIs used (deps.dev, OSV, securityscorecards.dev, the GitHub
search API) are public and unauthenticated.

```
python3 scripts/01_build_sample.py   # picks 90 projects, writes data/sample.json
python3 scripts/02_pull_data.py      # dependency graphs, scores, vulnerabilities
python3 scripts/03_analyse.py        # every number in the report
python3 scripts/04_figures.py        # the two figures
```

Step 1 writes the sample rule to `data/sample.json` before a single score is fetched, so the
rule cannot be tuned once the results are visible. Steps 2 to 4 need only `data/`.

Re-running step 1 will not reproduce this exact sample: GitHub star counts move, and packages
publish new default versions. The committed `data/` is the snapshot of 2026-12-17 that the
report describes.

`scripts/04_figures.py` needs matplotlib. Nothing else needs a third-party package.

## Data

| file | what it holds |
|---|---|
| `data/sample.json` | the sample rule, the pull timestamp, the 90 projects, selection hit rates |
| `data/projects.csv` | 90 rows: repo, ecosystem, package, version, stars, Scorecard score |
| `data/dependencies.csv` | 10,661 rows, one per dependency edge, with the dependency's repository, score and vulnerability count |

## Notes on the APIs

Three things cost time here and are not in the documentation, so they are written down:

- **deps.dev version lists are not in release order.** Taking `versions[-1]` gives Go
  pseudo-versions and, quietly, `three.js 0.77.1` instead of the current release. The current
  one is flagged `isDefault`.
- **deps.dev has no resolved dependency graphs for Go.** `:dependencies` returns 404 for every
  Go module on both `v3` and `v3alpha`. Only `:requirements`, the declared `go.mod` direct
  dependencies, is available. So Go is direct-only in this study and npm and PyPI are compared
  on both direct and transitive, which the report states wherever it matters.
- **Scorecard does not need running.** `/v3alpha/projects/<id>` returns `scorecard.overallScore`
  and every per-check score directly.

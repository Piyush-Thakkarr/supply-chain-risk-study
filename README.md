# Inherited supply chain risk across open source ecosystems

A one-day study of whether well-maintained open source projects still depend on
poorly-maintained packages, across npm, PyPI and Go.

Written for the OpenSSF BEAR project (LFX Mentorship, Winter 2027) to work through its
three questions on a real sample before applying.

**[Read the report](REPORT.md)** for the numbers, the figures and the limits.

## What it found

- **Ranking by stars overstated inherited risk.** Ranked by OpenSSF Criticality Score, the
  median project has 44% weak dependencies (34% with 15 stale picks set aside); ranked by number
  of dependents, 40% for npm and PyPI. By stars it was 60%. How clean the best-scoring projects
  are depends on the sample: 11% to 33% weak, against 33% to 37% by stars.
- Better-scoring projects carry fewer weak dependencies in every sample: r = -0.46 by stars,
  -0.43 by Criticality Score, -0.64 by dependents (npm and PyPI).
- The same small weak packages turn up in the star and dependents samples: pyyaml, h11, mdurl,
  annotated-types, function-bind and hasown. In the Criticality sample only function-bind and hasown
  stay near the top, and Go's go-spew and npm's debug lead.
- Those packages look neglected on paper but mostly are not: none of the 12 most shared has a
  known vulnerability in its latest release, 7 of the 8 npm ones have one maintainer, and their
  low scores come mainly from practice checks: 10 of 12 fail Code-Review, which one maintainer
  cannot pass, and all 12 fail the best-practices badge, pinning and static analysis.
- Checked against **Syft** for 27 projects: Syft read no `pyproject.toml`, so 4 of 8 Python
  projects came out empty; 3 of 10 npm libraries commit no lockfile; the Syft version changed
  the result for 5 of 27; and for Go, Syft recovers indirect dependencies, which raise the median
  weak share from 54.5% to 61.5%.
- Run through **GUAC** for 27 projects: GUAC v1.1.0 rejects the CycloneDX 1.7 that current Syft
  writes, but takes 1.5; its vulnerability counts match a direct OSV query for 26 of 27; and its
  whole-repository view disagrees with deps.dev's published-package view project by project
  (axios: 36% weak against 79%).
- Syft and deps.dev each see vulnerable packages the other misses, mostly build tools on Syft's
  side, so "depends on a vulnerable package" needs a defined view.
- 16% of dependency edges have no Scorecard; all scores are dated 24 August 2026; and the two
  official score sources disagree enough to flip about one classification in 14.
- Matching a repository to a package by name keeps picking old stand-ins: 13 of 90 in the
  Criticality sample are an old package or Go module path where a newer one exists.

![project score against weak dependency share](fig1_parent_vs_weak_deps.png)

## Reproducing

No API keys needed. All four APIs used (deps.dev, OSV, securityscorecards.dev, the GitHub
search API) are public and unauthenticated.

```
python3 scripts/01_build_sample.py   # picks 90 projects, writes data/sample.json
python3 scripts/02_pull_data.py      # dependency graphs, scores, vulnerabilities
python3 scripts/03_analyse.py        # the three questions and the checks on them
python3 scripts/04_figures.py        # the two figures
SYFT=/path/to/syft python3 scripts/05_syft_check.py   # the Syft comparison, needs git and Syft
python3 scripts/06_resample_by_dependents.py           # the sample ranked by dependents
python3 scripts/07_fair_reporting.py                   # the 12 shared weak packages, score dates
python3 scripts/08_syft_vulns.py                       # OSV on what Syft found
python3 scripts/09_resample_by_criticality.py          # the sample ranked by Criticality Score
python3 scripts/10_check_stale_picks.py                # which old picks are stand-ins
SYFT=... GUACGQL=... GUACONE=... bash scripts/11_guac_pipeline.sh   # Syft SBOMs into GUAC
python3 scripts/12_guac_query.py                       # the GUAC results, checked against OSV
python -m unittest discover -s tests                   # 29 offline tests, also run in CI
```

Step 1 writes the sample rule to `data/sample.json` before a single score is fetched, so the
rule cannot be tuned once the results are visible. Steps 3 and 4 run on the committed `data/`
alone, with one exception: the source-agreement check at the end of step 3 re-pulls 400 scores
from `api.securityscorecards.dev`, which takes a few seconds.

Re-running step 1 will not reproduce this exact sample: GitHub star counts move, and packages
publish new default versions. The committed `data/` is the snapshot of 2026-12-17 that the
report describes.

`scripts/04_figures.py` needs matplotlib; `scripts/05_syft_check.py` and `09` need git;
`05` and `11` need Syft (tested with v1.58.0); `11` and `12` need GUAC's `guacgql` and `guacone`
(tested with v1.1.0). Nothing else needs a third-party package.

## Data

| file | what it holds |
|---|---|
| `data/sample.json` | the sample rule, the pull timestamp, the 90 projects, selection hit rates |
| `data/projects.csv` | 90 rows: repo, ecosystem, package, version, stars, Scorecard score |
| `data/dependencies.csv` | 10,661 rows, one per dependency edge, with the dependency's repository, score and vulnerability count |
| `data/syft_comparison.csv` | per project: deps.dev count, Syft count at the root and repo-wide, root files, lockfile |
| `data/go_indirect.csv` | per Go project: direct and indirect module counts and weak share on each |
| `data/syft_versions.csv` | root package counts from Syft v1.18.1 and v1.58.0 for the same checkouts |
| `data/syft_root_packages.csv` | every package Syft found in each repository's root dependency files |
| `data/frame.json`, `data/frame_resolved.json` | the 500-repo star frame per language, and which repos resolve to a package, with dependents counts |
| `data/projects_by_dependents.csv`, `data/dependencies_by_dependents.csv` | the sample ranked by dependents and its 1,461 dependency edges |
| `data/weak_packages.csv` | release history, maintainers, vulnerabilities and Scorecard detail for the 12 shared weak packages |
| `data/sample_by_criticality.json`, `data/projects_by_criticality.csv`, `data/dependencies_by_criticality.csv` | the sample ranked by Criticality Score (snapshot 2025-07-25) and its 7,811 dependency edges |
| `data/guac_by_project.csv` | per project, from GUAC: packages, source links, Scorecards, weak and vulnerable counts, and a direct OSV check |
| `data/project_scorecards_extra.json` | Scorecard results for the 1,548 projects first seen in the dependents and Criticality samples |
| `data/project_scorecards.json` | Scorecard overall score and per-check breakdown for the 3,345 projects the star sample touches, parents and dependencies |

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

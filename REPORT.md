# Do well-scored projects inherit risk from weak dependencies?

A one-day miniature of the OpenSSF BEAR mentorship question, run on 2026-12-17.

Data sources: [deps.dev](https://deps.dev) for dependency graphs and OpenSSF Scorecard
scores, [OSV](https://osv.dev) for known vulnerabilities, the GitHub search API for the
sample frame. The main analysis uses deps.dev's precomputed scores and resolved graphs rather
than running Scorecard itself. For 27 projects the same question is then run through the tool
chain BEAR describes, Syft SBOMs into GUAC with GUAC's own OSV and deps.dev lookups (see
"Through GUAC").

## In short

- **Ranking by stars overstated inherited risk.** Two better samples agree. Ranked by OpenSSF
  Criticality Score, the median project has **44%** of its scored dependencies below 5.0, and
  **34%** once 15 stale picks are set aside; ranked by number of dependents (npm and PyPI only)
  it is **40%**. Ranked by stars it was 60%. For projects that themselves score 7.0 or above the
  figure lands anywhere from 11% to 33% depending on the sample, against 33% to 37% by stars, so that
  part is less settled than the median.
- **The same small weak packages show up in the star and dependents samples**: pyyaml, h11,
  mdurl, annotated-types, function-bind and hasown. In the Criticality sample function-bind and
  hasown are again among the most shared, but Go's go-spew and npm's debug lead.
- **Low scores on those packages mostly describe their size, not neglect.** None of the 12 most
  shared ones has a known vulnerability in its latest release, 7 of the 8 npm ones have a single
  maintainer, and their low scores come mainly from practice checks: 10 of 12 fail Code-Review,
  which a single maintainer cannot pass, and all 12 fail the best-practices badge, dependency
  pinning and static analysis, which small projects rarely set up.
- **SBOM-based pipelines miss data in ways that matter.** Syft read no `pyproject.toml`, so 4 of 8
  Python projects came out empty; 3 of 10 npm libraries commit no lockfile; and the Syft version
  changed the result for 5 of 27 projects. Syft does recover Go's indirect dependencies, which
  deps.dev cannot.
- **The Syft to GUAC pipeline works, with two catches.** GUAC v1.1.0 rejects the CycloneDX 1.7
  that current Syft writes by default, and accepts 1.5. Once in, GUAC's vulnerability counts match
  a direct OSV query for 26 of 27 projects. Its view of a repository and deps.dev's view of the
  published package disagree a lot project by project: axios is 36% weak one way and 79% the other.
- **Scores are not fixed facts.** deps.dev's Scorecard results date from 24 August 2026, and the
  two official sources disagree enough that about one classification in 14 depends on which
  one was asked.

## Sample

Fixed and written to `data/sample.json` before any score was fetched:

> the most-starred GitHub repositories per language (stars > 5000) that publish a package
> deps.dev resolves back to that repository, taking the registry default version, and whose
> default version has at least one dependency; the first 30 per ecosystem in star order.

| ecosystem | frame | repos tried | kept | hit rate |
|---|---|---|---|---|
| npm | 500 | 146 | 30 | 21% |
| PyPI | 500 | 150 | 30 | 20% |
| Go | 500 | 58 | 30 | 52% |

90 projects, 10,661 dependency edges, 5,239 distinct dependency versions.

## Coverage, before any headline

| | count | share |
|---|---|---|
| projects with a Scorecard score | 64 of 90 | 71% |
| dependency edges mapped to a repository | 10,315 | 97% |
| dependency edges with a Scorecard score | 8,944 | 84% |
| dependency edges with no score at all | 1,717 | 16% |
| dependency versions answered by OSV | 5,239 of 5,239 | 100% |
| dependency versions with a known vulnerability | 180 | 3.4% |

16% of dependencies have no Scorecard. They are **excluded** from every percentage below,
never counted as good. Any figure here is therefore about the scored majority.

## Question 1: which Scorecard checks fail most?

Checks scoring below 5, among sampled projects that have a check breakdown.

| check | npm (26) | PyPI (15) | Go (23) |
|---|---|---|---|
| CII-Best-Practices | 26 | 15 | 21 |
| Signed-Releases | 26 | 13 | 21 |
| Branch-Protection | 22 | 13 | 19 |
| Fuzzing | 25 | 8 | 16 |
| Pinned-Dependencies | 21 | 11 | 15 |
| Token-Permissions | 18 | 10 | 19 |
| SAST | 18 | 10 | 16 |
| Packaging | 22 | 7 | 12 |
| Code-Review | 15 | 5 | 10 |
| Security-Policy | 12 | 5 | 7 |

The two most-failed checks are the two nobody opts into. CII-Best-Practices fails for
essentially every project in all three ecosystems, and Signed-Releases nearly so. These
measure participation in a programme, not whether a project is careless, and a ranking of
"most failed checks" that leads with them is close to meaningless.

The differences that do look like ecosystem differences are **Fuzzing** (96% of npm
projects fail it against 53% of PyPI) and **Packaging** (85% of npm against 47% of PyPI).

## Question 2: do good projects still inherit risk?

The obvious framing is to split projects into good and bad. It does not survive the data:
only **13 of 90** projects score 7.0 or above, so a per-ecosystem split is n = 4, n = 6 and
n = 3. For the record, 9 of those 13 have a weak direct dependency, but that number should
not be quoted.

Using all 59 projects that have both a score and at least three scored dependencies:

| measure | value |
|---|---|
| project score against mean dependency score | r = +0.43 |
| project score against share of weak dependencies | r = -0.46 |
| mean dependency score across all projects | 4.82 |
| median share of a project's dependencies scoring below 5.0 | 60% |

![project score against weak dependency share](fig1_parent_vs_weak_deps.png)

So the answer is yes, with a qualification. Better-scoring projects do carry measurably
fewer weak dependencies, a moderate relationship rather than a strong one:

| project score | projects | median share of weak dependencies |
|---|---|---|
| below 5.0 | 23 | 72% |
| 5.0 to 7.0 | 24 | 54% |
| 7.0 and above | 12 | 37% |

The qualification is the size of what is left. The best-scoring band still sits at a median
of **37% weak dependencies**, and the median project across the sample is at **60%**. Three
projects out of 59 reach zero. In this sample, good practice at the top of the tree buys a
cleaner tree underneath, not a clean one. The next-but-one section shows how much of that is the
sample: ranked by dependents instead of stars, the top band falls to 11%.

Project scores themselves: median 5.4, mean 5.48, range 2.1 to 9.4.

## Question 3: are the same weak packages shared?

| package | ecosystem | score | projects reaching it (of 90) |
|---|---|---|---|
| function-bind | npm | 4.5 | 16 |
| hasown | npm | 4.0 | 16 |
| annotated-types | PyPI | 4.2 | 16 |
| h11 | PyPI | 4.4 | 16 |
| mdurl | PyPI | 3.4 | 15 |
| pyyaml | PyPI | 4.8 | 15 |
| gopd | npm | 3.8 | 14 |
| graceful-fs | npm | 3.4 | 14 |
| generator-function | npm | 2.8 | 13 |
| get-intrinsic | npm | 3.8 | 13 |
| has-symbols | npm | 3.8 | 13 |
| color-convert | npm | 3.3 | 13 |

![shared weak packages](fig2_shared_weak_packages.png)

Yes. Twelve low-scoring utility packages are each reached by between 13 and 16 of the 90
otherwise unrelated projects. These are the shared weak points BEAR asks about, and they
are almost all tiny single-purpose libraries rather than large projects.

## Does the sample change the answer?

BEAR's first open question is how to choose a fair sample, and whether OpenSSF Criticality Score
could help. Its Google Cloud hosting was turned down on 29 August 2026
(`ossf/criticality_score#833`): the old bucket still lists snapshots but every download answers
403. The last snapshot, dated 2025-07-25 and made by the last successful run, now sits in the
`data/` directory of the `ossf/criticality_score` repository. That was found after the first
resample below, which uses the score's strongest input instead; the second uses the snapshot.

The strongest input to Criticality Score is how many other packages depend on a project, and
deps.dev serves that openly for npm and PyPI, though not for Go. So the same 500-repository frame
per language was ranked by number of dependents instead of stars, and the top 30 per ecosystem
taken (`scripts/06_resample_by_dependents.py`).

The star sample was a poor sample. Half of its npm and PyPI projects have fewer than 100
dependents (14 of 30 and 16 of 30); the median is 137 for npm and 90 for PyPI, against 6,858 and
2,656 when ranked by dependents. Only 6 and 10 projects are in both, and none of the 12 thin or
mirror packages survives the change.

| npm and PyPI | ranked by stars | ranked by dependents |
|---|---|---|
| projects usable | 36 | 48 |
| project score against share of weak dependencies | r = -0.56 | r = -0.64 |
| median share of weak dependencies | 63% | **40%** |
| median for projects scoring below 5.0 | 72% (n=17) | 80% (n=13) |
| median for projects scoring 5.0 to 7.0 | 32% (n=10) | 35% (n=23) |
| median for projects scoring 7.0 and above | 33% (n=9) | **11%** (n=12) |
| dependency edges with no Scorecard | 15% | 18% |

Among packages that thousands of others depend on, a good Scorecard score goes with a much
cleaner tree: the top band sits at 11% weak. Poorly scored projects stay as bad as before. The
shared weak points hold, though: python-dateutil and pyyaml each sit under 9 of the 60, and h11, mdurl,
annotated-types, function-bind and hasown under 5 to 7, which is most of the list from the star
sample.


### Ranked by Criticality Score itself

`scripts/09_resample_by_criticality.py` takes the 2025-07-25 snapshot (checked by SHA-256),
filters repositories by language (npm: JavaScript or TypeScript; PyPI: Python; Go: Go), walks down
by `default_score` and keeps each one that publishes a package resolving back to it under the
same rule as before, until 30 per ecosystem. It took 96, 144 and 96 tries. Unlike the dependents
ranking, this covers Go, still direct-only. Only 6, 7 and 5 of the 30 are also in the star sample.

The rule's weak spot showed up again. 15 of the 90 sampled versions were published before July
2024, and `scripts/10_check_stale_picks.py` checks why: 13 are stand-ins, with a newer package or
module path that deps.dev ties to the same repository (`three.js` for `three`, `angular-cli` for
`@angular/cli`, Go's `traefik` v1 where `/v2` and `/v3` exist, and so on). One, `request` 2.88.2,
is the package's own final release. One, `opentelemetry-collector`, is unclear. The table gives
the result with and without all 15.

| median share of weak dependencies | stars | dependents | Criticality | Criticality, 15 stale out |
|---|---|---|---|---|
| all three ecosystems | 60% (n=59) | | 44% (n=70) | 34% (n=57) |
| npm and PyPI | 63% (n=36) | 40% (n=48) | 43% (n=44) | 33% (n=38) |
| Go, direct only | 57% (n=23) | | 44% (n=26) | 34% (n=19) |
| projects scoring 7.0 and above, all three | 37% (n=12) | | 33% (n=30) | 26% (n=26) |
| projects scoring 7.0 and above, npm and PyPI | 33% (n=9) | 11% (n=12) | 29% (n=20) | 25% (n=19) |
| r, project score against weak share, all three | -0.46 | | -0.43 | -0.42 |

Both ways of ranking by importance agree that stars made the median look worse than it is, by 13
to 30 points depending on the ecosystem and the sample. They disagree on how clean the best projects are: 11% by dependents, 25% to 33% by
Criticality Score. So the safe statement is about the median; the top band depends on how the
sample is drawn, which is itself an answer to BEAR's sampling question.

The shared weak points shift too. function-bind and hasown again each sit under 9 of the 90,
but the list is now led by Go's `github.com/davecgh/go-spew` (12 of 90) and npm's `debug` (11),
and the Python packages fall back: pyyaml 6, h11 4, mdurl and annotated-types 3 each.

## Fair reporting: neglected, or small and finished?

BEAR asks how to show where help is needed without shaming maintainers. The 12 most shared weak
packages from Question 3, checked against their registries, OSV and their Scorecard detail
(`scripts/07_fair_reporting.py`):

| | of 12 |
|---|---|
| known vulnerabilities in the latest release | 0 |
| released in the last year | 4 |
| last release more than two years ago | 4 |
| fail CII-Best-Practices, Pinned-Dependencies and SAST | 12 |
| fail Code-Review | 10 |
| npm packages with a single listed maintainer | 7 of 8 |

Three of them, gopd, get-intrinsic and has-symbols, sit in the same GitHub account.

A single maintainer cannot pass Code-Review, which counts changes approved by someone else, and
a finished library with nothing left to change scores 0 on Maintained, which counts commits and
issue activity in the last 90 days. A "needs help" list ranked by
overall Scorecard would mostly point at one-person, finished libraries with no known
vulnerabilities. Reporting release activity, vulnerabilities and maintainer count beside the
check-level results, rather than the overall score alone, separates "needs help" from "small and
done".

One trap worth recording: pyyaml shows Maintained 0 and shipped a release two days before this
study. That is not Scorecard being wrong. All these results are dated 24 August 2026, before that
release, and the only two packages with any release at all in the 90 days before that date, hasown and
annotated-types, are exactly the two with a nonzero Maintained score.

## Checking against Syft

BEAR's pipeline builds dependency lists from Syft SBOMs, not deps.dev. So for 10 projects per
ecosystem, leaving out the 12 thin or mirror packages named under Limits, each repository was
cloned at the tag of the exact release sampled above and scanned with Syft. 27 of 30 had a
matching tag; `nvbn/thefuck`, `localstack/localstack` and `avelino/awesome-go` did not.

Syft scans the whole repository, docs sites and example folders included, which is not what a
user installs. `axios` shows 207 npm packages across the repo but 25 in its root lockfile. So
the comparison counts only packages found in dependency files at the repository root.

| ecosystem | projects | Syft finds nothing at the root | median share of deps.dev's list Syft also finds | root lockfile |
|---|---|---|---|---|
| npm | 10 | 3 | 70% | 7 of 10 |
| PyPI | 8 | 4 | 0% | 2 of 8 |
| Go | 9 | 0 | 100% | `go.mod` pins every version |

Three things come out of this, and each is an answer to BEAR's question on missing data.

**npm libraries often commit no lockfile, and then a source SBOM is empty.** `express`, `pm2`
and `Semantic-UI` declare 28, 24 and 33 dependencies in `package.json` but commit no lockfile
anywhere in the repository, and Syft records none of them.

**Syft does not read modern Python dependency declarations.** `django`, `scikit-learn`,
`scrapy` and `PaddleOCR` all list their runtime dependencies under `[project] dependencies`
in `pyproject.toml`, 26 of them for scrapy. Syft v1.58.0 produced no entry at all from a
`pyproject.toml` in any of the four, with its default settings or with
`SYFT_PYTHON_GUESS_UNPINNED_REQUIREMENTS` turned on. A Python pipeline built
on source SBOMs would need to read `pyproject.toml` itself, or resolve the package from PyPI.

**The Syft version changes the answer.** The same 27 checkouts were scanned with v1.18.1 and
v1.58.0. Root package counts differ for 5: `Chart.js` 16 to 1,909, `webpack` 1,215 to 82,
`gatsby` 2,727 to 1,666, `flask` 0 to 80 (newer Syft reads `uv.lock`) and `lazygit` 0 to 66
(its `go.mod` uses the newer `ignore` and `tool` directives; with those
three lines removed, v1.18.1 finds 61 modules instead of 0). A pipeline has to pin its Syft version and
record it next to every result.

### Go with its indirect dependencies

deps.dev serves only Go's direct dependencies, which was the biggest limit of the main analysis.
`go.mod` lists indirect ones too, so Syft recovers them, and the Go numbers can be redone.

| | modules | median share scoring below 5.0 |
|---|---|---|
| direct only, these 9 projects, deps.dev's direct list scored at Syft's versions | 403 | 54.5% |
| direct and indirect, from Syft | 828 | 61.5% |

The tree doubles, and the weak share rises for 7 of the 9 projects. Nine projects cannot settle
it, but the direction is one way: direct-only most likely understated Go's inherited risk. 16% of
the full module list has no Scorecard, close to the 16% of the main analysis.

### Known vulnerabilities in the Syft view

Every package version in those root dependency files, checked against OSV
(`scripts/08_syft_vulns.py`): 4,277 versions, 160 with at least one known vulnerability.

| | npm (10) | PyPI (8) | Go (9) |
|---|---|---|---|
| vulnerable packages in the Syft view | 120 | 20 | 30 |
| of those, absent from deps.dev's list | 78 | 18 | 14 |
| vulnerable packages in deps.dev's view | 24 | 0 | 17 |
| projects clean in deps.dev but not in Syft | 3 | 3 | 2 |

Each view misses what the other sees. Syft finds vulnerable packages deps.dev never lists, but
most of the npm and PyPI ones are development and build tools: Chart.js's published package has
one dependency and its lockfile has 1,909, with all 46 of its vulnerable packages among the
extras. Those reach the project's own build machines rather than the people who install it. The
other way round, deps.dev shows 8 vulnerable dependencies for Semantic-UI, where Syft sees nothing
because there is no lockfile. BEAR's "how often do well-scored projects depend on vulnerable
packages" has two honest answers, one per view, and the pipeline has to choose which it reports.

## Through GUAC

The pipeline BEAR names is Scorecard, Syft SBOMs, GUAC and OSV. `scripts/11_guac_pipeline.sh`
holds the exact commands: GUAC v1.1.0's `guacgql` server with its in-memory backend, and
`guacone collect files` on Syft SBOMs of the 27 checkouts from the Syft section, with GUAC's
own OSV and deps.dev lookups turned on during ingestion. Both GUAC binaries were checked against
the release's published checksums. `scripts/12_guac_query.py` then asks GUAC's GraphQL API.

**Getting data in.** Syft v1.58.0 writes CycloneDX 1.7 by default, and GUAC v1.1.0 rejected it
with "no document processor registered for type: UNKNOWN". Asked for CycloneDX 1.5, Syft's output
ingested, all 27 documents. GUAC logged 63 errors, every one the same bug: it fails to record a
metrics counter when a deps.dev version lookup fails, so 63 of those lookups returned nothing.

**What GUAC holds.** 11,218 packages across the 27 SBOMs. GUAC linked 87% of them to a source
repository and 79% to a Scorecard; 59% of the scored ones are below 5.0. It checked 8,307 package
versions against OSV and found 511 with a known vulnerability. Every Scorecard in it is dated
24 August 2026: GUAC reads the same deps.dev cache as the main analysis. 84 packages are linked
to more than one source repository, and GUAC returns those links in no fixed order, so the query
takes the alphabetically first to keep the result repeatable; taking whichever came back last
moved some projects by a point or two between runs.

**Checking GUAC.** For every project, the vulnerable packages GUAC reports were compared with a
direct OSV query on the same SBOM's package URLs. They agree for 26 of 27; prometheus is 58 in
GUAC against 57 direct.

**Two views of the same project.** GUAC's view covers everything Syft found in the repository,
build and test tools included. deps.dev's covers what the published package pulls in. For the 19
projects with at least three scored dependencies in both:

| | GUAC, whole repository | deps.dev, published package |
|---|---|---|
| median share of scored dependencies below 5.0 | 52% | 46% |
| median number of scored dependencies | 92 | 29 |
| projects where this view is the higher one | 13 | 6 |

The medians are close, but single projects are not: axios is 36% weak in GUAC's view (178
scored) and 79% in deps.dev's (19 scored), and flask is 37% against 0%. A BEAR pipeline built on
repository SBOMs will report different projects as risky than one built on published packages,
so the report has to say which one it measures.

## Checks on the result

**The two official Scorecard sources disagree.** 400 projects re-pulled from
`api.securityscorecards.dev` and compared with deps.dev: 375 answered by both, 204 **exactly
equal** (54%), 304 within 0.5 (81%), mean absolute difference 0.28, largest 3.1
(`alexreardon/memoize-one`, 3.1 against 6.2). A score is not a fixed property of a repository;
it is a measurement with a date on it.

**So some share of every classification here is an artefact of which API was asked.** Projects
that change side of the line depending on the source:

| cutoff | projects that flip |
|---|---|
| 3.0 | 7 of 375 (2%) |
| 4.0 | 32 of 375 (9%) |
| 5.0 | 27 of 375 (7%) |
| 6.0 | 18 of 375 (5%) |
| 7.0 | 15 of 375 (4%) |

Roughly one classification in 14 at the 5.0 cutoff used here, and more in the middle of the
distribution than at its edges, which is what you would expect when most projects sit between
4 and 6. No cutoff is safe; a study should name its source and its pull date, and this one
does.

This check was first run on 60 projects, and the answer there was noise: 5.0 looked like the
one stable cutoff and 4.0 the worst, and redrawing the sample reversed it. 400 is enough for
the ordering to hold still. The small version is recorded here because the conclusion it
suggested was wrong and would have been published.

**Are the two sources only disagreeing about dates?** Every deps.dev result in that check is dated
24 August 2026, while securityscorecards.dev's range from August 2022 to today. A bigger date gap
goes with a slightly bigger difference (r = +0.19), but projects scored 31 to 90 days apart still
match exactly only 69% of the time, so dates explain part of it at most.

**The finding is not an artefact of the threshold.** Share of scored dependencies below
each cutoff: 19% below 3.0, 46% below 4.0, 61% below 5.0, 74% below 6.0, 86% below 7.0.

**Nor of monorepos.** 38 edges are self-referential, a package depending on a sibling from
the same repository and inheriting the parent's own score. Removing them moves r from
+0.434 to +0.429 and the median weak share not at all.

## Limits

- One day, 90 projects, one snapshot. Nothing here is a finished study.
- **All Scorecard scores here come from deps.dev and are dated 24 August 2026**, nearly four
  months before the pull. Anything that changed since, a release or a fixed check, is not seen.
- The dependents sample covers npm and PyPI only, because deps.dev serves no dependents counts
  for Go, and it ranks within the same star-limited frame rather than across every package.
- The Criticality Score snapshot is from July 2025, 17 months before the pull, so repositories
  that became important since then are missing from it.
- **deps.dev serves no resolved dependency graphs for Go.** `:dependencies` returns 404 for
  every Go module; only declared `go.mod` requirements are available. Go is therefore
  direct-only in the main analysis, while npm and PyPI are full transitive graphs. The Syft
  check above recovers the indirect modules for 9 Go projects and shows the weak share rising.
- **Go's major-version paths fool the sample rule too.** Go publishes a v2 or later under a new
  module path, such as `github.com/caddyserver/caddy/v2`. The rule asked for the module at the
  bare repository path, so it took `caddy v1.0.5` and `traefik v1.7.34`, both several years old,
  rather than the releases people run.
- 16% of dependency edges have no Scorecard and are excluded rather than imputed.
- Scores come from deps.dev's cache, not from running Scorecard, and as shown above that
  cache disagrees with the other official source by 0.28 on average.
- The sample rule admits repositories that publish a package but are really books or link
  collections, such as `clean-code-javascript` and `awesome-go`. They were left in rather
  than filtered out after the fact, because changing a sample rule once you have seen the
  results is how a study gets tuned to its answer.
- **Matching a repository to a package by its name can pick the wrong package.** The clearest
  case here is `mrdoob/three.js`, where the rule picked the npm package `three.js`, an
  abandoned mirror whose newest release is 0.77.1, rather than `three`, the real package at
  0.187.0. Both resolve back to the same repository, so nothing in the data flags it. Twelve
  of the 60 npm and PyPI projects have twelve or fewer published versions, which is the signature
  of this and of the book repositories above. Dropping all twelve moves the headline very
  little: r goes from -0.464 to -0.445, the mean dependency score from 4.82 to 4.84, and the
  median weak share from 60% to 56%. A real study should match repositories to packages by
  their published metadata, not by name.
- Stars are a poor proxy for importance: ranking by Criticality Score or by dependents moved the
  median weak share from 60% to between 34% and 44%.

## Reproducing

All numbers come from the committed `data/`, pulled on 2026-12-17: `projects.csv` (90 rows),
`dependencies.csv` (10,661 rows), and `project_scorecards.json`, which holds the per-check
Scorecard breakdown the first table needs and the scores the source-agreement check re-pulls
against. `sample.json` holds the sample rule and the selection statistics, written before any
score was fetched. `scripts/02_pull_data.py` prints the coverage table when it pulls the data, and
`scripts/03_analyse.py` prints the three questions and the checks from those files; its source-agreement
check re-pulls 400 scores live from `api.securityscorecards.dev`. Not covered by 02 and 03: the Syft section,
which `scripts/05_syft_check.py` reproduces into `syft_comparison.csv` and `go_indirect.csv`. `syft_versions.csv`
holds the v1.18.1 against v1.58.0 counts, and `syft_root_packages.csv` the packages Syft found.
`scripts/06` to `08` reproduce the sample, fair-reporting and vulnerability sections into
`projects_by_dependents.csv`, `dependencies_by_dependents.csv`, `frame_resolved.json` and
`weak_packages.csv`; `scripts/09` and `10` reproduce the Criticality sample into
`sample_by_criticality.json`, `projects_by_criticality.csv` and `dependencies_by_criticality.csv`.
Scorecards first seen in those samples are in `project_scorecards_extra.json`. `scripts/11` and
`12` reproduce "Through GUAC" into `guac_by_project.csv`; they need Syft, GUAC and git.

`python -m unittest discover -s tests` runs 29 offline tests that check the committed data and
the main numbers of each section above that can be computed from it. The checks that ask a live service, the source
agreement against `api.securityscorecards.dev`, the OSV counts and the GUAC run, are not tested.
GitHub Actions runs the tests on each push.

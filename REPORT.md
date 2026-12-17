# Do well-scored projects inherit risk from weak dependencies?

A one-day miniature of the OpenSSF BEAR mentorship question, run on 2026-12-17.

Data sources: [deps.dev](https://deps.dev) for dependency graphs and OpenSSF Scorecard
scores, [OSV](https://osv.dev) for known vulnerabilities, the GitHub search API for the
sample frame. No Scorecard runs and no GUAC instance: both are replaced by deps.dev's
precomputed scores and resolved graphs, which is the main shortcut here and is stated
again under Limits.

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
projects out of 59 reach zero. Good practice at the top of the tree buys a cleaner tree
underneath, not a clean one.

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

Yes. A small set of low-scoring utility packages sits under a sixth or more of a sample of
otherwise unrelated projects. These are the shared weak points BEAR asks about, and they
are almost all tiny single-purpose libraries rather than large projects.

## Checks on the result

**The two official Scorecard sources disagree.** 60 projects re-pulled from
`api.securityscorecards.dev` and compared with deps.dev: 54 answered by both, only **18
exactly equal**, 39 within 0.5, mean absolute difference 0.32, largest 1.7
(`kpdecker/jsdiff`, 3.2 against 4.9). A score is not a fixed property of a repository; it
is a measurement with a date on it.

**That makes the choice of cutoff matter more than it looks.** Share of the 54 that change
side of the line depending on which source you used:

| cutoff | projects that flip |
|---|---|
| 3.0 | 1 of 54 (2%) |
| 4.0 | 11 of 54 (20%) |
| 5.0 | 1 of 54 (2%) |
| 6.0 | 5 of 54 (9%) |
| 7.0 | 3 of 54 (6%) |

The 5.0 cutoff used here is stable. A study that had picked 4.0 would have had a fifth of
its classifications depend on which API it happened to query.

**The finding is not an artefact of the threshold.** Share of scored dependencies below
each cutoff: 19% below 3.0, 46% below 4.0, 61% below 5.0, 74% below 6.0, 86% below 7.0.

**Nor of monorepos.** 38 edges are self-referential, a package depending on a sibling from
the same repository and inheriting the parent's own score. Removing them moves r from
+0.434 to +0.429 and the median weak share not at all.

## Limits

- One day, 90 projects, one snapshot. Nothing here is a finished study.
- **deps.dev serves no resolved dependency graphs for Go.** `:dependencies` returns 404 for
  every Go module; only declared `go.mod` requirements are available. Go is therefore
  direct-only throughout, while npm and PyPI are full transitive graphs. Mixing the two
  without saying so would compare different things.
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
  of the 60 npm and PyPI projects have ten or fewer published versions, which is the signature
  of this and of the book repositories above. Dropping all twelve moves the headline very
  little: r goes from -0.464 to -0.445, the mean dependency score from 4.82 to 4.84, and the
  median weak share from 60% to 56%. A real study should match repositories to packages by
  their published metadata, not by name.
- Stars are a poor proxy for importance. OpenSSF Criticality Score would be the better
  frame and is what BEAR itself suggests.

## Reproducing

All numbers come from the committed `data/`, pulled on 2026-12-17: `projects.csv` (90 rows),
`dependencies.csv` (10,661 rows), and `project_scorecards.json`, which holds the per-check
Scorecard breakdown the first table needs and the scores the source-agreement check re-pulls
against. `sample.json` holds the sample rule and the selection statistics, written before any
score was fetched. `scripts/03_analyse.py` prints every number above from those files alone.

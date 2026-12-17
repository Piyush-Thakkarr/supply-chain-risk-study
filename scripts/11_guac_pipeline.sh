#!/usr/bin/env bash
# Syft SBOMs -> GUAC, with GUAC's own OSV and deps.dev lookups on ingest.
# Needs: the repo clones that scripts/05_syft_check.py leaves in .cache/syft_check/clones,
# Syft (tested v1.58.0) and GUAC's guacgql and guacone (tested v1.1.0, from
# https://github.com/guacsec/guac/releases, checked against guac_checksums.txt).
# Run: SYFT=/path/syft GUACGQL=/path/guacgql GUACONE=/path/guacone bash scripts/11_guac_pipeline.sh
# Then: python3 scripts/12_guac_query.py   (while the server is still running)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLONES="$ROOT/.cache/syft_check/clones"
OUT="$ROOT/.cache/guac/sboms"
mkdir -p "$OUT"

# 1. SBOMs as CycloneDX 1.5. Syft v1.58.0 writes CycloneDX 1.7 by default, which GUAC v1.1.0
#    rejects ("no document processor registered for type: UNKNOWN").
for d in "$CLONES"/*/; do
  n="$(basename "$d")"
  SYFT_CHECK_FOR_APP_UPDATE=false "$SYFT" -q "dir:$d" --source-name "$n" -o "cyclonedx-json@1.5=$OUT/$n.cdx.json"
done

# 2. GUAC's GraphQL server, keyvalue backend held in memory, on localhost:8080.
"$GUACGQL" --gql-backend keyvalue --gql-listen-port 8080 > "$ROOT/.cache/guac/guacgql.log" 2>&1 &
echo "guacgql pid $!"
for _ in $(seq 1 30); do
  curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d '{"query":"{ __typename }"}' http://localhost:8080/query && break
  sleep 1
done

# 3. Ingest, asking GUAC to look up OSV vulnerabilities and deps.dev metadata (source links, Scorecards).
"$GUACONE" collect files "$OUT" --add-vuln-on-ingest --add-depsdev-on-ingest > "$ROOT/.cache/guac/ingest.log" 2>&1
grep -o '"msg":"completed ingest[^"]*' "$ROOT/.cache/guac/ingest.log" | tail -1

#!/usr/bin/env bash
# The admin panel frontend's gates, as the PHP repository runs them, and
# the check that the build bundled in the package is the source's.
#
#   scripts/panel-check.sh          # npm ci, lint, typecheck, coverage, build, compare
#
# Needs Node 22 (resources/panel/package.json: >=20.19). Node is a
# development tool only: the package ships the build, src/shieldon/panel/static.
set -euo pipefail

cd "$(dirname "$0")/.."

BUILD=src/shieldon/panel/static
COMMITTED="$(mktemp -d)"
trap 'rm -rf "$COMMITTED"' EXIT

run() {
    printf '\n==> %s\n' "$*"
    "$@"
}

cp -R "$BUILD/." "$COMMITTED"

(
    cd resources/panel
    run npm ci --no-audit --no-fund
    run npm run lint
    run npm run typecheck
    # The tests, failing below 100% coverage (vite.config.ts).
    run npm run coverage
    run npm run build
)

# The screenshot harness's own tests (no Chromium needed).
run node --test scripts/panel-screenshots.test.mjs

printf '\n==> the bundled build is the source'"'"'s\n'
if ! diff -r "$COMMITTED" "$BUILD"; then
    echo "error: $BUILD differs from a fresh build; run npm run build in resources/panel" \
        "and commit $BUILD." >&2
    exit 1
fi

printf '\nThe panel'"'"'s gates passed.\n'

#!/usr/bin/env bash
# What changed in the PHP repository's admin panel since the copy here.
#
#   scripts/panel-diff.sh              # UPSTREAM..HEAD of the PHP repository
#   scripts/panel-diff.sh 3.x          # UPSTREAM..<ref>
#   scripts/panel-diff.sh 3.x --stat   # only which files changed
#
# The PHP repository is $SHIELDON_PHP_SOURCE, or ../shieldon next to this
# one. UPSTREAM is contracts/panel/UPSTREAM (the PHP commit the frontend,
# the contract and the screenshot harness were copied from; see PANEL.md).
# Then it checks that the copy here is still that commit's, but for the
# differences PANEL.md lists. The contract README's "Updating from the PHP
# repository" says how to take a change over.
set -euo pipefail

cd "$(dirname "$0")/.."

PHP="${SHIELDON_PHP_SOURCE:-../shieldon}"
REF="${1:-HEAD}"
STAT="${2:-}"
UPSTREAM="$(tr -d '[:space:]' < contracts/panel/UPSTREAM)"

# Both copies come from one commit.
if [[ "$(tr -d '[:space:]' < resources/panel/UPSTREAM)" != "$UPSTREAM" ]]; then
    echo "error: resources/panel/UPSTREAM and contracts/panel/UPSTREAM name different commits;" \
        "the frontend and the contract are copied together." >&2
    exit 1
fi

# The paths copied from the PHP repository, and the PHP files the copy's
# tests read (resources/panel-fixtures) or the port's own code follows.
COPIED=(contracts/panel resources/panel scripts/panel-screenshots.mjs scripts/panel-screenshots.test.mjs)
FOLLOWED=(docs/3.x/openapi.json src/Core/Http/EdgeRanges)

# The port's own files among the copy: the commit it was copied from.
OWN=(contracts/panel/UPSTREAM resources/panel/UPSTREAM)

# The port's own changes to the copy (PANEL.md, "What differs from PHP");
# an entry ending in "/" is a whole folder.
DIFFERS_ON_PURPOSE=(
    resources/panel/test/challenge-form.test.ts
    resources/panel/test/proof-of-work.test.ts
    resources/panel/test/slider.test.ts
    resources/panel/test/honeypot-plugin.test.ts
    resources/panel/test/fixtures/
    resources/panel/src/i18n/port/
)

# Files edited in a few lines only: how many lines the port's edit takes
# out and puts in ("diff" lines starting "<" or ">"). Their diff is shown,
# and any other edit in them fails, as for a file not listed. Change a
# count only with the edit PANEL.md lists.
declare -A EDITED_LINES=(
    [resources/panel/vite.config.ts]=53
    [resources/panel/src/i18n/index.tsx]=50
    [resources/panel/test/apidocs.test.tsx]=8
    [resources/panel/test/apikeys.test.tsx]=12
    [resources/panel/test/auth.test.tsx]=4
    [resources/panel/test/components.test.tsx]=13
    [resources/panel/test/edge.test.tsx]=2
    [resources/panel/test/edgepage.test.tsx]=4
    [resources/panel/test/logo.test.tsx]=2
    [resources/panel/test/system.test.tsx]=32
)

if ! git -C "$PHP" rev-parse --verify --quiet "$UPSTREAM^{commit}" > /dev/null; then
    echo "error: $PHP is not a checkout of the PHP repository holding $UPSTREAM;" \
        "set SHIELDON_PHP_SOURCE." >&2
    exit 2
fi

printf '==> UPSTREAM %s, compared with %s (%s)\n\n' "$UPSTREAM" "$REF" \
    "$(git -C "$PHP" rev-parse --short "$REF")"

git -C "$PHP" log --oneline "$UPSTREAM..$REF" -- "${COPIED[@]}" "${FOLLOWED[@]}"
echo
git -C "$PHP" diff --stat "$UPSTREAM" "$REF" -- "${COPIED[@]}" "${FOLLOWED[@]}"

if [[ "$STAT" != "--stat" ]]; then
    git -C "$PHP" --no-pager diff "$UPSTREAM" "$REF" -- "${COPIED[@]}" "${FOLLOWED[@]}"
fi

printf '\n==> The copy here against UPSTREAM\n'

on_purpose() {
    local file
    for file in "${DIFFERS_ON_PURPOSE[@]}"; do
        [[ "$file" == "$1" || ( "$file" == */ && "$1" == "$file"* ) ]] && return 0
    done
    return 1
}

own() {
    local file
    for file in "${OWN[@]}"; do
        [[ "$file" == "$1" ]] && return 0
    done
    return 1
}

edited=0
declare -A upstream_files=()
while read -r file; do
    upstream_files["$file"]=1

    if [[ -f "$file" ]] && git -C "$PHP" show "$UPSTREAM:$file" | cmp -s - "$file"; then
        continue
    fi

    if [[ -n "${EDITED_LINES[$file]:-}" && -f "$file" ]]; then
        changes="$(diff <(git -C "$PHP" show "$UPSTREAM:$file") "$file" || true)"
        count="$(grep -c '^[<>]' <<< "$changes" || true)"

        if [[ "$count" == "${EDITED_LINES[$file]}" ]]; then
            echo "differs on purpose in $count lines (PANEL.md): $file"
        else
            echo "differs beyond PANEL.md's edit ($count lines, ${EDITED_LINES[$file]} expected): $file"
            edited=1
        fi

        sed 's/^/    /' <<< "$changes"
    elif on_purpose "$file"; then
        echo "differs on purpose (PANEL.md): $file"
    elif [[ ! -f "$file" ]]; then
        echo "missing: $file"
        edited=1
    else
        echo "differs: $file"
        edited=1
    fi
done < <(git -C "$PHP" ls-tree -r --name-only "$UPSTREAM" -- "${COPIED[@]}")

# Files here that UPSTREAM does not have: tracked or not, but not ignored
# (node_modules, coverage). An extra case under contracts/panel/cases would
# be replayed as if it were the contract's.
while read -r file; do
    if [[ -n "${upstream_files[$file]:-}" ]] || own "$file"; then
        continue
    fi

    if on_purpose "$file"; then
        echo "added on purpose (PANEL.md): $file"
    else
        echo "added: $file"
        edited=1
    fi
done < <(git ls-files --cached --others --exclude-standard -- "${COPIED[@]}")

if ! git -C "$PHP" show "$UPSTREAM:docs/3.x/openapi.json" | cmp -s - resources/panel-fixtures/rest-openapi.json; then
    echo "differs: resources/panel-fixtures/rest-openapi.json (from docs/3.x/openapi.json)"
    edited=1
fi

if [[ "$edited" == 0 ]]; then
    echo "The copy is UPSTREAM's, but for the differences PANEL.md lists."
fi

exit "$edited"

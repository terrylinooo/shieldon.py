#!/usr/bin/env bash
# The panel's screenshots, taken from this port's own server and compared
# with the contract's baselines (contracts/panel/screenshots). Development
# only: Node 22+ and a Chromium (chromium, chromium-browser, google-chrome,
# $CHROMIUM) on this machine.
#
#   scripts/panel-screenshots.sh                         # the pages served so far
#   PAGES=Login scripts/panel-screenshots.sh             # some of them
#   scripts/panel-screenshots.sh --fuzzy                 # harness options pass through
#   PORT=8766 OUT=shots/port scripts/panel-screenshots.sh
#
# It starts scripts/panel_dev_server.py (the panel on seed.json, the clock
# frozen at the seed's now, on 127.0.0.1), runs scripts/panel-screenshots.mjs
# --base-url against it, then stops it. Each later stage adds its pages to
# PAGES; a page whose API is not served yet fails the run.
set -euo pipefail

cd "$(dirname "$0")/.."

PORT="${PORT:-8765}"
OUT="${OUT:-$(mktemp -d)/port}"
PAGES="${PAGES:-Login,Account,Dashboard,Rules,Logs,Audit,Users,Settings,System,Edge,EdgeBlocklist,EdgeRanges,Components}"

# Something already listening there would be screenshotted instead.
if curl -s -o /dev/null "http://127.0.0.1:$PORT/"; then
    echo "Port $PORT on 127.0.0.1 is already in use; choose another with PORT=." >&2
    exit 1
fi

uv run --locked python -m scripts.panel_dev_server --port "$PORT" &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null || true' EXIT

ready=""
for _ in $(seq 1 50); do
    if ! kill -0 "$SERVER" 2>/dev/null; then
        echo "The dev server stopped before it answered (see its error above)." >&2
        exit 1
    fi
    if curl -s -o /dev/null "http://127.0.0.1:$PORT/shieldon/login"; then
        ready=1
        break
    fi
    sleep 0.2
done

if [ -z "$ready" ]; then
    echo "The dev server did not answer on port $PORT within 10 s." >&2
    exit 1
fi

node scripts/panel-screenshots.mjs --base-url "http://127.0.0.1:$PORT" --pages "$PAGES" \
    --out "$OUT" "$@"

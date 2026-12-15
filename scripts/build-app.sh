#!/usr/bin/env bash
# Build one ArtCraft app from the original author's source with our Android shell.
# Usage: scripts/build-app.sh <app-id|all>
# Per-app adapters live in adapters/<app-id>/ (Rust android entry + build recipe).
# An app without a verified adapter fails loudly instead of shipping a guess.
set -euo pipefail
APP="${1:?app id required}"
if [ "$APP" = "all" ]; then
  for id in $(python3 -c "import json;print(' '.join(a['id'] for a in json.load(open('catalog.json'))['apps']))"); do
    bash "$0" "$id"
  done
  exit 0
fi
if [ ! -d "adapters/$APP" ]; then
  echo "::error::adapter for $APP not written yet (upstream source + own shell, per-app entry point)" >&2
  exit 1
fi
bash "adapters/$APP/build.sh"

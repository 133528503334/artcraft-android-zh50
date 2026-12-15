#!/usr/bin/env bash
# Build one ArtCraft app from the original author's source with our shell.
# Usage: scripts/build-app.sh <app-id|all>
# Per-app patch sets live in patches/<app-id>/ (pinned upstream + our patch
# + packaging). An app without an adapter fails loudly instead of shipping
# a guess. "all" builds every app that HAS an adapter and reports the rest.
set -euo pipefail
cd "$(dirname "$0")/.."
APP="${1:?app id required}"

build_one() {
  local id="$1"
  if [ ! -f "patches/$id/build.sh" ]; then
    echo "::error::adapter for $id not written yet (upstream source + own shell, per-app entry point)" >&2
    return 1
  fi
  echo "=== building $id ==="
  bash "patches/$id/build.sh"
}

if [ "$APP" = "all" ]; then
  built=() skipped=()
  for id in $(python3 -c "import json;print(' '.join(a['id'] for a in json.load(open('catalog.json'))['apps']))"); do
    if [ -f "patches/$id/build.sh" ]; then
      build_one "$id" && built+=("$id")
    else
      skipped+=("$id")
    fi
  done
  echo "built: ${built[*]:-none}"
  echo "skipped (no adapter yet): ${skipped[*]:-none}"
  [ "${#built[@]}" -gt 0 ]
else
  build_one "$APP"
fi

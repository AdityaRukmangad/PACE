#!/usr/bin/env bash
# Clean release archive of the committed tree: dist/pace-<sha>.zip.
# Only tracked files go in (git archive), so data/, results, node_modules and local secrets
# stay out by construction; the listing is checked again before reporting success.
set -euo pipefail
if [ -n "$(git status --porcelain)" ]; then
  echo "commit or stash changes first" >&2
  exit 1
fi
sha=$(git rev-parse --short HEAD)
out="dist/pace-$sha.zip"
mkdir -p dist
git archive --format=zip --prefix=pace/ -o "$out" HEAD
if unzip -Z1 "$out" | grep -E '^pace/data/|\.env$|pace_salt|node_modules/|^pace/experiments/results/'; then
  echo "release contains data, results or secrets: $out" >&2
  exit 1
fi
echo "release clean: $out ($(unzip -Z1 "$out" | wc -l) files, $(du -h "$out" | cut -f1))"

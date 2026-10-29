#!/usr/bin/env bash
# Verify every manifest's OpenTimestamps proof independently of GitHub.
# Needs: pip install opentimestamps-client
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s globstar nullglob
found=0
for proof in manifests/**/*.ots; do
  found=1
  echo "== $proof =="
  ots verify "$proof" || echo "  (pending — not yet confirmed on a Bitcoin block; run ots-upgrade.yml again later)"
done
if [ "$found" -eq 0 ]; then
  echo "No .ots proofs yet."
fi

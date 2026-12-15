#!/usr/bin/env bash
# Verify every manifest's OpenTimestamps proof independently of GitHub.
# Needs: pip install opentimestamps-client
#
# --no-bitcoin is deliberate: a reviewer without a local Bitcoin node still
# gets the block height and merkle root to check in any block explorer.
# Without it, `ots verify` exits 1 complaining about a missing bitcoin.conf
# even when the proof is complete, which reads as a failure and is not one.
# The exit code of `ots --no-bitcoin verify` carries no verdict, so it is
# not used here; read the lines it prints.
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s globstar nullglob
found=0
for proof in manifests/**/*.ots; do
  found=1
  target="${proof%.ots}"
  echo "== $proof =="
  if [ ! -f "$target" ]; then
    echo "  SKIPPED — its target file '$target' is deliberately not published in"
    echo "  this repo (see manifests/edu-bitacora/ANCLAJE.md). Verify it where you"
    echo "  hold the file:  ots verify -f <your copy> $proof"
    continue
  fi
  ots --no-bitcoin verify "$proof" || true
  echo "  (Each 'check that Bitcoin block N has merkleroot M' line above is the"
  echo "   proof: look up block N in any block explorer and compare M. A"
  echo "   'Pending confirmation' line instead means no block has confirmed it"
  echo "   yet — run .github/workflows/ots-upgrade.yml later. With a local"
  echo "   Bitcoin node, drop --no-bitcoin and ots checks the block for you.)"
done
if [ "$found" -eq 0 ]; then
  echo "No .ots proofs yet."
fi

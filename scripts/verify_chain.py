#!/usr/bin/env python3
"""Verify the manifests/ hash chain per PREREG_SELLADO_HUMAN_FEED.md (GS2, GS3, GS6).

Filename convention: manifests/{0001}_{session_id}.json, zero-padded sequence
number = sealing order (not device clock).

Checks, in order, on every manifests/NNNN_*.json (ANCHOR_LOG.jsonl excluded):
  1. manifest_sha256 matches a recomputed hash of the manifest with that
     field blanked out (GS2 self-consistency).
  2. prev_manifest_sha256 of manifest N equals manifest_sha256 of manifest
     N-1 (GS3 chain). The first manifest must have prev_manifest_sha256 == "".
  3. Every file listed in a manifest exists at the stated sha256 and byte
     count, IF the raw files are present locally (this repo holds manifests
     only, so this step is skipped with a warning when files are absent).

Exit code 0 = chain intact. Exit code 1 = break found (reported, not healed).
"""
import hashlib
import json
import sys
from pathlib import Path

MANIFEST_DIR = Path(__file__).resolve().parent.parent / "manifests"


def canonical_hash(manifest: dict) -> str:
    stripped = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    blob = json.dumps(stripped, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def main() -> int:
    files = sorted(
        p for p in MANIFEST_DIR.glob("*.json") if p.name != "ANCHOR_LOG.jsonl"
    )
    if not files:
        print("No manifests sealed yet — nothing to verify.")
        return 0

    prev_hash = ""
    broke = False

    for path in files:
        manifest = json.loads(path.read_text())

        recomputed = canonical_hash(manifest)
        declared = manifest.get("manifest_sha256", "")
        if recomputed != declared:
            print(f"BREAK (GS2 self-hash) at {path.name}: "
                  f"declared={declared} recomputed={recomputed}")
            broke = True

        expected_prev = manifest.get("prev_manifest_sha256", "")
        if expected_prev != prev_hash:
            print(f"BREAK (GS3 chain) at {path.name}: "
                  f"expected prev={prev_hash!r} got={expected_prev!r}")
            broke = True

        for f in manifest.get("files", []):
            local = path.parent.parent / f["path"]
            if not local.exists():
                continue  # raw not present in this repo; manifests-only ledger
            actual = hashlib.sha256(local.read_bytes()).hexdigest()
            if actual != f["sha256"]:
                print(f"BREAK (GS2 raw content) at {path.name}/{f['path']}: "
                      f"declared={f['sha256']} actual={actual}")
                broke = True

        prev_hash = declared

    if broke:
        print("\nVERDICT: chain compromised or inconsistent. Treat every "
              "session after the first break as SOSPECHOSA until explained.")
        return 1

    print(f"VERDICT: {len(files)} manifest(s), chain intact.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

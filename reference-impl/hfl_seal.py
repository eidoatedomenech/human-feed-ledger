#!/usr/bin/env python3
"""Real seal implementation for record3d-wifi/r3d, per PREREG_SELLADO_HUMAN_FEED.md.

Wire this in as the `seal` subcommand's implementation (or call it from the
existing CLI entry point). Intentionally dependency-free (stdlib only) so it
drops into the existing toolkit without a new venv.

Usage:
    python3 hfl_seal.py <session_dir> --session-id ID --device NAME \
        --depth-scale 1.01 --max-depth-m 5.0 \
        --end-cause BYE --sealed-dir sealed_manifests/

GS1: refuses to seal if a `derived/` sibling already exists for this
     session without a manifest already on record (derivation before
     sealing is a hard stop, not a warning).
GS2: chmod 444 on every raw file, AFTER the manifest is written and synced.
GS3: prev_manifest_sha256 is read from the local sealing-order index, never
     from the device clock.
GS4/GS7: never overwrites an existing manifest; a resend for an already
     -sealed session_id is refused outright.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_hash(manifest: dict) -> str:
    stripped = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    blob = json.dumps(stripped, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def last_sealed_hash(sealed_dir: Path) -> str:
    existing = sorted(sealed_dir.glob("*.json"))
    if not existing:
        return ""
    last = json.loads(existing[-1].read_text())
    return last["manifest_sha256"]


def next_sequence(sealed_dir: Path) -> int:
    existing = sorted(sealed_dir.glob("*.json"))
    return len(existing)


def session_already_sealed(sealed_dir: Path, session_id: str) -> bool:
    return any(
        json.loads(p.read_text()).get("session_id") == session_id
        for p in sealed_dir.glob("*.json")
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("session_dir", type=Path)
    ap.add_argument("--session-id", required=True)
    ap.add_argument("--device", required=True)
    ap.add_argument("--depth-scale", type=float, required=True)
    ap.add_argument("--max-depth-m", type=float, required=True)
    ap.add_argument("--end-cause", choices=["BYE", "DTLS", "consent"], required=True)
    ap.add_argument("--sealed-dir", type=Path, default=Path("sealed_manifests"))
    ap.add_argument(
        "--allow-derived",
        action="store_true",
        help="Override GS1's refusal (only for a documented, declared exception).",
    )
    args = ap.parse_args()

    if not args.session_dir.is_dir():
        print(f"REFUSED: {args.session_dir} is not a directory", file=sys.stderr)
        return 1

    args.sealed_dir.mkdir(parents=True, exist_ok=True)

    if session_already_sealed(args.sealed_dir, args.session_id):
        print(
            f"REFUSED (GS4/GS7): session {args.session_id!r} is already sealed. "
            "A capture error is fixed with a new, chained AMENDMENT manifest, "
            "never by resealing.",
            file=sys.stderr,
        )
        return 1

    derived_sibling = args.session_dir.parent / "derived" / args.session_id
    if derived_sibling.exists() and not args.allow_derived:
        print(
            f"REFUSED (GS1): {derived_sibling} already exists — derivation ran "
            "before sealing. Pass --allow-derived only with a declared, written "
            "exception; otherwise this session is VOID.",
            file=sys.stderr,
        )
        return 1

    files = sorted(p for p in args.session_dir.rglob("*") if p.is_file())
    if not files:
        print(f"REFUSED: no files found under {args.session_dir}", file=sys.stderr)
        return 1

    file_entries = []
    for p in files:
        file_entries.append(
            {
                "path": str(p.relative_to(args.session_dir)),
                "sha256": sha256_file(p),
                "bytes": p.stat().st_size,
            }
        )

    prev_hash = last_sealed_hash(args.sealed_dir)

    manifest = {
        "session_id": args.session_id,
        "captured_at_device": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "device": args.device,
        "calibration": {
            "depth_scale": args.depth_scale,
            "max_depth_m": args.max_depth_m,
            "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "files": file_entries,
        "end_cause": args.end_cause,
        "prev_manifest_sha256": prev_hash,
    }
    manifest["manifest_sha256"] = canonical_hash(manifest)

    seq = next_sequence(args.sealed_dir)
    out_path = args.sealed_dir / f"{seq:04d}_{args.session_id}.json"
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    os.fsync(os.open(tmp_path, os.O_RDONLY))
    tmp_path.rename(out_path)

    # GS2: raw goes read-only only AFTER the manifest is durably written.
    for p in files:
        os.chmod(p, 0o444)

    print(f"SEALED: {out_path}")
    print(f"  manifest_sha256      = {manifest['manifest_sha256']}")
    print(f"  prev_manifest_sha256 = {prev_hash or '(first session in this chain)'}")
    print(f"  files sealed read-only: {len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

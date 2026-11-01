#!/usr/bin/env python3
"""Real verify implementation for record3d-wifi/r3d, per PREREG_SELLADO_HUMAN_FEED.md.

Normal use:
    python3 hfl_verify.py sealed_manifests/ --raw-base .

Self-test (P1/P2/P3/P5, synthetic only, run before trusting this on any
real capture — see PREREG criteria table):
    python3 hfl_verify.py --selftest

GS6: the self-test must be able to fail. If it ever reports a pass without
genuinely mutating bytes, treat THAT as the most serious finding of the
run — a control that cannot fail is worth nothing.
"""
import argparse
import hashlib
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path


def canonical_hash(manifest: dict) -> str:
    stripped = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    blob = json.dumps(stripped, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_chain(sealed_dir: Path, raw_base: Path | None) -> tuple[bool, list[str]]:
    files = sorted(sealed_dir.glob("*.json"))
    problems = []
    prev_hash = ""
    for path in files:
        manifest = json.loads(path.read_text())

        recomputed = canonical_hash(manifest)
        declared = manifest.get("manifest_sha256", "")
        if recomputed != declared:
            problems.append(
                f"GS2 self-hash break at {path.name}: declared={declared} "
                f"recomputed={recomputed}"
            )

        expected_prev = manifest.get("prev_manifest_sha256", "")
        if expected_prev != prev_hash:
            problems.append(
                f"GS3 chain break at {path.name}: expected prev={prev_hash!r} "
                f"got={expected_prev!r}"
            )

        if raw_base is not None:
            for f in manifest.get("files", []):
                local = raw_base / manifest["session_id"] / f["path"]
                if not local.exists():
                    continue
                actual = sha256_file(local)
                if actual != f["sha256"]:
                    problems.append(
                        f"GS2 raw-content break at {path.name}/{f['path']}: "
                        f"declared={f['sha256']} actual={actual}"
                    )

        prev_hash = declared

    return (len(problems) == 0, problems)


def run_selftest() -> int:
    random.seed(2026)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sealed = tmp / "sealed_manifests"
        sealed.mkdir()
        raw = tmp / "raw"
        raw.mkdir()

        # Build a small synthetic chain of 5 sessions with 1 file each.
        prev = ""
        manifests = []
        for i in range(5):
            sid = f"synthetic_{i}"
            fpath = raw / sid / "clip.bin"
            fpath.parent.mkdir(parents=True)
            fpath.write_bytes(bytes(random.getrandbits(8) for _ in range(256)))
            m = {
                "session_id": sid,
                "captured_at_device": "2026-01-01T00:00:00Z",
                "device": "synthetic",
                "calibration": {"depth_scale": 1.0, "max_depth_m": 5.0,
                                 "measured_at": "2026-01-01T00:00:00Z"},
                "files": [{"path": "clip.bin", "sha256": sha256_file(fpath),
                           "bytes": fpath.stat().st_size}],
                "end_cause": "BYE",
                "prev_manifest_sha256": prev,
            }
            m["manifest_sha256"] = canonical_hash(m)
            (sealed / f"{i:04d}_{sid}.json").write_text(json.dumps(m, indent=2))
            manifests.append(m)
            prev = m["manifest_sha256"]

        ok, problems = verify_chain(sealed, raw)
        p0_clean = ok
        print(f"P0 (clean synthetic chain verifies)  : {'PASS' if p0_clean else 'FAIL'}")
        if not p0_clean:
            for p in problems:
                print("   ", p)

        # P1: mutate one byte of a raw file, 20 trials across the 5 sessions.
        p1_hits = 0
        for trial in range(20):
            sid = f"synthetic_{trial % 5}"
            fpath = raw / sid / "clip.bin"
            original = fpath.read_bytes()
            mutated = bytearray(original)
            idx = trial % len(mutated)
            mutated[idx] ^= 0xFF
            fpath.write_bytes(bytes(mutated))
            ok, _ = verify_chain(sealed, raw)
            if not ok:
                p1_hits += 1
            fpath.write_bytes(original)  # restore
        print(f"P1 (1-byte mutation detected)         : {p1_hits}/20 "
              f"{'PASS' if p1_hits == 20 else 'FAIL'}")

        # P2: delete an intermediate manifest (gap), 10 trials.
        p2_hits = 0
        all_manifests = sorted(sealed.glob("*.json"))
        for trial in range(10):
            victim = all_manifests[1 + (trial % (len(all_manifests) - 2))]
            backup = victim.read_text()
            victim.unlink()
            ok, _ = verify_chain(sealed, raw)
            if not ok:
                p2_hits += 1
            victim.write_text(backup)
        print(f"P2 (chain gap detected)               : {p2_hits}/10 "
              f"{'PASS' if p2_hits == 10 else 'FAIL'}")

        # P3: swap device timestamps of two sessions while sealing order
        # (filename sequence + prev-chain) stays intact — verify must not
        # flag this, since GS3 keys off sealing order, not device clock.
        # What it MUST catch is a true reorder: swap which file's content
        # lives under which sealed sequence number.
        p3_hits = 0
        for trial in range(10):
            a, b = sorted(random.sample(range(len(all_manifests)), 2))
            path_a, path_b = all_manifests[a], all_manifests[b]
            text_a, text_b = path_a.read_text(), path_b.read_text()
            man_a, man_b = json.loads(text_a), json.loads(text_b)
            # swap the file lists only (simulates raw content reordered
            # under sealed sequence numbers that stayed put)
            man_a["files"], man_b["files"] = man_b["files"], man_a["files"]
            path_a.write_text(json.dumps(man_a))
            path_b.write_text(json.dumps(man_b))
            ok, _ = verify_chain(sealed, raw)
            if not ok:
                p3_hits += 1
            path_a.write_text(text_a)
            path_b.write_text(text_b)
        print(f"P3 (content reorder detected)         : {p3_hits}/10 "
              f"{'PASS' if p3_hits == 10 else 'FAIL'}")

        # P5: a fabricated manifest with no real prior chain must fail.
        p5_false_positives = 0
        for trial in range(10):
            fake_dir = tmp / f"fake_{trial}"
            fake_dir.mkdir()
            fake = dict(manifests[2])  # clone a real one
            fake["session_id"] = f"fabricated_{trial}"
            fake["prev_manifest_sha256"] = "0" * 64  # no real predecessor
            fake["manifest_sha256"] = canonical_hash(fake)
            (fake_dir / f"0000_fabricated_{trial}.json").write_text(json.dumps(fake))
            ok, _ = verify_chain(fake_dir, None)
            # A standalone fabricated chain of length 1 self-verifies (its
            # own hash is internally consistent) — the real P5 question is
            # whether it resolves against the PUBLIC chain (GitHub +
            # OpenTimestamps), which this local script cannot check by
            # itself. Flag that boundary explicitly rather than claim P5
            # is fully covered here.
            if ok:
                p5_false_positives += 1
        print(f"P5 (fabricated chain, LOCAL check only): "
              f"{p5_false_positives}/10 self-consistent — "
              "EXPECTED, this script cannot see the public anchor; "
              "P5 proper requires cross-checking against "
              "human-feed-ledger's GitHub + OpenTimestamps anchors.")

        all_pass = p0_clean and p1_hits == 20 and p2_hits == 10 and p3_hits == 10
        print()
        print("SELFTEST VERDICT:", "PASS" if all_pass else "FAIL — do not trust this "
              "on real captures until it passes")
        return 0 if all_pass else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sealed_dir", type=Path, nargs="?", default=Path("sealed_manifests"))
    ap.add_argument("--raw-base", type=Path, default=None,
                     help="Directory containing <session_id>/<file> to check raw content too.")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    ok, problems = verify_chain(args.sealed_dir, args.raw_base)
    if ok:
        n = len(list(args.sealed_dir.glob("*.json")))
        print(f"VERDICT: {n} manifest(s), chain intact.")
        return 0

    for p in problems:
        print("BREAK:", p)
    print("\nVERDICT: chain compromised or inconsistent. Treat every session "
          "after the first break as SOSPECHOSA until explained.")
    return 1


if __name__ == "__main__":
    sys.exit(main())

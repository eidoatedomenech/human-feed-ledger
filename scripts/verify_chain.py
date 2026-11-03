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

Uso:
    python3 scripts/verify_chain.py                 # verifica manifests/
    python3 scripts/verify_chain.py --dir OTRO_DIR  # verifica otro directorio
    python3 scripts/verify_chain.py --json          # veredicto legible por máquina

Con --json se imprime UN objeto JSON en stdout (contrato del kit de
conformidad, ver CONFORMANCE.md):
    {"valida": bool, "primer_corte": int|null, "motivo": str|null,
     "n_manifiestos": int, "cortes": [{"indice", "fichero", "motivo", "detalle"}]}
`primer_corte` es el índice (base 0) del primer manifiesto roto en el orden
de verificación; `motivo` es el código de la primera comprobación que falla
en ese manifiesto.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

MANIFEST_DIR = Path(__file__).resolve().parent.parent / "manifests"

# Códigos de motivo (contrato estable; ver CONFORMANCE.md).
AUTOHASH = "AUTOHASH"            # GS2: manifest_sha256 no coincide con el recálculo
PREV = "PREV"                    # GS3: prev_manifest_sha256 no enlaza con el anterior
CONTENIDO_RAW = "CONTENIDO_RAW"  # GS2: bytes crudos presentes localmente no coinciden


def canonical_form(manifest: dict) -> str:
    stripped = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    return json.dumps(stripped, sort_keys=True, separators=(",", ":"))


def canonical_hash(manifest: dict) -> str:
    return hashlib.sha256(canonical_form(manifest).encode()).hexdigest()


def list_manifests(manifest_dir: Path) -> list:
    return sorted(
        p for p in manifest_dir.glob("*.json") if p.name != "ANCHOR_LOG.jsonl"
    )


def verify(manifest_dir: Path) -> tuple:
    """Devuelve (n_manifiestos, cortes). Cada corte: dict indice/fichero/motivo/detalle."""
    files = list_manifests(manifest_dir)
    cortes = []

    def corte(i, path, motivo, detalle):
        cortes.append({"indice": i, "fichero": path.name,
                       "motivo": motivo, "detalle": detalle})

    prev_hash = ""

    for i, path in enumerate(files):
        manifest = json.loads(path.read_text())

        recomputed = canonical_hash(manifest)
        declared = manifest.get("manifest_sha256", "")
        if recomputed != declared:
            corte(i, path, AUTOHASH,
                  f"BREAK (GS2 self-hash) at {path.name}: "
                  f"declared={declared} recomputed={recomputed}")

        expected_prev = manifest.get("prev_manifest_sha256", "")
        if expected_prev != prev_hash:
            corte(i, path, PREV,
                  f"BREAK (GS3 chain) at {path.name}: "
                  f"expected prev={prev_hash!r} got={expected_prev!r}")

        for f in manifest.get("files", []):
            local = path.parent.parent / f["path"]
            if not local.exists():
                continue  # raw not present in this repo; manifests-only ledger
            actual = hashlib.sha256(local.read_bytes()).hexdigest()
            if actual != f["sha256"]:
                corte(i, path, CONTENIDO_RAW,
                      f"BREAK (GS2 raw content) at {path.name}/{f['path']}: "
                      f"declared={f['sha256']} actual={actual}")

        prev_hash = declared

    return len(files), cortes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=MANIFEST_DIR,
                    help="directorio de manifiestos (por defecto: manifests/)")
    ap.add_argument("--json", action="store_true",
                    help="imprime el veredicto como un objeto JSON")
    args = ap.parse_args(argv)

    n, cortes = verify(args.dir)
    valida = not cortes

    if args.json:
        print(json.dumps({
            "valida": valida,
            "primer_corte": cortes[0]["indice"] if cortes else None,
            "motivo": cortes[0]["motivo"] if cortes else None,
            "n_manifiestos": n,
            "cortes": cortes,
        }, ensure_ascii=False))
        return 0 if valida else 1

    if n == 0:
        print("No manifests sealed yet — nothing to verify.")
        return 0

    for c in cortes:
        print(c["detalle"])

    if not valida:
        print("\nVERDICT: chain compromised or inconsistent. Treat every "
              "session after the first break as SOSPECHOSA until explained.")
        return 1

    print(f"VERDICT: {n} manifest(s), chain intact.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

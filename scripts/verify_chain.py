#!/usr/bin/env python3
"""Verify the manifests/ hash chain per PREREG_SELLADO_HUMAN_FEED.md (GS2, GS3, GS6).

Filename convention: manifests/{0001}_{session_id}.json, zero-padded sequence
number = sealing order (not device clock).

Checks, in order, on every manifests/*.json (sorted by code point of the
name; ANCHOR_LOG.jsonl and *.ots are not *.json and are ignored). The first
failing check names the break (code in brackets; see CONFORMANCE.md §3):
  1. The name is NNNN_<session_id>.json [NOMBRE_INVALIDO].
  2. The file is strict JSON: UTF-8 without BOM, one RFC 8259 value, no
     NaN/Infinity, no number overflowing a finite double, no unpaired
     surrogate escape [JSON_INVALIDO]. A truncated file is a break, not a
     crash.
  3. No object repeats a key [CLAVE_DUPLICADA].
  4. Every field of the format frozen in the PREREG is present with the
     right JSON type [CAMPO_FALTANTE / TIPO_INVALIDO]. An absent
     prev_manifest_sha256 is NOT the same as an empty one.
  5. manifest_sha256 matches a recomputed hash of the manifest with that
     field blanked out (GS2 self-consistency) [AUTOHASH].
  6. prev_manifest_sha256 of manifest N equals manifest_sha256 of manifest
     N-1 (GS3 chain). The first manifest must have prev_manifest_sha256 == ""
     [PREV].
  7. The sealing number NNNN of manifest N is that of N-1 plus one: a gap
     or a repeated number is a GS3 hole even if the hashes were redone to
     hide it [SECUENCIA].
  8. Every file listed in a manifest matches the stated sha256, IF the raw
     files are present locally (this repo holds manifests only, so this
     step is skipped, silently, when files are absent) [CONTENIDO_RAW].
     The stated byte count is NOT compared (it never was, despite what
     this docstring used to say): see CONFORMANCE.md §7.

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
import math
import re
import sys
from pathlib import Path

MANIFEST_DIR = Path(__file__).resolve().parent.parent / "manifests"

# Códigos de motivo (contrato estable; ver CONFORMANCE.md).
NOMBRE_INVALIDO = "NOMBRE_INVALIDO"  # *.json fuera de la convención NNNN_<id>.json
JSON_INVALIDO = "JSON_INVALIDO"  # no es UTF-8 estricto / JSON RFC 8259 representable
CLAVE_DUPLICADA = "CLAVE_DUPLICADA"  # un objeto repite clave: el sello sería ambiguo
CAMPO_FALTANTE = "CAMPO_FALTANTE"  # falta un campo del formato congelado en el PREREG
TIPO_INVALIDO = "TIPO_INVALIDO"    # un campo (o la raíz) tiene un tipo JSON que no le toca
AUTOHASH = "AUTOHASH"            # GS2: manifest_sha256 no coincide con el recálculo
PREV = "PREV"                    # GS3: prev_manifest_sha256 no enlaza con el anterior
SECUENCIA = "SECUENCIA"          # GS3: número de sellado no es el anterior + 1 (hueco o duplicado)
CONTENIDO_RAW = "CONTENIDO_RAW"  # GS2: bytes crudos presentes localmente no coinciden

NOMBRE = re.compile(r"([0-9]{4})_.+\.json", re.DOTALL)


def canonical_form(manifest: dict) -> str:
    stripped = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    return json.dumps(stripped, sort_keys=True, separators=(",", ":"))


def canonical_hash(manifest: dict) -> str:
    return hashlib.sha256(canonical_form(manifest).encode()).hexdigest()


class ManifiestoIlegible(ValueError):
    motivo = JSON_INVALIDO


class ClaveDuplicada(ManifiestoIlegible):
    motivo = CLAVE_DUPLICADA


def _hook_duplicados(vistos: list):
    # No lanza durante el parseo: anota, para que un JSON roto más adelante
    # se reporte como JSON_INVALIDO (va antes en el orden normativo).
    def hook(pares):
        obj = {}
        for k, v in pares:
            if k in obj:
                vistos.append(k)
            obj[k] = v
        return obj
    return hook


def _rechazar_constante(nombre):
    raise ManifiestoIlegible(f"{nombre} no es JSON (RFC 8259)")


def _revisar_valores(v):
    """Rechaza lo que Python acepta pero no tiene forma canónica portable."""
    if isinstance(v, float) and not math.isfinite(v):
        raise ManifiestoIlegible("número no representable como double finito")
    if isinstance(v, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in v):
        raise ManifiestoIlegible("escape \\uD800-\\uDFFF sin pareja")
    if isinstance(v, dict):
        for k, x in v.items():
            _revisar_valores(k)
            _revisar_valores(x)
    elif isinstance(v, list):
        for x in v:
            _revisar_valores(x)


def load_strict(raw: bytes):
    """Parseo estricto: UTF-8 sin BOM, un único valor JSON RFC 8259, sin
    NaN/Infinity, sin números que desborden, sin surrogados sueltos."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ManifiestoIlegible("empieza por BOM UTF-8")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifiestoIlegible(f"no es UTF-8 válido: {exc}") from None
    try:
        duplicadas = []
        obj = json.loads(text, parse_constant=_rechazar_constante,
                         object_pairs_hook=_hook_duplicados(duplicadas))
    except ManifiestoIlegible:
        raise
    except ValueError as exc:  # JSONDecodeError y límites de int de Python
        raise ManifiestoIlegible(f"JSON inválido: {exc}") from None
    _revisar_valores(obj)
    if duplicadas:
        raise ClaveDuplicada(f"clave duplicada {duplicadas[0]!r}")
    return obj


CAMPOS = ("session_id", "captured_at_device", "device", "calibration", "files",
          "end_cause", "prev_manifest_sha256", "manifest_sha256")
CAMPOS_TEXTO = ("session_id", "captured_at_device", "device", "end_cause",
                "prev_manifest_sha256", "manifest_sha256")
CAMPOS_CALIBRACION = ("depth_scale", "max_depth_m", "measured_at")
CAMPOS_FICHERO = ("path", "sha256", "bytes")


def _es_numero(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _es_natural(x) -> bool:
    # Entero LÉXICO: json.loads da int solo si no hay '.' ni exponente.
    return type(x) is int and x >= 0


def check_schema(m):
    """Formato congelado del PREREG. Devuelve (motivo, detalle) o None.
    El orden del recorrido es normativo (CONFORMANCE.md §3.4)."""
    if not isinstance(m, dict):
        return TIPO_INVALIDO, f"la raíz es {type(m).__name__}, no un objeto"
    faltan = [k for k in CAMPOS if k not in m]
    if faltan:
        return CAMPO_FALTANTE, f"faltan {faltan}"
    for k in CAMPOS_TEXTO:
        if not isinstance(m[k], str):
            return TIPO_INVALIDO, f"{k} no es string"
    if not isinstance(m["calibration"], dict):
        return TIPO_INVALIDO, "calibration no es un objeto"
    if not isinstance(m["files"], list):
        return TIPO_INVALIDO, "files no es un array"
    cal = m["calibration"]
    faltan = [k for k in CAMPOS_CALIBRACION if k not in cal]
    if faltan:
        return CAMPO_FALTANTE, f"faltan calibration.{faltan}"
    for k in ("depth_scale", "max_depth_m"):
        if not _es_numero(cal[k]):
            return TIPO_INVALIDO, f"calibration.{k} no es un número"
    if not isinstance(cal["measured_at"], str):
        return TIPO_INVALIDO, "calibration.measured_at no es string"
    for j, f in enumerate(m["files"]):
        if not isinstance(f, dict):
            return TIPO_INVALIDO, f"files[{j}] no es un objeto"
        faltan = [k for k in CAMPOS_FICHERO if k not in f]
        if faltan:
            return CAMPO_FALTANTE, f"faltan files[{j}].{faltan}"
        if not isinstance(f["path"], str) or not isinstance(f["sha256"], str):
            return TIPO_INVALIDO, f"files[{j}].path/sha256 no es string"
        if not _es_natural(f["bytes"]):
            return TIPO_INVALIDO, f"files[{j}].bytes no es un entero >= 0"
    return None


def list_manifests(manifest_dir: Path) -> list:
    # Orden por punto de código del nombre (no "natural", no regional).
    return sorted(
        (p for p in manifest_dir.glob("*.json") if p.name != "ANCHOR_LOG.jsonl"),
        key=lambda p: p.name,
    )


def verify(manifest_dir: Path) -> tuple:
    """Devuelve (n_manifiestos, cortes). Cada corte: dict indice/fichero/motivo/detalle."""
    files = list_manifests(manifest_dir)
    cortes = []

    def corte(i, path, motivo, detalle):
        cortes.append({"indice": i, "fichero": path.name,
                       "motivo": motivo, "detalle": detalle})

    prev_hash = ""
    prev_seq = None

    for i, path in enumerate(files):
        nombre = NOMBRE.fullmatch(path.name)
        if nombre is None:
            corte(i, path, NOMBRE_INVALIDO,
                  f"BREAK (naming) at {path.name}: not NNNN_<session_id>.json, "
                  "so it has no place in the sealing order")
            prev_hash, prev_seq = None, None
            continue
        seq = int(nombre.group(1))
        salto = prev_seq is not None and seq != prev_seq + 1
        seq_anterior, prev_seq = prev_seq, seq

        try:
            manifest = load_strict(path.read_bytes())
        except ManifiestoIlegible as exc:
            # Un fichero truncado o ilegible es un corte, no un aborto: el
            # verificador debe seguir dando veredicto.
            corte(i, path, exc.motivo, f"BREAK (unreadable) at {path.name}: {exc}")
            prev_hash = None  # sin hash declarado legible: no se evalúa PREV del siguiente
            continue

        problema = check_schema(manifest)
        if problema is not None:
            corte(i, path, problema[0],
                  f"BREAK (frozen format) at {path.name}: {problema[1]}")
            declared = manifest.get("manifest_sha256") if isinstance(manifest, dict) else None
            prev_hash = declared if isinstance(declared, str) else None
            continue

        recomputed = canonical_hash(manifest)
        declared = manifest.get("manifest_sha256", "")
        if recomputed != declared:
            corte(i, path, AUTOHASH,
                  f"BREAK (GS2 self-hash) at {path.name}: "
                  f"declared={declared} recomputed={recomputed}")

        expected_prev = manifest.get("prev_manifest_sha256", "")
        if prev_hash is not None and expected_prev != prev_hash:
            corte(i, path, PREV,
                  f"BREAK (GS3 chain) at {path.name}: "
                  f"expected prev={prev_hash!r} got={expected_prev!r}")

        if salto:
            corte(i, path, SECUENCIA,
                  f"BREAK (GS3 sealing sequence) at {path.name}: "
                  f"sequence {seq:04d} follows {seq_anterior:04d}")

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

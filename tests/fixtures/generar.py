#!/usr/bin/env python3
"""Regenera los manifiestos SINTÉTICOS de tests/fixtures/.

Nada de esto es una captura real: session_id empiezan por "sint-", device es
"SINTETICO", y los sha256 de files son de bytes inventados. Nunca copiar estos
ficheros a manifests/.

    python3 tests/fixtures/generar.py
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent

_spec = importlib.util.spec_from_file_location(
    "_vc", RAIZ / "scripts" / "verify_chain.py")
_vc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_vc)
canonical_hash = _vc.canonical_hash


def base(session_id: str, prev: str, captured: str) -> dict:
    rgb = f"rgb sintetico de {session_id}".encode()
    depth = f"depth sintetico de {session_id}".encode()
    m = {
        "session_id": session_id,
        "captured_at_device": captured,
        "device": "SINTETICO iPhone",
        "calibration": {"depth_scale": 0.001, "max_depth_m": 5.0,
                        "measured_at": "2026-11-01T09:00:00Z"},
        "files": [
            {"path": "rgb.mp4", "sha256": hashlib.sha256(rgb).hexdigest(),
             "bytes": len(rgb)},
            {"path": "depth.bin", "sha256": hashlib.sha256(depth).hexdigest(),
             "bytes": len(depth)},
        ],
        "end_cause": "BYE",
        "prev_manifest_sha256": prev,
        "manifest_sha256": "",
    }
    m["manifest_sha256"] = canonical_hash(m)
    return m


def escribir(nombre: str, m: dict) -> None:
    (AQUI / nombre).write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n",
                               encoding="utf-8")


def main() -> None:
    a = base("sint-a", "", "2026-11-02T10:00:00Z")
    b = base("sint-b", a["manifest_sha256"], "2026-11-02T11:00:00Z")
    c = base("sint-c", b["manifest_sha256"], "2026-11-02T12:00:00Z")
    escribir("valido_a.json", a)
    escribir("valido_b.json", b)
    escribir("valido_c.json", c)

    # Auto-hash mal: se cambia un campo DESPUÉS de calcular el hash.
    mal = copy.deepcopy(b)
    mal["device"] = "SINTETICO iPhone (editado tras sellar)"
    escribir("malo_autohash.json", mal)

    # prev roto: apunta a un hash que no es el último sellado (pero su
    # auto-hash es correcto, para que lo que falle sea solo GS3).
    roto = base("sint-b-roto", "0" * 64, "2026-11-02T11:00:00Z")
    escribir("malo_prev_roto.json", roto)

    # Campo faltante: sin end_cause (auto-hash recalculado sin él).
    falta = base("sint-b-falta", a["manifest_sha256"], "2026-11-02T11:00:00Z")
    del falta["end_cause"]
    falta["manifest_sha256"] = canonical_hash(falta)
    escribir("malo_falta_campo.json", falta)

    # Path de derivación (GS1/GS4), auto-hash correcto.
    deriv = base("sint-b-deriv", a["manifest_sha256"], "2026-11-02T11:00:00Z")
    deriv["files"][0]["path"] = "derived/pipeline_v1_abc/rgb.mp4"
    deriv["manifest_sha256"] = canonical_hash(deriv)
    escribir("malo_derivado.json", deriv)

    # Re-sellado de sint-a con contenido distinto (GS7), encadenado bien.
    resello = base("sint-a", a["manifest_sha256"], "2026-11-02T13:00:00Z")
    escribir("malo_resellado.json", resello)


if __name__ == "__main__":
    main()

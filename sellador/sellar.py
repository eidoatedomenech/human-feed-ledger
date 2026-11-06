#!/usr/bin/env python3
"""Sellador de manifiestos: puente app iPhone -> ledger.

Uso:
    python3 sellador/sellar.py <manifiesto.json> [--ledger DIR] [--raw-dir DIR]

Qué hace, en este orden (para en la PRIMERA violación, exit 1, sin "sanar"):

  0. Comprueba que la cadena existente en <ledger>/manifests/ está íntegra
     (nombres NNNN_<session_id>.json contiguos desde 0001, y
     scripts/verify_chain.py en verde). No se añade nada a una cadena rota.
  1. Valida el manifiesto de entrada contra el formato congelado del PREREG
     y las reglas GS1-GS7 que se pueden comprobar sin el raw (ver README).
  2. Calcula su posición: NNNN = último + 1. Exige que prev_manifest_sha256
     sea exactamente el manifest_sha256 del último manifiesto ("" solo si la
     cadena está vacía). NO reescribe prev ni recalcula el hash: si no
     cuadra, rechaza.
  3. Escribe manifests/{NNNN}_{session_id}.json con los MISMOS bytes de la
     entrada (copia literal; ver AMENDMENTS A1: el ancla OTS firma bytes).
  4. Corre <ledger>/scripts/verify_chain.py. Si falla, borra SOLO el fichero
     que esta ejecución acaba de crear y sale con 1.

No hace commit ni push: eso, y el anclaje (GS5), quedan en manos del operador
y del workflow anchor-timestamp.yml en master.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Formato congelado byte a byte en PREREG_SELLADO_HUMAN_FEED.md.
CAMPOS = (
    "session_id",
    "captured_at_device",
    "device",
    "calibration",
    "files",
    "end_cause",
    "prev_manifest_sha256",
    "manifest_sha256",
)
CAMPOS_CALIBRACION = ("depth_scale", "max_depth_m", "measured_at")
CAMPOS_FICHERO = ("path", "sha256", "bytes")
END_CAUSES = ("BYE", "DTLS", "consent")

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
NOMBRE_RE = re.compile(r"^(\d{4})_(.+)\.json$")
MAX_NNNN = 9999


class Rechazo(Exception):
    """Primera violación encontrada. Se informa tal cual; nada se repara."""

    def __init__(self, regla: str, detalle: str):
        super().__init__(f"[{regla}] {detalle}")
        self.regla = regla
        self.detalle = detalle


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def cargar_verify_chain(ledger: Path):
    """Importa el verify_chain.py del ledger para usar SU canonical_hash.

    Una sola definición del hash canónico: si el sellador y el verificador
    discreparan, la cadena se rompería en silencio.
    """
    ruta = ledger / "scripts" / "verify_chain.py"
    if not ruta.is_file():
        raise Rechazo("LEDGER", f"no existe {ruta}")
    spec = importlib.util.spec_from_file_location("_hfl_verify_chain", ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, ruta


def _sin_duplicados(pares):
    claves = [k for k, _ in pares]
    repetidas = sorted({k for k in claves if claves.count(k) > 1})
    if repetidas:
        raise Rechazo("FORMATO", f"claves JSON duplicadas: {repetidas}")
    return dict(pares)


def _sin_constantes(nombre):
    raise Rechazo("FORMATO", f"constante JSON no estándar: {nombre}")


def leer_json_estricto(ruta: Path) -> tuple[bytes, dict]:
    try:
        crudo = ruta.read_bytes()
    except OSError as e:
        raise Rechazo("ENTRADA", f"no se puede leer {ruta}: {e}")
    try:
        texto = crudo.decode("utf-8")
    except UnicodeDecodeError:
        raise Rechazo("FORMATO", "el manifiesto no es UTF-8 válido")
    try:
        obj = json.loads(texto, object_pairs_hook=_sin_duplicados,
                         parse_constant=_sin_constantes)
    except json.JSONDecodeError as e:
        raise Rechazo("FORMATO", f"JSON inválido: {e}")
    if not isinstance(obj, dict):
        raise Rechazo("FORMATO", "el manifiesto debe ser un objeto JSON")
    return crudo, obj


def _iso8601(valor, campo: str):
    if not isinstance(valor, str) or not valor:
        raise Rechazo("FORMATO", f"{campo} debe ser un string ISO8601 no vacío")
    try:
        datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        raise Rechazo("FORMATO", f"{campo} no es ISO8601: {valor!r}")


def _numero(valor, campo: str):
    # bool es subclase de int en Python: se excluye a propósito.
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise Rechazo("FORMATO", f"{campo} debe ser numérico")


def _string_no_vacio(valor, campo: str):
    if not isinstance(valor, str) or not valor.strip():
        raise Rechazo("FORMATO", f"{campo} debe ser un string no vacío")


def _claves_exactas(obj: dict, esperadas, donde: str):
    faltan = [c for c in esperadas if c not in obj]
    if faltan:
        raise Rechazo("FORMATO", f"faltan campos en {donde}: {faltan}")
    sobran = sorted(set(obj) - set(esperadas))
    if sobran:
        raise Rechazo("FORMATO",
                      f"campos no previstos en {donde} (formato congelado): {sobran}")


# --------------------------------------------------------------------------
# Estado de la cadena existente
# --------------------------------------------------------------------------

def leer_cadena(manifests: Path) -> list[tuple[int, str, Path, dict]]:
    """Devuelve [(nnnn, session_id, ruta, manifiesto)] ordenado.

    Rechaza: ficheros *.json que no siguen NNNN_<id>.json (verify_chain los
    metería en la cadena), numeración no contigua desde 0001 (NNNN fuera de
    orden / hueco) y session_id del nombre distinto del contenido.
    """
    if not manifests.is_dir():
        raise Rechazo("LEDGER", f"no existe el directorio {manifests}")
    cadena = []
    for p in sorted(manifests.glob("*.json")):
        m = NOMBRE_RE.match(p.name)
        if not m:
            raise Rechazo("NNNN", f"fichero fuera de convención en manifests/: {p.name}")
        cadena.append((int(m.group(1)), m.group(2), p))

    resultado = []
    for esperado, (nnnn, sid, p) in enumerate(cadena, start=1):
        if nnnn != esperado:
            raise Rechazo("NNNN",
                          f"numeración fuera de orden en manifests/: se esperaba "
                          f"{esperado:04d} y aparece {p.name}")
        try:
            contenido = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise Rechazo("LEDGER", f"{p.name} ilegible: {e}")
        if not isinstance(contenido, dict) or contenido.get("session_id") != sid:
            raise Rechazo("LEDGER",
                          f"{p.name}: session_id del contenido no coincide con el nombre")
        resultado.append((nnnn, sid, p, contenido))
    return resultado


def correr_verify_chain(ruta: Path) -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(ruta)], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


# --------------------------------------------------------------------------
# Validación del manifiesto (formato + GS1-GS7)
# --------------------------------------------------------------------------

def validar(man: dict, cadena, canonical_hash, raw_dir: Path | None) -> None:
    # Formato congelado: campos exactos, ni uno más ni uno menos.
    _claves_exactas(man, CAMPOS, "el manifiesto")

    sid = man["session_id"]
    if not isinstance(sid, str) or not SESSION_ID_RE.match(sid):
        raise Rechazo("FORMATO",
                      f"session_id inválido {sid!r} (permitido: [A-Za-z0-9._-], "
                      f"empieza por alfanumérico, máx. 128)")
    _iso8601(man["captured_at_device"], "captured_at_device")
    _string_no_vacio(man["device"], "device")

    cal = man["calibration"]
    if not isinstance(cal, dict):
        raise Rechazo("FORMATO", "calibration debe ser un objeto")
    _claves_exactas(cal, CAMPOS_CALIBRACION, "calibration")
    _numero(cal["depth_scale"], "calibration.depth_scale")
    _numero(cal["max_depth_m"], "calibration.max_depth_m")
    _iso8601(cal["measured_at"], "calibration.measured_at")

    files = man["files"]
    if not isinstance(files, list) or not files:
        raise Rechazo("FORMATO", "files debe ser una lista no vacía")
    vistos = set()
    for i, f in enumerate(files):
        donde = f"files[{i}]"
        if not isinstance(f, dict):
            raise Rechazo("FORMATO", f"{donde} debe ser un objeto")
        _claves_exactas(f, CAMPOS_FICHERO, donde)
        ruta = f["path"]
        _string_no_vacio(ruta, f"{donde}.path")
        partes = Path(ruta).parts
        if Path(ruta).is_absolute() or ".." in partes or "\\" in ruta:
            raise Rechazo("FORMATO", f"{donde}.path debe ser relativo y sin '..': {ruta!r}")
        # GS1/GS4: un manifiesto de capa 0 sella RAW, nunca salida derivada.
        if partes and partes[0] == "derived":
            raise Rechazo("GS1", f"{donde}.path apunta a una derivación ({ruta!r}); "
                                 "el manifiesto de capa 0 solo sella RAW")
        if ruta in vistos:
            raise Rechazo("FORMATO", f"{donde}.path repetido: {ruta!r}")
        vistos.add(ruta)
        if not isinstance(f["sha256"], str) or not SHA256_RE.match(f["sha256"]):
            raise Rechazo("FORMATO", f"{donde}.sha256 debe ser 64 hex en minúsculas")
        b = f["bytes"]
        if isinstance(b, bool) or not isinstance(b, int) or b < 0:
            raise Rechazo("FORMATO", f"{donde}.bytes debe ser entero >= 0")

    if man["end_cause"] not in END_CAUSES:
        raise Rechazo("FORMATO", f"end_cause debe ser uno de {list(END_CAUSES)}: "
                                 f"{man['end_cause']!r}")

    prev = man["prev_manifest_sha256"]
    declarado = man["manifest_sha256"]
    if not isinstance(prev, str) or (prev and not SHA256_RE.match(prev)):
        raise Rechazo("FORMATO", "prev_manifest_sha256 debe ser \"\" o 64 hex en minúsculas")
    if not isinstance(declarado, str) or not SHA256_RE.match(declarado):
        raise Rechazo("FORMATO", "manifest_sha256 debe ser 64 hex en minúsculas")

    # GS2 (auto-consistencia): el hash declarado es el del contenido canónico.
    recalculado = canonical_hash(man)
    if recalculado != declarado:
        raise Rechazo("GS2", f"auto-hash no coincide: declarado={declarado} "
                             f"recalculado={recalculado}")

    # GS7: lo sellado no se re-sella ni se edita; una corrección es una
    # sesión de ENMIENDA nueva, con su propio session_id.
    for nnnn, s, p, c in cadena:
        if s == sid:
            raise Rechazo("GS7", f"session_id {sid!r} ya está sellado en {p.name}; "
                                 "una corrección va en un manifiesto de ENMIENDA nuevo")
        if c.get("manifest_sha256") == declarado:
            raise Rechazo("GS7", f"este manifiesto ya está sellado como {p.name}")

    # GS3 (encadenado): prev == manifest_sha256 del último sellado.
    tip = cadena[-1][3].get("manifest_sha256", "") if cadena else ""
    if not cadena and prev != "":
        raise Rechazo("GS3", "la cadena está vacía: prev_manifest_sha256 debe ser \"\" "
                             f"(sesión 0), y es {prev!r}")
    if cadena and prev == "":
        raise Rechazo("GS3", "prev_manifest_sha256 vacío solo vale para la sesión 0; "
                             f"debe ser {tip} ({cadena[-1][2].name})")
    if prev != tip:
        raise Rechazo("GS3", f"prev roto: prev_manifest_sha256={prev} pero el último "
                             f"sellado ({cadena[-1][2].name}) tiene {tip}")

    # GS2 (bytes del raw): solo si se aporta el raw localmente.
    if raw_dir is not None:
        for f in files:
            local = raw_dir / f["path"]
            if not local.is_file():
                raise Rechazo("GS2", f"falta el raw {local}")
            datos = local.read_bytes()
            if len(datos) != f["bytes"]:
                raise Rechazo("GS2", f"{f['path']}: bytes declarados={f['bytes']} "
                                     f"reales={len(datos)}")
            real = hashlib.sha256(datos).hexdigest()
            if real != f["sha256"]:
                raise Rechazo("GS2", f"{f['path']}: sha256 declarado={f['sha256']} "
                                     f"real={real}")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def sellar(entrada: Path, ledger: Path, raw_dir: Path | None) -> Path:
    vc, ruta_vc = cargar_verify_chain(ledger)
    manifests = ledger / "manifests"

    # 0. La cadena existente debe estar íntegra antes de tocarla.
    cadena = leer_cadena(manifests)
    rc, salida = correr_verify_chain(ruta_vc)
    if rc != 0:
        raise Rechazo("GS3", "la cadena existente NO pasa verify_chain.py; no se añade "
                             f"nada a una cadena rota:\n{salida}")

    # 1-2. Validación y posición.
    crudo, man = leer_json_estricto(entrada)
    validar(man, cadena, vc.canonical_hash, raw_dir)
    nnnn = len(cadena) + 1
    if nnnn > MAX_NNNN:
        raise Rechazo("NNNN", f"se agotó la numeración de 4 dígitos ({MAX_NNNN})")
    destino = manifests / f"{nnnn:04d}_{man['session_id']}.json"

    # 3. Copia literal, sin sobrescribir jamás ('x' = falla si existe).
    try:
        with open(destino, "xb") as fh:
            fh.write(crudo)
    except FileExistsError:
        raise Rechazo("GS7", f"{destino.name} ya existe; no se sobrescribe")

    # 4. Verificación final con el verificador independiente.
    rc, salida = correr_verify_chain(ruta_vc)
    if rc != 0:
        destino.unlink()  # solo lo que esta ejecución acaba de escribir
        raise Rechazo("VERIFY", "verify_chain.py falla tras escribir; se retira "
                                f"{destino.name} (creado por esta ejecución):\n{salida}")
    print(salida)
    return destino


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Valida un manifiesto (GS1-GS7) y lo encadena en manifests/.")
    ap.add_argument("manifiesto", type=Path, help="manifiesto JSON producido por la app")
    ap.add_argument("--ledger", type=Path, default=REPO_ROOT,
                    help="raíz del ledger (por defecto, este repo)")
    ap.add_argument("--raw-dir", type=Path, default=None,
                    help="directorio con el raw de la sesión, para comprobar sha256/bytes (GS2)")
    args = ap.parse_args(argv)

    try:
        destino = sellar(args.manifiesto, args.ledger.resolve(), args.raw_dir)
    except Rechazo as r:
        print(f"RECHAZADO {r}", file=sys.stderr)
        return 1
    print(f"SELLADO {destino.relative_to(args.ledger.resolve())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Harness del kit de conformidad: corre un verificador contra TODOS los
vectores de conformance/vectores/ y compara su veredicto con el esperado.

Solo usa la biblioteca estándar. No regenera los vectores: los lee tal cual
están commiteados y primero comprueba su huella contra vectores/SHA256SUMS
(un vector editado a mano o añadido sin registrar hace fallar el kit).

Uso:
    python3 conformance/run_conformance.py
    python3 conformance/run_conformance.py --verificador "mi-cli-swift verify"
    python3 conformance/run_conformance.py --solo r07_latido_ausente

Contrato con el verificador (ver CONFORMANCE.md §4): se invoca como
    <verificador> --dir <directorio> --json
y debe imprimir en stdout un objeto JSON con al menos
    {"valida": bool, "primer_corte": int|null, "motivo": str|null}
y salir con código 0 si valida, 1 si no.

Código de salida del harness: 0 si todos los vectores coinciden, 1 si no.
"""
import argparse
import base64
import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DIR_VECTORES = AQUI / "vectores"
VERIFICADOR_POR_DEFECTO = [sys.executable, str(AQUI.parent / "scripts" / "verify_chain.py")]
FORMATO = "hfl-conformidad/1"
MOTIVOS = {"NOMBRE_INVALIDO", "JSON_INVALIDO", "CLAVE_DUPLICADA", "CAMPO_FALTANTE",
           "TIPO_INVALIDO", "AUTOHASH", "PREV", "SECUENCIA", "CONTENIDO_RAW"}
CLAVES_VEREDICTO = ("valida", "primer_corte", "motivo")


class VectorMalo(Exception):
    pass


def comprobar_huellas() -> list:
    """Devuelve la lista de errores de integridad de los vectores (vacía = bien)."""
    errores = []
    sums_path = DIR_VECTORES / "SHA256SUMS"
    if not sums_path.exists():
        return ["falta conformance/vectores/SHA256SUMS"]
    declarados = {}
    for linea in sums_path.read_text().splitlines():
        if not linea.strip():
            continue
        digest, nombre = linea.split(None, 1)
        declarados[nombre.strip()] = digest
    presentes = {p.name for p in DIR_VECTORES.glob("*.json")}
    for nombre in sorted(presentes - declarados.keys()):
        errores.append(f"{nombre}: vector no registrado en SHA256SUMS")
    for nombre in sorted(declarados.keys() - presentes):
        errores.append(f"{nombre}: registrado en SHA256SUMS pero no existe")
    for nombre in sorted(presentes & declarados.keys()):
        real = hashlib.sha256((DIR_VECTORES / nombre).read_bytes()).hexdigest()
        if real != declarados[nombre]:
            errores.append(f"{nombre}: huella distinta de SHA256SUMS (¿editado a mano?)")
    return errores


def cargar_vector(path: Path) -> dict:
    v = json.loads(path.read_text(encoding="utf-8"))
    if v.get("formato") != FORMATO:
        raise VectorMalo(f"formato {v.get('formato')!r} != {FORMATO!r}")
    if v.get("id") != path.stem:
        raise VectorMalo(f"id {v.get('id')!r} no coincide con el nombre del fichero")
    esp = v.get("esperado")
    if not isinstance(esp, dict) or set(esp) != set(CLAVES_VEREDICTO):
        raise VectorMalo("'esperado' debe tener exactamente valida/primer_corte/motivo")
    if esp["valida"] is True:
        if esp["primer_corte"] is not None or esp["motivo"] is not None:
            raise VectorMalo("vector válido con primer_corte/motivo no nulos")
    elif esp["valida"] is False:
        if type(esp["primer_corte"]) is not int or esp["motivo"] not in MOTIVOS:
            raise VectorMalo("vector roto sin primer_corte entero o con motivo desconocido")
    else:
        raise VectorMalo("'valida' debe ser booleano")
    nombres = set()
    for e in v.get("entradas", []):
        n = e.get("nombre", "")
        if not n or "/" in n or "\\" in n or n in (".", ".."):
            raise VectorMalo(f"nombre de entrada inválido: {n!r}")
        if n in nombres:
            raise VectorMalo(f"nombre de entrada repetido: {n!r}")
        nombres.add(n)
        if ("contenido" in e) == ("contenido_base64" in e):
            raise VectorMalo(f"{n}: exactamente uno de contenido / contenido_base64")
    return v


def materializar(v: dict, destino: Path) -> None:
    destino.mkdir(parents=True)
    for e in v["entradas"]:
        if "contenido" in e:
            datos = e["contenido"].encode("utf-8")
        else:
            datos = base64.b64decode(e["contenido_base64"], validate=True)
        (destino / e["nombre"]).write_bytes(datos)


def ejecutar(verificador: list, directorio: Path) -> tuple:
    """Devuelve (veredicto|None, código_salida, diagnóstico)."""
    try:
        r = subprocess.run(verificador + ["--dir", str(directorio), "--json"],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return None, None, "timeout (60 s)"
    try:
        out = json.loads(r.stdout)
        if not isinstance(out, dict) or not all(k in out for k in CLAVES_VEREDICTO):
            raise ValueError("faltan claves de veredicto")
    except ValueError as exc:
        cola = (r.stderr.strip().splitlines() or ["(stderr vacío)"])[-1]
        return None, r.returncode, f"sin veredicto JSON ({exc}); stderr: {cola}"
    return {k: out[k] for k in CLAVES_VEREDICTO}, r.returncode, ""


def coincide(obtenido, esperado, codigo) -> bool:
    if obtenido is None:
        return False
    if any(obtenido[k] != esperado[k] or type(obtenido[k]) is not type(esperado[k])
           for k in CLAVES_VEREDICTO):
        return False
    return codigo == (0 if esperado["valida"] else 1)


def invertido(esp: dict) -> dict:
    if esp["valida"]:
        return {"valida": False, "primer_corte": 0, "motivo": "AUTOHASH"}
    return {"valida": True, "primer_corte": None, "motivo": None}


def fmt(v) -> str:
    if v is None:
        return "—"
    if v["valida"]:
        return "VÁLIDA"
    return f"ROTA@{v['primer_corte']} {v['motivo']}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Kit de conformidad de cadenas human-feed-ledger")
    ap.add_argument("--verificador", help="comando del verificador (por defecto: "
                    "python3 scripts/verify_chain.py)")
    ap.add_argument("--solo", action="append", default=[], help="id de vector (repetible)")
    args = ap.parse_args(argv)
    verificador = shlex.split(args.verificador) if args.verificador else VERIFICADOR_POR_DEFECTO

    errores = comprobar_huellas()
    if errores:
        print("INTEGRIDAD DE LOS VECTORES: FALLA")
        for e in errores:
            print("  ", e)
        return 1

    rutas = sorted(DIR_VECTORES.glob("*.json"))
    if args.solo:
        rutas = [p for p in rutas if p.stem in args.solo]
        if len(rutas) != len(set(args.solo)):
            print("algún --solo no corresponde a ningún vector")
            return 1
    if not rutas:
        print("No hay vectores: un kit vacío no prueba nada.")
        return 1

    fallos = 0
    print(f"verificador: {' '.join(verificador)}\n")
    print(f"{'vector':<42} {'esperado':<26} {'obtenido':<26} resultado")
    with tempfile.TemporaryDirectory(prefix="hfl-conformidad-") as tmp:
        for p in rutas:
            try:
                v = cargar_vector(p)
            except (VectorMalo, ValueError) as exc:
                print(f"{p.stem:<42} VECTOR MALFORMADO: {exc}")
                fallos += 1
                continue
            # Estructura <tmp>/<id>/manifests/: igual que el repo, y sin
            # ficheros crudos al lado, así que la comprobación de crudo
            # (local) no puede activarse por accidente.
            d = Path(tmp) / v["id"] / "manifests"
            materializar(v, d)
            obtenido, codigo, diag = ejecutar(verificador, d)
            bien = coincide(obtenido, v["esperado"], codigo)
            # GS6 aplicado al propio harness: la comparación tiene que poder
            # fallar. Con la expectativa invertida, este mismo resultado
            # DEBE contar como desacuerdo.
            if bien and coincide(obtenido, invertido(v["esperado"]), codigo):
                print(f"{v['id']:<42} CONTROL NEGATIVO ROTO: el harness acepta lo contrario")
                fallos += 1
                continue
            res = "OK" if bien else "FALLA"
            if not bien and obtenido is not None and codigo != (0 if obtenido["valida"] else 1):
                res += f" (código de salida {codigo} incoherente con el veredicto)"
            if diag:
                res += f" — {diag}"
            print(f"{v['id']:<42} {fmt(v['esperado']):<26} {fmt(obtenido):<26} {res}")
            fallos += 0 if bien else 1

    total = len(rutas)
    print(f"\n{total - fallos}/{total} vectores conformes.")
    return 0 if fallos == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Generador ÚNICO de los vectores de conformidad (conformance/vectores/).

Los vectores son FIJOS: se generaron una vez con este script y se
commitearon. El harness (conformance/run_conformance.py) NO los regenera:
lee los JSON commiteados y comprueba su huella contra
conformance/vectores/SHA256SUMS. Este script queda en el repo solo para que
un auditor pueda ver cómo se construyó cada vector.

Los veredictos esperados están escritos A MANO aquí, derivados del PREREG
congelado y de la especificación de CONFORMANCE.md, NUNCA de ejecutar
verify_chain.py. Si regeneras y el SHA256SUMS cambia, eso es un cambio de
contrato y debe justificarse en CONFORMANCE.md.

Uso:  python3 conformance/herramientas/generar_vectores.py
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIR_VECTORES = RAIZ / "vectores"
FORMATO = "hfl-conformidad/1"

# Hashes de ficheros crudos ficticios (los vectores son solo manifiestos).
FAKE = [hashlib.sha256(f"raw-sintetico-{i}".encode()).hexdigest() for i in range(16)]


# --------------------------------------------------------------------------
# Forma canónica: idéntica a A1 / verify_chain.py. Se reimplementa aquí a
# propósito (no se importa) para que el generador no dependa del verificador
# que los vectores ponen a prueba.
# --------------------------------------------------------------------------
def canonico(m: dict) -> str:
    return json.dumps({k: v for k, v in m.items() if k != "manifest_sha256"},
                      sort_keys=True, separators=(",", ":"))


def h(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


def manifiesto(sid, captured, prev, n_files=1, **extra):
    m = {
        "session_id": sid,
        "captured_at_device": captured,
        "device": "iPhone-sintetico",
        "calibration": {"depth_scale": 0.001, "max_depth_m": 5.0,
                        "measured_at": "2026-10-01T09:00:00Z"},
        "files": [{"path": f"rgb_{sid}_{k}.mp4", "sha256": FAKE[k], "bytes": 1024 + k}
                  for k in range(n_files)],
        "end_cause": "BYE",
        "prev_manifest_sha256": prev,
    }
    m.update(extra)
    return m


def sellar(m: dict) -> dict:
    m = dict(m)
    m.pop("manifest_sha256", None)
    m["manifest_sha256"] = h(canonico(m))
    return m


def texto(m) -> str:
    return json.dumps(m, indent=2, ensure_ascii=False) + "\n"


def entrada(nombre, m=None, contenido=None, contenido_bytes=None, con_canonico=True):
    e = {"nombre": nombre}
    if contenido_bytes is not None:
        e["contenido_base64"] = base64.b64encode(contenido_bytes).decode()
    else:
        e["contenido"] = contenido if contenido is not None else texto(m)
    if m is not None and con_canonico and isinstance(m, dict):
        c = canonico(m)
        e["canonico"] = c
        e["sha256_canonico"] = h(c)
    return e


def cadena(n, inicio=1, ts=None):
    """Cadena honesta de n manifiestos, numerada desde `inicio`."""
    ts = ts or [f"2026-10-{10 + i:02d}T12:00:00Z" for i in range(n)]
    ms, prev = [], ""
    for i in range(n):
        m = sellar(manifiesto(f"s{i}", ts[i], prev, n_files=1 + i % 2))
        ms.append(m)
        prev = m["manifest_sha256"]
    nombres = [f"{inicio + i:04d}_s{i}.json" for i in range(n)]
    return nombres, ms


def ok():
    return {"valida": True, "primer_corte": None, "motivo": None}


def roto(i, motivo):
    return {"valida": False, "primer_corte": i, "motivo": motivo}


VECTORES = []


def vector(vid, titulo, regla, descripcion, entradas, esperado):
    VECTORES.append({
        "formato": FORMATO, "id": vid, "titulo": titulo, "regla": regla,
        "descripcion": descripcion, "entradas": entradas, "esperado": esperado,
    })


# ==========================================================================
# VÁLIDAS
# ==========================================================================
n, ms = cadena(1)
vector("v01_genesis_unica", "Génesis única", "GS3",
       "Un solo manifiesto con prev_manifest_sha256 vacío. Válida localmente. "
       "Ojo (P5): una cadena fabricada de longitud 1 es igual de "
       "autoconsistente; solo el ancla externa la distingue.",
       [entrada(n[0], ms[0])], ok())

n, ms = cadena(4)
vector("v02_cadena_cuatro", "Cadena honesta de cuatro", "GS2+GS3",
       "Cuatro manifiestos bien encadenados. Incluye ANCHOR_LOG.jsonl y un "
       "proof .ots, que el verificador DEBE ignorar (solo se consideran "
       "nombres que acaban exactamente en '.json').",
       [entrada(x, m) for x, m in zip(n, ms)] + [
           entrada("ANCHOR_LOG.jsonl",
                   contenido='{"file":"manifests/0001_s0.json","sha256":"00"}\n'),
           entrada("0001_s0.json.ots",
                   contenido_bytes=b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2"),
       ], ok())

vector("v03_cadena_vacia", "Cadena vacía", "—",
       "Directorio sin manifiestos. Veredicto vacuo: válida, primer_corte "
       "null. No prueba nada; borrar TODA la cadena solo lo detecta el ancla.",
       [], ok())

ts = ["2026-10-10T12:00:00Z", "2026-10-11T12:00:00Z",
      "2026-10-09T08:00:00Z", "2026-10-12T12:00:00Z"]
n, ms = cadena(4, ts=ts)
vector("v04_timestamp_retrocede", "Timestamp de dispositivo que retrocede", "GS3/P3",
       "El tercer manifiesto (índice 2) tiene captured_at_device ANTERIOR al "
       "del segundo, pero se selló honestamente en ese orden. El PREREG "
       "declara ese reloj 'NO FIABLE, se guarda igual' y GS3 se rige por el "
       "orden de sellado real, no por el reloj: la cadena es VÁLIDA. Una "
       "implementación que la rechace no es conforme.",
       [entrada(x, m) for x, m in zip(n, ms)], ok())

n, ms = cadena(4)
vector("v05_truncada_cola_prefijo_valido", "Truncada por la cola (prefijo válido)", "GS3/GS5",
       "Los dos últimos manifiestos de una cadena de cuatro han desaparecido. "
       "Lo que queda es un prefijo íntegro: localmente es VÁLIDA. Es un punto "
       "ciego declarado: borrar la cola solo lo detecta el ancla externa "
       "(ANCHOR_LOG / OpenTimestamps). El vector existe para que ninguna "
       "implementación pretenda detectar lo que no puede.",
       [entrada(x, m) for x, m in zip(n[:2], ms[:2])], ok())

# --- canonicalización: el vector más importante para un port no-Python ---
# Tres manifiestos encadenados, escritos a mano con trampas de formato. Solo
# usan campos del PREREG: las trampas numéricas van en calibration y bytes.
def _plantilla(sid, device, ds, md, files_json, end_cause):
    return (
        '{\n'
        f'  "session_id": "{sid}",\n'
        '  "captured_at_device": "2026-10-20T10:00:00+02:00",\n'
        f'  "device": "{device}",\n'
        f'  "calibration": {{"max_depth_m": {md}, "measured_at": "2026-10-20T09:59:00Z", "depth_scale": {ds}}},\n'
        f'  "files": {files_json},\n'
        f'  "end_cause": "{end_cause}",\n'
        '  "prev_manifest_sha256": "__P__",\n'
        '  "manifest_sha256": "__H__"\n'
        '}\n'
    )


plantillas6 = [
    ("0001_sesion-unicode.json", _plantilla(
        "sesi\\u00f3n_\u00f1and\u00fa_\U0001F600",
        'iPhone \\"Pro\\"/LiDAR\\t\\u0001 n\u0303 \u00f1 \\\\ fin',
        "1.50", "2e3",
        '[{"path": "derived/pipeline_v1_abc/rgb.mp4", "sha256": "' + FAKE[3] + '", "bytes": 9007199254740993}]',
        "consent")),
    ("0002_sesion-ceros.json", _plantilla(
        "s1", "iPhone", "-0.0", "0.00001",
        '[{"path": "depth/0000.exr", "sha256": "' + FAKE[4] + '", "bytes": 0}]', "BYE")),
    ("0003_sesion-exponentes.json", _plantilla(
        "s2", "iPhone", "1E16", "7", "[]", "DTLS")),
]
e6, prev6 = [], ""
for nombre, pl in plantillas6:
    pl = pl.replace("__P__", prev6)
    c6 = canonico(json.loads(pl))
    e = entrada(nombre, contenido=pl.replace("__H__", h(c6)))
    e["canonico"], e["sha256_canonico"] = c6, h(c6)
    e6.append(e)
    prev6 = h(c6)
vector("v06_canonicalizacion", "Canonicalización (trampas de portabilidad)", "GS2/A1",
       "Cadena válida de tres manifiestos escritos a propósito con: no-ASCII "
       "(ó escapado, ñ y ú literales, ñ en NFC y en NFD, emoji fuera del "
       "BMP), comillas, barra '/', barra invertida, tabulador y carácter de "
       "control en strings; números 1.50, 2e3, -0.0, 0.00001, 1E16, el "
       "entero 7 en un campo numérico, bytes 0 y un entero > 2^53 "
       "(9007199254740993); files vacío. La forma canónica es la de Python "
       "json.dumps(sort_keys=True, separators=(',',':'), ensure_ascii=True): "
       "ver 'canonico' de cada entrada. Un port que use JSONSerialization "
       "tal cual FALLARÁ este vector (escapa '/', pierde int-vs-float, "
       "redondea el entero grande).",
       e6, ok())

n, ms = cadena(3)
ref = []
for x, m in zip(n, ms):
    # mismo contenido, otro formato: claves en orden inverso, sin sangría,
    # escapes \u innecesarios en el fichero. La forma canónica no cambia.
    t = json.dumps(dict(reversed(list(m.items()))), ensure_ascii=True)
    t = t.replace('"session_id"', '"\\u0073ession_id"')
    ref.append(entrada(x, m, contenido="\n\n  " + t + "  \n"))
vector("v07_reformateo_no_rompe", "Reformatear el fichero no rompe la cadena", "A1",
       "Mismos manifiestos que una cadena honesta, pero cada fichero "
       "reescrito con otro orden de claves, sin sangría, con espacios "
       "alrededor y con un escape \\u0073 en un nombre de clave. A1: la "
       "cadena se calcula sobre el contenido canónico, no sobre los bytes. "
       "VÁLIDA (los bytes sí cambian, y eso lo vigila el ancla, no esto).",
       ref, ok())

n, ms = cadena(3, inicio=0)
vector("v08_numeracion_desde_0000", "Numeración que empieza en 0000", "convención",
       "La convención de nombres no fija el número inicial (el docstring dice "
       "0001, el selftest histórico usaba 0000). Solo se exige que cada "
       "número sea el anterior + 1. VÁLIDA.",
       [entrada(x, m) for x, m in zip(n, ms)], ok())

# ==========================================================================
# ROTAS
# ==========================================================================
n, ms = cadena(4)
t = dict(ms[1]); t["device"] = "iPhone-OTRO"
vector("r01_entrada_tocada", "Entrada tocada (auto-hash mal)", "GS2",
       "Se cambia 'device' del manifiesto índice 1 sin recalcular su "
       "manifest_sha256. Corte en 1 por AUTOHASH. El índice 2 enlaza con el "
       "hash DECLARADO de 1, que no cambió, así que no hay corte extra en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], t), entrada(n[2], ms[2]), entrada(n[3], ms[3])],
       roto(1, "AUTOHASH"))

t = sellar(dict(ms[1], device="iPhone-OTRO"))
vector("r02_entrada_tocada_rehasheada", "Entrada tocada y re-hasheada", "GS3",
       "Igual que r01 pero el atacante recalcula el manifest_sha256 del "
       "índice 1. El índice 1 queda autoconsistente; el corte aparece en 2, "
       "cuyo prev apunta al hash original. PREV en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], t), entrada(n[2], ms[2]), entrada(n[3], ms[3])],
       roto(2, "PREV"))

t = sellar(dict(ms[2], prev_manifest_sha256="ab" * 32))
vector("r03_prev_roto", "prev roto", "GS3",
       "El índice 2 tiene un prev_manifest_sha256 que no es el hash de 1 (y "
       "está re-hasheado, para aislar la comprobación de enlace). PREV en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada(n[2], t), entrada(n[3], ms[3])],
       roto(2, "PREV"))

g = sellar(dict(ms[0], prev_manifest_sha256="cd" * 32))
vector("r04_genesis_con_prev", "Génesis con prev no vacío", "GS3",
       "El primer manifiesto declara un predecesor que no existe en la "
       "cadena. PREREG: prev vacío SOLO en la sesión 0. PREV en 0.",
       [entrada(n[0], g)], roto(0, "PREV"))

vector("r05_orden_alterado", "Orden alterado", "GS3/P3",
       "Se intercambian los manifiestos 1 y 2 de posición (cada uno toma el "
       "número de secuencia del otro en el nombre). El contenido está "
       "intacto, pero el orden de sellado no. PREV en 1.",
       [entrada(n[0], ms[0]), entrada("0002_s2.json", ms[2]),
        entrada("0003_s1.json", ms[1]), entrada(n[3], ms[3])],
       roto(1, "PREV"))

vector("r06_hueco_borrado", "Hueco: manifiesto intermedio borrado", "GS3/P2",
       "Se borra el fichero 0002 de una cadena de cuatro. El siguiente "
       "(ahora índice 1) enlaza con un hash que ya no está. PREV en 1 (el "
       "enlace se comprueba antes que la numeración).",
       [entrada(n[0], ms[0]), entrada(n[2], ms[2]), entrada(n[3], ms[3])],
       roto(1, "PREV"))

re_ = sellar(dict(ms[3], prev_manifest_sha256=ms[1]["manifest_sha256"]))
vector("r07_latido_ausente", "Latido ausente: hueco en la numeración, cadena re-encadenada", "GS3/P2",
       "Falta el número de secuencia 0003 (el 'latido' de la cadena) y el "
       "manifiesto 0004 ha sido re-encadenado y re-hasheado para apuntar a "
       "0002: los hashes cuadran. La única huella local del borrado es el "
       "salto 0002→0004 en la numeración de sellado. GS3: 'Un hueco … es "
       "KILL'. SECUENCIA en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada("0004_s3.json", re_)],
       roto(2, "SECUENCIA"))

d = sellar(manifiesto("s1b", "2026-10-11T13:00:00Z", ms[1]["manifest_sha256"]))
vector("r08_numero_duplicado", "Número de secuencia duplicado", "GS3",
       "Dos ficheros reclaman el número 0002 ('0002_s1.json' y "
       "'0002_s1b.json'); los hashes encadenan bien. Dos sesiones no pueden "
       "ocupar el mismo puesto en el orden de sellado. SECUENCIA en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada("0002_s1b.json", d)],
       roto(2, "SECUENCIA"))

vector("r09_manifiesto_duplicado", "Manifiesto duplicado (réplica)", "GS3",
       "El manifiesto índice 1 aparece otra vez, copiado tal cual, como "
       "0003. Es autoconsistente, pero su prev apunta al índice 0, no al 1. "
       "PREV en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada("0003_s1.json", ms[1])],
       roto(2, "PREV"))

t = dict(ms[1]); del t["end_cause"]; t = sellar(t)
vector("r10_campo_faltante", "Campo faltante (re-hasheado)", "formato congelado",
       "Al índice 1 le falta 'end_cause' y su hash se recalculó para que "
       "GS2 cuadre (el índice 2 queda con prev roto, pero el primer corte es "
       "1). El formato del manifiesto está congelado byte a byte en el "
       "PREREG. CAMPO_FALTANTE en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], t), entrada(n[2], ms[2])],
       roto(1, "CAMPO_FALTANTE"))

g = dict(ms[0]); del g["prev_manifest_sha256"]; g = sellar(g)
vector("r11_genesis_sin_prev", "Génesis sin el campo prev", "formato congelado/GS3",
       "El primer manifiesto omite 'prev_manifest_sha256' en vez de llevarlo "
       "vacío. Ausente no es lo mismo que vacío: el PREREG exige el campo, "
       "'vacío SOLO en la sesión 0'. CAMPO_FALTANTE en 0.",
       [entrada(n[0], g)], roto(0, "CAMPO_FALTANTE"))

t = dict(ms[2]); del t["manifest_sha256"]
vector("r12_sin_manifest_sha256", "Manifiesto sin manifest_sha256", "formato congelado/GS1",
       "El índice 2 no lleva el campo manifest_sha256 (nunca se cerró). "
       "CAMPO_FALTANTE en 2 (se comprueba antes que el auto-hash).",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada(n[2], t, con_canonico=False)],
       roto(2, "CAMPO_FALTANTE"))

t = json.loads(json.dumps(ms[1])); t["files"][0]["bytes"] = "1024"; t = sellar(t)
vector("r13_tipo_invalido", "Tipo inválido: bytes como string", "formato congelado",
       "En el índice 1, files[0].bytes vale \"1024\" (string) en vez de 1024 "
       "(entero); re-hasheado. Dos manifiestos que solo difieren en ese tipo "
       "tienen hashes distintos y significan lo mismo para un humano: el "
       "tipo forma parte del formato. TIPO_INVALIDO en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], t)], roto(1, "TIPO_INVALIDO"))

full = texto(ms[3])
vector("r14_truncada_media_escritura", "Truncada a media escritura", "GS1",
       "El último fichero (índice 3) se cortó a mitad de escritura (p.ej. la "
       "app murió al cerrar la sesión): JSON incompleto. El prefijo 0..2 es "
       "válido. JSON_INVALIDO en 3. El verificador debe emitir veredicto, no "
       "abortar.",
       [entrada(x, m) for x, m in zip(n[:3], ms[:3])] +
       [entrada(n[3], contenido=full[: len(full) // 2])],
       roto(3, "JSON_INVALIDO"))

u = sellar(manifiesto("s3", "2026-10-13T12:00:00Z", ms[2]["manifest_sha256"],
                      device="iPhone-ñ"))
b = texto(u).encode("utf-8")
corte_utf8 = b.index("ñ".encode()) + 1          # entre los dos bytes de 'ñ'
vector("r15_truncada_utf8", "Truncada en mitad de un carácter UTF-8", "GS1",
       "Como r14, pero el corte cae entre los dos bytes de 'ñ' (0xC3|0xB1): "
       "el fichero ni siquiera es UTF-8 válido. Contenido en base64. "
       "JSON_INVALIDO en 3.",
       [entrada(x, m) for x, m in zip(n[:3], ms[:3])] +
       [entrada("0004_s3.json", contenido_bytes=b[:corte_utf8])],
       roto(3, "JSON_INVALIDO"))

# clave duplicada: el hash cuadra con la interpretación "gana la última"
# (Python); un parser "gana la primera" vería otro manifiesto.
base = dict(ms[1]); base.pop("manifest_sha256")
ultima = dict(base, end_cause="DTLS")
hdup = h(canonico(ultima))
t = texto(dict(base, manifest_sha256=hdup))
t = t.replace('"end_cause": "BYE",', '"end_cause": "BYE",\n  "end_cause": "DTLS",')
vector("r16_clave_duplicada", "Clave duplicada en un objeto", "GS2",
       "El índice 1 contiene \"end_cause\" dos veces (\"BYE\" y luego "
       "\"DTLS\"). Su manifest_sha256 cuadra si el parser se queda con la "
       "última (Python); otro parser se quedaría con la primera y vería "
       "otro manifiesto. Un sello no puede ser ambiguo. CLAVE_DUPLICADA en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], contenido=t)],
       roto(1, "CLAVE_DUPLICADA"))

vector("r17_nombre_invalido", "Fichero .json fuera de la convención de nombres", "convención",
       "Junto a una cadena válida aparece 'notas.json' (contenido '{}'). Todo "
       "*.json del directorio es candidato a manifiesto; uno que no sigue "
       "NNNN_<id>.json no tiene puesto en el orden de sellado. Orden por "
       "código de carácter: queda en el índice 2. NOMBRE_INVALIDO en 2.",
       [entrada(n[0], ms[0]), entrada(n[1], ms[1]), entrada("notas.json", contenido="{}\n")],
       roto(2, "NOMBRE_INVALIDO"))

nan_m = manifiesto("s1", "2026-10-11T12:00:00Z", ms[0]["manifest_sha256"])
nan_t = texto(dict(nan_m, manifest_sha256="__H__")).replace('"depth_scale": 0.001', '"depth_scale": NaN')
nan_h = h(json.dumps({k: v for k, v in json.loads(nan_t).items() if k != "manifest_sha256"},
                     sort_keys=True, separators=(",", ":")))
vector("r18_nan", "NaN en un número (JSON no estándar)", "formato",
       "depth_scale vale NaN, que no es JSON (RFC 8259) aunque Python lo "
       "acepte por defecto; el hash está calculado con la forma que Python "
       "emitiría ('NaN'). JSON_INVALIDO en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], contenido=nan_t.replace("__H__", nan_h))],
       roto(1, "JSON_INVALIDO"))

a, bb = dict(ms[1]), dict(ms[2])
a["captured_at_device"], bb["captured_at_device"] = ms[2]["captured_at_device"], ms[1]["captured_at_device"]
vector("r19_timestamps_intercambiados", "Timestamps de dispositivo re-fechados tras sellar", "GS2/P3",
       "Se intercambian los captured_at_device de los índices 1 y 2 DESPUÉS "
       "de sellar, sin re-hashear. Contraste con v04: un reloj que retrocede "
       "al capturar es legal; re-fechar lo ya sellado no. AUTOHASH en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], a), entrada(n[2], bb), entrada(n[3], ms[3])],
       roto(1, "AUTOHASH"))

vector("r20_raiz_no_objeto", "La raíz del fichero no es un objeto", "formato",
       "El único fichero contiene un array JSON '[]'. JSON válido, manifiesto "
       "no. TIPO_INVALIDO en 0.",
       [entrada("0001_s0.json", contenido="[]\n")], roto(0, "TIPO_INVALIDO"))

t = json.loads(json.dumps(ms[1])); del t["files"][0]["sha256"]; t = sellar(t)
vector("r21_campo_faltante_en_files", "Campo faltante dentro de files[]", "GS2/formato",
       "files[0] del índice 1 no declara sha256 (re-hasheado). Sin sha256 no "
       "hay nada contra lo que verificar el crudo: GS2 queda vacío de "
       "contenido. CAMPO_FALTANTE en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], t)], roto(1, "CAMPO_FALTANTE"))

g = dict(ms[0]); g["end_cause"] = "DTLS"
vector("r22_genesis_tocada", "Génesis tocada (auto-hash mal)", "GS2",
       "Se cambia end_cause del génesis sin re-hashear. AUTOHASH en 0.",
       [entrada(n[0], g), entrada(n[1], ms[1])], roto(0, "AUTOHASH"))

vector("r23_bom_utf8", "Fichero con BOM UTF-8", "formato",
       "Manifiesto génesis correcto pero precedido de la marca BOM (EF BB "
       "BF). RFC 8259 prohíbe emitirla; muchas librerías la toleran en "
       "silencio y otras no, así que dos verificadores discreparían. Se "
       "rechaza: JSON_INVALIDO en 0.",
       [entrada(n[0], contenido_bytes=b"\xef\xbb\xbf" + texto(ms[0]).encode())],
       roto(0, "JSON_INVALIDO"))


def _rehash_texto(t: str) -> str:
    """Rellena __H__ con el hash que Python calcularía al parsear t (aunque t
    contenga algo que un verificador conforme debe rechazar)."""
    d = json.loads(t)
    d.pop("manifest_sha256")
    return t.replace("__H__", h(json.dumps(d, sort_keys=True, separators=(",", ":"))))


inf_t = texto(dict(manifiesto("s1", "2026-10-11T12:00:00Z", ms[0]["manifest_sha256"]),
                   manifest_sha256="__H__")).replace('"max_depth_m": 5.0', '"max_depth_m": 1e400')
vector("r24_numero_no_finito", "Número que desborda a infinito", "formato",
       "max_depth_m vale 1e400: gramática JSON válida, pero no cabe en un "
       "double y Python lo convierte en inf (y lo re-emitiría como "
       "'Infinity', que no es JSON). Un número no representable no puede "
       "entrar en una forma canónica. JSON_INVALIDO en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], contenido=_rehash_texto(inf_t))],
       roto(1, "JSON_INVALIDO"))

sur_t = texto(dict(manifiesto("s1", "2026-10-11T12:00:00Z", ms[0]["manifest_sha256"]),
                   manifest_sha256="__H__")).replace('"device": "iPhone-sintetico"',
                                                     '"device": "iPhone-\\ud800"')
vector("r25_surrogado_suelto", "Escape \\uD800 suelto (surrogado sin pareja)", "formato",
       "device contiene el escape \\ud800 sin su pareja: no es un carácter "
       "Unicode. Python lo acepta y lo re-emite; Swift (String) no puede ni "
       "representarlo. Dos verificadores discreparían. JSON_INVALIDO en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], contenido=_rehash_texto(sur_t))],
       roto(1, "JSON_INVALIDO"))


dn_t = texto(ms[1]).replace('"measured_at": "2026-10-01T09:00:00Z"',
                            '"measured_at": "2026-10-01T09:00:00Z",\n    "measured_at": "2026-10-02T09:00:00Z"')
dn_t += "}\n"   # basura al final: JSON inválido detectable solo al acabar
assert dn_t.count('"measured_at"') == 2
vector("r26_duplicada_y_json_invalido", "Clave duplicada y JSON inválido en el mismo fichero", "formato",
       "El índice 1 repite 'measured_at' dentro de calibration (al principio "
       "del texto) y además lleva una '}' sobrante al final. Fija la "
       "precedencia: JSON_INVALIDO se comprueba antes que CLAVE_DUPLICADA, "
       "aunque la clave repetida aparezca antes en el texto. Un parser que "
       "aborte en la primera rareza que encuentre daría CLAVE_DUPLICADA y "
       "no sería conforme. JSON_INVALIDO en 1.",
       [entrada(n[0], ms[0]), entrada(n[1], contenido=dn_t)],
       roto(1, "JSON_INVALIDO"))

def main():
    for old in DIR_VECTORES.glob("*.json"):
        old.unlink()
    ids = [v["id"] for v in VECTORES]
    assert len(ids) == len(set(ids)), "ids duplicados"
    sums = []
    for v in VECTORES:
        p = DIR_VECTORES / f"{v['id']}.json"
        data = (json.dumps(v, indent=2, ensure_ascii=False) + "\n").encode()
        p.write_bytes(data)
        sums.append(f"{hashlib.sha256(data).hexdigest()}  {p.name}")
    (DIR_VECTORES / "SHA256SUMS").write_text("\n".join(sorted(sums, key=lambda s: s[66:])) + "\n")
    print(f"{len(VECTORES)} vectores escritos en {DIR_VECTORES}", file=sys.stderr)


if __name__ == "__main__":
    main()

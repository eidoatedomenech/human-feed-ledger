#!/usr/bin/env python3
"""generar_fixtures.py · fabrica `fixtures/` para las pruebas de la bitácora. Python 3, sólo stdlib.

Dos etapas, deterministas (misma entrada -> mismos bytes):

  1. `fixtures/limpia/`  = una cadena VÁLIDA y pequeña (37 entradas, 5 sesiones) derivada de líneas
     REALES del iPhone (`modulos/bitacora/muestra_limpia/`, 1.358 entradas). Se encoge porque el
     verificador exige que la cadena empiece en `seq` 1 (`verificar.py:161`): no vale un trozo del medio.
  2. `fixtures/<ataque>/` = una copia de `limpia/` por cada uno de los nueve ataques con nombre del
     `selftest_bitacora.swift` (byte_seq5000, rehash_seq5000, borrada_seq7000, intercambiadas_6000_6001,
     cierre_truncado, manifiesto_editado, sesion_ajena, sin_evidencia_a_mano, kill9).

REGLA DURA (puerta `tests-no-reimplementa-canonico`): aquí NO se serializa ninguna entrada. Una línea es
  PREFIJO + b',"hash":"' + 64 hex + b'"}'   con   hash = sha256(PREFIJO)
y lo único que se toca del PREFIJO son tres campos enteros/hex por sustitución de bytes (`seq`, `origen`,
`prevHash`); el hash se recalcula sobre los bytes resultantes. La forma canónica (Canonico.swift) no se
reimplementa: reimplementarla es el fallo que este repo lleva registrado tres veces.

Uso:  generar_fixtures.py [--muestra DIR] [--salida DIR]
"""
import hashlib, json, os, re, shutil, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
MUESTRA_POR_DEFECTO = os.path.normpath(os.path.join(AQUI, "..", "..", "modulos", "bitacora", "muestra_limpia"))
CEROS = "0" * 64
SUF = 75              # ,"hash":" (9) + 64 hex + "} (2)
PREV = 77             # "prevHash":" (12) + 64 hex + " (1)

# ---------------------------------------------------------------------------------------------------
# El plan de la muestra pequeña. Cada sesión es un fichero REAL y una lista de `seq` ORIGINALES.
# Las seq que no están se dejan fuera; al re-encadenar, nada queda colgando (se reescriben seq/origen).
# El orden es el del RELOJ DE PARED real, para no fabricar una cadena que vaya hacia atrás en el tiempo.
# Las sesiones 1-3 y 4 van ÍNTEGRAS (sin recortar). La 4 es la que murió sin `sesionFin`, tal cual estaba.
# La 5 toma su arranque entero y luego sus latidos y su `sesionFin` REALES, para que los pulsos queden a
# <= 10,1 s y no salga ningún hueco de RESETWATCH; es la única que trae trabajo (objetos, estados, entropía).
PLAN = [
    ("s20261103T141352890Z", list(range(1063, 1068))),                      # 5: inicio, 3 latidos, fin
    ("s20261103T141733762Z", list(range(1068, 1072))),                      # 4: inicio, 2 latidos, fin
    ("s20261103T142337327Z", list(range(1072, 1076))),                      # 4: inicio, 2 latidos, fin
    ("s20261103T144336771Z", [1076, 1077]),                                 # 2: SIN CIERRE (murió)
    ("s20261103T144442119Z", list(range(1227, 1245)) + [1305, 1332, 1349, 1358]),   # 22: trabajo real
]
# seq resultantes: A 1-5 · B 6-9 · C 10-13 · D 14-15 (sin cierre) · E 16-37 (19=objetoNuevo, 37=sesionFin)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def partir(linea):
    """linea (bytes, sin \\n) -> PREFIJO. Comprueba el sufijo como hace el verificador."""
    assert linea[-2:] == b'"}' and linea[-SUF:-66] == b',"hash":"', "sufijo inesperado"
    pre = linea[:-SUF]
    assert sha(pre).encode() == linea[-66:-2], "la línea de origen ya venía con el hash mal"
    assert pre[-PREV:-65] == b'"prevHash":"' and pre[-1:] == b'"', "prevHash no está al final del prefijo"
    return pre


def sellar(pre):
    return pre + b',"hash":"' + sha(pre).encode() + b'"}'


def set_seq(pre, n):
    pre2, k = re.subn(rb'^\{"seq":\d+,', b'{"seq":%d,' % n, pre)
    assert k == 1, "no se encontró el campo seq"
    return pre2


def set_prev(pre, h):
    assert len(h) == 64
    return pre[:-65] + h.encode() + b'"'


def set_origen(pre, mapa):
    """Reescribe `origen`:[...] pasando cada seq original por `mapa`. Un origen fuera del mapa es un
    fallo del PLAN (apuntaría a una entrada que no está en la muestra), no algo que tapar."""
    trozos = re.findall(rb'"origen":\[([0-9,]*)\]', pre)
    assert len(trozos) == 1, "se esperaba exactamente un campo origen, hay %d" % len(trozos)
    viejo = trozos[0]
    if not viejo:
        return pre
    nuevos = []
    for x in viejo.split(b","):
        o = int(x)
        assert o in mapa, "origen %d fuera de la muestra: arregla PLAN" % o
        nuevos.append(b"%d" % mapa[o])
    return pre.replace(b'"origen":[' + viejo + b']', b'"origen":[' + b",".join(nuevos) + b']', 1)


def canonico_manifiesto(d):
    """El `canonical_hash` de human-feed-ledger, igual que verificar.py:285. Es la receta DECLARADA del
    manifiesto (json.dumps de Python), no una reimplementación de la canonicalización de las entradas."""
    sin = {k: v for k, v in d.items() if k != "manifest_sha256"}
    return sha(json.dumps(sin, sort_keys=True, separators=(",", ":")).encode())


# ---------------------------------------------------------------------------------------------- etapa 1
def construir_limpia(muestra, destino):
    os.makedirs(os.path.join(destino, "manifests"))
    # mapa global seq vieja -> nueva, ANTES de tocar nada (los `origen` pueden mirar hacia atrás)
    mapa, n = {}, 0
    for _, seqs in PLAN:
        for s in seqs:
            n += 1
            mapa[s] = n

    prev_hash, prev_man, orden, resumen = CEROS, "", 0, []
    for ses, seqs in PLAN:
        crudas = {}
        with open(os.path.join(muestra, ses + ".jsonl"), "rb") as f:
            for linea in f:
                linea = linea.rstrip(b"\n")
                if not linea:
                    continue
                s = int(re.match(rb'\{"seq":(\d+),', linea).group(1))
                if s in seqs:
                    crudas[s] = linea
        assert len(crudas) == len(seqs), "faltan seq en %s: %s" % (ses, sorted(set(seqs) - set(crudas)))

        salida, info = [], {"n_latidos": 0, "cerrada": False}
        for s in seqs:
            pre = partir(crudas[s])
            pre = set_seq(pre, mapa[s])
            pre = set_origen(pre, mapa)
            pre = set_prev(pre, prev_hash)
            linea = sellar(pre)
            e = json.loads(linea.decode("utf-8"))
            assert e["sesion"] == ses, "la línea dice otra sesión"
            tipo = e["evento"]["tipo"]
            if tipo == "latido":
                info["n_latidos"] += 1
            info["cerrada"] = tipo == "sesionFin"
            if "t_inicio" not in info:
                info["t_inicio"] = e["tPared"]
            info["t_fin"], prev_hash = e["tPared"], e["hash"]
            salida.append(linea)

        datos = b"".join(l + b"\n" for l in salida)
        with open(os.path.join(destino, ses + ".jsonl"), "wb") as f:
            f.write(datos)

        orden += 1
        man = json.load(open(os.path.join(muestra, "manifests",
                                         [n for n in sorted(os.listdir(os.path.join(muestra, "manifests")))
                                          if n.endswith("_" + ses + ".json")][0]), encoding="utf-8"))
        man.update({"files": [{"bytes": len(datos), "path": ses + ".jsonl", "sha256": sha(datos)}],
                    "seq_primera": mapa[seqs[0]], "seq_ultima": mapa[seqs[-1]], "n_entradas": len(seqs),
                    "n_latidos": info["n_latidos"], "ultimo_hash": prev_hash,
                    "t_pared_inicio": info["t_inicio"], "t_pared_fin": info["t_fin"],
                    "end_cause": "normal" if info["cerrada"] else "interrumpida",
                    "prev_manifest_sha256": prev_man})
        man["manifest_sha256"] = canonico_manifiesto(man)
        prev_man = man["manifest_sha256"]
        with open(os.path.join(destino, "manifests", "%04d_%s.json" % (orden, ses)), "w", encoding="utf-8") as f:
            json.dump(man, f, sort_keys=True, indent=1, ensure_ascii=False)
            f.write("\n")
        resumen.append({"cerrada": info["cerrada"], "hash_ultimo": prev_hash, "n": len(seqs),
                        "seq_primera": mapa[seqs[0]], "seq_ultima": mapa[seqs[-1]], "sesion": ses})

    escribir_indice(destino, resumen)
    return n


def escribir_indice(destino, resumen):
    idx = {"actualizado": "2026-11-03T14:43:46.851Z",
           "formato": "bitacora-indice-v1", "sesiones": resumen,
           "ultima_seq": resumen[-1]["seq_ultima"], "ultimo_hash": resumen[-1]["hash_ultimo"]}
    with open(os.path.join(destino, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, sort_keys=True, indent=1, ensure_ascii=False)
        f.write("\n")


# ---------------------------------------------------------------------------------------------- etapa 2
def lineas(p):
    with open(p, "rb") as f:
        return [l for l in f.read().split(b"\n") if l]


def escribir(p, ls):
    with open(p, "wb") as f:
        f.write(b"".join(l + b"\n" for l in ls))


def por_seq(ls, s):
    for i, l in enumerate(ls):
        if int(re.match(rb'\{"seq":(\d+),', l).group(1)) == s:
            return i
    raise AssertionError("no hay seq %d" % s)


def ataques(base, destino_padre, sesiones):
    """Los nueve casos del selftest_bitacora.swift. Los NOMBRES se conservan; las seq objetivo se
    reescalan a la muestra de 37 entradas (el Swift usa 10.000: no cabe en un repo)."""
    A, C, E = sesiones[0], sesiones[2], sesiones[4]

    def copia(nombre):
        d = os.path.join(destino_padre, nombre)
        shutil.copytree(base, d)
        return d, os.path.join(d, E + ".jsonl")

    # 1. byte_seq5000 (aquí seq 19): un byte cambiado y el hash SIN tocar -> falla en esa misma seq
    _, p = copia("byte_seq5000")
    ls = lineas(p); i = por_seq(ls, 19)
    ls[i] = ls[i].replace(b'"tPared":"2026', b'"tPared":"2025', 1)
    escribir(p, ls)

    # 2. rehash_seq5000 (seq 19): el mismo byte PERO recalculando el hash -> la línea cuadra y falla la
    #    SIGUIENTE, por prevHash. Es el caso que prueba que la cadena, y no la línea, es lo que ata.
    _, p = copia("rehash_seq5000")
    ls = lineas(p); i = por_seq(ls, 19)
    ls[i] = sellar(partir(ls[i]).replace(b'"tPared":"2026', b'"tPared":"2025', 1))
    escribir(p, ls)

    # 3. borrada_seq7000 (seq 27): una entrada borrada -> hueco de seq
    _, p = copia("borrada_seq7000")
    ls = lineas(p); del ls[por_seq(ls, 27)]
    escribir(p, ls)

    # 4. intercambiadas_6000_6001 (seq 24/25): reordenadas -> la cadena NO es un conjunto
    _, p = copia("intercambiadas_6000_6001")
    ls = lineas(p); i = por_seq(ls, 24)
    ls[i], ls[i + 1] = ls[i + 1], ls[i]
    escribir(p, ls)

    # 5. cierre_truncado: a una sesión CERRADA y que NO es la última (C, seq 10-13) se le recortan las
    #    2 últimas entradas, `sesionFin` incluido -> lo delata la seq de la sesión siguiente
    d, _ = copia("cierre_truncado")
    pc = os.path.join(d, C + ".jsonl")
    escribir(pc, lineas(pc)[:-2])

    # 6. manifiesto_editado: un manifiesto editado a mano -> manifest_sha256 no coincide
    d, _ = copia("manifiesto_editado")
    pm = os.path.join(d, "manifests", "0001_%s.json" % A)
    t = open(pm, encoding="utf-8").read().replace('"n_entradas": 5', '"n_entradas": 4', 1)
    assert '"n_entradas": 4' in t
    open(pm, "w", encoding="utf-8").write(t)

    # 7. sesion_ajena (seq 3): entrada atribuida a otra sesión, con hash VÁLIDO -> la desmiente el
    #    nombre del fichero
    d, _ = copia("sesion_ajena")
    p = os.path.join(d, A + ".jsonl")
    ls = lineas(p); i = por_seq(ls, 3)
    ls[i] = sellar(partir(ls[i]).replace(b'"sesion":"' + A.encode() + b'"', b'"sesion":"sX"', 1))
    escribir(p, ls)

    # 8. sin_evidencia_a_mano (seq 19, un objetoNuevo): percepción a la que se le vacía la evidencia y
    #    se le recalcula el hash -> la cadena cuadra y aun así la rechaza la REGLA del contrato
    _, p = copia("sin_evidencia_a_mano")
    ls = lineas(p); i = por_seq(ls, 19)
    pre = re.sub(rb'"evidencia":\[.*?\],"origen"', b'"evidencia":[],"origen"', partir(ls[i]), count=1)
    ls[i] = sellar(pre)
    escribir(p, ls)

    # 9. kill9: NO es manipulación, es el ARTEFACTO de morir a mitad de escritura (SIGKILL al escritor).
    #    La última sesión se queda SIN `sesionFin`, sin manifiesto propio, con `indice.json` atrasado y
    #    con media línea en la cola. El criterio del Swift es que, aun así, LA CADENA VERIFICA.
    d, p = copia("kill9")
    os.remove(os.path.join(d, "manifests", "0005_%s.json" % E))
    ls = lineas(p)[:-1]                                        # se va el sesionFin: nadie lo escribió
    escribir(p, ls)
    with open(p, "ab") as f:
        f.write(ls[0][:160])                                   # media línea, sin \n: el write que murió
    idx = json.load(open(os.path.join(d, "indice.json"), encoding="utf-8"))
    idx["sesiones"] = idx["sesiones"][:-1]                     # el índice se quedó en la sesión anterior
    idx["ultima_seq"] = idx["sesiones"][-1]["seq_ultima"]
    idx["ultimo_hash"] = idx["sesiones"][-1]["hash_ultimo"]
    with open(os.path.join(d, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, sort_keys=True, indent=1, ensure_ascii=False)
        f.write("\n")


def main(argv):
    muestra, salida = MUESTRA_POR_DEFECTO, os.path.join(AQUI, "fixtures")
    for i, a in enumerate(argv):
        if a == "--muestra":
            muestra = argv[i + 1]
        if a == "--salida":
            salida = argv[i + 1]
    if not os.path.isdir(muestra):
        print("no encuentro la muestra: %s\n(pásala con --muestra DIR)" % muestra, file=sys.stderr)
        return 2
    if os.path.isdir(salida):
        shutil.rmtree(salida)
    limpia = os.path.join(salida, "limpia")
    n = construir_limpia(muestra, limpia)
    ataques(limpia, salida, [s for s, _ in PLAN])
    tot = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(salida) for f in fs)
    print("fixtures en %s · limpia: %d entradas, %d sesiones · 10 carpetas · %d B" % (salida, n, len(PLAN), tot))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

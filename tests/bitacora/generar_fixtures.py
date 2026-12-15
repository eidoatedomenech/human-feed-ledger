#!/usr/bin/env python3
"""generar_fixtures.py · fabrica `fixtures/` para las pruebas de la bitácora. Python 3, sólo stdlib.

Cuatro etapas, deterministas (misma entrada -> mismos bytes):

  1. `fixtures/limpia/`  = una cadena VÁLIDA y pequeña (37 entradas, 5 sesiones) derivada de líneas
     REALES del iPhone (`modulos/bitacora/muestra_limpia/`, 1.358 entradas). Se encoge porque el
     verificador exige que la cadena empiece en `seq` 1 (`verificar.py:161`): no vale un trozo del medio.
  2. `fixtures/<ataque>/` = una copia de `limpia/` por cada uno de los nueve ataques con nombre del
     `selftest_bitacora.swift` (byte_seq5000, rehash_seq5000, borrada_seq7000, intercambiadas_6000_6001,
     cierre_truncado, manifiesto_editado, sesion_ajena, sin_evidencia_a_mano, kill9).
  3. `fixtures/manos_27nov/` = una RODAJA de la sesión del 27 nov 2026 (`s20261127T175612958Z`, 9.562
     entradas), la que lleva `contacto`: la mano por LiDAR. Ver RODAJA27 más abajo.
  4. `fixtures/manos_27nov_mano_cambiada/` = esa rodaja con el `lado` de un `contacto` cambiado y el
     hash SIN tocar: tiene que fallar en esa misma seq.

REGLA DURA (puerta `tests-no-reimplementa-canonico`): aquí NO se serializa ninguna entrada. Una línea es
  PREFIJO + b',"hash":"' + 64 hex + b'"}'   con   hash = sha256(PREFIJO)
y lo único que se toca del PREFIJO son tres campos enteros/hex por sustitución de bytes (`seq`, `origen`,
`prevHash`); el hash se recalcula sobre los bytes resultantes. La forma canónica (Canonico.swift) no se
reimplementa: reimplementarla es el fallo que este repo lleva registrado tres veces.

NINGUNA de las dos fuentes se publica en este repo (una es 1.358 entradas de una sesión, la otra pesa
6.957.212 B y es la que está anclada en Bitcoin). Por eso este script hace falta sólo para REGENERAR
`fixtures/`, y pide las dos rutas a la vez: sin ellas no borra nada.

Uso:  generar_fixtures.py --muestra DIR --fuente27 DIR [--salida DIR]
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


def escribir_indice(destino, resumen, actualizado="2026-11-03T14:43:46.851Z"):
    idx = {"actualizado": actualizado,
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


# ---------------------------------------------------------------------------------------- etapas 3 y 4
# LA RODAJA DE MANOS. Sesión real del 27 nov 2026 (Edu 2.20.0 build 49, iPhone14,2, 9.562 entradas,
# seq 45879-55440): la MISMA cuya cabeza está anclada en Bitcoin (manifests/edu-bitacora/ANCLAJE.md).
# Por qué este tramo y no otro: en esta sesión los `etiqueta` se vuelcan todos al arrancar (el último es
# el 47794) y el primer `contacto` no llega hasta el 48021. Son los dos únicos extremos que fijan el
# corte: cualquier rodaja con las dos cosas dentro tiene que empezar en 47794, y 288 entradas es lo
# mínimo que además alcanza pares inicio/fin de contacto cerrados. No es una elección estética.
SESION27 = "s20261127T175612958Z"
MANIFIESTO27 = "bitacora~manifests~0058_%s.json" % SESION27
ANCLA27 = 45879            # el `sesionInicio` REAL de la sesión: el verificador exige que la cadena abra ahí
RODAJA27 = (47794, 48081)  # contigua: 47794 = último `etiqueta`, 48081 = último `contacto` que cabe
EXCLUIDAS27 = 17           # 15 por privacidad + 2 con `origen` fuera de la rodaja (se asierta abajo)
SEQ_ATAQUE27 = 228         # seq YA REENCADENADA del `contacto` atacado (era la 48027; se asierta abajo)


def origen_de(linea):
    t = re.findall(rb'"origen":\[([0-9,]*)\]', linea)
    assert len(t) == 1, "se esperaba exactamente un campo origen, hay %d" % len(t)
    return [int(x) for x in t[0].split(b",") if x]


def plan_rodaja(crudas):
    """Las seq que se publican, por REGLA y no a mano. Dos reglas y un cierre:

      1. PRIVACIDAD: fuera toda entrada cuya línea contenga la cadena `person` — fichas de clase
         `person`, votos `person:N` dentro de `clases`, e hipótesis que citan un id `person_*`. Es más
         ancha que «0 fichas de persona» a propósito: así `grep -ri person fixtures/manos_27nov` da 0 y
         cualquiera puede comprobarlo sin leer el formato.
      2. RE-ENCADENADO: fuera toda entrada cuyo `origen` apunte fuera de la rodaja (en esta sesión son
         dos `estadoCreido` que citan la seq 1425, de una sesión ANTERIOR que no se publica). Dejarlas
         sería publicar un `origen` que no existe, que es justo lo que el verificador llama
         `origenInexistente`.
      3. CIERRE: y fuera lo que apunte a algo que se va por 1 o por 2, hasta que no quede nada colgando.
    """
    a, b = RODAJA27
    fuera = {s for s in range(a, b + 1) if b"person" in crudas[s].lower()}
    fuera |= {s for s in range(a, b + 1)
              if any(o != ANCLA27 and not (a <= o <= b) for o in origen_de(crudas[s]))}
    while True:
        nuevos = {s for s in range(a, b + 1)
                  if s not in fuera and any(o in fuera for o in origen_de(crudas[s]))}
        if not nuevos:
            break
        fuera |= nuevos
    assert len(fuera) == EXCLUIDAS27, "la rodaja excluye %d entradas, se declararon %d" % (len(fuera), EXCLUIDAS27)
    return [ANCLA27] + [s for s in range(a, b + 1) if s not in fuera]


def construir_rodaja(fuente, destino):
    """Etapa 3. Mismas piezas que `construir_limpia` (partir/set_seq/set_origen/set_prev/sellar): aquí
    tampoco se re-serializa ninguna entrada. La rodaja es del MEDIO de la sesión, así que se RE-ENCADENA
    entera: seq desde 1, primer `prevHash` a 64 ceros y manifiesto e índice rehechos. Consecuencia que
    está escrita en el README: el contenido es real pero los hashes NO son los del fichero anclado."""
    a, b = RODAJA27
    crudas = {}
    with open(os.path.join(fuente, "bitacora~%s.jsonl" % SESION27), "rb") as f:
        for linea in f:
            linea = linea.rstrip(b"\n")
            if not linea:
                continue
            s = int(re.match(rb'\{"seq":(\d+),', linea).group(1))
            if s == ANCLA27 or a <= s <= b:
                crudas[s] = linea
    assert len(crudas) == b - a + 2, "faltan líneas en la fuente del 27 nov"

    seqs = plan_rodaja(crudas)
    mapa = {s: i + 1 for i, s in enumerate(seqs)}
    os.makedirs(os.path.join(destino, "manifests"))

    prev, salida, n_lat, cerrada, t_ini = CEROS, [], 0, False, None
    for s in seqs:
        pre = set_prev(set_origen(set_seq(partir(crudas[s]), mapa[s]), mapa), prev)
        linea = sellar(pre)
        e = json.loads(linea.decode("utf-8"))
        assert e["sesion"] == SESION27, "la línea dice otra sesión"
        tipo = e["evento"]["tipo"]
        n_lat += tipo == "latido"
        cerrada = tipo == "sesionFin"
        if t_ini is None:
            t_ini = e["tPared"]
        t_fin, prev = e["tPared"], e["hash"]
        salida.append(linea)
    datos = b"".join(l + b"\n" for l in salida)
    with open(os.path.join(destino, SESION27 + ".jsonl"), "wb") as f:
        f.write(datos)

    man = json.load(open(os.path.join(fuente, MANIFIESTO27), encoding="utf-8"))
    man.update({"files": [{"bytes": len(datos), "path": SESION27 + ".jsonl", "sha256": sha(datos)}],
                "seq_primera": 1, "seq_ultima": len(seqs), "n_entradas": len(seqs), "n_latidos": n_lat,
                "ultimo_hash": prev, "t_pared_inicio": t_ini, "t_pared_fin": t_fin,
                "end_cause": "normal" if cerrada else "interrumpida", "prev_manifest_sha256": ""})
    man["manifest_sha256"] = canonico_manifiesto(man)
    with open(os.path.join(destino, "manifests", "0001_%s.json" % SESION27), "w", encoding="utf-8") as f:
        json.dump(man, f, sort_keys=True, indent=1, ensure_ascii=False)
        f.write("\n")
    escribir_indice(destino, [{"cerrada": cerrada, "hash_ultimo": prev, "n": len(seqs),
                               "seq_primera": 1, "seq_ultima": len(seqs), "sesion": SESION27}],
                    actualizado=t_fin)
    return len(seqs)


def ataque_contacto(base, destino_padre):
    """Etapa 4. Un `contacto` dice QUÉ MANO tocó: se le cambia `derecha` por `izquierda` y se deja el
    hash como estaba. El verificador tiene que fallar en esa seq exacta y decir `hash: declarado`."""
    d = os.path.join(destino_padre, "manos_27nov_mano_cambiada")
    shutil.copytree(base, d)
    p = os.path.join(d, SESION27 + ".jsonl")
    ls = lineas(p)
    i = por_seq(ls, SEQ_ATAQUE27)
    assert b'"tipo":"contacto"' in ls[i] and b'"fase":"fin"' in ls[i] and b'"lado":"derecha"' in ls[i], \
        "SEQ_ATAQUE27 (%d) ya no es un `contacto` de fase fin con lado derecha" % SEQ_ATAQUE27
    ls[i] = ls[i].replace(b'"lado":"derecha"', b'"lado":"izquierda"', 1)   # el hash NO se recalcula
    escribir(p, ls)


def main(argv):
    muestra, fuente27, salida = MUESTRA_POR_DEFECTO, None, os.path.join(AQUI, "fixtures")
    for i, a in enumerate(argv):
        if a == "--muestra":
            muestra = argv[i + 1]
        if a == "--fuente27":
            fuente27 = argv[i + 1]
        if a == "--salida":
            salida = argv[i + 1]
    if not os.path.isdir(muestra):
        print("no encuentro la muestra: %s\n(pásala con --muestra DIR)" % muestra, file=sys.stderr)
        return 2
    if not fuente27 or not os.path.isfile(os.path.join(fuente27, "bitacora~%s.jsonl" % SESION27)):
        print("no encuentro la sesión del 27 nov (bitacora~%s.jsonl)\n(pasa su carpeta con --fuente27 DIR)"
              % SESION27, file=sys.stderr)
        return 2
    if os.path.isdir(salida):
        shutil.rmtree(salida)
    limpia = os.path.join(salida, "limpia")
    n = construir_limpia(muestra, limpia)
    ataques(limpia, salida, [s for s, _ in PLAN])
    manos = os.path.join(salida, "manos_27nov")
    n27 = construir_rodaja(fuente27, manos)
    ataque_contacto(manos, salida)
    tot = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(salida) for f in fs)
    print("fixtures en %s · limpia: %d entradas, %d sesiones · manos_27nov: %d entradas · 12 carpetas · %d B"
          % (salida, n, len(PLAN), n27, tot))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""verificar_bitacora.py · verifica FUERA del dispositivo una carpeta `Documents/bitacora/` copiada del iPhone.
Python 3, sólo biblioteca estándar. No re-serializa nada: el hash de cada entrada se recalcula sobre los bytes
exactos de la línea (ver FORMATO en README.md):

    línea = PREFIJO + ',"hash":"' + HASH64 + '"}' + '\\n'          HASH64 = sha256(bytes de PREFIJO)

Uso:  verificar_bitacora.py CARPETA [--periodo S] [--huecos-fallan] [--json]
Salida: 0 = cadena íntegra (los huecos de latido se INFORMAN, no fallan salvo --huecos-fallan) · 1 = fallo · 2 = uso.
Comprueba: forma y hash de cada línea, seq global sin huecos, prevHash (también entre sesiones), nombre de sesión,
estructura (sesionInicio primero, nada tras sesionFin), reglas de evidencia y origen del contrato, latidos
(huecos > 2×periodo), manifiestos (hash canónico, enlace prev, sha256/bytes/seq/n/último hash/tPared) e indice.json.
De `files[]` se comprueba `files[0]` (el jsonl) siempre, y cada extra posterior SI está presente: uno ausente no
rompe (política heredada del audio); uno presente alterado falla con su índice, sha256 y bytes.
Un fallo NO se repara: se informa la seq donde se detecta y se sigue para contar el alcance.
"""
import hashlib, json, os, re, sys
from datetime import datetime, timezone

CICLO = {"sesionInicio", "sesionFin", "latido", "interrupcion", "relocalizado"}
DERIVADOS = {"estadoCreido", "significadoNuevo", "significadoReforzado", "entropiaActualizada"}
PERCEPCION = {"nubeResumen", "superficie", "objetoNuevo", "objetoVisto", "objetoMovido", "objetoAusente",
              "objetoFusionado", "etiqueta", "contacto", "estadoObservado",
              # [P4.d] sonda de hueco: percepción con medidas, no derivado (contrato/Tipos.swift). Faltaba
              # aquí y hacía fallar bitácoras íntegras con «tipo desconocido»; lo vigila autoprueba_tipos.py
              "huecoMedido",
              # [nombre-unico · 8 nov] cambio de clase vigente de una neurona (contrato/Tipos.swift)
              "claseCambiada",
              # [rasgo-de-lenguaje · 24 nov] rasgo de lenguaje puesto en la ficha: percepción CON evidencia
              # (fuente etiquetador, medidas dim/vistas/norma), no derivado — no sale de otras entradas de la
              # bitácora. Mismo caso que `huecoMedido` de arriba: si falta aquí, una bitácora íntegra que
              # traiga el evento se rechaza con «tipo desconocido». Lo vigila autoprueba_tipos.py.
              "rasgoLenguaje"}
TIPOS = CICLO | DERIVADOS | PERCEPCION
FUENTES = {"yolo", "lidar", "nube", "malla", "mano", "camara", "etiquetador", "usuario", "sistema"}
CEROS = "0" * 64
MARCA = b',"hash":"'
HEX64 = re.compile(rb"^[0-9a-f]{64}$")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_fichero(p):
    """sha256 y bytes de un fichero, por bloques de 4 MiB (objetos.json real ≈ 35 MB)."""
    h, n = hashlib.sha256(), 0
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""):
            h.update(b)
            n += len(b)
    return h.hexdigest(), n


def _rechaza(c):
    raise ValueError("constante no JSON: " + c)


def parse_pared(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


class Informe:
    def __init__(self):
        self.fallos, self.avisos, self.huecos, self.info = [], [], [], []

    def fallo(self, seq, ses, linea, motivo):
        self.fallos.append({"seq": seq, "sesion": ses, "linea": linea, "motivo": motivo})

    def aviso(self, m):
        self.avisos.append(m)


def primera_seq(path):
    with open(path, "rb") as f:
        cab = f.readline(60)
    m = re.match(rb'\{"seq":(\d+),', cab)
    return int(m.group(1)) if m else None


def analizar_linea(l):
    """l = bytes SIN el \\n. Devuelve (entrada|None, motivo|None). Hash sobre los bytes exactos."""
    if len(l) < 75 + 2 or l[-2:] != b'"}':
        return None, "forma: no termina en \"} o es demasiado corta (%d B)" % len(l)
    if l[-75:-66] != MARCA:
        return None, 'forma: falta el sufijo ,"hash":"<64 hex>"}'
    decl = l[-66:-2]
    if not HEX64.match(decl):
        return None, "forma: el hash declarado no son 64 hex minúsculas"
    calc = sha(l[:-75]).encode()
    if calc != decl:
        return None, "hash: declarado %s… recalculado %s…" % (decl[:12].decode(), calc[:12].decode())
    try:
        e = json.loads(l.decode("utf-8"), parse_constant=_rechaza)
    except Exception as x:
        return None, "forma: JSON no decodifica (%s)" % x
    if not isinstance(e, dict) or e.get("hash") != decl.decode():
        return None, "forma: campo hash ≠ sufijo"
    return e, None


def reglas(e, exige_medidas):
    """Devuelve lista de motivos (vacía = cumple) para las reglas del contrato."""
    m = []
    seq = e.get("seq")
    ev = e.get("evento")
    if not isinstance(ev, dict):
        return ["regla: sin evento"]
    t = ev.get("tipo")
    if t not in TIPOS:
        return ["regla: tipo desconocido %r" % t]
    for k, ty in (("tArkit", (int, float)), ("datos", dict), ("evidencia", list), ("origen", list), ("autor", str)):
        if not isinstance(ev.get(k), ty):
            m.append("regla: campo %s ausente o de tipo erróneo" % k)
    if m:
        return m
    if not isinstance(e.get("seq"), int) or isinstance(e.get("seq"), bool) or e["seq"] < 1:
        return ["regla: seq inválida"]
    for x in ev["evidencia"]:
        if (not isinstance(x, dict) or x.get("fuente") not in FUENTES or not isinstance(x.get("medidas"), dict)
                or not isinstance(x.get("fotograma"), int) or not isinstance(x.get("tArkit"), (int, float))):
            m.append("regla: evidencia mal formada")
            break
    origen = ev["origen"]
    if t in DERIVADOS and not origen:
        m.append("regla: sinOrigen(%s)" % t)
    elif t in PERCEPCION:
        ok = any((len(x.get("medidas", {})) > 0) if exige_medidas else True for x in ev["evidencia"] if isinstance(x, dict))
        if not ok:
            m.append("regla: sinEvidencia(%s)" % t)
    for o in origen:
        if not isinstance(o, int) or o < 1 or o >= seq:
            m.append("regla: origenInexistente(%s)" % o)
            break
    # [P37.b] GUARDA DE CONFUSION DE PROCEDENCIA — HIGIENE DEL DATO, NO SEGURIDAD.
    # Una observacion que dice venir de un SENSOR tiene que apuntar a la percepcion que la
    # sostiene; una declarada por el usuario no, porque no hay percepcion que apuntar.
    # NO protege contra una entrada forjada: quien escribe el fichero elige `fuente`, asi que le
    # basta poner "usuario" para esquivar esta rama; y si pone "lidar" puede apuntar en `origen`
    # a un seq REAL anterior, porque anade al final de una bitacora real. Medido en
    # artifacts/bitacora-firmada-20261107/ANEXO_P37b.md: el falsificador PASA por las dos ramas.
    # Lo unico que evita es un registro que MIENTA SOBRE SU PROPIA PROCEDENCIA.
    if t == "estadoObservado":
        fuentes = {x.get("fuente") for x in ev["evidencia"] if isinstance(x, dict)}
        if fuentes and fuentes != {"usuario"} and not origen:
            m.append("regla: sensorSinOrigen(estadoObservado) fuentes=%s" % sorted(fuentes))
    return m


def escanear(carpeta, rep):
    nombres = [n for n in os.listdir(carpeta) if n.endswith(".jsonl") and not n.startswith(".")]
    items = []
    for n in nombres:
        p = os.path.join(carpeta, n)
        if os.path.getsize(p) == 0:
            rep.aviso("%s: fichero vacío (sesión sin entradas)" % n)
            continue
        ps = primera_seq(p)
        items.append((ps if ps is not None else 1 << 62, n))
    items.sort()
    esperada, prev = 1, CEROS
    sesiones, anillo_ultima = [], None
    for idx, (_, nombre) in enumerate(items):
        stem = nombre[:-6]
        es_ultimo = idx == len(items) - 1
        data = open(os.path.join(carpeta, nombre), "rb").read()
        info = {"sesion": stem, "archivo": nombre, "seq_primera": None, "seq_ultima": None, "n": 0, "t_inicio": None,
                "t_fin": None, "cerrada": False, "ultimo_hash": None, "exige_medidas": True, "periodo": None,
                "dispositivo": "?", "bytes": len(data), "pulsos": [], "sha256": sha(data), "n_latidos": 0}
        pos, nlin, vista_primera, fin_visto = 0, 0, False, False
        while pos < len(data):
            nl = data.find(b"\n", pos)
            fin = len(data) if nl < 0 else nl
            completa = nl >= 0
            nlin += 1
            e, motivo = analizar_linea(data[pos:fin])
            motivos = [motivo] if motivo else []
            if e is not None:
                ev = e.get("evento", {}) if isinstance(e.get("evento"), dict) else {}
                if e.get("sesion") != stem:
                    motivos.append("sesion: la línea dice «%s» pero el fichero es «%s»" % (e.get("sesion"), stem))
                if e.get("seq") != esperada:
                    motivos.append("seq: esperada %d, hay %s" % (esperada, e.get("seq")))
                if prev is not None and e.get("prevHash") != prev:
                    motivos.append("prevHash: no encadena con la entrada anterior")
                exige = info["exige_medidas"]
                if ev.get("tipo") == "sesionInicio":
                    exige = str(ev.get("datos", {}).get("exige_medidas", "1")) != "0"
                motivos += reglas(e, exige)
                if not vista_primera and ev.get("tipo") != "sesionInicio":
                    motivos.append("estructura: la primera entrada no es sesionInicio")
                if fin_visto:
                    motivos.append("estructura: entradas después de sesionFin")
                if not completa and not es_ultimo:
                    motivos.append("forma: línea sin \\n final en una sesión no última")
            if not completa and es_ultimo and motivos:
                rep.aviso("%s: cola cortada de %d bytes tras la línea %d (crash sin recuperar; la app la aparta a .torn al reabrir)"
                          % (nombre, len(data) - pos, nlin - 1))
                break
            if e is not None:
                ev = e["evento"]
                if not vista_primera:
                    vista_primera = True
                    info["seq_primera"], info["t_inicio"] = e["seq"], e["tPared"]
                    d = ev.get("datos", {})
                    info["exige_medidas"] = str(d.get("exige_medidas", "1")) != "0"
                    info["dispositivo"] = d.get("dispositivo", "?")
                    try:
                        info["periodo"] = float(d.get("latido_periodo_s"))
                    except (TypeError, ValueError):
                        info["periodo"] = None
                info["seq_ultima"], info["t_fin"], info["n"], info["ultimo_hash"] = e["seq"], e["tPared"], info["n"] + 1, e["hash"]
                if ev["tipo"] in ("latido", "sesionInicio", "sesionFin"):
                    info["pulsos"].append((e["seq"], ev["tipo"], e["tPared"]))
                if ev["tipo"] == "latido":
                    info["n_latidos"] += 1
                if ev["tipo"] == "sesionFin":
                    fin_visto = True
                info["cerrada"] = ev["tipo"] == "sesionFin"
                if motivos:
                    rep.fallo(esperada, stem, nlin, "; ".join(motivos))
                esperada, prev = e["seq"] + 1, e["hash"]
                anillo_ultima = (e["seq"], e["hash"])
            else:
                rep.fallo(esperada, stem, nlin, "; ".join(motivos))
                esperada, prev = esperada + 1, None
            pos = fin + 1
        if info["n"]:
            sesiones.append(info)
        else:
            rep.aviso("%s: sin entradas válidas" % nombre)
    return sesiones, anillo_ultima


def latidos(sesiones, rep, periodo_cli):
    for s in sesiones:
        per = periodo_cli or s["periodo"] or 10.0
        s["periodo_usado"] = per
        p = s["pulsos"]
        for a, b in zip(p, p[1:]):
            try:
                dt = (parse_pared(b[2]) - parse_pared(a[2])).total_seconds()
            except ValueError:
                rep.fallo(b[0], s["sesion"], 0, "tPared ilegible")
                continue
            if dt > 2 * per:
                rep.huecos.append({"sesion": s["sesion"], "entre_seq": [a[0], b[0]], "de": a[1], "a": b[1], "segundos": round(dt, 3),
                                   "umbral_s": 2 * per})
    # intersesión: sesión sin cierre seguida de otra = reinicio/crash
    for a, b in zip(sesiones, sesiones[1:]):
        if not a["cerrada"]:
            try:
                dt = (parse_pared(b["t_inicio"]) - parse_pared(a["t_fin"])).total_seconds()
            except ValueError:
                dt = float("nan")
            rep.info.append("sesión %s terminó SIN sesionFin (última seq %d); %s empieza %.1f s después de su última entrada"
                            % (a["sesion"], a["seq_ultima"], b["sesion"], dt))


def manifiestos(carpeta, sesiones, rep):
    dm = os.path.join(carpeta, "manifests")
    if not os.path.isdir(dm):
        rep.fallo(None, "-", 0, "manifiestos: no existe la carpeta manifests/")
        return []
    ms = sorted(n for n in os.listdir(dm) if n.endswith(".json") and not n.startswith("."))
    por_ses = {s["sesion"]: s for s in sesiones}
    vistos, prev, out, ord_prev = set(), "", [], 0
    for n in ms:
        try:
            d = json.load(open(os.path.join(dm, n), encoding="utf-8"))
        except Exception as x:
            rep.fallo(None, "-", 0, "manifiesto %s ilegible: %s" % (n, x))
            continue
        ses = d.get("session_id", "?")
        vistos.add(ses)
        m = re.match(r"^(\d{4})_(.+)\.json$", n)
        if not m or m.group(2) != ses:
            rep.fallo(None, ses, 0, "manifiesto %s: el nombre no es NNNN_<sesion>.json" % n)
        elif int(m.group(1)) != ord_prev + 1:
            rep.fallo(None, ses, 0, "manifiesto %s: ordinal %s, se esperaba %04d (hueco o reordenación)" % (n, m.group(1), ord_prev + 1))
        if m:
            ord_prev = int(m.group(1))
        sin = {k: v for k, v in d.items() if k != "manifest_sha256"}
        # igual que human-feed-ledger/scripts/verify_chain.py: canonical_hash
        rec = sha(json.dumps(sin, sort_keys=True, separators=(",", ":")).encode())
        if rec != d.get("manifest_sha256"):
            rep.fallo(None, ses, 0, "manifiesto %s: manifest_sha256 no coincide (declarado %s…, recalculado %s…)" % (n, str(d.get("manifest_sha256"))[:12], rec[:12]))
        if d.get("prev_manifest_sha256") != prev:
            rep.fallo(None, ses, 0, "manifiesto %s: prev_manifest_sha256 no encadena (GS3)" % n)
        prev = d.get("manifest_sha256", "")
        s = por_ses.get(ses)
        if s is None:
            rep.aviso("manifiesto %s: su sesión no está en la carpeta" % n)
            out.append((n, d))
            continue
        f0 = (d.get("files") or [{}])[0]
        if f0.get("sha256") != s["sha256"] or f0.get("bytes") != s["bytes"]:
            rep.fallo(s["seq_ultima"], ses, 0, "manifiesto %s: sha256/bytes del fichero ≠ manifiesto (GS2)" % n)
        # [B6] files[0] no basta: objetos.json (y el audio) se sella en files[1..]. Se conserva la
        # política del audio: un extra ausente no rompe; uno presente alterado sí, con índice exacto.
        for idx, f in enumerate(d.get("files") or []):
            if idx == 0:
                continue
            rel, decl = f.get("path"), f.get("sha256")
            by = f.get("bytes")
            if not isinstance(rel, str) or not rel or not isinstance(decl, str) \
                    or not isinstance(by, int) or isinstance(by, bool) or by < 0:
                rep.fallo(s["seq_ultima"], ses, 0,
                          "manifiesto %s: files[%d] incompleto o con tipos inválidos" % (n, idx))
                continue
            p = os.path.join(carpeta, rel)
            if not os.path.exists(p):
                continue
            try:
                en_disco, nbytes = sha_fichero(p)
            except OSError:
                rep.fallo(s["seq_ultima"], ses, 0,
                          "manifiesto %s: files[%d] %s no se puede leer" % (n, idx, rel))
                continue
            if decl != en_disco or by != nbytes:
                rep.fallo(s["seq_ultima"], ses, 0,
                          "manifiesto %s: files[%d] %s: sha256/bytes del fichero ≠ manifiesto "
                          "(declarado %s/%d, disco %s/%d)" % (n, idx, rel, decl, by, en_disco, nbytes))
        for k, v in (("seq_primera", s["seq_primera"]), ("seq_ultima", s["seq_ultima"]), ("n_entradas", s["n"]),
                     ("ultimo_hash", s["ultimo_hash"]), ("t_pared_inicio", s["t_inicio"]), ("t_pared_fin", s["t_fin"]),
                     ("n_latidos", s["n_latidos"])):
            if d.get(k) != v:
                rep.fallo(s["seq_ultima"], ses, 0, "manifiesto %s: %s declarado %r ≠ fichero %r" % (n, k, d.get(k), v))
        if d.get("end_cause") == "normal" and not s["cerrada"]:
            rep.fallo(s["seq_ultima"], ses, 0, "manifiesto %s: dice cierre normal pero la sesión no acaba en sesionFin" % n)
        if d.get("end_cause") == "interrumpida" and s["cerrada"]:
            rep.fallo(s["seq_ultima"], ses, 0, "manifiesto %s: dice interrumpida pero la sesión acaba en sesionFin" % n)
        out.append((n, d))
    for i, s in enumerate(sesiones):
        if s["sesion"] not in vistos:
            if i == len(sesiones) - 1:
                rep.aviso("sesión %s (la última) sin manifiesto: en curso o sin cerrar" % s["sesion"])
            else:
                rep.fallo(s["seq_ultima"], s["sesion"], 0, "sesión sin manifiesto (borrado o nunca sellado, GS1)")
    return out


def indice(carpeta, ultima, rep):
    p = os.path.join(carpeta, "indice.json")
    if not os.path.exists(p):
        rep.aviso("indice.json ausente")
        return
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception as x:
        rep.aviso("indice.json ilegible: %s" % x)
        return
    us = ultima[0] if ultima else 0
    if d.get("ultima_seq", 0) > us:
        rep.fallo(d["ultima_seq"], "-", 0, "indice: dice última seq %s > %s en disco (¿ficheros truncados?)" % (d["ultima_seq"], us))
    elif d.get("ultima_seq") == us and ultima and d.get("ultimo_hash") != ultima[1]:
        rep.fallo(us, "-", 0, "indice: misma seq pero hash distinto")
    elif d.get("ultima_seq", 0) < us:
        rep.aviso("indice atrasado (%s < %s): normal tras un crash" % (d.get("ultima_seq"), us))


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Verifica una carpeta bitacora/ copiada del iPhone (ver docstring del fichero).")
    ap.add_argument("carpeta")
    ap.add_argument("--periodo", type=float, default=None, help="periodo de latido en s (por defecto el declarado en sesionInicio)")
    ap.add_argument("--huecos-fallan", action="store_true", help="los huecos de latido > 2×periodo hacen fallar (exit 1)")
    ap.add_argument("--json", action="store_true")
    try:
        ns = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    if not os.path.isdir(ns.carpeta):
        print("no existe la carpeta", ns.carpeta)
        return 2
    carpeta, periodo = ns.carpeta, ns.periodo
    argv = list(argv)
    if ns.huecos_fallan and "--huecos-fallan" not in argv:
        argv.append("--huecos-fallan")
    rep = Informe()
    sesiones, ultima = escanear(carpeta, rep)
    latidos(sesiones, rep, periodo)
    mans = manifiestos(carpeta, sesiones, rep)
    indice(carpeta, ultima, rep)
    torn = [(n, os.path.getsize(os.path.join(carpeta, n))) for n in sorted(os.listdir(carpeta)) if n.endswith(".torn")]
    total = sum(s["n"] for s in sesiones)
    fallos_huecos = ("--huecos-fallan" in argv) and bool(rep.huecos)
    ok = not rep.fallos and not fallos_huecos
    if "--json" in argv:
        print(json.dumps({"ok": ok, "entradas": total, "sesiones": [{k: v for k, v in s.items() if k != "pulsos"} for s in sesiones],
                          "fallos": rep.fallos, "avisos": rep.avisos, "huecos": rep.huecos, "info": rep.info,
                          "cabeza": {"seq": ultima[0] if ultima else 0, "hash": ultima[1] if ultima else CEROS}}, indent=1))
        return 0 if ok else 1
    print("verificar_bitacora · carpeta %s" % os.path.abspath(carpeta))
    print("sesiones: %d · entradas: %d · última seq: %s" % (len(sesiones), total, ultima[0] if ultima else 0))
    for s in sesiones:
        print("  %-28s seq %6s…%-6s n=%-6d latidos=%-4d %s  %s → %s  (periodo %.0f s)" % (
            s["sesion"], s["seq_primera"], s["seq_ultima"], s["n"], s["n_latidos"], "CERRADA " if s["cerrada"] else "SIN CIERRE",
            s["t_inicio"], s["t_fin"], s["periodo_usado"]))
    for n, sz in torn:
        print("  fragmento apartado: %s (%d bytes)" % (n, sz))
    print("\nLATIDOS (RESETWATCH): %d hueco(s) > 2×periodo" % len(rep.huecos))
    for h in rep.huecos:
        print("  HUECO sesión %s entre seq %d (%s) y %d (%s): %.1f s > %.0f s" % (h["sesion"], h["entre_seq"][0], h["de"], h["entre_seq"][1], h["a"], h["segundos"], h["umbral_s"]))
    for i in rep.info:
        print("  INFO " + i)
    print("\nMANIFIESTOS: %d" % len(mans))
    for n, d in mans:
        print("  %-24s seq %s…%s n=%s end_cause=%s manifest_sha256=%s…" % (n, d.get("seq_primera"), d.get("seq_ultima"), d.get("n_entradas"), d.get("end_cause"), str(d.get("manifest_sha256"))[:16]))
    for a in rep.avisos:
        print("AVISO  " + a)
    print("\nFALLOS: %d" % len(rep.fallos))
    for f in rep.fallos[:40]:
        print("  FALLO seq=%s sesión=%s línea=%s · %s" % (f["seq"], f["sesion"], f["linea"], f["motivo"]))
    if len(rep.fallos) > 40:
        print("  … y %d más" % (len(rep.fallos) - 40))
    if rep.fallos:
        pf = rep.fallos[0]
        print("\nPRIMER FALLO: seq %s (sesión %s, línea %s)" % (pf["seq"] if pf["seq"] is not None else "—", pf["sesion"], pf["linea"]))
    if mans:
        print("CABEZA DE CADENA (para anclar): manifiesto %s sha256 %s" % (mans[-1][0], mans[-1][1].get("manifest_sha256")))
    print("VEREDICTO: %s" % ("CADENA ÍNTEGRA" if ok else "FALLA"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

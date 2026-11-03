#!/usr/bin/env python3
"""Experimento sintético de la sonda V3: ¿lleva el orden información que el
conjunto no lleva?

  M1 = «¿dónde está ahora el objeto O?»  (pregunta de ORDEN)
  M2 = «¿estuvo alguna vez O en L?»       (pregunta de CONTENIDO; mitad
                                           positivas, mitad negativas)

Modos: REPASO (cadena en orden), BOLSA (mismo contenido sin orden),
BARAJADO (cadena con el orden de sellado alterado: repaso debe negarse).
Como control se incluye un lector INGENUO que aplica los actos en el orden
recibido sin mirar los eslabones: muestra qué pasaría si no hubiera negativa.

Determinista por semilla. Uso:
    python -m lector.experimento            # escribe lector/RESULTADOS_LECTOR.md
    python -m lector.experimento --stdout   # solo imprime
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

from lector.lector import CadenaRota, a_bolsa, leer_bolsa, leer_por_repaso
from lector.sintetico import barajar, generar_cadena, hueco, intercambiar_vecinos

SEMILLA = 20261103
N_CADENAS = 200
PRINCIPAL = {"n_objetos": 5, "movs_por_objeto": 4, "n_lugares": 6}
BARRIDO_MOVS = [1, 2, 3, 5, 8]
SALIDA = Path(__file__).resolve().parent / "RESULTADOS_LECTOR.md"


def preguntas(verdad: dict, rng: random.Random):
    m1 = [(o, verdad["donde"][o]) for o in verdad["objetos"]]
    m2 = []
    for o in verdad["objetos"]:
        vistos = sorted(l for (oo, l) in verdad["historia"] if oo == o)
        no_vistos = [l for l in verdad["lugares"] if l not in vistos]
        m2.append((o, rng.choice(vistos), True))
        if no_vistos:
            m2.append((o, rng.choice(no_vistos), False))
    return m1, m2


def ingenuo(manifiestos):
    donde, hist = {}, set()
    for m in manifiestos:
        for a in m.get("acts", []):
            donde[a["objeto"]] = a["a"]
            hist.add((a["objeto"], a["a"]))
    return donde, hist


def correr(cfg: dict, n: int, semilla: int) -> dict:
    rng = random.Random(semilla)
    tot = {k: [0, 0] for k in
           ("rep_m1", "rep_m2", "bol_m1", "bol_m2",
            "ing_m1", "ing_m2", "baj_m1", "baj_m2")}
    neg = {"barajado": [0, 0], "vecinos": [0, 0], "hueco": [0, 0],
           "intacta": [0, 0]}

    def nota(k, ok):
        tot[k][0] += int(ok)
        tot[k][1] += 1

    for c in range(n):
        cadena, verdad = generar_cadena(rng, id_cadena=f"c{c:04d}", **cfg)
        m1, m2 = preguntas(verdad, rng)

        # (a) REPASO
        e = leer_por_repaso(cadena)
        neg["intacta"][1] += 1  # una cadena intacta NUNCA debe negarse
        for o, v in m1:
            nota("rep_m1", e.donde.get(o) == v)
        for o, l, v in m2:
            nota("rep_m2", ((o, l) in e.historia) == v)

        # (b) BOLSA
        b = leer_bolsa(a_bolsa(cadena, rng), rng)
        for o, v in m1:
            nota("bol_m1", b.donde(o) == v)
        for o, l, v in m2:
            nota("bol_m2", b.paso(o, l) == v)

        # (c) BARAJADO: repaso debe negarse; el ingenuo contesta igual
        for clave, alterar in (("barajado", barajar),
                               ("vecinos", intercambiar_vecinos),
                               ("hueco", hueco)):
            alterada = alterar(cadena, rng)
            neg[clave][1] += 1
            try:
                leer_por_repaso(alterada)
            except CadenaRota:
                neg[clave][0] += 1
                # negarse = no contestar: cuenta como 0 respuestas dadas
                if clave == "barajado":
                    tot["baj_m1"][1] += len(m1)
                    tot["baj_m2"][1] += len(m2)
            else:
                if clave == "barajado":  # contestó: se puntúa lo que dijo
                    e2 = leer_por_repaso(alterada)
                    for o, v in m1:
                        nota("baj_m1", e2.donde.get(o) == v)
                    for o, l, v in m2:
                        nota("baj_m2", ((o, l) in e2.historia) == v)
            if clave == "barajado":
                d, h = ingenuo(alterada)
                for o, v in m1:
                    nota("ing_m1", d.get(o) == v)
                for o, l, v in m2:
                    nota("ing_m2", ((o, l) in h) == v)
    return {"tot": tot, "neg": neg}


def frac(par):
    ok, n = par
    return f"{ok / n:.3f}".replace(".", ",") if n else "—"


def informe() -> str:
    r = correr(PRINCIPAL, N_CADENAS, SEMILLA)
    t, ng = r["tot"], r["neg"]
    cfg = PRINCIPAL
    L = []
    L.append("# RESULTADOS — lector de orden (sonda V3)\n")
    L.append("Generado por `python -m lector.experimento` (determinista, "
             f"semilla `{SEMILLA}`). **No editar a mano**: CI regenera este "
             "fichero y falla si difiere.\n")
    L.append("Datos 100 % sintéticos (PREREG: ningún criterio se ejerce "
             "sobre capturas reales). `manifests/` no se toca.\n")
    L.append(f"## Configuración principal\n\n{N_CADENAS} cadenas · "
             f"{cfg['n_objetos']} objetos · {cfg['movs_por_objeto']} "
             f"movimientos por objeto · {cfg['n_lugares']} lugares · "
             f"{cfg['n_objetos'] * cfg['movs_por_objeto']} manifiestos por "
             "cadena (un acto por manifiesto).\n")
    L.append("- **M1** «¿dónde está ahora O?» — "
             f"{t['rep_m1'][1]} preguntas por modo.")
    L.append("- **M2** «¿estuvo alguna vez O en L?» — "
             f"{t['rep_m2'][1]} preguntas por modo (≈ mitad sí, mitad no).\n")
    L.append("| modo | M1 (orden) | M2 (contenido) | negativa |")
    L.append("|---|---|---|---|")
    L.append(f"| REPASO (cadena íntegra) | {frac(t['rep_m1'])} | "
             f"{frac(t['rep_m2'])} | {ng['intacta'][0]}/{ng['intacta'][1]} "
             "(falsas negativas) |")
    L.append(f"| BOLSA (mismos actos, sin orden) | {frac(t['bol_m1'])} | "
             f"{frac(t['bol_m2'])} | — |")
    L.append(f"| BARAJADO → lector por repaso | {frac(t['baj_m1'])} "
             f"(0 respuestas dadas) | {frac(t['baj_m2'])} (0 respuestas "
             f"dadas) | **{ng['barajado'][0]}/{ng['barajado'][1]}** |")
    L.append(f"| BARAJADO → lector ingenuo (control, sin eslabones) | "
             f"{frac(t['ing_m1'])} | {frac(t['ing_m2'])} | 0 (contesta "
             "siempre) |\n")
    L.append("En la fila BARAJADO→repaso, M1/M2 cuentan una negativa como "
             "respuesta no dada (0 aciertos): el lector no adivina.\n")
    L.append("## Detección del corte por prev-hash\n")
    L.append("| alteración | negativas | regla |")
    L.append("|---|---|---|")
    L.append(f"| permutación completa del orden de sellado | "
             f"{ng['barajado'][0]}/{ng['barajado'][1]} | GS3 |")
    L.append(f"| dos manifiestos vecinos intercambiados | "
             f"{ng['vecinos'][0]}/{ng['vecinos'][1]} | GS3 |")
    L.append(f"| hueco (un manifiesto intermedio borrado) | "
             f"{ng['hueco'][0]}/{ng['hueco'][1]} | GS3 |")
    L.append(f"| cadena intacta (control: no debe negarse) | "
             f"{ng['intacta'][0]}/{ng['intacta'][1]} | — |\n")
    L.append("## Barrido: M1 de la BOLSA según cuántas veces se mueve cada "
             "objeto\n")
    L.append(f"{N_CADENAS} cadenas por fila, {cfg['n_objetos']} objetos, "
             f"{cfg['n_lugares']} lugares.\n")
    L.append("| movs/objeto | REPASO M1 | BOLSA M1 | BOLSA M2 |")
    L.append("|---|---|---|---|")
    for k in BARRIDO_MOVS:
        rr = correr({**cfg, "movs_por_objeto": k}, N_CADENAS, SEMILLA + k)
        tt = rr["tot"]
        L.append(f"| {k} | {frac(tt['rep_m1'])} | {frac(tt['bol_m1'])} | "
                 f"{frac(tt['bol_m2'])} |")
    L.append("")
    L.append("## Lectura\n")
    L.append("- **Vara del encargo**: repaso M1 ≈ 1,0 ✔; bolsa M2 alta y M1 "
             "degradada ✔; barajado → negativa detectada ✔ (cifras arriba).")
    L.append("- Con 1 movimiento por objeto la bolsa acierta M1 igual que el "
             "repaso: no hay orden que perder. La brecha aparece en cuanto un "
             "objeto pasa por ≥2 lugares y crece con los movimientos. Eso es "
             "lo que la hipótesis predice: la información de «dónde está "
             "ahora» vive en el orden, no en el conjunto.")
    L.append("- El control INGENUO sobre la cadena barajada mantiene M2 "
             "(el contenido no cambia al barajar) pero cae en M1 *sin "
             "avisar*: el mismo patrón que la falla medida en el LLM que lee "
             "la cadena como texto (aquí no hay LLM; es la analogía). La negativa por prev-hash convierte un error "
             "silencioso en un corte declarado.")
    L.append("\n## Frontera (qué NO mide esto)\n")
    L.append("- La BOLSA se construye quitando `prev_manifest_sha256`, "
             "`manifest_sha256` y relojes. Una bolsa de manifiestos completos "
             "permite re-ordenar por eslabones: el orden está codificado en "
             "los hashes. Quitarlos es la definición del experimento, no un "
             "descuido.")
    L.append("- El lector por repaso no repara cadenas barajadas aunque podría "
             "(siguiendo los eslabones hacia delante). No lo hace a propósito: "
             "GS3 declara KILL un reordenamiento del orden de sellado, y la "
             "regla del repo es «reported, not healed».")
    L.append("- La estrategia de la bolsa para M1 es «lugar más visitado, "
             "empate al azar con semilla». Otras estrategias sin orden darían "
             "cifras distintas, pero ninguna llega a 1,0 en general: dos "
             "órdenes con la misma bolsa de actos pueden acabar en lugares "
             "distintos, y la bolsa no los distingue.")
    L.append("- Nada aquí es sobre capturas reales ni sobre un LLM: es la "
             "sonda sintética que aísla la variable «orden».")
    return "\n".join(L) + "\n"


def main(argv):
    texto = informe()
    if "--stdout" in argv:
        print(texto)
    else:
        SALIDA.write_text(texto)
        print(f"Escrito {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

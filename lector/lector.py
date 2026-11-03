#!/usr/bin/env python3
"""Lector de orden (sonda V3) sobre la cadena de manifiestos.

Tres modos, misma entrada:

  (a) REPASO  — `leer_por_repaso(manifiestos)`: recorre los manifiestos en
      orden de sellado y, ANTES de aplicar cada uno, comprueba su auto-hash
      (GS2) y que su `prev_manifest_sha256` sea el `manifest_sha256` del
      anterior (GS3). Aplica los actos uno a uno: el estado actual es el
      último destino de cada objeto.
  (b) BOLSA   — `leer_bolsa(bolsa)`: recibe SOLO el multiconjunto de actos
      (sin posiciones, sin hashes de cadena, sin relojes). Responde «¿pasó
      X?» por pertenencia; para «¿dónde está ahora?» tiene que adivinar.
  (c) BARAJADO — la misma entrada que (a) pero con el orden de sellado
      alterado. El lector por repaso NO re-ordena ni repara: al primer
      eslabón roto lanza `CadenaRota` y se niega a contestar (GS3: un
      hueco o reordenamiento es KILL; "reported, not healed").

El hash canónico se importa de `scripts/verify_chain.py` para que haya una
sola definición (AMENDMENTS A1), no dos que puedan divergir.

Los actos viajan en el campo `acts` (capa 2, REGISTRO DE ACTOS) de cada
manifiesto sintético: `[{"objeto": "...", "a": "<lugar>"}]`. El formato
congelado de capa 0 no se toca; `acts` es un campo adicional que el hash
canónico cubre igual que el resto.
"""
from __future__ import annotations

import importlib.util
import json
import random
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

_spec = importlib.util.spec_from_file_location(
    "verify_chain", RAIZ / "scripts" / "verify_chain.py")
_vc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_vc)
canonical_hash = _vc.canonical_hash


class CadenaRota(Exception):
    """Negativa del lector: la cadena no se puede repasar con garantías."""

    def __init__(self, indice: int, regla: str, detalle: str):
        self.indice = indice
        self.regla = regla
        super().__init__(f"NEGATIVA en posición {indice} ({regla}): {detalle}")


@dataclass
class Estado:
    donde: dict[str, str]          # objeto -> lugar actual
    historia: set[tuple[str, str]]  # (objeto, lugar) que han ocurrido
    n_manifiestos: int


# --------------------------------------------------------------- (a) REPASO
def leer_por_repaso(manifiestos: list[dict]) -> Estado:
    prev = ""
    donde: dict[str, str] = {}
    historia: set[tuple[str, str]] = set()
    for i, m in enumerate(manifiestos):
        declarado = m.get("manifest_sha256", "")
        if canonical_hash(m) != declarado:
            raise CadenaRota(i, "GS2", "auto-hash no coincide")
        if m.get("prev_manifest_sha256", None) != prev:
            raise CadenaRota(
                i, "GS3",
                f"prev={m.get('prev_manifest_sha256')!r} esperado={prev!r}")
        for acto in m.get("acts", []):
            donde[acto["objeto"]] = acto["a"]
            historia.add((acto["objeto"], acto["a"]))
        prev = declarado
    return Estado(donde, historia, len(manifiestos))


# ---------------------------------------------------------------- (b) BOLSA
def a_bolsa(manifiestos: list[dict], rng: random.Random) -> list[dict]:
    """Mismo contenido, sin orden: solo los actos, barajados.

    Se quitan `prev_manifest_sha256`/`manifest_sha256` y los relojes a
    propósito: los eslabones SON el orden. Una bolsa de manifiestos
    completos permitiría reconstruir la secuencia, y eso ya no sería una
    bolsa — sería la cadena.
    """
    actos = [dict(a) for m in manifiestos for a in m.get("acts", [])]
    rng.shuffle(actos)
    return actos


@dataclass
class LectorBolsa:
    cuenta: dict[str, Counter]
    rng: random.Random

    def donde(self, objeto: str) -> str | None:
        """Mejor apuesta sin orden: el lugar más visitado; empate al azar."""
        c = self.cuenta.get(objeto)
        if not c:
            return None
        top = max(c.values())
        return self.rng.choice(sorted(l for l, n in c.items() if n == top))

    def paso(self, objeto: str, lugar: str) -> bool:
        return self.cuenta.get(objeto, Counter())[lugar] > 0


def leer_bolsa(bolsa: list[dict], rng: random.Random) -> LectorBolsa:
    cuenta: dict[str, Counter] = {}
    for a in bolsa:
        cuenta.setdefault(a["objeto"], Counter())[a["a"]] += 1
    return LectorBolsa(cuenta, rng)


# ---------------------------------------------------------------- utilidades
def cargar_directorio(directorio: Path) -> list[dict]:
    """Carga manifests/NNNN_*.json en orden de sellado (número de fichero)."""
    rutas = sorted(p for p in directorio.glob("*.json"))
    return [json.loads(p.read_text()) for p in rutas]


def main(argv: list[str]) -> int:
    directorio = Path(argv[1]) if len(argv) > 1 else RAIZ / "manifests"
    ms = cargar_directorio(directorio)
    if not ms:
        print(f"Sin manifiestos en {directorio} — nada que repasar.")
        return 0
    try:
        e = leer_por_repaso(ms)
    except CadenaRota as exc:
        print(exc)
        print("El lector se niega a dar un estado actual.")
        return 1
    print(f"{e.n_manifiestos} manifiesto(s) repasados, cadena íntegra.")
    for obj, lugar in sorted(e.donde.items()):
        print(f"  {obj}: {lugar}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

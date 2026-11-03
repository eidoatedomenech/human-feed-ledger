"""Generador de cadenas sintéticas: varios objetos que se mueven varias veces.

Autocontenido y determinista por semilla. Cada manifiesto es una sesión con
UN acto (un objeto que va a un lugar). Los ficheros listados no existen:
son huellas sintéticas, igual que exige el PREREG («todos sobre datos
sintéticos de prueba»). `captured_at_device` se rellena con un reloj
deliberadamente ruidoso: el PREREG lo declara NO FIABLE y el lector no lo usa.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone

from lector.lector import canonical_hash

LUGARES = ["mesa", "cocina", "estante", "cajón", "suelo", "baño",
           "mochila", "sofá"]
OBJETOS = ["taza", "llaves", "libro", "móvil", "gafas", "cartera"]


def sellar(base: dict, prev: str) -> dict:
    m = dict(base)
    m["prev_manifest_sha256"] = prev
    m["manifest_sha256"] = canonical_hash(m)
    return m


def generar_cadena(rng: random.Random, n_objetos: int, movs_por_objeto: int,
                   n_lugares: int, id_cadena: str = "c"
                   ) -> tuple[list[dict], dict]:
    """Devuelve (cadena, verdad). La verdad sale del generador, no de ningún
    lector, para que M1/M2 no se midan contra sí mismos."""
    objetos = OBJETOS[:n_objetos]
    lugares = LUGARES[:n_lugares]
    # Secuencia de actos: cada objeto aparece movs_por_objeto veces,
    # intercalados al azar; nunca "se mueve" al lugar donde ya está.
    turnos = [o for o in objetos for _ in range(movs_por_objeto)]
    rng.shuffle(turnos)
    donde: dict[str, str] = {}
    historia: set[tuple[str, str]] = set()
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    cadena, prev = [], ""
    for i, obj in enumerate(turnos):
        destino = rng.choice([l for l in lugares if l != donde.get(obj)])
        donde[obj] = destino
        historia.add((obj, destino))
        sid = f"{id_cadena}_s{i:04d}"
        reloj = t0 + timedelta(minutes=10 * i + rng.randint(-300, 300))
        base = {
            "session_id": sid,
            "captured_at_device": reloj.isoformat(),
            "device": "sintetico",
            "calibration": {"depth_scale": 0.001, "max_depth_m": 5.0,
                            "measured_at": t0.isoformat()},
            "files": [{"path": f"{sid}/rgb.mp4",
                       "sha256": hashlib.sha256(sid.encode()).hexdigest(),
                       "bytes": 0}],
            "end_cause": "BYE",
            "acts": [{"objeto": obj, "a": destino}],
        }
        m = sellar(base, prev)
        cadena.append(m)
        prev = m["manifest_sha256"]
    verdad = {"donde": dict(donde), "historia": historia,
              "objetos": objetos, "lugares": lugares}
    return cadena, verdad


def barajar(cadena: list[dict], rng: random.Random) -> list[dict]:
    """Permuta el orden de sellado (nunca devuelve la identidad)."""
    perm = list(range(len(cadena)))
    while perm == sorted(perm):
        rng.shuffle(perm)
    return [cadena[i] for i in perm]


def intercambiar_vecinos(cadena: list[dict], rng: random.Random) -> list[dict]:
    """El reordenamiento mínimo: dos manifiestos consecutivos intercambiados."""
    i = rng.randrange(len(cadena) - 1)
    c = list(cadena)
    c[i], c[i + 1] = c[i + 1], c[i]
    return c


def hueco(cadena: list[dict], rng: random.Random) -> list[dict]:
    """Borra un manifiesto intermedio (P2)."""
    i = rng.randrange(1, len(cadena) - 1)
    return cadena[:i] + cadena[i + 1:]

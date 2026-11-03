"""Tests del lector de orden. Ejecutar: python -m unittest discover -s tests"""
import copy
import random
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from lector.lector import (CadenaRota, a_bolsa, canonical_hash,  # noqa: E402
                           leer_bolsa, leer_por_repaso)
from lector.sintetico import (barajar, generar_cadena, hueco,  # noqa: E402
                              intercambiar_vecinos)
from lector import experimento  # noqa: E402


def cadena(semilla=1, **kw):
    cfg = {"n_objetos": 4, "movs_por_objeto": 4, "n_lugares": 5, **kw}
    return generar_cadena(random.Random(semilla), **cfg)


class TestCadenaSintetica(unittest.TestCase):
    def test_formato_y_eslabones(self):
        c, _ = cadena()
        self.assertEqual(c[0]["prev_manifest_sha256"], "")
        for a, b in zip(c, c[1:]):
            self.assertEqual(b["prev_manifest_sha256"], a["manifest_sha256"])
        for m in c:
            self.assertEqual(canonical_hash(m), m["manifest_sha256"])
            for k in ("session_id", "captured_at_device", "device",
                      "calibration", "files", "end_cause"):
                self.assertIn(k, m)

    def test_verify_chain_acepta_la_sintetica(self):
        """La cadena sintética pasa el verificador real del repo."""
        import json, tempfile, shutil
        c, _ = cadena()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "scripts").mkdir()
            (tmp / "manifests").mkdir()
            shutil.copy(RAIZ / "scripts" / "verify_chain.py", tmp / "scripts")
            for i, m in enumerate(c):
                (tmp / "manifests" / f"{i:04d}_{m['session_id']}.json"
                 ).write_text(json.dumps(m, indent=2))
            r = subprocess.run([sys.executable, str(tmp / "scripts" /
                                "verify_chain.py")], capture_output=True)
            self.assertEqual(r.returncode, 0, r.stdout)
        finally:
            shutil.rmtree(tmp)


class TestRepaso(unittest.TestCase):
    def test_estado_actual_exacto(self):
        for s in range(30):
            c, verdad = cadena(s)
            e = leer_por_repaso(c)
            self.assertEqual(e.donde, verdad["donde"])
            self.assertEqual(e.historia, verdad["historia"])

    def test_cadena_vacia(self):
        self.assertEqual(leer_por_repaso([]).donde, {})

    def test_niega_barajado(self):
        for s in range(30):
            c, _ = cadena(s)
            with self.assertRaises(CadenaRota) as cm:
                leer_por_repaso(barajar(c, random.Random(s)))
            self.assertEqual(cm.exception.regla, "GS3")

    def test_niega_vecinos_y_hueco(self):
        for s in range(30):
            c, _ = cadena(s)
            for f in (intercambiar_vecinos, hueco):
                with self.assertRaises(CadenaRota):
                    leer_por_repaso(f(c, random.Random(s)))

    def test_niega_primer_manifiesto_quitado(self):
        c, _ = cadena()
        with self.assertRaises(CadenaRota) as cm:
            leer_por_repaso(c[1:])
        self.assertEqual(cm.exception.indice, 0)

    def test_niega_acto_mutado_aunque_eslabones_cuadren(self):
        """Cambiar un destino sin re-sellar rompe el auto-hash (GS2)."""
        c, _ = cadena()
        c = copy.deepcopy(c)
        c[5]["acts"][0]["a"] = "otro_lugar"
        with self.assertRaises(CadenaRota) as cm:
            leer_por_repaso(c)
        self.assertEqual((cm.exception.indice, cm.exception.regla), (5, "GS2"))

    def test_niega_manifiesto_fabricado(self):
        """P5 en miniatura: un manifiesto re-sellado desde cero no encaja."""
        from lector.sintetico import sellar
        c, _ = cadena()
        falso = {k: v for k, v in c[5].items()
                 if k not in ("manifest_sha256", "prev_manifest_sha256")}
        falso["acts"] = [{"objeto": "taza", "a": "baño"}]
        c = c[:5] + [sellar(falso, "")] + c[6:]
        with self.assertRaises(CadenaRota):
            leer_por_repaso(c)


class TestBolsa(unittest.TestCase):
    def test_bolsa_sin_orden_ni_eslabones(self):
        c, _ = cadena()
        b = a_bolsa(c, random.Random(0))
        self.assertEqual(len(b), len(c))
        for a in b:
            self.assertEqual(set(a), {"objeto", "a"})

    def test_bolsa_contesta_contenido(self):
        c, verdad = cadena()
        lb = leer_bolsa(a_bolsa(c, random.Random(0)), random.Random(0))
        for o, l in verdad["historia"]:
            self.assertTrue(lb.paso(o, l))
        self.assertFalse(lb.paso("taza", "no_existe"))

    def test_bolsa_no_distingue_ordenes(self):
        """Dos cadenas con la misma bolsa y distinto estado final: la bolsa
        da la misma respuesta a ambas, así que falla al menos una."""
        from lector.sintetico import sellar
        def hecha(destinos):
            prev, out = "", []
            for i, d in enumerate(destinos):
                m = sellar({"session_id": f"s{i}", "acts":
                            [{"objeto": "taza", "a": d}]}, prev)
                out.append(m)
                prev = m["manifest_sha256"]
            return out
        c1, c2 = hecha(["mesa", "cocina"]), hecha(["cocina", "mesa"])
        self.assertNotEqual(leer_por_repaso(c1).donde,
                            leer_por_repaso(c2).donde)
        b1 = sorted(map(str, a_bolsa(c1, random.Random(0))))
        b2 = sorted(map(str, a_bolsa(c2, random.Random(0))))
        self.assertEqual(b1, b2)


class TestExperimento(unittest.TestCase):
    def test_vara(self):
        r = experimento.correr(experimento.PRINCIPAL, 50, 7)
        t, ng = r["tot"], r["neg"]
        f = lambda k: t[k][0] / t[k][1]
        self.assertEqual(f("rep_m1"), 1.0)
        self.assertEqual(f("rep_m2"), 1.0)
        self.assertGreaterEqual(f("bol_m2"), 0.95)
        self.assertLess(f("bol_m1"), 0.8)
        self.assertEqual(t["baj_m1"][0], 0)  # negarse: no contesta
        for k in ("barajado", "vecinos", "hueco"):
            self.assertEqual(ng[k][0], ng[k][1])
        self.assertEqual(ng["intacta"][0], 0)

    def test_resultados_versionados_al_dia(self):
        self.assertEqual(experimento.SALIDA.read_text(), experimento.informe(),
                         "RESULTADOS_LECTOR.md no coincide: regenerar con "
                         "python -m lector.experimento")


if __name__ == "__main__":
    unittest.main()

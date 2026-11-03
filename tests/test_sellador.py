"""Tests del sellador (stdlib unittest; sin dependencias).

Cada test monta un ledger TEMPORAL (copia de scripts/verify_chain.py + un
manifests/ vacío) y sella ahí manifiestos SINTÉTICOS de tests/fixtures/.
El manifests/ real del repo no se toca nunca; hay un test que lo comprueba.

    python3 -m unittest discover -s tests -v
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FIX = RAIZ / "tests" / "fixtures"
SELLAR = RAIZ / "sellador" / "sellar.py"
VERIFY = RAIZ / "scripts" / "verify_chain.py"


def contenido_manifests_real():
    return sorted(p.name for p in (RAIZ / "manifests").iterdir())


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = Path(self._tmp.name)
        (self.ledger / "scripts").mkdir()
        (self.ledger / "manifests").mkdir()
        shutil.copy2(VERIFY, self.ledger / "scripts" / "verify_chain.py")
        self.manifests_real_antes = contenido_manifests_real()

    def tearDown(self):
        self._tmp.cleanup()
        # Ningún test puede haber escrito en el manifests/ real.
        self.assertEqual(contenido_manifests_real(), self.manifests_real_antes)

    def sellar(self, fixture, *extra):
        entrada = fixture if isinstance(fixture, Path) else FIX / fixture
        return subprocess.run(
            [sys.executable, str(SELLAR), str(entrada), "--ledger", str(self.ledger),
             *extra],
            capture_output=True, text=True)

    def listado(self):
        return sorted(p.name for p in (self.ledger / "manifests").glob("*.json"))

    def verify(self):
        return subprocess.run(
            [sys.executable, str(self.ledger / "scripts" / "verify_chain.py")],
            capture_output=True, text=True)

    def assertRechazo(self, r, regla):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(f"RECHAZADO [{regla}]", r.stderr)


class TestAltas(Base):
    def test_alta_valida(self):
        r = self.sellar("valido_a.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SELLADO manifests/0001_sint-a.json", r.stdout)
        self.assertIn("chain intact", r.stdout)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])
        # Copia literal: mismos bytes que la entrada (A1: el ancla firma bytes).
        self.assertEqual((self.ledger / "manifests" / "0001_sint-a.json").read_bytes(),
                         (FIX / "valido_a.json").read_bytes())
        self.assertEqual(self.verify().returncode, 0)

    def test_segunda_alta_encadena_con_la_primera(self):
        self.assertEqual(self.sellar("valido_a.json").returncode, 0)
        r = self.sellar("valido_b.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.listado(), ["0001_sint-a.json", "0002_sint-b.json"])
        a = json.loads((self.ledger / "manifests" / "0001_sint-a.json").read_text())
        b = json.loads((self.ledger / "manifests" / "0002_sint-b.json").read_text())
        self.assertEqual(b["prev_manifest_sha256"], a["manifest_sha256"])
        self.assertIn("2 manifest(s), chain intact", r.stdout)

    def test_tercera_alta(self):
        for f in ("valido_a.json", "valido_b.json", "valido_c.json"):
            self.assertEqual(self.sellar(f).returncode, 0)
        self.assertEqual(self.listado()[-1], "0003_sint-c.json")

    def test_raw_dir_correcto(self):
        raw = self.ledger / "raw"
        raw.mkdir()
        (raw / "rgb.mp4").write_bytes(b"rgb sintetico de sint-a")
        (raw / "depth.bin").write_bytes(b"depth sintetico de sint-a")
        r = self.sellar("valido_a.json", "--raw-dir", str(raw))
        self.assertEqual(r.returncode, 0, r.stderr)


class TestRechazos(Base):
    def _con_a(self):
        self.assertEqual(self.sellar("valido_a.json").returncode, 0)

    def test_autohash_mal(self):
        self._con_a()
        r = self.sellar("malo_autohash.json")
        self.assertRechazo(r, "GS2")
        self.assertIn("auto-hash", r.stderr)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])

    def test_prev_roto(self):
        self._con_a()
        r = self.sellar("malo_prev_roto.json")
        self.assertRechazo(r, "GS3")
        self.assertIn("prev roto", r.stderr)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])

    def test_prev_no_vacio_en_cadena_vacia(self):
        r = self.sellar("valido_b.json")
        self.assertRechazo(r, "GS3")
        self.assertEqual(self.listado(), [])

    def test_prev_vacio_con_cadena_no_vacia(self):
        self._con_a()
        otra = json.loads((FIX / "valido_a.json").read_text())
        # sesión 0 distinta (otro id) con hash propio correcto: prev "" ilegal.
        sys.path.insert(0, str(RAIZ / "scripts"))
        import verify_chain
        otra["session_id"] = "sint-otra-cero"
        otra["manifest_sha256"] = verify_chain.canonical_hash(otra)
        p = self.ledger / "otra.json"
        p.write_text(json.dumps(otra))
        self.assertRechazo(self.sellar(p), "GS3")

    def test_campo_faltante(self):
        self._con_a()
        r = self.sellar("malo_falta_campo.json")
        self.assertRechazo(r, "FORMATO")
        self.assertIn("end_cause", r.stderr)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])

    def test_campo_extra(self):
        m = json.loads((FIX / "valido_a.json").read_text())
        m["extra"] = 1
        p = self.ledger / "extra.json"
        p.write_text(json.dumps(m))
        self.assertRechazo(self.sellar(p), "FORMATO")

    def test_nnnn_fuera_de_orden(self):
        self._con_a()
        # Se simula un hueco: 0001 existe, aparece un 0003 sin 0002.
        shutil.copy2(FIX / "valido_b.json",
                     self.ledger / "manifests" / "0003_sint-b.json")
        r = self.sellar("valido_c.json")
        self.assertRechazo(r, "NNNN")
        self.assertIn("se esperaba 0002", r.stderr)
        # No se "sana": el 0003 intruso sigue ahí y no se escribió nada nuevo.
        self.assertEqual(self.listado(), ["0001_sint-a.json", "0003_sint-b.json"])

    def test_nnnn_no_empieza_en_0001(self):
        shutil.copy2(FIX / "valido_a.json",
                     self.ledger / "manifests" / "0002_sint-a.json")
        self.assertRechazo(self.sellar("valido_b.json"), "NNNN")

    def test_fichero_fuera_de_convencion(self):
        (self.ledger / "manifests" / "suelto.json").write_text("{}")
        self.assertRechazo(self.sellar("valido_a.json"), "NNNN")

    def test_cadena_existente_rota(self):
        # 0001 manipulado a mano: verify_chain falla -> no se añade nada.
        m = json.loads((FIX / "valido_a.json").read_text())
        m["device"] = "manipulado"
        (self.ledger / "manifests" / "0001_sint-a.json").write_text(json.dumps(m))
        r = self.sellar("valido_b.json")
        self.assertRechazo(r, "GS3")
        self.assertIn("NO pasa verify_chain", r.stderr)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])

    def test_derivado(self):
        self._con_a()
        self.assertRechazo(self.sellar("malo_derivado.json"), "GS1")

    def test_resellado(self):
        self._con_a()
        self.assertRechazo(self.sellar("malo_resellado.json"), "GS7")

    def test_mismo_manifiesto_dos_veces(self):
        self._con_a()
        r = self.sellar("valido_a.json")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.listado(), ["0001_sint-a.json"])

    def test_session_id_peligroso(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import verify_chain
        m = json.loads((FIX / "valido_a.json").read_text())
        m["session_id"] = "../../fuera"
        m["manifest_sha256"] = verify_chain.canonical_hash(m)
        p = self.ledger / "peligro.json"
        p.write_text(json.dumps(m))
        self.assertRechazo(self.sellar(p), "FORMATO")
        self.assertEqual(self.listado(), [])

    def test_claves_duplicadas(self):
        texto = (FIX / "valido_a.json").read_text()
        texto = texto.replace('"device":', '"device": "x", "device":', 1)
        p = self.ledger / "dup.json"
        p.write_text(texto)
        self.assertRechazo(self.sellar(p), "FORMATO")

    def test_raw_dir_un_byte_mutado(self):
        # GS6: el control debe poder fallar.
        raw = self.ledger / "raw"
        raw.mkdir()
        (raw / "rgb.mp4").write_bytes(b"rgb sintetico de sint-A")  # 1 byte distinto
        (raw / "depth.bin").write_bytes(b"depth sintetico de sint-a")
        r = self.sellar("valido_a.json", "--raw-dir", str(raw))
        self.assertRechazo(r, "GS2")
        self.assertEqual(self.listado(), [])

    def test_primera_violacion(self):
        # Falta un campo Y el auto-hash está mal: se informa solo la primera.
        m = json.loads((FIX / "malo_autohash.json").read_text())
        del m["end_cause"]
        p = self.ledger / "dos_fallos.json"
        p.write_text(json.dumps(m))
        r = self.sellar(p)
        self.assertRechazo(r, "FORMATO")
        self.assertEqual(r.stderr.count("RECHAZADO"), 1)


class TestGS6Postsellado(Base):
    def test_mutar_un_byte_de_un_sellado_rompe_verify(self):
        self.assertEqual(self.sellar("valido_a.json").returncode, 0)
        self.assertEqual(self.sellar("valido_b.json").returncode, 0)
        p = self.ledger / "manifests" / "0001_sint-a.json"
        p.write_text(p.read_text().replace("SINTETICO", "SINTETICA", 1))
        self.assertEqual(self.verify().returncode, 1)


class TestFixtures(unittest.TestCase):
    def test_fixtures_al_dia(self):
        """Los fixtures commiteados son exactamente los que produce generar.py."""
        with tempfile.TemporaryDirectory() as d:
            copia = Path(d) / "tests" / "fixtures"
            copia.mkdir(parents=True)
            shutil.copy2(FIX / "generar.py", copia / "generar.py")
            (Path(d) / "scripts").mkdir()
            shutil.copy2(VERIFY, Path(d) / "scripts" / "verify_chain.py")
            subprocess.run([sys.executable, str(copia / "generar.py")], check=True)
            for p in sorted(copia.glob("*.json")):
                self.assertEqual(p.read_bytes(), (FIX / p.name).read_bytes(), p.name)
            self.assertEqual(sorted(x.name for x in copia.glob("*.json")),
                             sorted(x.name for x in FIX.glob("*.json")))


if __name__ == "__main__":
    unittest.main()

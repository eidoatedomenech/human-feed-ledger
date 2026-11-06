# sellador/ — puente app iPhone → ledger

`sellar.py` recibe un manifiesto de sesión producido por la bitácora interna
de la app iPhone, lo valida contra `PREREG_SELLADO_HUMAN_FEED.md`
(congelado, no se toca) y, solo si todo cuadra, lo coloca en la cadena
como `manifests/{NNNN}_{session_id}.json`.

```bash
python3 sellador/sellar.py ruta/al/manifiesto.json
python3 sellador/sellar.py ruta/al/manifiesto.json --raw-dir ruta/al/raw   # además comprueba sha256/bytes del raw
```

- **exit 0** → `SELLADO manifests/NNNN_<id>.json` + veredicto de `verify_chain.py`.
- **exit 1** → `RECHAZADO [<regla>] <motivo>` por stderr, en la **primera**
  violación. No se escribe nada, no se corrige nada.

El sellador **no** hace commit ni push. Tras un `SELLADO`, el operador revisa,
hace commit y push a `master`; ahí `anchor-timestamp.yml` ancla el fichero (GS5).

## Qué es y qué no es

No es un segundo implementador de `seal`/`verify` (ver `AMENDMENTS.md` A4: dos
implementaciones divergentes son peor que ninguna). **No calcula ni reescribe
hashes**: el manifiesto llega con `manifest_sha256` y `prev_manifest_sha256`
ya fijados por la app, y el sellador solo comprueba que son correctos y que
encajan en la punta de la cadena de este repo. Si no encajan, rechaza: arreglar
el `prev` aquí sería "sanar" la cadena.

El fichero se escribe con los **mismos bytes** que la entrada. Así el hash de
bytes que estampa OpenTimestamps (A1) es el del fichero que produjo la app.

El hash canónico se toma del propio `scripts/verify_chain.py` del ledger
(importado, no copiado): sellador y verificador no pueden discrepar.

## Orden de comprobación

0. **Cadena existente** (antes de leer la entrada):
   - todo `manifests/*.json` sigue `NNNN_<session_id>.json` → si no, `[NNNN]`;
   - numeración contigua desde `0001` → si hay hueco o desorden, `[NNNN]`;
   - el `session_id` del nombre coincide con el del contenido → si no, `[LEDGER]`;
   - `verify_chain.py` en verde → si no, `[GS3]`. Nunca se añade a una cadena rota.
1. **Formato congelado** `[FORMATO]`: JSON UTF-8 estricto (sin claves
   duplicadas ni `NaN`); exactamente los 8 campos del PREREG (ni faltan ni
   sobran), y exactamente los de `calibration` y de cada `files[i]`; tipos;
   `captured_at_device` y `measured_at` ISO8601; `end_cause ∈ {BYE, DTLS, consent}`;
   sha256 en 64 hex minúsculas; `files` no vacío, sin paths repetidos, relativos
   y sin `..`; `session_id` en `[A-Za-z0-9._-]` (va en el nombre del fichero).
2. **GS1/GS4** `[GS1]` (se comprueba al recorrer `files`, dentro del paso 1):
   ningún `files[i].path` bajo `derived/`. El manifiesto de capa 0 sella RAW,
   antes de cualquier derivación.
3. **GS2** `[GS2]`: `manifest_sha256` == hash canónico recalculado (auto-hash).
4. **GS7** `[GS7]`: el `session_id` no está ya sellado y el mismo
   `manifest_sha256` no aparece ya en la cadena. Una corrección es un
   manifiesto de ENMIENDA nuevo, con otro `session_id`.
5. **GS3** `[GS3]`: `prev_manifest_sha256` == `manifest_sha256` del último
   sellado; `""` solo si la cadena está vacía.
6. **GS2 raw** `[GS2]` (solo con `--raw-dir`): cada fichero existe, con los
   bytes y el sha256 declarados.
7. Escritura con `open(..., "xb")` (nunca sobrescribe) y `verify_chain.py`
   final. Si ese verify fallara, se borra **solo** el fichero que esta
   ejecución acaba de crear y sale con 1 `[VERIFY]`.

## Lo que el sellador no puede comprobar (declarado)

- **GS1 en el tiempo** (que el manifiesto se calculó antes de derivar) y
  **GS2 solo-lectura** del raw: son propiedades del dispositivo, no del JSON.
- **GS5** (ancla externa en ≤ 7 días): ocurre después, en el workflow de `master`.
- **GS6** a nivel de esquema: los tests mutan un byte (del raw con `--raw-dir`,
  y de un manifiesto ya sellado) y comprueban que se detecta; eso prueba el
  control, no cada sesión real.
- **P5** sigue sin cubrirse localmente (ver A4): una sesión 0 fabricada es
  autoconsistente y solo el ancla pública la delata.
- Sin `--raw-dir` los bytes del raw no se comprueban: este repo solo guarda
  manifiestos.

## Tests

Manifiestos **sintéticos** en `tests/fixtures/` (`session_id` `sint-*`,
`device` `SINTETICO`), regenerables con `python3 tests/fixtures/generar.py`.
Cada test monta un ledger temporal; un `tearDown` comprueba que el
`manifests/` real no ha cambiado.

```bash
python3 -m unittest discover -s tests -v
```

CI: `.github/workflows/sellador-tests.yml` (Python 3.11 y 3.13), más
`verify_chain.py` sobre la cadena real.

# tests/bitacora · la cadena append-only, probada desde fuera de la app
*Versión en inglés (canónica para el revisor): [`README.md`](README.md).*

Correr: **`./correr.sh`** (1,2 s, Python 3 pelado, cero dependencias; `-v` saca la salida entera del verificador). `SALIDA.txt` es la corrida real, con fecha. Regenerar: `python3 generar_fixtures.py`, determinista byte a byte. `verificar.py` es copia **byte a byte** del verificador del módulo (`modulos/bitacora/verificar_bitacora.py`, sha256 `a80e3719b56cc83c…`): aquí no se cambia el motor, sólo se le ponen casos. `fixtures/limpia/` son **37 entradas REALES** de un iPhone en 5 sesiones (las 10 carpetas, 254 KB; sin imágenes, sin recortes, 0 fichas de clase `person`); las otras nueve son copias atacadas, con los nombres del `selftest_bitacora.swift` y las seq reescaladas a esta muestra (el Swift ataca 10.000 entradas: no caben en un repo).

| caso | qué le hace a la cadena | qué debe decir el verificador |
|---|---|---|
| `limpia` | nada: control positivo | `CADENA ÍNTEGRA`, 0 fallos |
| `byte_seq5000` | cambia 1 byte del `tPared` de la seq 19 | falla **en 19**, por `hash` |
| `rehash_seq5000` | el mismo byte, pero recalculando el hash de la línea | falla **en 20**, por `prevHash`: lo que ata es la cadena, no la línea |
| `borrada_seq7000` | borra la entrada 27 | falla **en 27**: `seq: esperada 27` |
| `intercambiadas_6000_6001` | reordena las entradas 24 y 25 | falla **en 24**: la cadena no es un conjunto |
| `cierre_truncado` | recorta el `sesionFin` de una sesión ya cerrada | falla **en 12**, delatado por la seq de la sesión siguiente |
| `manifiesto_editado` | edita `n_entradas` en el manifiesto `0001` | `manifest_sha256 no coincide` |
| `sesion_ajena` | atribuye la seq 3 a otra sesión, con hash **válido** | falla **en 3**: el nombre del fichero la desmiente |
| `sin_evidencia_a_mano` | vacía la `evidencia` de una percepción y la rehasha | falla **en 19**: `regla: sinEvidencia(objetoNuevo)` |
| `kill9` | muerte a mitad de escritura: sin `sesionFin`, sin manifiesto, `indice.json` atrasado, media línea en la cola | `CADENA ÍNTEGRA` (un crash no rompe nada) |

**Qué NO prueba**, citado del `README.md` del módulo: «la cadena **no impide** que quien tenga el dispositivo reescriba TODO desde la entrada k recalculando hashes y manifiestos. Sólo detecta la edición si la cabeza (`manifest_sha256`) se ancló fuera antes» — el paso que cierra ese agujero es el ancla externa, [`../../manifests/edu-bitacora/ANCLAJE.md`](../../manifests/edu-bitacora/ANCLAJE.md); y «**mide integridad temporal, no veracidad**: `tPared` es el reloj del dispositivo (no fiable, como en el ledger) […] la bitácora fuerza que cada percepción traiga evidencia con números, no que los números sean verdad». Tampoco prueba el iPhone, ni la paridad Swift↔Python, que aquí se **cita** y no se re-mide (en la máquina de `SALIDA.txt` no hay `swift`): «el verificador Python recalcula los mismos hashes sin re-serializar, y coincide con el Swift en las 10 carpetas probadas (limpia, 8 adulteradas, kill9)».
**En producción**, leído de `acto-desde-el-video-cuatro-brazos-20261129/RESULTADOS.md` **línea 69** (fuera de este repo), verbatim: «**`cadena_acto` 94 / 55.555 / 0 huecos / 0 roturas / 0 hashes malos**» — 94 sesiones y 55.555 entradas servidas sin un solo hueco, rotura ni hash malo.

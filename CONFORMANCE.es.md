# CONFORMANCE — kit de conformidad de cadenas
*Versión en inglés (canónica para el revisor): [`CONFORMANCE.md`](CONFORMANCE.md).*

Este kit fija, con vectores **inmutables y commiteados**, qué veredicto debe
dar cualquier verificador de la cadena de manifiestos de este repo:
`scripts/verify_chain.py` hoy, y mañana la implementación Swift de la
bitácora de la app de iPhone. Dos verificadores escritos por separado son
una ventaja (A4) **solo si coinciden en todos los casos**; este kit es la
forma de comprobarlo.

`PREREG_SELLADO_HUMAN_FEED.md` sigue congelado: nada de aquí lo modifica.
Este documento **interpreta** sus reglas (GS1-GS7, formato del manifiesto)
en forma de algoritmo exacto. Allí donde la interpretación es una decisión
y no una lectura literal, está marcada como **[DECISIÓN]** en §7.

---

## 1. Contenido

| ruta | qué es |
|---|---|
| `conformance/vectores/*.json` | 34 vectores (8 válidos `v*`, 26 rotos `r*`). JSON plano, UTF-8. |
| `conformance/vectores/SHA256SUMS` | huella de cada vector. El harness falla si un vector no cuadra o no está registrado. |
| `conformance/run_conformance.py` | harness: corre un verificador contra todos los vectores y compara. Solo stdlib. |
| `conformance/herramientas/generar_vectores.py` | cómo se construyó cada vector. **No** se ejecuta en el harness; la CI comprueba que regenerar da exactamente los mismos bytes. |
| `.github/workflows/conformance.yml` | CI: harness en Python 3.9 y 3.13, en cada push/PR que toque el verificador o el kit. |

Ejecutar:

```bash
python3 conformance/run_conformance.py
```

Contra otro verificador (p.ej. una CLI construida desde el paquete Swift):

```bash
python3 conformance/run_conformance.py --verificador "./hfl-verify"
```

Un port **no necesita** el harness Python: puede leer los JSON de
`conformance/vectores/` directamente desde sus tests (XCTest, etc.). El
harness es solo una forma cómoda de correrlos contra una CLI.

---

## 2. Formato de un vector (`hfl-conformidad/1`)

```json
{
  "formato": "hfl-conformidad/1",
  "id": "r07_latido_ausente",
  "titulo": "…",
  "regla": "GS3/P2",
  "descripcion": "…",
  "entradas": [
    {"nombre": "0001_s0.json", "contenido": "<texto UTF-8 exacto del fichero>",
     "canonico": "<forma canónica, informativa>", "sha256_canonico": "<hex>"},
    {"nombre": "0004_s3.json", "contenido_base64": "<bytes exactos en base64>"}
  ],
  "esperado": {"valida": false, "primer_corte": 2, "motivo": "SECUENCIA"}
}
```

- `id` = nombre del fichero sin `.json`.
- `entradas` = el contenido de un directorio `manifests/`. Cada una lleva
  **exactamente uno** de `contenido` (texto; se escribe codificado en UTF-8)
  o `contenido_base64` (bytes exactos; se usa cuando el fichero no es UTF-8
  válido o lleva BOM). El orden de la lista **no** es el orden de
  verificación: el verificador ordena él mismo (§3.1).
- `canonico` / `sha256_canonico`: **informativos**, presentes en entradas
  que el generador construyó a partir de un objeto. Sirven para depurar un
  canonicalizador nuevo; ningún veredicto depende de ellos. En vectores
  rotos describen el objeto tal como está (tocado), no el original.
- `esperado` es **normativo**, y solo sus tres campos:
  - `valida`: `true` si no hay ningún corte.
  - `primer_corte`: índice (base 0, en el orden de §3.1) de la primera
    entrada con algún corte; `null` si es válida.
  - `motivo`: código (§3.3) de la **primera comprobación que falla** en esa
    entrada; `null` si es válida.

Lo que un verificador diga de las entradas **posteriores** al primer corte
es informativo: GS3 declara toda la cadena posterior SOSPECHOSA, así que no
se exige acuerdo ahí.

---

## 3. Algoritmo normativo

### 3.1 Qué entradas y en qué orden

1. Son candidatas **todas** las entradas cuyo nombre termina exactamente en
   `.json` (sensible a mayúsculas). Todo lo demás se ignora:
   `ANCHOR_LOG.jsonl`, `*.json.ots`, etc.
2. Orden: ascendente por nombre, comparando **puntos de código Unicode**
   (equivalente a comparar los bytes UTF-8). Nada de orden "natural",
   numérico ni dependiente de la configuración regional (el de Finder no
   sirve).
3. Cadena vacía (cero candidatas) ⇒ `valida: true`.

### 3.2 Comprobaciones por entrada, en este orden

Para cada entrada `i`, se aplican en orden; la primera que falla da el
`motivo` de esa entrada.

| # | código | comprobación |
|---|---|---|
| 1 | `NOMBRE_INVALIDO` | el nombre casa con `^[0-9]{4}_.+\.json$` (4 dígitos ASCII, `_`, al menos un carácter, `.json`). |
| 2 | `JSON_INVALIDO` | los bytes son UTF-8 estricto **sin BOM**, y forman **un único** valor JSON RFC 8259 (espacio en blanco permitido alrededor). Además: ningún `NaN`/`Infinity`/`-Infinity`; ningún número que no quepa en un double IEEE-754 finito (p.ej. `1e400`); ningún escape `\uD800`-`\uDFFF` sin su pareja. |
| 3 | `CLAVE_DUPLICADA` | ningún objeto, a ninguna profundidad, repite una clave (comparando las claves ya des-escapadas: `"a"` y `"a"` son la misma). |
| 4 | `TIPO_INVALIDO` / `CAMPO_FALTANTE` | esquema (§3.4). |
| 5 | `AUTOHASH` | `manifest_sha256` == sha256 en hex minúsculas de la forma canónica (§5) del manifiesto **sin** la clave `manifest_sha256`. (GS2) |
| 6 | `PREV` | `prev_manifest_sha256` == el `manifest_sha256` **declarado** de la entrada `i-1`; para `i = 0`, == `""`. (GS3) |
| 7 | `SECUENCIA` | para `i > 0`: el número de 4 dígitos del nombre == el de la entrada `i-1` + 1. El número inicial es libre. (GS3) |
| 8 | `CONTENIDO_RAW` | solo `verify_chain.py`, solo si los ficheros crudos están presentes localmente: su sha256 coincide con `files[].sha256`. **Ningún vector lo ejercita** (los vectores son solo manifiestos), y un port sin acceso a los crudos no lo implementa. |

Notas:

- `PREV` usa el hash **declarado** del anterior, no el recalculado. Si el
  anterior estaba tocado sin re-hashear (r01), el corte es AUTOHASH en el
  anterior y el siguiente no corta. Si se re-hasheó (r02), el corte se
  desplaza al siguiente, por PREV.
- `PREV` va antes que `SECUENCIA`: un borrado intermedio ordinario se
  reporta como PREV (r06); SECUENCIA solo aparece primero cuando los hashes
  se rehicieron para tapar el hueco (r07).

### 3.3 Códigos de motivo

`NOMBRE_INVALIDO`, `JSON_INVALIDO`, `CLAVE_DUPLICADA`, `CAMPO_FALTANTE`,
`TIPO_INVALIDO`, `AUTOHASH`, `PREV`, `SECUENCIA`, `CONTENIDO_RAW`.
Son el contrato: no se traducen ni se renombran.

### 3.4 Esquema

Del formato congelado en el PREREG. Se recorre en este orden y se reporta
el primer problema:

1. La raíz es un objeto; si no ⇒ `TIPO_INVALIDO`.
2. Están las 8 claves de nivel superior: `session_id`,
   `captured_at_device`, `device`, `calibration`, `files`, `end_cause`,
   `prev_manifest_sha256`, `manifest_sha256`; si falta alguna ⇒
   `CAMPO_FALTANTE`.
3. Tipos de nivel superior ⇒ si no, `TIPO_INVALIDO`: las 6 de texto son
   strings; `calibration` es objeto; `files` es array.
4. `calibration` tiene `depth_scale`, `max_depth_m`, `measured_at`
   (`CAMPO_FALTANTE`); los dos primeros son **números** (entero o decimal,
   nunca booleano) y `measured_at` es string (`TIPO_INVALIDO`).
5. Cada elemento de `files`, en orden: es objeto (`TIPO_INVALIDO`); tiene
   `path`, `sha256`, `bytes` (`CAMPO_FALTANTE`); `path` y `sha256` son
   strings y `bytes` es un **entero** ≥ 0 (`TIPO_INVALIDO`). "Entero" es
   léxico: un número JSON sin `.` ni exponente. `1024.0` y `1e3` no son
   enteros.

Claves extra: **se aceptan** y entran en el hash ([DECISIÓN] §7).
Valores: no se validan (`end_cause` fuera de `BYE|DTLS|consent`, fechas no
ISO8601, sha256 que no sean 64 hex…) ([DECISIÓN] §7).

---

## 4. Contrato de CLI (para correr un port con el harness)

```
<verificador> --dir <directorio> --json
```

- Imprime en stdout un objeto JSON con al menos
  `{"valida": bool, "primer_corte": int|null, "motivo": string|null}`
  (`verify_chain.py` añade `n_manifiestos` y `cortes`, informativos).
- Sale con código 0 si `valida`, 1 si no. Un veredicto con código
  incoherente cuenta como fallo.
- Debe emitir veredicto para **cualquier** contenido del directorio: abortar
  con una excepción ante un fichero truncado no es un veredicto.

---

## 5. Forma canónica (la parte difícil de portar)

Definida en A1: `json.dumps(manifiesto_sin_manifest_sha256,
sort_keys=True, separators=(",", ":"))` de Python, con su
`ensure_ascii=True` por defecto, aplicada al **valor parseado** (no a los
bytes). El hash es sha256 de esa cadena (ASCII puro) en hex minúsculas.
Reformatear el fichero no cambia el hash (v07).

Para reproducirla sin Python:

- **Objetos**: claves ordenadas por punto de código Unicode; `{`, `}`, `:`
  y `,` sin espacios.
- **Arrays**: orden original.
- **`true` / `false` / `null`**: literales.
- **Strings**: entre comillas; `"` ⇒ `\"`, `\` ⇒ `\\`, y `\n` `\r` `\t`
  `\b` `\f` en su forma corta. Cualquier otro carácter fuera de
  `0x20`-`0x7E` ⇒ `\uXXXX` con hex **en minúsculas** (incluido `0x7F` y los
  de control); fuera del BMP ⇒ par de surrogados (`😀` ⇒ `\ud83d\ude00`).
  `/` **no** se escapa. **No** se normaliza Unicode: `ñ` (U+00F1) y `n` +
  U+0303 son distintos y así deben quedar (v06). Trabaja sobre escalares
  Unicode, no sobre `Character` de Swift.
- **Enteros** (número JSON sin `.` ni exponente): precisión arbitraria,
  dígitos decimales sin ceros a la izquierda, `-0` ⇒ `0`. `9007199254740993`
  (> 2^53) debe sobrevivir exacto (v06): no lo pases por `Double`.
- **Decimales** (con `.` o exponente): se parsean a double IEEE-754 (redondeo
  al más cercano) y se imprimen como `repr()` de Python: los dígitos más
  cortos que reproducen el double; notación posicional si
  1e-4 ≤ |x| < 1e16, con al menos un decimal (`2e3` ⇒ `2000.0`, `1.50` ⇒
  `1.5`, `-0.0` ⇒ `-0.0`); si no, científica con exponente con signo y al
  menos 2 dígitos y sin `.0` sobrante (`0.00001` ⇒ `1e-05`, `1E16` ⇒
  `1e+16`). No des por hecho que `Double.description` de Swift coincide
  en los umbrales de notación: compruébalo con v06.

Trampas conocidas para un port Swift:

- `JSONSerialization` escapa `/` como `\/`, no distingue `7` de `7.0`
  (`NSNumber`) y pierde precisión en enteros > 2^53. **No sirve tal cual**
  para canonicalizar; hace falta un parser que conserve la forma léxica de
  los números (o al menos entero-vs-decimal) y un serializador propio.
- `JSONSerialization` / `JSONDecoder` aceptan BOM y, según versión, claves
  duplicadas; el algoritmo exige rechazarlos (r16, r23).
- `JSONEncoder` con `.sortedKeys` no garantiza el orden por punto de código
  ni el formato de números de §5.
- No ordenes nombres de fichero con `localizedStandardCompare`.

---

## 6. Los vectores, uno a uno

Entre paréntesis, la regla del PREREG que ejercita.

### Válidos

| id | qué fija |
|---|---|
| `v01_genesis_unica` | Un solo manifiesto con prev `""`. Válido. Recordatorio de P5: una cadena fabricada de longitud 1 es igual de autoconsistente; solo el ancla externa la distingue. (GS3) |
| `v02_cadena_cuatro` | Cadena honesta de 4. Lleva al lado `ANCHOR_LOG.jsonl` y un `.json.ots` binario que **deben ignorarse**. (GS2+GS3) |
| `v03_cadena_vacia` | Cero manifiestos ⇒ válida, `primer_corte: null`. Veredicto vacuo: borrar la cadena entera solo lo ve el ancla. |
| `v04_timestamp_retrocede` | El `captured_at_device` del índice 2 es anterior al del 1, con la cadena sellada honestamente en ese orden. El PREREG declara ese reloj "NO FIABLE, se guarda igual" y GS3 se rige por el orden de sellado real ⇒ **válida**. Rechazarla es no conforme. (GS3/P3) |
| `v05_truncada_cola_prefijo_valido` | Faltan los dos últimos de una cadena de 4. Lo que queda es un prefijo íntegro ⇒ **válida localmente**. Punto ciego declarado: truncar por la cola solo lo detecta el ancla (GS5). El vector existe para que nadie pretenda detectarlo en local. |
| `v06_canonicalizacion` | Cadena de 3 escrita a mano con todas las trampas de §5: `ó` escapado, `ñ`/`ú` literales, `ñ` NFC y NFD, emoji, `"`, `/`, `\`, tabulador, control `\u0001`, números `1.50`, `2e3`, `-0.0`, `0.00001`, `1E16`, `7`, `0`, `9007199254740993`, `files` vacío. Cada entrada trae su `canonico`. **El primer vector que debe pasar un port.** (GS2/A1) |
| `v07_reformateo_no_rompe` | Mismos manifiestos con otro orden de claves, sin sangría, con espacios alrededor y `s` en un nombre de clave ⇒ válida. (A1) |
| `v08_numeracion_desde_0000` | Numeración 0000, 0001, 0002 ⇒ válida: el número inicial es libre. |

### Rotos

| id | esperado | qué fija |
|---|---|---|
| `r01_entrada_tocada` | 1 `AUTOHASH` | `device` del índice 1 cambiado sin re-hashear. El 2 no corta: enlaza con el hash declarado. (GS2) |
| `r02_entrada_tocada_rehasheada` | 2 `PREV` | Igual, pero el atacante re-hashea el 1: el corte se desplaza al 2. (GS3) |
| `r03_prev_roto` | 2 `PREV` | prev del 2 apunta a un hash ajeno (re-hasheado para aislar el enlace). (GS3) |
| `r04_genesis_con_prev` | 0 `PREV` | El génesis declara un predecesor. "Vacío SOLO en la sesión 0". (GS3) |
| `r05_orden_alterado` | 1 `PREV` | Los manifiestos 1 y 2 intercambian su número de secuencia. Contenido intacto, orden no. (GS3/P3) |
| `r06_hueco_borrado` | 1 `PREV` | Borrado el 0002 de 4. (GS3/P2) |
| `r07_latido_ausente` | 2 `SECUENCIA` | Falta el 0003 y el 0004 se re-encadenó y re-hasheó para apuntar al 0002: los hashes cuadran. La única huella local es el salto 0002→0004 en la numeración de sellado. "Un hueco … es KILL". (GS3/P2) |
| `r08_numero_duplicado` | 2 `SECUENCIA` | Dos ficheros con el número 0002, bien encadenados entre sí. Dos sesiones no ocupan un mismo puesto de sellado. (GS3) |
| `r09_manifiesto_duplicado` | 2 `PREV` | El manifiesto 1 repetido tal cual como 0003: autoconsistente, pero su prev apunta al 0. (GS3) |
| `r10_campo_faltante` | 1 `CAMPO_FALTANTE` | Falta `end_cause`, re-hasheado para que GS2 cuadre. (formato congelado) |
| `r11_genesis_sin_prev` | 0 `CAMPO_FALTANTE` | El génesis **omite** `prev_manifest_sha256` en lugar de llevarlo vacío. Ausente ≠ vacío. (formato/GS3) |
| `r12_sin_manifest_sha256` | 2 `CAMPO_FALTANTE` | Manifiesto nunca cerrado: sin `manifest_sha256`. (formato/GS1) |
| `r13_tipo_invalido` | 1 `TIPO_INVALIDO` | `files[0].bytes` es `"1024"` (string), re-hasheado. (formato) |
| `r14_truncada_media_escritura` | 3 `JSON_INVALIDO` | El último fichero cortado a mitad de escritura (la app murió al cerrar); prefijo válido. Hay que dar veredicto, no abortar. (GS1) |
| `r15_truncada_utf8` | 3 `JSON_INVALIDO` | Igual, cortado entre los dos bytes de `ñ`: ni siquiera es UTF-8. En base64. (GS1) |
| `r16_clave_duplicada` | 1 `CLAVE_DUPLICADA` | `end_cause` dos veces (`BYE`, `DTLS`); el hash cuadra con "gana la última" (Python). Otro parser vería otro manifiesto: un sello no puede ser ambiguo. (GS2) |
| `r17_nombre_invalido` | 2 `NOMBRE_INVALIDO` | `notas.json` (`{}`) junto a una cadena válida. Todo `*.json` es candidato; uno fuera de `NNNN_<id>.json` no tiene puesto de sellado. |
| `r18_nan` | 1 `JSON_INVALIDO` | `depth_scale: NaN`, hash calculado como lo haría Python. No es JSON. |
| `r19_timestamps_intercambiados` | 1 `AUTOHASH` | Intercambio de `captured_at_device` entre 1 y 2 **después** de sellar, sin re-hashear. Contraste con v04: un reloj que retrocede al capturar es legal; re-fechar lo sellado no. (GS2/P3) |
| `r20_raiz_no_objeto` | 0 `TIPO_INVALIDO` | El fichero es `[]`. JSON válido, manifiesto no. |
| `r21_campo_faltante_en_files` | 1 `CAMPO_FALTANTE` | `files[0]` sin `sha256`, re-hasheado. Sin él GS2 no tiene contra qué comprobar el crudo. |
| `r22_genesis_tocada` | 0 `AUTOHASH` | `end_cause` del génesis cambiado sin re-hashear. (GS2) |
| `r23_bom_utf8` | 0 `JSON_INVALIDO` | Génesis correcto precedido de BOM (EF BB BF). Unas librerías lo toleran y otras no ⇒ se rechaza. |
| `r24_numero_no_finito` | 1 `JSON_INVALIDO` | `max_depth_m: 1e400`: gramática válida, pero desborda a infinito y Python lo re-emitiría como `Infinity`. |
| `r25_surrogado_suelto` | 1 `JSON_INVALIDO` | `\ud800` sin pareja en `device`: Python lo acepta, Swift no puede ni representarlo. |
| `r26_duplicada_y_json_invalido` | 1 `JSON_INVALIDO` | `measured_at` repetida al principio del texto y una `}` sobrante al final. Fija la precedencia JSON_INVALIDO > CLAVE_DUPLICADA: un parser que aborte en la primera rareza diría CLAVE_DUPLICADA. |

---

## 7. Decisiones de interpretación (para revisión del dueño)

El PREREG es la autoridad; estas son las lecturas que el kit fija donde el
texto no baja a ese detalle. Cambiar cualquiera es un cambio de contrato:
se regeneran los vectores y se anota aquí.

1. **"Latido" = número de secuencia de sellado.** El PREREG no define
   "latido". El kit lo interpreta como el pulso `NNNN` de los nombres de
   fichero, que el docstring de `verify_chain.py` declara "orden de sellado
   (no reloj de dispositivo)". Un latido ausente es un salto en esa
   numeración. Si "latido" se refiere a otra cosa (p.ej. un evento
   periódico de la bitácora iPhone), hace falta un vector nuevo.
2. **Reloj de dispositivo que retrocede ⇒ válida** (v04), porque el PREREG
   declara ese reloj no fiable y P3 lo trata como algo que **no** debe
   romper el orden de sellado.
3. **Truncado de cola y cadena vacía ⇒ válidas localmente** (v03, v05).
   No es debilidad del verificador sino límite de cualquier verificador
   local, igual que P5 en A4: solo el ancla ve lo que ya no está.
4. **Número inicial libre** (v08): el histórico usó 0000 y 0001.
5. **Claves extra aceptadas.** El PREREG congela el formato "byte a byte",
   pero GS7 prevé manifiestos de ENMIENDA cuyo formato no está fijado; ser
   estricto aquí podría rechazar una enmienda legítima. Entran en el hash,
   así que no pueden añadirse después del sellado. Pendiente de decisión.
6. **Valores no validados** (`end_cause` fuera del enumerado, fechas,
   formato de hashes de fichero). El kit verifica integridad y forma, no
   semántica. Pendiente de decisión.
7. **JSON estricto** (BOM, NaN, desbordes, surrogados sueltos, claves
   duplicadas ⇒ rechazo): no lo dice el PREREG; se exige porque cada uno de
   esos casos hace que dos verificadores honestos discrepen sobre el mismo
   fichero, que es justo lo que este kit existe para impedir.

8. **Fuera del kit, encontrado al leer el código:** el docstring original
   de `verify_chain.py` decía que la comprobación de crudo verifica "sha256
   and byte count" y que se salta "with a warning". El código nunca comparó
   `bytes` ni avisa. No lo destapa ningún vector (los vectores no llevan
   crudo) y no se ha tocado: el docstring ahora dice lo que el código hace.
   Arreglarlo es un cambio aparte.

---

## 8. Reglas del kit

- Los vectores no se editan a mano. Se cambia el generador, se regenera, se
  actualiza `SHA256SUMS` y se justifica aquí. La CI comprueba que el
  generador reproduce los bytes commiteados.
- Un vector que falla contra `verify_chain.py` **nunca** se arregla
  ablandando el vector ni el verificador: se arregla el verificador, en un
  commit propio, y el vector queda como test de regresión (GS6: el control
  tiene que poder fallar).
- El harness también tiene control negativo: si un veredicto coincidiera a
  la vez con el esperado y con su contrario, el vector cuenta como fallo.

# CONFORMANCE — chain conformance kit
*Spanish original: [`CONFORMANCE.es.md`](CONFORMANCE.es.md).*

This kit fixes, with **immutable, committed** vectors, which verdict any
verifier of this repo's manifest chain must produce:
`scripts/verify_chain.py` today, and tomorrow the Swift implementation in
the iPhone app's log (`bitácora`). Two independently written verifiers are
an advantage (A4) **only if they agree on every case**; this kit is how you
check that.

`PREREG_SELLADO_HUMAN_FEED.md` stays frozen: nothing here modifies it.
This document **interprets** its rules (GS1-GS7, manifest format) as an
exact algorithm. Wherever the interpretation is a decision rather than a
literal reading, it is marked **[DECISIÓN]** in §7.

---

## 1. Contents

| path | what it is |
|---|---|
| `conformance/vectores/*.json` | 34 vectors (8 valid `v*`, 26 broken `r*`). Plain JSON, UTF-8. |
| `conformance/vectores/SHA256SUMS` | fingerprint of each vector. The harness fails if a vector does not match or is not registered. |
| `conformance/run_conformance.py` | harness: runs a verifier against every vector and compares. Stdlib only. |
| `conformance/herramientas/generar_vectores.py` | how each vector was built. **Not** executed by the harness; CI checks that regenerating yields exactly the same bytes. |
| `.github/workflows/conformance.yml` | CI: harness on Python 3.9 and 3.13, on every push/PR touching the verifier or the kit. |

Run it:

```bash
python3 conformance/run_conformance.py
```

Against another verifier (e.g. a CLI built from the Swift package):

```bash
python3 conformance/run_conformance.py --verificador "./hfl-verify"
```

A port **does not need** the Python harness: it can read the JSON files in
`conformance/vectores/` straight from its own tests (XCTest, etc.). The
harness is only a convenient way to run them against a CLI.

---

## 2. Vector format (`hfl-conformidad/1`)

```json
{
  "formato": "hfl-conformidad/1",
  "id": "r07_latido_ausente",
  "titulo": "…",
  "regla": "GS3/P2",
  "descripcion": "…",
  "entradas": [
    {"nombre": "0001_s0.json", "contenido": "<exact UTF-8 text of the file>",
     "canonico": "<canonical form, informative>", "sha256_canonico": "<hex>"},
    {"nombre": "0004_s3.json", "contenido_base64": "<exact bytes in base64>"}
  ],
  "esperado": {"valida": false, "primer_corte": 2, "motivo": "SECUENCIA"}
}
```

- `id` = the file name without `.json`.
- `entradas` = the contents of a `manifests/` directory. Each entry carries
  **exactly one** of `contenido` (text; written out UTF-8 encoded) or
  `contenido_base64` (exact bytes; used when the file is not valid UTF-8 or
  carries a BOM). The order of the list is **not** the verification order:
  the verifier sorts them itself (§3.1).
- `canonico` / `sha256_canonico`: **informative**, present on entries the
  generator built from an object. They help debug a new canonicaliser; no
  verdict depends on them. In broken vectors they describe the object as it
  stands (tampered), not the original.
- `esperado` is **normative**, and only its three fields:
  - `valida`: `true` if there is no break at all.
  - `primer_corte`: index (0-based, in the order of §3.1) of the first
    entry with any break; `null` if the chain is valid.
  - `motivo`: code (§3.3) of the **first check that fails** on that entry;
    `null` if valid.

What a verifier says about entries **after** the first break is
informative: GS3 declares the whole subsequent chain SUSPECT, so no
agreement is required there.

---

## 3. Normative algorithm

### 3.1 Which entries, and in what order

1. Candidates are **all** entries whose name ends exactly in `.json`
   (case sensitive). Everything else is ignored: `ANCHOR_LOG.jsonl`,
   `*.json.ots`, etc.
2. Order: ascending by name, comparing **Unicode code points**
   (equivalent to comparing the UTF-8 bytes). No "natural", numeric or
   locale-dependent ordering (Finder's will not do).
3. An empty chain (zero candidates) ⇒ `valida: true`.

### 3.2 Per-entry checks, in this order

For each entry `i` they are applied in order; the first one that fails
gives that entry's `motivo`.

| # | code | check |
|---|---|---|
| 1 | `NOMBRE_INVALIDO` | the name matches `^[0-9]{4}_.+\.json$` (4 ASCII digits, `_`, at least one character, `.json`). |
| 2 | `JSON_INVALIDO` | the bytes are strict UTF-8 **without BOM**, and form **a single** RFC 8259 JSON value (surrounding whitespace allowed). Also: no `NaN`/`Infinity`/`-Infinity`; no number that does not fit a finite IEEE-754 double (e.g. `1e400`); no `\uD800`-`\uDFFF` escape without its pair. |
| 3 | `CLAVE_DUPLICADA` | no object, at any depth, repeats a key (comparing keys already un-escaped: `"a"` and `"a"` are the same). |
| 4 | `TIPO_INVALIDO` / `CAMPO_FALTANTE` | schema (§3.4). |
| 5 | `AUTOHASH` | `manifest_sha256` == lowercase hex sha256 of the canonical form (§5) of the manifest **without** the `manifest_sha256` key. (GS2) |
| 6 | `PREV` | `prev_manifest_sha256` == the **declared** `manifest_sha256` of entry `i-1`; for `i = 0`, == `""`. (GS3) |
| 7 | `SECUENCIA` | for `i > 0`: the 4-digit number in the name == that of entry `i-1` + 1. The starting number is free. (GS3) |
| 8 | `CONTENIDO_RAW` | `verify_chain.py` only, and only if the raw files are present locally: their sha256 matches `files[].sha256`. **No vector exercises it** (the vectors are manifests only), and a port without access to the raw files does not implement it. |

Notes:

- `PREV` uses the **declared** hash of the previous entry, not the
  recomputed one. If the previous entry was tampered with and not
  re-hashed (r01), the break is AUTOHASH on that previous entry and the
  next one does not break. If it was re-hashed (r02), the break moves to
  the next one, as PREV.
- `PREV` comes before `SECUENCIA`: an ordinary intermediate deletion is
  reported as PREV (r06); SECUENCIA only comes first when the hashes were
  redone to cover the gap (r07).

### 3.3 Reason codes

`NOMBRE_INVALIDO`, `JSON_INVALIDO`, `CLAVE_DUPLICADA`, `CAMPO_FALTANTE`,
`TIPO_INVALIDO`, `AUTOHASH`, `PREV`, `SECUENCIA`, `CONTENIDO_RAW`.
They are the contract: they are neither translated nor renamed.

### 3.4 Schema

From the format frozen in the PREREG. It is walked in this order and the
first problem is reported:

1. The root is an object; if not ⇒ `TIPO_INVALIDO`.
2. All 8 top-level keys are present: `session_id`,
   `captured_at_device`, `device`, `calibration`, `files`, `end_cause`,
   `prev_manifest_sha256`, `manifest_sha256`; if any is missing ⇒
   `CAMPO_FALTANTE`.
3. Top-level types ⇒ if not, `TIPO_INVALIDO`: the 6 textual ones are
   strings; `calibration` is an object; `files` is an array.
4. `calibration` has `depth_scale`, `max_depth_m`, `measured_at`
   (`CAMPO_FALTANTE`); the first two are **numbers** (integer or decimal,
   never boolean) and `measured_at` is a string (`TIPO_INVALIDO`).
5. Each element of `files`, in order: is an object (`TIPO_INVALIDO`); has
   `path`, `sha256`, `bytes` (`CAMPO_FALTANTE`); `path` and `sha256` are
   strings and `bytes` is an **integer** ≥ 0 (`TIPO_INVALIDO`). "Integer"
   is lexical: a JSON number with no `.` and no exponent. `1024.0` and
   `1e3` are not integers.

Extra keys: **accepted**, and they enter the hash ([DECISIÓN] §7).
Values: not validated (`end_cause` outside `BYE|DTLS|consent`, non-ISO8601
dates, sha256 that are not 64 hex chars…) ([DECISIÓN] §7).

---

## 4. CLI contract (to run a port with the harness)

```
<verifier> --dir <directory> --json
```

- Prints to stdout a JSON object with at least
  `{"valida": bool, "primer_corte": int|null, "motivo": string|null}`
  (`verify_chain.py` adds `n_manifiestos` and `cortes`, informative).
- Exits with code 0 if `valida`, 1 if not. A verdict with an inconsistent
  exit code counts as a failure.
- It must emit a verdict for **any** directory contents: aborting with an
  exception on a truncated file is not a verdict.

---

## 5. Canonical form (the hard part to port)

Defined in A1: Python's `json.dumps(manifiesto_sin_manifest_sha256,
sort_keys=True, separators=(",", ":"))`, with its default
`ensure_ascii=True`, applied to the **parsed value** (not to the bytes).
The hash is the sha256 of that string (pure ASCII) in lowercase hex.
Reformatting the file does not change the hash (v07).

To reproduce it without Python:

- **Objects**: keys sorted by Unicode code point; `{`, `}`, `:` and `,`
  with no spaces.
- **Arrays**: original order.
- **`true` / `false` / `null`**: literals.
- **Strings**: double-quoted; `"` ⇒ `\"`, `\` ⇒ `\\`, and `\n` `\r` `\t`
  `\b` `\f` in their short form. Any other character outside
  `0x20`-`0x7E` ⇒ `\uXXXX` with **lowercase** hex (including `0x7F` and
  the control characters); outside the BMP ⇒ a surrogate pair
  (`😀` ⇒ `\ud83d\ude00`). `/` is **not** escaped. Unicode is **not**
  normalised: `ñ` (U+00F1) and `n` + U+0303 are different and must stay
  that way (v06). Work on Unicode scalars, not on Swift `Character`s.
- **Integers** (a JSON number with no `.` and no exponent): arbitrary
  precision, decimal digits with no leading zeros, `-0` ⇒ `0`.
  `9007199254740993` (> 2^53) must survive exactly (v06): do not put it
  through a `Double`.
- **Decimals** (with `.` or an exponent): parsed to an IEEE-754 double
  (round to nearest) and printed as Python's `repr()`: the shortest digits
  that round-trip the double; positional notation if
  1e-4 ≤ |x| < 1e16, with at least one decimal place (`2e3` ⇒ `2000.0`,
  `1.50` ⇒ `1.5`, `-0.0` ⇒ `-0.0`); otherwise scientific, with a signed
  exponent of at least 2 digits and no trailing `.0` (`0.00001` ⇒ `1e-05`,
  `1E16` ⇒ `1e+16`). Do not assume Swift's `Double.description` agrees at
  the notation thresholds: check it with v06.

Known traps for a Swift port:

- `JSONSerialization` escapes `/` as `\/`, does not distinguish `7` from
  `7.0` (`NSNumber`) and loses precision on integers > 2^53. **It is not
  usable as-is** for canonicalisation; you need a parser that preserves the
  lexical form of numbers (or at least integer-vs-decimal) and a
  serialiser of your own.
- `JSONSerialization` / `JSONDecoder` accept a BOM and, depending on the
  version, duplicate keys; the algorithm requires rejecting them (r16,
  r23).
- `JSONEncoder` with `.sortedKeys` guarantees neither code-point ordering
  nor the number formatting of §5.
- Do not sort file names with `localizedStandardCompare`.

---

## 6. The vectors, one by one

In parentheses, the PREREG rule each one exercises.

### Valid

| id | what it fixes |
|---|---|
| `v01_genesis_unica` | A single manifest with prev `""`. Valid. A reminder of P5: a fabricated chain of length 1 is just as self-consistent; only the external anchor tells them apart. (GS3) |
| `v02_cadena_cuatro` | An honest chain of 4. It carries an `ANCHOR_LOG.jsonl` and a binary `.json.ots` alongside, which **must be ignored**. (GS2+GS3) |
| `v03_cadena_vacia` | Zero manifests ⇒ valid, `primer_corte: null`. A vacuous verdict: deleting the entire chain is visible only to the anchor. |
| `v04_timestamp_retrocede` | The `captured_at_device` of index 2 is earlier than that of index 1, with the chain honestly sealed in that order. The PREREG declares that clock "NOT RELIABLE, stored anyway" and GS3 is governed by the real sealing order ⇒ **valid**. Rejecting it is non-conformant. (GS3/P3) |
| `v05_truncada_cola_prefijo_valido` | The last two of a chain of 4 are missing. What remains is an intact prefix ⇒ **locally valid**. A declared blind spot: truncation from the tail is detected only by the anchor (GS5). The vector exists so that nobody claims to detect it locally. |
| `v06_canonicalizacion` | A chain of 3 written by hand with every trap in §5: an escaped `ó`, literal `ñ`/`ú`, `ñ` in NFC and NFD, an emoji, `"`, `/`, `\`, a tab, the control character `\u0001`, the numbers `1.50`, `2e3`, `-0.0`, `0.00001`, `1E16`, `7`, `0`, `9007199254740993`, an empty `files`. Each entry carries its `canonico`. **The first vector a port must pass.** (GS2/A1) |
| `v07_reformateo_no_rompe` | The same manifests with a different key order, no indentation, surrounding whitespace and an `s` in a key name ⇒ valid. (A1) |
| `v08_numeracion_desde_0000` | Numbering 0000, 0001, 0002 ⇒ valid: the starting number is free. |

### Broken

| id | expected | what it fixes |
|---|---|---|
| `r01_entrada_tocada` | 1 `AUTOHASH` | `device` of index 1 changed without re-hashing. Index 2 does not break: it links to the declared hash. (GS2) |
| `r02_entrada_tocada_rehasheada` | 2 `PREV` | Same, but the attacker re-hashes index 1: the break moves to index 2. (GS3) |
| `r03_prev_roto` | 2 `PREV` | prev of index 2 points at a foreign hash (re-hashed to isolate the link). (GS3) |
| `r04_genesis_con_prev` | 0 `PREV` | The genesis declares a predecessor. "Empty ONLY in session 0". (GS3) |
| `r05_orden_alterado` | 1 `PREV` | Manifests 1 and 2 swap their sequence number. Content intact, order not. (GS3/P3) |
| `r06_hueco_borrado` | 1 `PREV` | 0002 of 4 deleted. (GS3/P2) |
| `r07_latido_ausente` | 2 `SECUENCIA` | 0003 is missing and 0004 was re-chained and re-hashed to point at 0002: the hashes add up. The only local trace is the 0002→0004 jump in the sealing numbering. "A gap … is KILL". (GS3/P2) |
| `r08_numero_duplicado` | 2 `SECUENCIA` | Two files numbered 0002, correctly chained to each other. Two sessions do not occupy the same sealing slot. (GS3) |
| `r09_manifiesto_duplicado` | 2 `PREV` | Manifest 1 repeated verbatim as 0003: self-consistent, but its prev points at index 0. (GS3) |
| `r10_campo_faltante` | 1 `CAMPO_FALTANTE` | `end_cause` is missing, re-hashed so that GS2 adds up. (frozen format) |
| `r11_genesis_sin_prev` | 0 `CAMPO_FALTANTE` | The genesis **omits** `prev_manifest_sha256` instead of carrying it empty. Absent ≠ empty. (format/GS3) |
| `r12_sin_manifest_sha256` | 2 `CAMPO_FALTANTE` | A manifest never closed: no `manifest_sha256`. (format/GS1) |
| `r13_tipo_invalido` | 1 `TIPO_INVALIDO` | `files[0].bytes` is `"1024"` (a string), re-hashed. (format) |
| `r14_truncada_media_escritura` | 3 `JSON_INVALIDO` | The last file cut off mid-write (the app died while closing); valid prefix. A verdict is required, not an abort. (GS1) |
| `r15_truncada_utf8` | 3 `JSON_INVALIDO` | Same, cut between the two bytes of `ñ`: it is not even UTF-8. In base64. (GS1) |
| `r16_clave_duplicada` | 1 `CLAVE_DUPLICADA` | `end_cause` twice (`BYE`, `DTLS`); the hash matches under "last one wins" (Python). Another parser would see a different manifest: a seal cannot be ambiguous. (GS2) |
| `r17_nombre_invalido` | 2 `NOMBRE_INVALIDO` | `notas.json` (`{}`) next to a valid chain. Every `*.json` is a candidate; one outside `NNNN_<id>.json` has no sealing slot. |
| `r18_nan` | 1 `JSON_INVALIDO` | `depth_scale: NaN`, with the hash computed the way Python would. It is not JSON. |
| `r19_timestamps_intercambiados` | 1 `AUTOHASH` | `captured_at_device` swapped between 1 and 2 **after** sealing, without re-hashing. Contrast with v04: a clock that goes backwards at capture time is legal; re-dating what was sealed is not. (GS2/P3) |
| `r20_raiz_no_objeto` | 0 `TIPO_INVALIDO` | The file is `[]`. Valid JSON, not a manifest. |
| `r21_campo_faltante_en_files` | 1 `CAMPO_FALTANTE` | `files[0]` without `sha256`, re-hashed. Without it GS2 has nothing to check the raw file against. |
| `r22_genesis_tocada` | 0 `AUTOHASH` | `end_cause` of the genesis changed without re-hashing. (GS2) |
| `r23_bom_utf8` | 0 `JSON_INVALIDO` | A correct genesis preceded by a BOM (EF BB BF). Some libraries tolerate it and others do not ⇒ it is rejected. |
| `r24_numero_no_finito` | 1 `JSON_INVALIDO` | `max_depth_m: 1e400`: valid grammar, but it overflows to infinity and Python would re-emit it as `Infinity`. |
| `r25_surrogado_suelto` | 1 `JSON_INVALIDO` | `\ud800` without its pair in `device`: Python accepts it, Swift cannot even represent it. |
| `r26_duplicada_y_json_invalido` | 1 `JSON_INVALIDO` | `measured_at` repeated near the start of the text and a stray `}` at the end. It fixes the precedence JSON_INVALIDO > CLAVE_DUPLICADA: a parser that aborts at the first oddity would say CLAVE_DUPLICADA. |

---

## 7. Interpretation decisions (for the owner's review)

The PREREG is the authority; these are the readings the kit fixes where
the text does not go down to that level of detail. Changing any of them is
a change of contract: the vectors are regenerated and it is recorded here.

1. **"Heartbeat" = sealing sequence number.** The PREREG does not define
   "latido" (heartbeat). The kit reads it as the `NNNN` pulse in the file
   names, which `verify_chain.py`'s docstring declares to be "sealing order
   (not device clock)". A missing heartbeat is a jump in that numbering.
   If "latido" means something else (e.g. a periodic event in the iPhone
   log), a new vector is needed.
2. **A device clock that goes backwards ⇒ valid** (v04), because the
   PREREG declares that clock unreliable and P3 treats it as something
   that must **not** break the sealing order.
3. **Tail truncation and an empty chain ⇒ locally valid** (v03, v05).
   This is not a weakness of the verifier but the limit of any local
   verifier, just like P5 in A4: only the anchor sees what is no longer
   there.
4. **Free starting number** (v08): the history used 0000 and 0001.
5. **Extra keys accepted.** The PREREG freezes the format "byte for byte",
   but GS7 anticipates AMENDMENT manifests whose format is not fixed;
   being strict here could reject a legitimate amendment. They enter the
   hash, so they cannot be added after sealing. Decision pending.
6. **Values not validated** (`end_cause` outside the enumeration, dates,
   file hash format). The kit verifies integrity and form, not semantics.
   Decision pending.
7. **Strict JSON** (BOM, NaN, overflows, lone surrogates, duplicate keys
   ⇒ rejection): the PREREG does not say so; it is required because each
   of those cases makes two honest verifiers disagree about the same file,
   which is precisely what this kit exists to prevent.

8. **Outside the kit, found while reading the code:** the original
   docstring of `verify_chain.py` said the raw check verifies "sha256
   and byte count" and that it skips "with a warning". The code never
   compared `bytes` and never warns. No vector exposes it (the vectors
   carry no raw files) and it was left untouched: the docstring now says
   what the code does. Fixing it is a separate change.

---

## 8. Rules of the kit

- The vectors are not edited by hand. You change the generator, regenerate,
  update `SHA256SUMS` and justify it here. CI checks that the generator
  reproduces the committed bytes.
- A vector that fails against `verify_chain.py` is **never** fixed by
  softening the vector or the verifier: the verifier is fixed, in a commit
  of its own, and the vector stays as a regression test (GS6: the control
  has to be able to fail).
- The harness also has a negative control: if a verdict matched both the
  expected one and its opposite at the same time, the vector counts as a
  failure.

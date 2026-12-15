# tests/bitacora — the append-only chain, tested from outside the app
*Spanish original: [`README.es.md`](README.es.md).*

Run: **`./correr.sh`** (~1.2 s, plain Python 3, zero dependencies; `-v` prints the verifier's full output). `SALIDA.txt` is the real run, dated. Regenerate the fixtures: `python3 generar_fixtures.py`, deterministic byte for byte. `verificar.py` is a **byte-for-byte** copy of the module's verifier (`modulos/bitacora/verificar_bitacora.py`, sha256 `a80e3719b56cc83c…`): the engine is not modified here, it is only given cases. `fixtures/limpia/` holds **37 REAL entries** from an iPhone across 5 sessions (all 10 folders, 254 KB; no images, no crops, 0 records of class `person`); the other nine are attacked copies, keeping the names from `selftest_bitacora.swift` with the seq numbers rescaled to this sample (the Swift one attacks 10,000 entries: they do not belong in a repo).

| case | what it does to the chain | what the verifier must say |
|---|---|---|
| `limpia` | nothing: positive control | `CADENA ÍNTEGRA`, 0 failures |
| `byte_seq5000` | flips 1 byte of the `tPared` of seq 19 | fails **at 19**, on `hash` |
| `rehash_seq5000` | the same byte, but recomputing the line's hash | fails **at 20**, on `prevHash`: what binds is the chain, not the line |
| `borrada_seq7000` | deletes entry 27 | fails **at 27**: `seq: esperada 27` |
| `intercambiadas_6000_6001` | reorders entries 24 and 25 | fails **at 24**: the chain is not a set |
| `cierre_truncado` | cuts the `sesionFin` off an already closed session | fails **at 12**, given away by the next session's seq |
| `manifiesto_editado` | edits `n_entradas` in manifest `0001` | `manifest_sha256 no coincide` |
| `sesion_ajena` | attributes seq 3 to another session, with a **valid** hash | fails **at 3**: the file name contradicts it |
| `sin_evidencia_a_mano` | empties the `evidencia` of a perception and re-hashes it | fails **at 19**: `regla: sinEvidencia(objetoNuevo)` |
| `kill9` | death mid-write: no `sesionFin`, no manifest, stale `indice.json`, half a line at the tail | `CADENA ÍNTEGRA` (a crash breaks nothing) |

**What this does NOT prove.** Quoted from the module's own `README.md`: "the chain **does not prevent** whoever holds the device from rewriting EVERYTHING from entry k onwards, recomputing hashes and manifests. It only detects the edit if the head (`manifest_sha256`) was anchored externally beforehand"; and "it **measures temporal integrity, not truthfulness**: `tPared` is the device clock (unreliable, as in the ledger) […] the log forces every perception to carry evidence with numbers, not for those numbers to be true". So these 10 cases prove that an edit is **detected**, not that it is **impossible**: all ten attacks assume an attacker who did not also redo the whole chain. The step that closes that hole is the external anchor — see [`../../manifests/edu-bitacora/ANCLAJE.md`](../../manifests/edu-bitacora/ANCLAJE.md), which timestamps one chain head into a Bitcoin block, so that no later rewrite can reproduce it. Without that anchor, this suite measures tamper-**evidence**, and nothing more. It also does not test the iPhone, nor Swift↔Python parity, which is **quoted** here and not re-measured (the machine in `SALIDA.txt` has no `swift`): "the Python verifier recomputes the same hashes without re-serialising, and agrees with the Swift one on all 10 folders tested (limpia, 8 tampered, kill9)".
**In production**, read from `acto-desde-el-video-cuatro-brazos-20261129/RESULTADOS.md` **line 69** (outside this repo), verbatim: "**`cadena_acto` 94 / 55.555 / 0 huecos / 0 roturas / 0 hashes malos**" — 94 sessions and 55,555 entries served without a single gap, break or bad hash.

# ANCLAJE · sesión de dibujo del 27 nov 2026
*Versión en inglés (canónica para el revisor): [`ANCLAJE.md`](ANCLAJE.md).*

1. **Qué se ancló.** La cabeza de cadena de la bitácora de Edu para la sesión
   `s20261127T175612958Z` (Edu 2.20.0 build 49, iPhone14,2, 9.562 entradas, seq 45879–55440,
   1.811 s de pared). La cabeza es `manifest_sha256` = `3b45f9f5d06888e2f7801e1c34308b8c977733821ca9a0371496a69b80831a5c`.
2. **Qué fichero lleva el sello.** `0058_s20261127T175612958Z.json`, sha256 de sus bytes
   `c4056b93067a37f762cd0833fd20c700a954c42d14d2d3f7af108aa81b6f0990` (836 B). Son **dos hashes
   distintos y no intercambiables** (ver `AMENDMENTS.md` A1): el sello compromete los bytes del
   fichero, y esos bytes contienen la cabeza, así que la comprometen por transitividad.
3. **Cuándo.** Sellado el 2026-12-15, ~02:23 UTC, con `opentimestamps-client 0.8.0`.
4. **Con qué comando.** `ots stamp 0058_s20261127T175612958Z.json s20261127T175612958Z.jsonl`
5. **Estado: CONFIRMADO en Bitcoin.** Subido a bloque el 2026-12-15 a las 16:53 UTC con
   `ots upgrade manifests/edu-bitacora/*.ots` (las dos pruebas devolvieron `Success! Timestamp complete`).
   Cada `.ots` lleva ahora cuatro `BitcoinBlockHeaderAttestation`, una por calendario
   (`btc.calendar.catallaxy.com`, `alice.btc.calendar.opentimestamps.org`,
   `bob.btc.calendar.opentimestamps.org`, `finney.calendar.eternitywall.com`). El bloque más
   temprano es el que fecha el fichero; los otros tres son corroboración independiente.

   | bloque | raíz de Merkle | hora del bloque (UTC) |
   |---|---|---|
   | 980216 | `d55eac7700068be515d72b461bbf5748c1a96fa8bc34f1b3e3e764ed092a2840` | 2026-12-15T02:31:27Z |
   | 980221 | `168d05c172583af55bbb520bd9c7aadef239bca808dffe4f25acc9ee64cb002f` | 2026-12-15T02:47:47Z |
   | 980236 | `38106e706575f06720968137c7aec9dae70efccd7877e83cf9b17f87e7e9bb70` | 2026-12-15T04:59:16Z |
   | 980252 | `5b144fe16224a78711d2477c37321f629ac7fffc6c05b7f4da52ad6f9ec4d58a` | 2026-12-15T07:56:31Z |

   Así que el fichero existía **antes de 2026-12-15T02:31:27Z**. Eso es lo que prueba un sello, y
   todo lo que prueba. `.github/workflows/ots-upgrade.yml` repite la subida a diario para cualquier
   manifiesto futuro.
6. **Cómo lo comprueba un tercero, sin nodo de Bitcoin.** Desde la raíz del repo:
   ```bash
   pip install opentimestamps-client
   ots --no-bitcoin verify manifests/edu-bitacora/0058_s20261127T175612958Z.json.ots
   ```
   Imprime una línea `To verify manually, check that Bitcoin block N has merkleroot M` por bloque —
   las cuatro filas de la tabla de arriba. Luego confirma cada una contra el explorador de bloques
   que prefieras, p. ej.
   ```bash
   H=$(curl -s https://blockstream.info/api/block-height/980216)
   curl -s "https://blockstream.info/api/block/$H" | grep -o '"merkle_root":"[^"]*"'
   ```
   que debe devolver `d55eac7700068be515d72b461bbf5748c1a96fa8bc34f1b3e3e764ed092a2840`. Las cuatro
   filas se comprobaron así el 2026-12-15 y las cuatro cuadraron.
   **Lee la salida, no el código de salida**: sin `--no-bitcoin`, `ots verify` intenta alcanzar un
   `bitcoind` local y, si no hay, sale 1 diciendo `Could not connect to Bitcoin node` — que es un
   nodo que falta, no una prueba que falla. Con `--no-bitcoin` también sale 1, porque se niega a
   comprobar el bloque él mismo. `scripts/verify_ots.sh` lo corre sobre cada `.ots` del repo y
   explica los dos casos.
7. **Cómo se comprueba que el sello es de ESE fichero.** Cambiando un solo byte del manifiesto,
   `ots verify` corta antes de llamar a ningún calendario con `File does not match original!`:
   ```bash
   cp manifests/edu-bitacora/0058_s20261127T175612958Z.json /tmp/tampered.json
   printf 'x' | dd of=/tmp/tampered.json bs=1 seek=20 count=1 conv=notrunc status=none
   ots verify -f /tmp/tampered.json manifests/edu-bitacora/0058_s20261127T175612958Z.json.ots
   ```
   Reproducido el 2026-12-15; la corrida anterior queda en
   `artifacts/anclar-cadena-opentimestamps-20261215/results/control_negativo.txt` (fuera de este repo).
8. **Qué NO está aquí.** `s20261127T175612958Z.jsonl` (6.957.212 B) no se publica: lleva el contenido
   de la sesión. Su prueba `s20261127T175612958Z.jsonl.ots` **sí** está, y su sha256
   (`97b2c676…381c`) va dentro del manifiesto en `files[0]`, así que quien reciba el fichero puede
   verificar las dos cosas sin que el fichero esté en el repo — con
   `ots verify -f <tu copia> manifests/edu-bitacora/s20261127T175612958Z.jsonl.ots`.
9. **Alcance honesto.** Esto fecha **una** sesión, la 58 de la historia. `verify_chain.py` no la ve
   (vive en una subcarpeta a propósito: su `prev_manifest_sha256` apunta al manifiesto 0057, que no
   está en este repo, y mezclarla rompería la cadena del repo). Las 57 sesiones anteriores y las
   posteriores siguen sin anclar. Un sello prueba que el fichero no es más joven que el bloque; no
   dice nada sobre si la sesión ocurrió como se describe.

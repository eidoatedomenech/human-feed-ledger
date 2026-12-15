# ANCLAJE · sesión de dibujo del 27 nov 2026

1. **Qué se ancló.** La cabeza de cadena de la bitácora de Edu para la sesión
   `s20261127T175612958Z` (Edu 2.20.0 build 49, iPhone14,2, 9.562 entradas, seq 45879–55440,
   1.811 s de pared). La cabeza es `manifest_sha256` = `3b45f9f5d06888e2f7801e1c34308b8c977733821ca9a0371496a69b80831a5c`.
2. **Qué fichero lleva el sello.** `0058_s20261127T175612958Z.json`, sha256 de sus bytes
   `c4056b93067a37f762cd0833fd20c700a954c42d14d2d3f7af108aa81b6f0990` (836 B). Son **dos hashes
   distintos y no intercambiables** (ver `AMENDMENTS.md` A1): el sello compromete los bytes del
   fichero, y esos bytes contienen la cabeza, así que la comprometen por transitividad.
3. **Cuándo.** 2026-12-15, ~02:23 UTC, con `opentimestamps-client 0.8.0` (venv `~/venvs/ots`).
4. **Con qué comando.** `ots stamp 0058_s20261127T175612958Z.json s20261127T175612958Z.jsonl`
5. **Estado HOY: sellado, NO confirmado en un bloque.** Cada `.ots` lleva cuatro
   `PendingAttestation`: `btc.calendar.catallaxy.com`, `alice.btc.calendar.opentimestamps.org`,
   `bob.btc.calendar.opentimestamps.org` y `finney.calendar.eternitywall.com`. Son promesas de
   cuatro calendarios independientes, **no** una prueba de Bitcoin. La subida a bloque tarda horas.
6. **Cómo pasa a prueba de bloque.** `ots upgrade manifests/edu-bitacora/*.ots` (reescribe el `.ots`
   añadiendo el camino Merkle hasta la cabecera del bloque). Hacerlo a partir de mañana y volver a commitear.
7. **Cómo lo comprueba un tercero.** `pip install opentimestamps-client` y, desde la raíz del repo,
   `ots verify manifests/edu-bitacora/0058_s20261127T175612958Z.json.ots`. Mientras esté pendiente dirá
   «Pending confirmation in Bitcoin blockchain» y saldrá con código 1; una vez subido dirá la fecha del
   bloque y saldrá 0. `scripts/verify_ots.sh` recorre todos los `.ots` del repo.
8. **Cómo se comprueba que el sello es de ESE fichero.** Cambiando un solo byte del manifiesto,
   `ots verify` corta antes de llamar a ningún calendario con «File does not match original!».
   Hecho y guardado en `artifacts/anclar-cadena-opentimestamps-20261215/results/control_negativo.txt`.
9. **Qué NO está aquí.** `s20261127T175612958Z.jsonl` (6.957.212 B) no se publica: lleva el contenido de
   la sesión. Su prueba `s20261127T175612958Z.jsonl.ots` sí está, y su sha256
   (`97b2c676…381c`) va dentro del manifiesto en `files[0]`, así que quien reciba el fichero puede
   verificar las dos cosas sin que el fichero esté en el repo.
10. **Alcance honesto.** Esto fecha **una** sesión, la 58 de la historia. `verify_chain.py` no la ve
    (vive en una subcarpeta a propósito: su `prev_manifest_sha256` apunta al manifiesto 0057, que no
    está en este repo, y mezclarla rompería la cadena del repo). Las 57 sesiones anteriores y las
    posteriores siguen sin anclar.

# human-feed-ledger

Cadena de custodia para el "human feed" del proyecto Phase 0: capturas
reales (LiDAR + registro de actos) que anclan el entrenamiento futuro en
datos verificablemente humanos, no en texto/vídeo generado por otro modelo.

**Este repo contiene solo manifiestos (JSON pequeños con hashes).
Nunca vídeo, audio ni depth crudo.** Los datos en sí viven sellados
localmente junto al toolkit de captura (`record3d-wifi/r3d`); aquí solo se
publica su huella.

## Qué hay aquí

- `PREREG_SELLADO_HUMAN_FEED.md` — el esquema de sellado, congelado antes de
  implementarlo: formato del manifiesto, reglas GS1-GS7, criterios P1-P5.
- `manifests/` — un fichero `{NNNN}_{session_id}.json` por sesión sellada,
  en orden de sellado real (no de reloj de dispositivo), encadenado por
  `prev_manifest_sha256`.
- `manifests/ANCHOR_LOG.jsonl` — generado por el workflow de GitHub
  Actions en cada push: estampa cada manifiesto nuevo con el reloj del
  propio runner de GitHub (testigo independiente del operador).
- `scripts/verify_chain.py` — verifica la cadena: auto-hash de cada
  manifiesto, encadenado `prev → actual`, y contenido crudo si está
  presente localmente. Sale con código 1 en el primer corte, sin "sanarlo".
- `.github/workflows/anchor-timestamp.yml` — ancla primaria (GS5): corre
  en cada push a `manifests/**`. Estampa el reloj del runner en
  `ANCHOR_LOG.jsonl` **y** llama a `ots stamp` sobre cada manifiesto
  nuevo, produciendo un `.json.ots` pendiente.
- `.github/workflows/ots-upgrade.yml` — ancla secundaria, independiente de
  GitHub: corre a diario (y a demanda) y llama a `ots upgrade` sobre todo
  `.ots` pendiente, para que cuando un bloque de Bitcoin lo confirme, el
  proof quede verificable sin confiar en GitHub, en los calendarios de
  OpenTimestamps, ni en el operador.
- `scripts/verify_ots.sh` — verifica cada `.ots` localmente con
  `ots verify`, sin pasar por este repo ni por GitHub en absoluto.

- `AMENDMENTS.md` — añadidos posteriores al PREREG congelado, fechados.
  **Leer antes de auditar**: A1 explica por qué hay dos hashes distintos
  por sesión (contenido canónico vs bytes del fichero) y por qué no deben
  coincidir.
- `reference-impl/` — el `seal`/`verify` real, destinado a
  `record3d-wifi/r3d`; está aquí solo para que exista en control de
  versiones hasta poder moverlo (ver A3). No lo corras desde aquí.

## Qué falta (deliberado, en este commit)

- El propio script `seal` que produce los manifiestos pertenece a
  `record3d-wifi/r3d`, no a este repo — este repo es solo el testigo
  externo, no el capturador. La copia en `reference-impl/` es custodia
  temporal, no su sitio.
- Ningún criterio (P1-P5) se ha ejercido todavía sobre una captura humana
  real. Estado medido en `AMENDMENTS.md`.

Ver `PREREG_SELLADO_HUMAN_FEED.md` para la frontera exacta de lo que este
esquema garantiza (integridad temporal) y lo que no (autenticidad de la
escena).

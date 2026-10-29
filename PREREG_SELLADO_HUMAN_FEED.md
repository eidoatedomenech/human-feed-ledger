PREREG_SELLADO_HUMAN_FEED.md
Carpeta: human-feed-ledger/ (repo privado, solo manifiestos — nunca vídeo ni audio crudo)
Fecha de congelación: antes de escribir el código de seal/verify/anchor.

OBJETO BAJO PRUEBA: el esquema de sellado mismo — no una conducta del cuerpo
simulado. Se declara y se congela igual que cualquier PREREG del proyecto,
con la misma regla de fondo: nada se ajusta después de ver si el esquema
"funciona".

PREGUNTA: ¿puede este esquema garantizar, de forma verificable por un
tercero que no confía en el operador, que ninguna captura RAW ni ningún
registro de actos derivado ha sido insertado, borrado, reordenado o
re-fechado después de su sellado original?

LO QUE EL ESQUEMA NO PRETENDE PROBAR, declarado para no vender de más:
autenticidad de la escena (que lo grabado sea una acción humana genuina y
no un montaje delante del sensor). Esto certifica integridad temporal, no
veracidad de contenido. Cualquier informe que cite este sellado como
evidencia debe declarar esta frontera explícitamente — es la misma
disciplina que G8 ya exige en el resto del proyecto ("qué mide el
experimento" separado de "defectos de mi propio arnés").

CAPAS: RAW (0) → DERIVADA (1) → REGISTRO DE ACTOS (2) → RELEASE (3).
Este PREREG rige el sellado de las capas 0-2; el corte de un RELEASE es un
evento posterior, con su propio PREREG.

FORMATO DEL MANIFIESTO DE SESIÓN (capa 0, RAW), congelado byte a byte:

```json
{
  "session_id":            "string",
  "captured_at_device":    "ISO8601 — reloj del dispositivo, NO FIABLE, se guarda igual",
  "device":                "string",
  "calibration": {"depth_scale": 0.0, "max_depth_m": 0.0, "measured_at": "ISO8601"},
  "files": [{"path": "rgb.mp4", "sha256": "...", "bytes": 0}],
  "end_cause":              "BYE|DTLS|consent",
  "prev_manifest_sha256":   "string — vacío SOLO en la sesión 0 de toda la cadena",
  "manifest_sha256":        "string — hash de todo lo anterior, calculado al cerrar"
}
```

REGLAS, cada una con un porqué:

- GS1 (sellado inmediato): el manifiesto se calcula ANTES de que cualquier
  script de derivación toque los ficheros. Una derivación que corre sin
  manifiesto previo VOID toda la sesión — no se repara a posteriori.
- GS2 (solo lectura del raw): sellada la sesión, los ficheros de capa 0
  pasan a modo solo lectura. `verify` debe FALLAR si un solo bit no
  coincide con el sha256 declarado.
- GS3 (encadenado obligatorio): `prev_manifest_sha256` debe ser
  exactamente el `manifest_sha256` de la sesión inmediatamente anterior en
  orden de sellado real. Un hueco o un reordenamiento es KILL: toda la
  cadena posterior queda SOSPECHOSA hasta que se explique, no se descarta
  en silencio.
- GS4 (la derivación nunca sustituye): cada corrida de pipeline derivado
  escribe su propia carpeta versionada (`derived/pipeline_v{N}_{commit}/`);
  jamás sobrescribe una versión anterior. Mismo principio que ya rige
  `decode --redo` en el toolkit `record3d-wifi/r3d`.
- GS5 (ancla externa periódica): cada sesión sellada se publica, en un
  plazo máximo de 7 días, fuera del control directo del operador — este
  repo (push + workflow de timestamp del runner) y, cuando se active,
  OpenTimestamps sobre el mismo hash.
- GS6 (el control debe poder fallar): `verify` incluye un test negativo
  obligatorio — mutar un byte de un fichero ya sellado y comprobar que lo
  detecta. Si el test negativo no falla como se espera, el ESQUEMA ENTERO
  queda VOID, no solo esa sesión.
- GS7: un error de captura no se corrige editando el manifiesto de una
  sesión ya sellada. Se documenta en un manifiesto de ENMIENDA nuevo,
  encadenado como cualquier otro.

CRITERIOS DECLARADOS ANTES DE IMPLEMENTAR (todos sobre datos sintéticos de
prueba, nunca sobre capturas reales hasta que P1-P5 pasen):

| # | criterio | umbral | si falla |
|---|---|---|---|
| P1 | `verify` detecta mutación de 1 byte en cualquier fichero, cualquier capa | 20/20 mutaciones | KILL del esquema |
| P2 | `verify` detecta un hueco en la cadena (manifiesto intermedio borrado) | 10/10 huecos | KILL del esquema |
| P3 | `verify` detecta reordenamiento (timestamps de dispositivo intercambiados, orden de sellado real preservado) | 10/10 casos | KILL del esquema |
| P4 | el ancla externa resuelve, independiente, al mismo hash que el manifiesto local, para toda sesión sellada hace >24h | 100% | sesión marcada NO ANCLADA, no VOID |
| P5 | SUELO: un manifiesto fabricado desde cero (sin cadena previa real) debe FALLAR `verify` contra la cadena pública | 0 falsos positivos en 10 intentos | si pasa alguno, el esquema entero es VOID |

Rule G1 del proyecto se mantiene: un criterio que falla ES el resultado.
No se ajusta el umbral después de verlo fallar.

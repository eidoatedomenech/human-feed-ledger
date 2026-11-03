# RESULTADOS — lector de orden (sonda V3)

Generado por `python -m lector.experimento` (determinista, semilla `20261103`). **No editar a mano**: CI regenera este fichero y falla si difiere.

Datos 100 % sintéticos (PREREG: ningún criterio se ejerce sobre capturas reales). `manifests/` no se toca.

## Configuración principal

200 cadenas · 5 objetos · 4 movimientos por objeto · 6 lugares · 20 manifiestos por cadena (un acto por manifiesto).

- **M1** «¿dónde está ahora O?» — 1000 preguntas por modo.
- **M2** «¿estuvo alguna vez O en L?» — 2000 preguntas por modo (≈ mitad sí, mitad no).

| modo | M1 (orden) | M2 (contenido) | negativa |
|---|---|---|---|
| REPASO (cadena íntegra) | 1,000 | 1,000 | 0/200 (falsas negativas) |
| BOLSA (mismos actos, sin orden) | 0,466 | 1,000 | — |
| BARAJADO → lector por repaso | 0,000 (0 respuestas dadas) | 0,000 (0 respuestas dadas) | **200/200** |
| BARAJADO → lector ingenuo (control, sin eslabones) | 0,342 | 1,000 | 0 (contesta siempre) |

En la fila BARAJADO→repaso, M1/M2 cuentan una negativa como respuesta no dada (0 aciertos): el lector no adivina.

## Detección del corte por prev-hash

| alteración | negativas | regla |
|---|---|---|
| permutación completa del orden de sellado | 200/200 | GS3 |
| dos manifiestos vecinos intercambiados | 200/200 | GS3 |
| hueco (un manifiesto intermedio borrado) | 200/200 | GS3 |
| cadena intacta (control: no debe negarse) | 0/200 | — |

## Barrido: M1 de la BOLSA según cuántas veces se mueve cada objeto

200 cadenas por fila, 5 objetos, 6 lugares.

| movs/objeto | REPASO M1 | BOLSA M1 | BOLSA M2 |
|---|---|---|---|
| 1 | 1,000 | 1,000 | 1,000 |
| 2 | 1,000 | 0,511 | 1,000 |
| 3 | 1,000 | 0,480 | 1,000 |
| 5 | 1,000 | 0,452 | 1,000 |
| 8 | 1,000 | 0,364 | 1,000 |

## Lectura

- **Vara del encargo**: repaso M1 ≈ 1,0 ✔; bolsa M2 alta y M1 degradada ✔; barajado → negativa detectada ✔ (cifras arriba).
- Con 1 movimiento por objeto la bolsa acierta M1 igual que el repaso: no hay orden que perder. La brecha aparece en cuanto un objeto pasa por ≥2 lugares y crece con los movimientos. Eso es lo que la hipótesis predice: la información de «dónde está ahora» vive en el orden, no en el conjunto.
- El control INGENUO sobre la cadena barajada mantiene M2 (el contenido no cambia al barajar) pero cae en M1 *sin avisar*: el mismo patrón que la falla medida en el LLM que lee la cadena como texto (aquí no hay LLM; es la analogía). La negativa por prev-hash convierte un error silencioso en un corte declarado.

## Frontera (qué NO mide esto)

- La BOLSA se construye quitando `prev_manifest_sha256`, `manifest_sha256` y relojes. Una bolsa de manifiestos completos permite re-ordenar por eslabones: el orden está codificado en los hashes. Quitarlos es la definición del experimento, no un descuido.
- El lector por repaso no repara cadenas barajadas aunque podría (siguiendo los eslabones hacia delante). No lo hace a propósito: GS3 declara KILL un reordenamiento del orden de sellado, y la regla del repo es «reported, not healed».
- La estrategia de la bolsa para M1 es «lugar más visitado, empate al azar con semilla». Otras estrategias sin orden darían cifras distintas, pero ninguna llega a 1,0 en general: dos órdenes con la misma bolsa de actos pueden acabar en lugares distintos, y la bolsa no los distingue.
- Nada aquí es sobre capturas reales ni sobre un LLM: es la sonda sintética que aísla la variable «orden».

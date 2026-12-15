#!/usr/bin/env bash
# correr.sh · los nueve ataques con nombre contra la bitácora encadenada. Python 3 y nada más.
#   ./correr.sh            corre los 10 casos (1 control limpio + 9 ataques)
#   ./correr.sh -v         además imprime la salida completa del verificador por caso
# Un caso PASA cuando el verificador dice lo que se espera de él: la carpeta limpia y `kill9` deben
# verificar; los otros ocho deben FALLAR, y el PRIMER fallo tiene que caer en la seq esperada con el
# motivo esperado. Detectar tarde o por el motivo equivocado es FALLA.
set -u
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
VERBOSO=0; [ "${1:-}" = "-v" ] && VERBOSO=1
# verificar.py imprime la ruta ABSOLUTA de cada carpeta, y es copia byte a byte del verificador
# del módulo: no se toca. Para que SALIDA.txt sea igual en cualquier máquina (y no publique el
# home de nadie), sólo al ECHO del detalle se le sustituye la raíz del repo por <repo>. Lo que se
# comprueba con grep es la salida cruda, sin sustituir.
RAIZ=$(cd ../.. && pwd)

#      carpeta                    veredicto  primer_fallo_seq  trozo_del_motivo
CASOS=(
  "limpia|INTEGRA|-|"
  "byte_seq5000|FALLA|19|hash: declarado"
  "rehash_seq5000|FALLA|20|prevHash: no encadena"
  "borrada_seq7000|FALLA|27|seq: esperada 27"
  "intercambiadas_6000_6001|FALLA|24|seq: esperada 24"
  "cierre_truncado|FALLA|12|seq: esperada 12"
  "manifiesto_editado|FALLA|-|manifest_sha256 no coincide"
  "sesion_ajena|FALLA|3|sesion: la línea dice"
  "sin_evidencia_a_mano|FALLA|19|regla: sinEvidencia(objetoNuevo)"
  "kill9|INTEGRA|-|"
  # La rodaja de MANOS (sesión real del 27 nov 2026, la anclada en Bitcoin). Re-encadenada: ver README.
  "manos_27nov|INTEGRA|-|"
  "manos_27nov_mano_cambiada|FALLA|228|hash: declarado"
)

echo "bitácora · nueve ataques con nombre + la rodaja de manos · $($PY -V 2>&1) · $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "verificar.py sha256 $(sha256sum verificar.py | cut -c1-16)…  (copia byte a byte del verificador de modulos/bitacora/)"
echo
printf '%-26s %-9s %-7s %s\n' CASO ESPERADO SEQ VEREDICTO
printf -- '---------------------------------------------------------------------------\n'
NP=0; NF=0
for c in "${CASOS[@]}"; do
  IFS='|' read -r dir esp seq motivo <<< "$c"
  SAL=$($PY -I verificar.py "fixtures/$dir" 2>&1); RC=$?
  [ "$VERBOSO" = 1 ] && { echo "######## fixtures/$dir"; echo "$SAL" | sed "s#$RAIZ#<repo>#g"; }
  ok=1; por=""
  if [ "$esp" = "INTEGRA" ]; then
    { [ "$RC" -eq 0 ] && echo "$SAL" | grep -qF "VEREDICTO: CADENA ÍNTEGRA"; } || { ok=0; por="esperaba cadena íntegra (rc=$RC)"; }
  else
    { [ "$RC" -eq 1 ] && echo "$SAL" | grep -qF "VEREDICTO: FALLA"; } || { ok=0; por="esperaba FALLA (rc=$RC)"; }
    if [ "$ok" = 1 ] && [ "$seq" != "-" ]; then
      echo "$SAL" | grep -qF "PRIMER FALLO: seq $seq " || { ok=0; por="el primer fallo no cae en seq $seq"; }
    fi
    if [ "$ok" = 1 ] && [ -n "$motivo" ]; then
      echo "$SAL" | grep -qF "$motivo" || { ok=0; por="falta el motivo «$motivo»"; }
    fi
  fi
  NL=$(echo "$SAL" | grep -c '^  FALLO ' || true)
  if [ "$ok" = 1 ]; then
    NP=$((NP+1)); printf '%-26s %-9s %-7s PASA   (%s fallo(s) informado(s))\n' "$dir" "$esp" "$seq" "$NL"
  else
    NF=$((NF+1)); printf '%-26s %-9s %-7s FALLA  ← %s\n' "$dir" "$esp" "$seq" "$por"
  fi
done
printf -- '---------------------------------------------------------------------------\n'
echo "TOTAL: $NP PASA / $NF FALLA   (12 casos = 2 controles limpios + 9 manipulaciones + kill9)"
[ "$NF" -eq 0 ] || exit 1

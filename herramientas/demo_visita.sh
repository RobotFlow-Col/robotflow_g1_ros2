#!/bin/bash
# demo_visita.sh [corto] — demostración del vocabulario gestual propio
# Sincronía determinista: espera la duración REAL de cada gesto + su liberación,
# así el siguiente nunca choca (nada de reintentos que descuadren la voz).
IF=eth0
A=~/robot_tools/arm_action; H=~/robot_tools/hablar_robot; W=~/escena15
export LD_LIBRARY_PATH=~/sdk_arm/thirdparty/lib/aarch64
MODO="$1"
RELEASE=3.2          # cola de release_arm medida (ficha 120)

declare -A DUR=( [vz_mano_oido]=5.7 [vz_pensar_corto]=7.7 [vz_sigo_aqui]=10.8 [vz_escucha]=6.4
                 [vz_asentir]=6.6 [vz_ceder_turno]=5.0 [vz_dar_palabra]=5.2 [vz_despedida_breve]=7.5
                 [vz_no_puedo]=6.9 [vz_disculpa]=4.6 [vz_contraste]=8.2 [vz_alto_suave]=5.4
                 [vz_enumerar]=5.2 [vz_niveles]=4.8 [vz_nosotros]=4.7 )

echo "════════════════════════════════════════════"
echo "  DEMO — vocabulario gestual propio del G1"
echo "════════════════════════════════════════════"
pkill -f hablar_robot 2>/dev/null
~/robot_tools/parar_audio viernes $IF >/dev/null 2>&1
N=$($A -n $IF -l 2>/dev/null | grep -o "vz_[a-z_]*" | sort -u | wc -l)
[ "$N" -lt 14 ] && echo "⚠️  Solo veo $N gestos (deberían ser 14) — revisa la app"
echo "✔ $N gestos cargados · audio limpio"
echo ""

escena(){          # $1 rotulo  $2 gesto  $3 wav  $4 retardo del gesto
  local g="$2" out
  printf "  · %-22s %s\n" "$g" "$1"
  [ -n "$3" ] && { $H "$W/$3" $IF >/dev/null 2>&1 & }
  sleep "${4:-0.2}"
  out=$(timeout 15 $A -n $IF --name "$g" 2>&1)
  echo "$out" | grep -q 7400 && printf "      (ocupado — reintento)\n" && { sleep 2; $A -n $IF --name "$g" >/dev/null 2>&1; }
  sleep "${DUR[$g]:-6}"      # el gesto termina
  sleep $RELEASE             # el servicio se libera
  wait                       # y la voz acaba de sonar
}

echo "▶ Presentación"
$A -n $IF --name vz_escucha >/dev/null 2>&1; sleep 6.4; sleep $RELEASE
$H "$W/g00.wav" $IF >/dev/null 2>&1
sleep 1
echo ""
echo "▶ Conversación"
escena "no te entendí"          vz_mano_oido       g02.wav
escena "déjame pensarlo"        vz_pensar_corto    g03.wav
escena "dos caminos"            vz_contraste       g05.wav 0.4
if [ "$MODO" != "corto" ]; then
  escena "tres pasos"           vz_enumerar        g06.wav 0.5
  escena "pequeño/mediano/grande" vz_niveles       g07.wav 1.2
fi
escena "eso no puedo"           vz_no_puedo        g08.wav
if [ "$MODO" != "corto" ]; then
  escena "me equivoqué"         vz_disculpa        g09.wav
  escena "espera un momento"    vz_alto_suave      g10.wav
  escena "entre todos"          vz_nosotros        g11.wav
fi
escena "adelante, cuéntanos"    vz_dar_palabra     g12.wav
escena "sí, entiendo"           vz_asentir         g13.wav
escena "la palabra es suya"     vz_ceder_turno     g14.wav
escena "hasta luego"            vz_despedida_breve g15.wav
echo ""
echo "✅ demo terminada"

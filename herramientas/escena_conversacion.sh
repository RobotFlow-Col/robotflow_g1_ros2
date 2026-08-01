#!/bin/bash
# escena_conversacion.sh v4 — el 7400 ES el semáforo: reintentar hasta aceptado
IF=eth0
A=~/robot_tools/arm_action
H=~/robot_tools/hablar_robot
W=~/escena_wavs
export LD_LIBRARY_PATH=~/sdk_arm/thirdparty/lib/aarch64

lanzar() {  # reintenta $1 hasta que el servicio lo acepte (máx 30 s)
  for i in $(seq 1 30); do
    out=$(timeout 10 $A -n $IF --name "$1" 2>&1)
    if echo "$out" | grep -q "7400"; then sleep 1; else
      [ $i -gt 1 ] && echo "   (aceptado al intento $i)"
      return 0
    fi
  done
  echo "   ⚠️ $1 nunca aceptado"
}

escena() {  # $1 titulo, $2 accion, $3 wav opcional
  echo "— $1"
  lanzar "$2"
  [ -n "$3" ] && { $H "$W/$3" $IF >/dev/null 2>&1; }
}

escena "1: se asienta a ESCUCHAR"            vz_escucha
escena "2: NO ENTENDIÓ (mano al oído + voz)" vz_mano_oido    f1.wav
escena "3: PIENSA (barbilla + mmm)"          vz_pensar_corto f2.wav
escena "4: EXPLICA (beat_poco de fondo)"     vz_beat_poco    f3.wav
escena "5: TAREA COMPLEJA (sigo aquí + voz)" vz_sigo_aqui    f4.wav
escena "6: ENERGÍA (beat_medio + pregunta)"  vz_beat_medio   f5.wav
escena "7: cierre, vuelve a ESCUCHAR"        vz_escucha
echo "✅ escena terminada"

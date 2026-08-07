#!/bin/bash
# Despliega el repo en la Jetson y reinicia el panel.
# 🔒 REGLA: config.yaml y perfil.md del robot NO se pisan — son SUYOS
#    (el nombre, el perfil y los ajustes del panel viven en la Jetson;
#     el repo solo lleva la semilla para robots nuevos).
set -e
# La Jetson tiene dos caras: LAN del robot (eth0) y wifi de casa.
# Se usa la primera que responda — la ruta cambia según cómo esté conectado el Mac.
for IP in 192.168.123.164 192.168.86.234; do
    if ssh -o ConnectTimeout=3 -o BatchMode=yes "unitree@$IP" true 2>/dev/null; then
        DESTINO="unitree@$IP"; break
    fi
done
[ -z "$DESTINO" ] && { echo "❌ la Jetson no responde por ninguna ruta"; exit 1; }
echo "→ desplegando por $DESTINO"
rsync -a --exclude datos --exclude __pycache__ --exclude .git \
      --exclude config/config.yaml --exclude config/perfil.md --exclude config/biografia.md \
      "$(dirname "$0")/" "$DESTINO:~/asistente_v2/"
ssh "$DESTINO" 'pkill -f "panel/servidor[.]py" 2>/dev/null; true'
ssh -f "$DESTINO" 'setsid ~/asistente_v2/arrancar_panel.sh < /dev/null &'
echo "✅ desplegado y panel reiniciado"

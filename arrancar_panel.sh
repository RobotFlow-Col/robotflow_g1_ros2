#!/bin/bash
# Arranca el panel del asistente desacoplado de la sesión (sobrevive al logout)
cd ~/asistente_v2
pkill -f "panel/servidor[.]py" 2>/dev/null
sleep 0.5
exec ~/pipecat_prueba/.venv/bin/python -u asistente/panel/servidor.py >> ~/asistente_v2/panel.log 2>&1

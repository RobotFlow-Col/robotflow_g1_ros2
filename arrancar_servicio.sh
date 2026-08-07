#!/bin/bash
# Arranca EL ASISTENTE desacoplado de la sesión (lo usa el @reboot y sirve a mano).
# Con la compuerta de audio (tarea 1, 03/08) el servicio en reposo cuesta CERO:
# sordo por defecto, ni un byte viaja al ASR sin el botón F1.
cd ~/asistente_v2
set -a; source ~/.asistente.env; set +a
exec ~/pipecat_prueba/.venv/bin/python -u asistente/servicio.py >> ~/asistente_v2/datos/servicio.log 2>&1

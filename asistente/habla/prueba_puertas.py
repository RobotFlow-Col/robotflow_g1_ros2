#!/usr/bin/env python3
"""M2.4 — PRUEBA DE FUEGO de la cadena de puertas: la misma frase, cayendo
puerta a puerta. Cada caída debe OÍRSE como un cambio de voz.

Uso:  prueba_puertas.py [romper]
  romper = lista separada por comas de claves a sabotear ANTES de arrancar:
           cartesia,gemini,deepgram  (la de kokoro no se rompe con clave:
           se rompe corriendo FUERA del venv, donde kokoro_onnx no existe)
"""

import os
import sys
import time
from pathlib import Path

romper = sys.argv[1].split(",") if len(sys.argv) > 1 else []
for nombre, var in (("cartesia", "CARTESIA_API_KEY"),
                    ("gemini", "GEMINI_API_KEY"),
                    ("deepgram", "DEEPGRAM_API_KEY")):
    if nombre in romper:
        os.environ[var] = "clave_rota_a_proposito"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.eventos import bus                   # noqa: E402
from asistente.habla.estados import Habla           # noqa: E402

t0 = time.time()
bus.suscribir("habla.estado", lambda t, d: print(
    "  [%5.2f s] estado → %s" % (time.time() - t0, d["estado"])))
bus.suscribir("habla.fallback", lambda t, d: print(
    "  [%5.2f s] 🔀 puerta caída: %s (%s)"
    % (time.time() - t0, d["desde"], d["motivo"][:80])))
bus.suscribir("habla.error", lambda t, d: print("  ❌", d["motivo"]))

print(f"rotas a propósito: {romper or 'ninguna'}")
h = Habla()
h.arrancar()
t0 = time.time()
h.decir("Probando la cadena de puertas del habla. ¿Qué voz me toca hoy?")
h.espera_fin(90)
time.sleep(12)                       # que suene entero (el aviso dura ~10 s)
h.cerrar()

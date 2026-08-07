#!/usr/bin/env python3
"""M4.1-bis — repetición legible de los actos 3, 4 y 6 (tras quitar el
gesto de "escuchando": la quietud digna manda)."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.eventos import bus                      # noqa: E402
from asistente.expresion.ejecutor import Ejecutor      # noqa: E402

bus.suscribir("expresion.gesto", lambda t, d: print(
    f"   🕺 gesto: {d['nombre']} ({d['origen']})"))
bus.suscribir("expresion.omitido", lambda t, d: print(
    f"   🚫 omitido: {d['gesto']} ({d['motivo']})"))

e = Ejecutor()
e.arrancar()

print("3) pensando RÁPIDO (0,8 s) → el robot debe quedarse QUIETO…")
bus.publicar("cerebro.estado", estado="pensando")
time.sleep(0.8)
bus.publicar("cerebro.estado", estado="escuchando")
time.sleep(4)
print("   (¿quieto? bien)")

print("4) pensando que SE ALARGA → ahora SÍ el gesto de pensar")
bus.publicar("cerebro.estado", estado="pensando")
time.sleep(3.0)
bus.publicar("cerebro.estado", estado="escuchando")
time.sleep(7)

print("6) lanzo vz_niveles (dos tiempos, largo)…")
e.simbolo("vz_niveles", offset_s=0.0)
time.sleep(4.0)          # que el gesto VIVA un poco antes de la tijera
print("   ✂️ ¡AHORA EL CORTE! — los brazos deben frenarse a MEDIO gesto")
bus.publicar("habla.estado", estado="interrumpido")
time.sleep(6)
print("fin")

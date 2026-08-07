#!/usr/bin/env python3
"""M2.2 — PRUEBA de decir() en vivo: Cartesia streaming → altavoz del robot.

Tres actos:
  1. decir() corto — medir el TTFB del motor y ver la partitura de palabras
  2. decir() largo + callar() a los 3 s — el corte de producción completo
     (stream de Cartesia cerrado + PlayStop), a mitad de palabra
  3. decir() encadenado — un decir() nuevo pisa al anterior (el turno manda)
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.eventos import bus                   # noqa: E402
from asistente.config import cargar                 # noqa: E402
from asistente.habla.estados import Habla           # noqa: E402

t0 = time.time()
bus.suscribir("habla.estado", lambda t, d: print(
    "  [%6.2f s] estado → %s" % (time.time() - t0, d["estado"])))
bus.suscribir("habla.palabra", lambda t, d: print(
    "  [%6.2f s]   📜 «%s» (%.2f-%.2f s)"
    % (time.time() - t0, d["palabra"], d["ini_s"], d["fin_s"])))
bus.suscribir("habla.error", lambda t, d: print("  ❌", d["motivo"]))

h = Habla()
h.arrancar()

print("\n── ACTO 1: decir() corto, con partitura ──")
t0 = time.time()
h.decir(f"Hola, soy {cargar().robot.nombre}. Ya hablo en vivo, "
        "sin ningún archivo de por medio.")
h.espera_fin(30)
time.sleep(4)                    # que suene el búfer del altavoz

print("\n── ACTO 2: decir() largo + callar() a los 3 s ──")
t0 = time.time()
h.decir("Voy a contar hasta diez muy despacio: uno, dos, tres, cuatro, cinco, "
        "seis, siete, ocho, nueve y diez. Y ahora la segunda parte, que no "
        "debería llegar a oírse nunca porque me van a interrumpir.")
time.sleep(3.0)
print("  [%6.2f s] ✂️  CALLAR" % (time.time() - t0))
h.callar()
time.sleep(2)

print("\n── ACTO 3: un decir() pisa al anterior ──")
t0 = time.time()
h.decir("Esta frase también va a ser pisada por la siguiente, seguro, seguro.")
time.sleep(2.0)
h.decir("¿Ves? El turno nuevo manda.")
h.espera_fin(30)
time.sleep(4)

h.cerrar()
print("\nfin — ¿qué se oyó?")

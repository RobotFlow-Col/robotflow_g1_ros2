#!/usr/bin/env python3
"""M4.1 — PRUEBA del ejecutor y la 4ª capa, con eventos SIMULADOS del bus.

Actos (el robot SE MUEVE):
  1. oido.no_entendi        → vz_mano_oido
  2. el mismo estado otra vez YA → debe OMITIRSE (enfriamiento)
  3. cerebro.pensando + respuesta rápida (0,8 s) → NO debe gesticular
  4. cerebro.pensando que se alarga (3 s)        → vz_pensar_corto
  5. símbolo a petición: high_five (con auto-release de fábrica)
  6. interrupción a mitad de un enseñado → StopCustomAction + quietud
     (se lanza vz_niveles —2 tiempos, largo— y al segundo se corta)
"""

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

print("1) no_entendi → mano al oído")
bus.publicar("oido.estado", estado="no_entendi")
time.sleep(8)

print("2) no_entendi otra vez YA → enfriamiento (nada)")
bus.publicar("oido.estado", estado="no_entendi")
time.sleep(3)

print("3) pensando + respuesta rápida → NO gesticula")
bus.publicar("cerebro.estado", estado="pensando")
time.sleep(0.8)
bus.publicar("cerebro.estado", estado="escuchando")
time.sleep(4)

print("4) pensando que SE ALARGA → gesto de pensar")
bus.publicar("cerebro.estado", estado="pensando")
time.sleep(3.0)
bus.publicar("cerebro.estado", estado="escuchando")
time.sleep(6)

print("5) símbolo a petición: high_five (vuelve solo a los 4 s)")
e.simbolo("high_five", offset_s=0.0)
time.sleep(10)

print("6) vz_niveles lanzado… y CORTADO al segundo (interrupción)")
e.simbolo("vz_niveles", offset_s=0.0)
time.sleep(2.5)
bus.publicar("habla.estado", estado="interrumpido")
time.sleep(5)

print("fin — ¿qué se vio?")

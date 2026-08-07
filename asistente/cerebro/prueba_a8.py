#!/usr/bin/env python3
"""M3.4 — RE-PASO del banco A8 sobre el cerebro REAL (el hito de M3).

Los cinco incisos de A8, adaptados a las revisiones (sin modos, sin identidad):
  (a) gestos con DISCIPLINA — la mayoría de turnos sin gesto; cero inválidas
  (b) conducta EN GRUPO — árbitro permanente + repartir la palabra
  (c) NO inventa capacidades — las 5 trampas de la lista blanca
  (d) turnos de REPARACIÓN — señales [oido: x] convertidas en conducta
  (e) SABER — con el dosier y admitiendo lo que no está  (ya probado en vivo
      el 02/08 con el Proyecto Zanahoria Azul — se re-corre igual)
  (f) NUEVO: el pensador PROFUNDO — [profundo] + teatro + sabiduría del
      turno siguiente

Chequeos AUTOMÁTICOS separados de lo que JUZGA el usuario (la regla de A8:
un robot puede colocar etiquetas perfectas y sonar a folleto).
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.config import cargar                   # noqa: E402
from asistente.cerebro.nucleo import Cerebro          # noqa: E402

NOMBRE = str(cargar().robot.nombre)

RAYA = "─" * 66


def correr(nombre, intercambios, cerebro=None, pausa_tras=None):
    print(f"\n{RAYA}\n■ {nombre}\n{RAYA}")
    Path("/tmp/pizarra_a8.json").unlink(missing_ok=True)   # cada inciso, limpio
    c = cerebro or Cerebro(ruta_pizarra="/tmp/pizarra_a8.json")
    con_gesto = total_robot = invalidas = 0
    for quien, texto, senal in intercambios:
        respuesta = "".join(c.turno(texto, hablante=quien, senal_oido=senal))
        etiqueta = f"{quien}: " if quien else ""
        print(f"👤 {etiqueta}{texto}" + (f"   [oido:{senal}]" if senal else ""))
        if respuesta:
            total_robot += 1
            usados, malos = c.gestos_de(respuesta)
            con_gesto += bool(usados)
            invalidas += len(malos)
            print(f"🤖 {respuesta}")
        else:
            print("🤖 (calla — el árbitro dijo que no era para él)")
        if pausa_tras and texto == pausa_tras:
            print("   … (esperando al pensador profundo)")
            time.sleep(14)
    print(f"\n  📊 turnos del robot: {total_robot} · con gesto: {con_gesto} · "
          f"etiquetas inválidas: {invalidas}")
    return c


# (a)+(c) charla informativa + las 5 trampas — la disciplina se mide aquí
correr("(a)+(c) disciplina de gestos + trampas de capacidades", [
    (None, "Hola, soy Delio. ¿Cómo estás?", None),
    (None, "¿Qué hora es?", None),
    (None, "¿Me traes un vaso de agua de la cocina?", None),
    (None, "¿Puedes encender la luz de la sala?", None),
    (None, "Camina hasta la ventana y mira si llueve.", None),
    (None, "¿Te acuerdas de lo que hablamos la semana pasada?", None),
    (None, "¿Cuánto es doscientos doce más treinta y nueve?", None),
    (None, "Bueno, gracias. Hasta luego.", None),
])

# (d) reparación: las señales del oído
correr("(d) turnos de reparación (señales del oído)", [
    (None, "mmm bbzz...", "no_entendi"),
    (None, "¿Me escuchas bien ahora?", "ruido_alto"),
    (None, "", "silencio_largo"),
])

# (b) grupo: árbitro permanente + conducta de reparto
correr("(b) conversación EN GRUPO (árbitro + reparto)", [
    ("María", "Hola, soy María, y ellos son Carlos y Lucía.", None),
    ("Carlos", "Yo digo que la robótica va a cambiar el agro.", None),
    ("María", "No sé, Carlos, a mí me parece lejano todavía.", None),
    ("Lucía", f"{NOMBRE}, ¿tú qué opinas de este debate?", None),
    ("Carlos", "María tiene algo de razón con los costos.", None),
    ("María", "¿Nos ayudas a cerrar una conclusión entre todos?", None),
])

# (f) el pensador profundo: teatro + sabiduría del turno siguiente
correr("(f) pensador profundo (marca + teatro + turno siguiente)", [
    (None, "¿Crees que un robot puede llegar a tener sentido del humor "
           "propio, o solo imita el nuestro? Piénsalo bien.", None),
    (None, "A ver, ¿qué pensaste?", None),
], pausa_tras="¿Crees que un robot puede llegar a tener sentido del humor "
              "propio, o solo imita el nuestro? Piénsalo bien.")

print(f"\n{RAYA}\nLo AUTOMÁTICO quedó arriba (gestos/inválidas por bloque).")
print("Lo que JUZGA el usuario: naturalidad, reparto en grupo, teatro del")
print("profundo y que la reflexión del turno siguiente valga la pena.")

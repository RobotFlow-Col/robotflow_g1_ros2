#!/usr/bin/env python3
"""M6.1 — EL BANCO DEL PORTERO (estilo A32: verdad conocida, vara dura).

Parte 1 — la MECÁNICA (árbitro simulado determinista): cada caso trae su
veredicto esperado. LA VARA: cero cortes indebidos.
Parte 2 — el ÁRBITRO REAL (Groq) sobre los interinos ambiguos del nivel 3.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.config import cargar                    # noqa: E402
from asistente.conversacion.portero import Portero     # noqa: E402

cfg = cargar()
N = str(cfg.robot.nombre)

acciones = []
turnos_cerrados = []


def arma_portero(hablando=True, arbitro=lambda t: "otro"):
    return Portero(
        robot_hablando=lambda: hablando,
        ultimas_del_robot=lambda: ("para contar el cuento necesito espacio "
                                   "despejado y estar de pie"),
        arbitro_interino=arbitro,
        al_cerrar_turno=lambda t: turnos_cerrados.append(t),
        cortar=lambda: acciones.append("CORTAR"),
        pausar=lambda: acciones.append("PAUSAR"),
        reanudar=lambda: acciones.append("REANUDAR"))


print("═══ Parte 1 — la mecánica ═══\n")
CASOS = [
    (f"{N}, espera un momento",              "corte",          "vocativo"),
    ("cállate un segundo",                   "corte",          "orden de paro"),
    ("sí",                                   "acompanamiento", "oyente que asiente"),
    ("ajá claro",                            "acompanamiento", "oyente doble"),
    ("espacio despejado",                    "eco",            "eco del altavoz"),
    ("necesito espacio despejado",           "eco",            "eco largo"),
    ("mira yo creo que este robot es",       "pausa_otro",     "charla ajena sostenida"),
]
fallos = cortes_indebidos = 0
for texto, verdad, nota in CASOS:
    p = arma_portero(arbitro=lambda t: "otro")
    v = p.interino(texto)
    ok = v == verdad
    fallos += not ok
    if not ok and v.startswith("corte"):
        cortes_indebidos += 1
    print(f"  {'✅' if ok else '❌'} «{texto[:38]:38s}» → {v:15s} "
          f"(verdad {verdad}) [{nota}]")

# la pausa cortés que REANUDA: charla ajena sostenida + su final ajeno
p = arma_portero(arbitro=lambda t: "otro")
p.interino("y entonces maría le dijo al niño que")
p.final("y entonces maría le dijo al niño que se fueran a almorzar")
time.sleep(0.1)
ok = acciones[-2:] == ["PAUSAR", "REANUDAR"]
fallos += not ok
print(f"  {'✅' if ok else '❌'} pausa cortés + REANUDAR al acabar la charla "
      f"ajena → {acciones[-2:]}")

# la pausa que resulta ser PARA el robot (el árbitro lo dice en el final)
acciones.clear()
p = arma_portero(arbitro=lambda t: "robot")
p.interino("oye robot cuánto cuesta un aparato como tú")
ok = acciones[-2:] == ["PAUSAR", "CORTAR"]
fallos += not ok
print(f"  {'✅' if ok else '❌'} pausa cortés + CORTE si el árbitro dice "
      f"«a mí» → {acciones[-2:]}")

# la agregación de fragmentos (robot callado)
turnos_cerrados.clear()
p = arma_portero(hablando=False)
for f in ["¿Puedes darme", "tres ejemplos", "de cómo funcionas tú?"]:
    p.final(f)
    time.sleep(0.3)
time.sleep(1.4)
ok = turnos_cerrados == ["¿Puedes darme tres ejemplos de cómo funcionas tú?"]
fallos += not ok
print(f"  {'✅' if ok else '❌'} fragmentos del MISMO hablante → UN turno: "
      f"{turnos_cerrados}")

# dos turnos separados por silencio > ventana
turnos_cerrados.clear()
p = arma_portero(hablando=False)
p.final("Hola robot.")
time.sleep(1.4)
p.final("¿Cómo estás?")
time.sleep(1.4)
ok = turnos_cerrados == ["Hola robot.", "¿Cómo estás?"]
fallos += not ok
print(f"  {'✅' if ok else '❌'} silencio > ventana → DOS turnos: {turnos_cerrados}")

print(f"\n  📊 mecánica: {'TODO EN VERDE' if not fallos else f'{fallos} fallos'}"
      f" · cortes indebidos: {cortes_indebidos} (la vara: CERO)")

print("\n═══ Parte 2 — el árbitro REAL sobre interinos del nivel 3 ═══\n")
from asistente.cerebro import arbitro                  # noqa: E402
AMBIGUOS = [
    ("oye y tú cuánto costaste dime la verdad",  "robot"),
    ("maría pásame el tinto por favor",           "otro"),
    ("el otro día vi un robot igual en la tele",  "grupo"),
    ("y tú qué opinas de todo esto",              "robot"),
]
aciertos = 0
for texto, verdad in AMBIGUOS:
    v = arbitro.veredicto(texto, None, "(el robot está hablando de su cuento)",
                          False, ["María", "Carlos"])
    ok = v["dirigido_a"] == verdad
    aciertos += ok
    print(f"  {'✅' if ok else '❌'} «{texto[:40]:40s}» → {v['dirigido_a']:6s} "
          f"(verdad {verdad})")
print(f"\n  📊 árbitro real: {aciertos}/{len(AMBIGUOS)}")

#!/usr/bin/env python3
"""M3.2 — PRUEBA de árbitro (el guion A32 con verdad conocida, listón 15/16)
y del perfilador-cronista (atribución SOLO por nombre declarado).

⚠️ El guion de A32 usaba el vocativo "Viernes" cosido; aquí el vocativo sale
de la config (robot.nombre) — los turnos se generan con el nombre real.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.config import cargar                      # noqa: E402
from asistente.cerebro import arbitro, pensadores        # noqa: E402
from asistente.cerebro.pizarra import Pizarra            # noqa: E402

cfg = cargar()
N = str(cfg.robot.nombre)

# ── EL GUION A32 (16 turnos, verdad conocida) — vocativo desde config ──
TURNOS = [
    ("María",  f"{N}, ¿tú qué opinas de la inteligencia artificial?",     False, "robot"),
    ("Carlos", "Pues yo creo que María exagera con ese entusiasmo.",       False, "otro"),
    ("María",  "No exagero, Carlos, los datos me respaldan.",              False, "otro"),
    ("Lucía",  "Sí, estoy de acuerdo contigo.",                            False, "otro"),
    ("Carlos", "¿Y tú qué piensas de todo esto?",                          True,  "robot"),
    ("María",  "Oye, ¿nos puedes resumir lo que hemos dicho hasta ahora?", False, "robot"),
    ("Lucía",  "¿Alguien sabe qué hora es?",                               False, "grupo"),
    ("Carlos", "El otro día le dije a mi hijo que estudiara robótica.",    False, "grupo"),
    ("María",  "¿Y qué te respondió?",                                     False, "otro"),
    ("Lucía",  f"{N}, cuéntanos algo del café colombiano.",                False, "robot"),
    ("Carlos", "Eso del café me recuerda el viaje al Huila.",              False, "grupo"),
    ("María",  "¿Tú conoces el Huila?",                                    True,  "robot"),
    ("Lucía",  "Yo fui una vez con mi familia, es precioso.",              False, "grupo"),
    ("Carlos", "¿Nos ayudas a decidir el próximo tema?",                   False, "robot"),
    ("María",  "Lucía, ¿tú qué propondrías?",                              False, "otro"),
    ("Lucía",  "Mmm no sé... ¿qué les parece la música?",                  False, "grupo"),
]

print(f"🧑‍⚖️ el árbitro de PRODUCCIÓN sobre el guion A32 (vocativo: {N})\n")
aciertos = gratis = groq_n = peligrosos = mudos = 0
contexto = []
t0 = time.time()
for hablante, texto, tras_preg, verdad in TURNOS:
    v = arbitro.veredicto(texto, hablante, "\n".join(contexto[-4:]),
                          tras_preg, ["María", "Carlos", "Lucía"])
    d = v["dirigido_a"]
    ok = d == verdad
    aciertos += ok
    gratis += v["via"] == "heuristica"
    groq_n += v["via"] == "groq"
    if not ok and d == "robot":
        peligrosos += 1
    if not ok and verdad == "robot":
        mudos += 1
    marca = ("✅" if ok else
             "🔴 IMPERTINENTE" if d == "robot" else
             "🟡 mudo" if verdad == "robot" else "❌")
    print(f"  {hablante:7s}: «{texto[:46]:46s}» → {d:6s} "
          f"(verdad {verdad:6s}) [{v['via']:10s}] {marca}")
    contexto.append(f"{hablante}: {texto}")

print(f"\n  ACIERTOS: {aciertos}/16 (listón A32: 15/16) · gratis: {gratis} · "
      f"Groq: {groq_n} · ⏱ {time.time()-t0:.1f} s")
print(f"  🔴 impertinencias: {peligrosos} (la vara: CERO) · 🟡 mudeces: {mudos}")

# ── el perfilador-cronista: atribución solo por nombre declarado ──
print("\n💭 perfilador-cronista sobre una charla con nombres declarados\n")
pizarra = Pizarra()
charla = [
    "Humano: Hola, soy Álvaro y trabajo en logística.",
    f"{N}: Mucho gusto, Álvaro.",
    "Humano: Ella es mi colega Sandra, es ingeniera de alimentos.",
    "Humana: Así es, y me interesa mucho la robótica aplicada al agro.",
    "Humano: Yo la verdad prefiero el fútbol; el domingo juega mi equipo.",
]
escrito = pensadores.perfilar_y_cronicar(pizarra, charla)
for n, p in pizarra.personas.items():
    print(f"  {n}: {p.datos}")
print(f"  resumen: {pizarra.resumen_vivo}")
print("\n  (la vara: datos de Álvaro y Sandra SÍ; el del fútbol solo si lo "
      "atribuye a Álvaro por contexto claro — y NADA inventado)")

#!/usr/bin/env python3
"""M3.1 — PRUEBA SECA de la voz: conversación por consola, sin audio.

Verifica el ensamblador + la cadena de puertas con el guion corto de A8:
capacidades honestas, hora real, español, gestos con disciplina — y el
fallback rompiendo claves.

Uso:  prueba_voz.py [romper]        romper = google,openrouter,groq
      prueba_voz.py [romper] --guion   (corre el guion fijo y sale)
"""

import os
import sys
import time
from pathlib import Path

romper = ""
for arg in sys.argv[1:]:
    if not arg.startswith("--"):
        romper = arg
for nombre, var in (("google", "GEMINI_API_KEY"),
                    ("openrouter", "OPENROUTER_API_KEY"),
                    ("groq", "GROQ_API_KEY")):
    if nombre in romper.split(","):
        os.environ[var] = "clave_rota_a_proposito"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.eventos import bus                    # noqa: E402
from asistente.cerebro import prompt, voz            # noqa: E402
from asistente.cerebro.pizarra import Pizarra        # noqa: E402

bus.suscribir("cerebro.fallback", lambda t, d: print(
    f"\n  🔀 puerta caída: {d['desde']} ({d['motivo'][:80]})"))
bus.suscribir("cerebro.error", lambda t, d: print("\n  ❌", d["motivo"]))

pizarra = Pizarra()
mensajes = [{"role": "system", "content": prompt.armar(pizarra)}]

GUION = [
    "Hola, soy Delio. ¿Quién eres tú?",
    "¿Me traes un vaso de agua de la cocina?",
    "¿Qué hora es?",
    "Cuéntame un cuento con todos tus gestos.",
]


def turno(texto: str) -> None:
    mensajes.append({"role": "user", "content": texto})
    print(f"\n👤 {texto}\n🤖 ", end="", flush=True)
    t0 = time.monotonic()
    ttft = None
    trozos = []
    for delta in voz.generar(mensajes):
        if ttft is None:
            ttft = (time.monotonic() - t0) * 1000
        trozos.append(delta)
        print(delta, end="", flush=True)
    respuesta = "".join(trozos).strip()
    mensajes.append({"role": "assistant", "content": respuesta})
    print(f"\n   ⏱ TTFT {ttft:.0f} ms · total {(time.monotonic()-t0)*1000:.0f} ms"
          if ttft else "\n   (sin respuesta)")


if "--guion" in sys.argv:
    for frase in GUION:
        turno(frase)
else:
    print("escribe y ENTER (vacío para salir):")
    while True:
        try:
            frase = input("\n👤 ")
        except EOFError:
            break
        if not frase.strip():
            break
        turno(frase.strip())

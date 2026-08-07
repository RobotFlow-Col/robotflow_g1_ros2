#!/usr/bin/env python3
"""Herramienta del panel: dice UNA frase por la cadena real y termina.
Uso: prueba_frase.py "texto"    (corre bajo el venv — ahí vive Kokoro)"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from asistente.habla.estados import Habla                    # noqa: E402

h = Habla()
h.arrancar()
h.decir(sys.argv[1] if len(sys.argv) > 1 else "Probando la voz del robot.")
h.espera_fin(60)
time.sleep(8)                    # que el búfer del altavoz termine de sonar
h.cerrar()

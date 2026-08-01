#!/usr/bin/env python3
"""HITO M0 — un módulo lee la config y reacciona a un cambio SIN reiniciar.

Se suscribe a habla.volumen y a expresion.cuentero_habilitado; al editar
config.yaml, imprime la reacción en caliente. Ctrl-C para salir.
"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from asistente.config import cargar, claves_presentes

cfg = cargar()
print(f"🤖 nombre del robot (de config, jamás cosido): {cfg.robot.nombre}")
print(f"🔊 volumen inicial: {cfg.habla.volumen}")
print(f"🎭 cuentero_habilitado: {cfg.expresion.cuentero_habilitado}")
print(f"🔑 claves en el entorno: {sum(claves_presentes().values())}/6 presentes")
print("── vigilando config.yaml (edítalo y guarda) ──")

def reacciona(ruta, viejo, nuevo):
    print(f"  ⚡ EN CALIENTE: {ruta}: {viejo} → {nuevo}")

cfg.al_cambiar("habla.volumen", reacciona)
cfg.al_cambiar("expresion.cuentero_habilitado", reacciona)
cfg.al_cambiar("robot.nombre", reacciona)

try:
    while True:
        time.sleep(0.5)
except KeyboardInterrupt:
    cfg.detener()

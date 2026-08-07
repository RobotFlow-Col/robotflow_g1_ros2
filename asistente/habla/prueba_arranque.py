#!/usr/bin/env python3
"""M2.3 — EL EXPERIMENTO DEL FLUJO PERPETUO (hipótesis nº1 contra el ~1 s).

Ficha 91: PlayStream tarda ~1 s FIJO en arrancar (búfer del servicio).
Hipótesis: manteniendo el stream vivo con silencio continuo, ese búfer se
paga UNA vez por sesión — y la frase real sale casi al instante.

Método (el de la ficha 91): el DJI graba el altavoz (no pasa por el AEC) y
la forma de onda da el instante audible. UNA grabación continua, TRES pitidos:

  A) stream FRÍO (sin perpetuo)      → esperado ~1 s de retardo
  B) perpetuo tras 4 s de silencio   → la hipótesis: MUCHO menos
  C) perpetuo, segundo pitido        → confirma que se sostiene

El retardo ABSOLUTO arrastra el pequeño desfase de arranque de arecord
(igual para los tres) — la COMPARACIÓN entre ellos es exacta.
"""

import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.config import cargar                 # noqa: E402
from asistente.habla.altavoz import Altavoz         # noqa: E402

cfg = cargar()
WAV = Path.home() / "asistente_v2" / "datos" / "m23_arranque.wav"

# el pitido: 880 Hz · 1,2 s · FUERTE (el 1º salió casi al suelo de ruido del DJI)
t = np.arange(int(16000 * 1.2)) / 16000.0
BEEP = (np.sin(2 * np.pi * 880 * t) * 26000).astype(np.int16).tobytes()

print("🎙️ grabando con el DJI (cronómetro acústico, ficha 91)…")
t_rec = time.time()
rec = subprocess.Popen(
    ["arecord", "-D", str(cfg.oido.dji_dispositivo), "-f", "S16_LE",
     "-r", "16000", "-c", "1", "-q", str(WAV)])

alta = Altavoz(perpetuo=False)
alta.arrancar()
time.sleep(2.0)

marcas = {}
print("A) pitido con stream FRÍO…")
marcas["A_frio"] = time.time()
alta.enviar(BEEP)
time.sleep(4.0)

print("   encendiendo el flujo perpetuo (4 s de silencio para pagar el búfer)…")
alta.flujo_perpetuo(True)
time.sleep(4.0)

print("B) pitido con el stream CALIENTE…")
marcas["B_caliente"] = time.time()
alta.enviar(BEEP)
time.sleep(4.0)

print("C) segundo pitido caliente…")
marcas["C_caliente2"] = time.time()
alta.enviar(BEEP)
time.sleep(4.0)

print("D) control: perpetuo APAGADO + corte → pitido frío otra vez…")
alta.flujo_perpetuo(False)
alta.callar()
time.sleep(2.0)
marcas["D_frio2"] = time.time()
alta.enviar(BEEP)
time.sleep(4.0)

rec.terminate(); rec.wait()
alta.cerrar()

import json
json.dump({k: v - t_rec for k, v in marcas.items()},
          open(WAV.with_suffix(".marcas.json"), "w"), indent=1)

# ── análisis: energía EN 880 Hz por ventana de 10 ms (Goertzel) ──
# El RMS a secas se disparó con ruido de sala en el 1er intento; el tono
# puro no se confunde con nada. Segmentación con huecos tolerantes (f.91).
import wave                                          # noqa: E402
with wave.open(str(WAV), "rb") as w:
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
x = x.astype(np.float64) / 32768.0
V = 160
n = len(x) // V
tr = x[:n * V].reshape(n, V)
c = 2 * np.cos(2 * np.pi * 880 / 16000.0)
def _goertzel(v):
    s1 = s2 = 0.0
    for m in v:
        s0 = m + c * s1 - s2
        s2, s1 = s1, s0
    return s1 * s1 + s2 * s2 - c * s1 * s2
e880 = np.array([_goertzel(v) for v in tr])
umbral = np.percentile(e880, 50) * 30 + e880.max() * 0.02

print("\n── resultados (retardo envío → tono audible; el desfase de arecord")
print("   es COMÚN a los cuatro — la comparación entre ellos es exacta) ──")
for nombre, t_envio in marcas.items():
    rel = t_envio - t_rec
    a = max(int((rel - 0.3) * 100), 0)
    b = min(int((rel + 3.5) * 100), n)
    encima = np.flatnonzero(e880[a:b] > umbral)
    if len(encima) < 5:
        print(f"  {nombre:12s}: ❌ tono no hallado en su ventana")
        continue
    retardo = (a + encima[0]) / 100.0 - rel
    print(f"  {nombre:12s}: {retardo*1000:6.0f} ms")
print(f"\n(grabación y marcas en {WAV.parent}/ por si hay que auditar)")

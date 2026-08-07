#!/usr/bin/env python3
"""M2.1 — PRUEBA del demonio del altavoz: streaming + corte a mitad de palabra.

Reproduce un WAV (16 kHz/mono/16 bits) empujándolo en trozos de 250 ms —como
lo hará el TTS en vivo— y a los `corte_s` segundos ordena callar(). Lo que
debe oírse: la voz muere A MITAD DE PALABRA (ficha 90, ahora por el camino
de producción).

Uso:  prueba_altavoz.py <fichero.wav> [corte_s=0 → sin corte] [perpetuo=0|1]
"""

import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.eventos import bus                       # noqa: E402
from asistente.habla.altavoz import Altavoz             # noqa: E402

wav_ruta = sys.argv[1]
corte_s = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
perpetuo = len(sys.argv) > 3 and sys.argv[3] == "1"

with wave.open(wav_ruta, "rb") as w:
    assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2), \
        "el WAV debe ser 16 kHz · mono · 16 bits"
    pcm = w.readframes(w.getnframes())
dur = len(pcm) / 32000.0
print(f"WAV: {dur:.1f} s · corte en t={corte_s or '—'} s · perpetuo={perpetuo}")

t0 = time.time()
bus.suscribir("habla.altavoz", lambda t, d: print(
    "  [%6.2f s] %s" % (time.time() - t0, d["evento"].upper())))

alta = Altavoz(perpetuo=perpetuo)
alta.arrancar()
t0 = time.time()

TROZO = 8000                                    # 250 ms — el ritmo del TTS en vivo
enviado = 0
while enviado < len(pcm):
    ahora = time.time() - t0
    if corte_s and ahora >= corte_s:
        print(f"  [{ahora:6.2f} s] ✂️  CALLAR (quedaban {(len(pcm)-enviado)/32000.0:.1f} s por enviar)")
        alta.callar()
        break
    alta.enviar(pcm[enviado:enviado + TROZO])
    enviado += TROZO
    time.sleep(0.25)

espera = 3.0 if corte_s else max(0.0, dur - (time.time() - t0)) + 2.5
time.sleep(espera)
alta.cerrar()
print("fin — ¿qué se oyó?")

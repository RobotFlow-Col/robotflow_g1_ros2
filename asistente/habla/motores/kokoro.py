#!/usr/bin/env python3
"""4ª puerta del habla: Kokoro LOCAL — la voz sin internet (ficha 95).

Salvado por el oído del usuario: em_alex/ef_dora aprobadas; 7,5 s de audio
en 3,3 s de CPU en la Jetson. Vive en el venv de pipecat (kokoro_onnx) —
la importación es PEREZOSA: si el proceso corre fuera del venv, esta puerta
falla limpia y la cadena sigue a los avisos.

Genera a 24 kHz → remuestreo a 16 kHz. La modulación es por VELOCIDAD
(ficha 95): velocidad "slowest".."fastest" → speed numérico.
"""

from __future__ import annotations

import audioop
from pathlib import Path

from asistente.config import cargar

cfg = cargar()

_kokoro = None                          # el modelo se carga UNA vez (tarda segundos)

VELOCIDADES = {"slowest": 0.7, "slow": 0.85, "normal": 1.0,
               "fast": 1.15, "fastest": 1.3}


def sintetizar(texto: str, voz_id: str | None = None, velocidad: str | None = None):
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro          # solo existe en el venv
        base = Path(str(cfg.rutas.kokoro)).expanduser()
        _kokoro = Kokoro(str(base / "kokoro-v1.0.onnx"),
                         str(base / "voices-v1.0.bin"))
    import numpy as np
    muestras, tasa = _kokoro.create(
        texto, voice=str(cfg.habla.kokoro_voz), lang="es",
        speed=VELOCIDADES.get(velocidad or "normal", 1.0))
    pcm = (np.clip(muestras, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
    if int(tasa) != int(cfg.habla.tasa_playstream_hz):
        pcm, _ = audioop.ratecv(pcm, 2, 1, int(tasa),
                                int(cfg.habla.tasa_playstream_hz), None)
    yield "pcm", pcm

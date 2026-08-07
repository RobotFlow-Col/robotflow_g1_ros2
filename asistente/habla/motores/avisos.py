#!/usr/bin/env python3
"""5ª y última puerta: el AVISO pregrabado (fichas 93/121).

Si hasta Kokoro falló, el robot no puede DECIR nada — pero puede avisar
que se quedó sin voz con un WAV pregenerado (16 kHz/mono/16b). El texto
pedido se ignora: esta puerta no habla, avisa. Los WAV viven en
rutas.avisos y se generan con la voz titular cuando HAY internet
(preordenado, no improvisado — el espíritu de la ficha 121).
"""

from __future__ import annotations

import wave
from pathlib import Path

from asistente.config import cargar

cfg = cargar()


def sintetizar(texto: str, voz_id: str | None = None, velocidad: str | None = None):
    ruta = Path(str(cfg.rutas.avisos)).expanduser() / "sin_voz.wav"
    with wave.open(str(ruta), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) \
            == (int(cfg.habla.tasa_playstream_hz), 1, 2)
        yield "pcm", w.readframes(w.getnframes())

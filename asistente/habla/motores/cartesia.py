#!/usr/bin/env python3
"""El motor TITULAR del habla: Cartesia sonic-3 en streaming (fichas 89-91).

Receta VERIFICADA (A9/A13bis): POST /tts/sse con salida raw pcm_s16le a
16000 Hz — el formato EXACTO de PlayStream, sin remuestrear — y
`add_timestamps` para la partitura de palabra (la regla de medir de la
coreografía, ficha 84).

Generador: produce eventos según llegan del stream —
  ("pcm", bytes)                          audio listo para el altavoz
  ("palabras", [(palabra, ini_s, fin_s)]) timestamps de palabra
El que llama corta cuando quiere cerrando el generador (callar()).
"""

from __future__ import annotations

import base64
import json
import os

import requests

from asistente.config import cargar

cfg = cargar()

URL = "https://api.cartesia.ai/tts/sse"
VERSION = "2025-04-16"


def sintetizar(texto: str, voz_id: str | None = None, velocidad: str | None = None):
    clave = os.environ.get("CARTESIA_API_KEY")
    if not clave:
        raise RuntimeError("falta CARTESIA_API_KEY en el entorno")
    if voz_id is None:
        from asistente.habla.elenco import voz_id as _resolver
        voz_id = _resolver(str(cfg.habla.voz))

    cuerpo = {
        "model_id": str(cfg.habla.motores.cartesia.modelo),
        "transcript": texto,
        "language": "es",
        "voice": {"mode": "id", "id": voz_id},
        "add_timestamps": True,
        "output_format": {"container": "raw", "encoding": "pcm_s16le",
                          "sample_rate": int(cfg.habla.tasa_playstream_hz)},
    }
    if velocidad:                       # modulación por VELOCIDAD (ficha 95)
        cuerpo["speed"] = velocidad

    r = requests.post(URL, json=cuerpo, stream=True, timeout=(5, 15), headers={
        "X-API-Key": clave, "Cartesia-Version": VERSION,
        "Content-Type": "application/json"})
    r.raise_for_status()
    try:
        for linea in r.iter_lines():
            if not linea or not linea.startswith(b"data: "):
                continue
            try:
                obj = json.loads(linea[6:])
            except json.JSONDecodeError:
                continue
            if obj.get("data"):
                yield "pcm", base64.b64decode(obj["data"])
            wt = obj.get("word_timestamps")
            if wt and wt.get("words"):
                yield "palabras", list(zip(wt["words"], wt["start"], wt["end"]))
    finally:
        r.close()                       # callar(): el corte cierra el stream

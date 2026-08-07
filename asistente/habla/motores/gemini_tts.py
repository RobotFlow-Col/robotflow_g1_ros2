#!/usr/bin/env python3
"""2ª puerta del habla: Gemini TTS en streaming (receta A9, ficha 89).

Líder de calidad de la 1ª tanda (juicio del usuario) y PASARELA INDEPENDIENTE
de Cartesia/Deepgram. Entrega PCM a 24 kHz → se remuestrea a 16 kHz al vuelo
(audioop con estado entre trozos). Sin timestamps de palabra (vara 3): los
gestos finos usan el estimador silábico cuando toque (M4).
"""

from __future__ import annotations

import audioop
import base64
import json
import os

import requests

from asistente.config import cargar

cfg = cargar()

TASA_GEMINI = 24000


def sintetizar(texto: str, voz_id: str | None = None, velocidad: str | None = None):
    clave = os.environ.get("GEMINI_API_KEY")
    if not clave:
        raise RuntimeError("falta GEMINI_API_KEY en el entorno")
    modelo = str(cfg.habla.motores.gemini.modelo)
    voz = str(cfg.habla.motores.gemini.voz)

    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{modelo}:streamGenerateContent?alt=sse")
    cuerpo = {
        "contents": [{"parts": [{"text": texto}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig":
                             {"prebuiltVoiceConfig": {"voiceName": voz}}},
        },
    }
    r = requests.post(url, json=cuerpo, stream=True, timeout=(5, 15),
                      headers={"x-goog-api-key": clave})
    r.raise_for_status()
    estado = None                        # el remuestreador conserva fase entre trozos
    try:
        for linea in r.iter_lines():
            if not linea or not linea.startswith(b"data: "):
                continue
            try:
                partes = json.loads(linea[6:])["candidates"][0]["content"]["parts"]
            except (KeyError, IndexError, json.JSONDecodeError):
                continue
            for p in partes:
                dato = p.get("inlineData", {}).get("data")
                if dato:
                    pcm24 = base64.b64decode(dato)
                    pcm16, estado = audioop.ratecv(
                        pcm24, 2, 1, TASA_GEMINI,
                        int(cfg.habla.tasa_playstream_hz), estado)
                    yield "pcm", pcm16
    finally:
        r.close()

#!/usr/bin/env python3
"""M3 — LA VOZ: la única cámara con salida al usuario (dosier §1, ficha 88).

Streaming por la CADENA DE PUERTAS del cerebro (ficha 87 + la regla 142):
  google_directo (583 ms TTFT) → openrouter (mismo modelo, otra pasarela)
  → groq_directo (llama, 368 ms) → None (el que llama avisa por el habla)

La regla de M1/M2 aplicada al LLM: una puerta cae por excepción O por
generador MUDO (ni un token), con timeout de LECTURA entre tokens — el
proveedor que acepta y se cuelga no sobrevive al vigilante (trampa 6 del
dosier, ficha 142).

Todas las pasarelas hablan el dialecto OpenAI (receta A6/A7/A8 verificada);
solo cambian URL, clave y modelo — por eso una sola función de streaming.
"""

from __future__ import annotations

import json
import os

import requests

from asistente.config import cargar
from asistente.eventos import bus

cfg = cargar()

PASARELAS = {
    "google_directo": ("https://generativelanguage.googleapis.com/v1beta/openai"
                       "/chat/completions", "GEMINI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions",
                   "OPENROUTER_API_KEY"),
    "groq_directo": ("https://api.groq.com/openai/v1/chat/completions",
                     "GROQ_API_KEY"),
}


def _stream(proveedor: str, modelo: str, mensajes: list, max_tokens: int):
    url, var = PASARELAS[proveedor]
    clave = os.environ.get(var)
    if not clave:
        raise RuntimeError(f"falta {var} en el entorno")
    r = requests.post(
        url, headers={"Authorization": f"Bearer {clave}"},
        json={"model": modelo, "messages": mensajes, "stream": True,
              "max_tokens": max_tokens, "temperature": 0.7},
        stream=True, timeout=(5, 15))
    r.raise_for_status()
    try:
        for linea in r.iter_lines():
            if not linea or not linea.startswith(b"data: "):
                continue
            dato = linea[6:]
            if dato == b"[DONE]":
                break
            try:
                delta = json.loads(dato)["choices"][0]["delta"].get("content", "")
            except (KeyError, IndexError, json.JSONDecodeError):
                continue
            if delta:
                yield delta
    finally:
        r.close()


def generar(mensajes: list, max_tokens: int = 300):
    """Genera la réplica en streaming por la cadena. Produce trozos de texto.
    Si TODAS las puertas caen, produce nada y publica cerebro.error — el que
    llama decide el aviso local (el habla ya tiene el suyo)."""
    puertas = [(str(cfg.cerebro.voz.titular.proveedor),
                str(cfg.cerebro.voz.titular.modelo))]
    puertas += [(str(p["proveedor"]), str(p["modelo"]))
                for p in cfg.cerebro.voz.puertas]

    for proveedor, modelo in puertas:
        produjo = False
        try:
            for delta in _stream(proveedor, modelo, mensajes, max_tokens):
                produjo = True
                yield delta
            if produjo:
                return
            motivo = "mudo"                       # aceptó y no entregó NADA
        except Exception as e:                    # noqa: BLE001
            if produjo:
                # murió a MITAD de réplica: no se repite con otra puerta
                # (dos medias réplicas confunden más que una corta) — se
                # remata el turno y el fallback queda armado para el próximo
                bus.publicar("cerebro.fallback", desde=proveedor,
                             motivo=f"a mitad: {str(e)[:80]}")
                return
            motivo = str(e)[:120]
        bus.publicar("cerebro.fallback", desde=proveedor, motivo=motivo)
    bus.publicar("cerebro.error", motivo="TODAS las puertas de la voz cayeron")

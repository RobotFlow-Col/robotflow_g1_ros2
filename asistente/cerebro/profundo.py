#!/usr/bin/env python3
"""M3 — EL PENSADOR PROFUNDO: el especialista episódico (dosier §3quinquies).

Los razonadores que suspendieron A6 por lentos son PERFECTOS aquí: su defecto
era de latencia, no de inteligencia. Entra BAJO DEMANDA (la voz lo invoca con
la marca [profundo]), tarda lo que tarde (5-20 s, enmascarado por teatro), y
ESCRIBE A LA PIZARRA — jamás habla: la personalidad vive solo en la voz.

La sabiduría del turno siguiente: su reflexión llega a la pizarra y la voz la
usa en su próxima intervención — como los buenos conversadores, que llegan
una réplica tarde con la idea buena.
"""

from __future__ import annotations

import os

import requests

import json
import time
from pathlib import Path

from asistente.config import cargar
from asistente.eventos import bus
from asistente.cerebro.pizarra import Pizarra

cfg = cargar()

URL = "https://openrouter.ai/api/v1/chat/completions"
USO = Path.home() / "asistente_v2" / "datos" / "profundo_uso.json"


def _uso_permitido() -> bool:
    """🔒 La contención de gasto (petición del usuario, 02/08): el registro
    de invocaciones persiste a disco; pasado el tope, el profundo NO entra
    y la voz responde igual — solo que sin la reflexión."""
    ahora = time.time()
    marcas = []
    if USO.exists():
        marcas = [t for t in json.loads(USO.read_text()) if ahora - t < 86400]
    hora = sum(1 for t in marcas if ahora - t < 3600)
    if (hora >= int(cfg.cerebro.profundo.tope_por_hora)
            or len(marcas) >= int(cfg.cerebro.profundo.tope_por_dia)):
        bus.publicar("cerebro.profundo_contenido",
                     motivo=f"tope alcanzado ({hora}/h, {len(marcas)}/día)")
        return False
    marcas.append(ahora)
    USO.parent.mkdir(parents=True, exist_ok=True)
    USO.write_text(json.dumps(marcas))
    return True


def reflexionar(pregunta: str, pizarra: Pizarra, contexto: str = "") -> str:
    clave = os.environ.get("OPENROUTER_API_KEY")
    if not clave:
        raise RuntimeError("falta OPENROUTER_API_KEY")
    if not _uso_permitido():
        pizarra.reflexion = ""
        return ""
    r = requests.post(
        URL, headers={"Authorization": f"Bearer {clave}"},
        json={"model": str(cfg.cerebro.profundo.modelo),
              "max_tokens": 500,
              "messages": [{"role": "user", "content": (
                  "Eres el pensador profundo de un robot conversacional. Tu "
                  "reflexión NO se lee en voz alta: es material interno para "
                  "que la voz del robot responda mejor en su siguiente turno.\n"
                  "Piensa a fondo la pregunta y devuelve una reflexión CORTA y "
                  "sustanciosa (4-6 frases, en español): la idea central, un "
                  "matiz que un contestador rápido pasaría por alto, y si hay "
                  "honestidad que guardar (límites de lo que se sabe), dilo.\n"
                  + (f"Contexto de la conversación:\n{contexto}\n" if contexto else "")
                  + f"\nLA PREGUNTA: {pregunta}")}]},
        timeout=(5, 60))
    r.raise_for_status()
    texto = r.json()["choices"][0]["message"]["content"].strip()
    pizarra.reflexion = texto
    pizarra.guardar()
    return texto

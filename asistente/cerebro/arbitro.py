#!/usr/bin/env python3
"""M3 — EL ÁRBITRO: conducta PERMANENTE con varias voces (fichas 100 → 141).

Ya no es "el pensador del modo reunión" — los modos murieron. Cuando hay más
de una voz alrededor, cada turno ajeno pasa por la escalera (A32: 15/16):

  1) Heurísticas GRATIS: vocativo (el nombre del robot, de config — jamás
     cosido) · turno inmediato tras pregunta directa del robot
  2) Clasificador Groq (368 ms, temperature 0) para los ambiguos
  3) Duda o fallo → CONTENCIÓN: callar ES el veredicto (jamás impertinente)

Sus señales nunca dependieron de biometría (por eso sobrevivió a la ficha
140): vocativo, estructura de turnos, contenido. El `hablante` es opcional —
si nadie se ha presentado, clasifica igual.

NUNCA el modelo profundo: esto es un reflejo de ~1 s, no una meditación.
"""

from __future__ import annotations

import json
import os
import re

import requests

from asistente.config import cargar

cfg = cargar()

URL = "https://api.groq.com/openai/v1/chat/completions"


def heuristica(texto: str, tras_pregunta_robot: bool) -> str | None:
    """Peldaño 1: los casos claros, gratis."""
    if re.search(rf"\b{re.escape(str(cfg.robot.nombre).lower())}\b", texto.lower()):
        return "robot"
    if tras_pregunta_robot:
        return "robot"
    return None


def _clasificar_llm(texto: str, hablante: str | None, contexto: str,
                    presentes: list[str]) -> str:
    clave = os.environ.get("GROQ_API_KEY")
    if not clave:
        raise RuntimeError("falta GROQ_API_KEY")
    quien = hablante or "alguien"
    gente = (" Personas presentes: " + ", ".join(presentes) + "."
             if presentes else "")
    prompt = (
        f"Eres el árbitro de turnos de un robot conversacional llamado "
        f"{cfg.robot.nombre} que participa en una conversación con varias "
        f"personas.{gente} Clasifica a quién va dirigido el turno.\n"
        'Responde SOLO un JSON: {"dirigido_a": "robot"|"grupo"|"otro"}\n'
        f'- "robot": se dirigen a {cfg.robot.nombre} (aunque no lo nombren: '
        "peticiones al asistente, segunda persona hacia él)\n"
        '- "otro": se dirigen a OTRA persona concreta — también cuando '
        "REPLICAN o rebaten lo que esa persona acaba de decir aunque no la "
        "nombren, o cuando comentan algo DE una persona presente\n"
        '- "grupo": hablan al aire o entre todos — compartir una experiencia '
        "propia al hilo del tema, sin replicar a nadie en concreto, es "
        '"grupo"\n'
        f"Contexto reciente:\n{contexto or '(inicio)'}\n"
        f"TURNO A CLASIFICAR — {quien}: «{texto}»")
    r = requests.post(URL, headers={"Authorization": f"Bearer {clave}"},
                      json={"model": str(cfg.cerebro.pensadores.modelo),
                            "temperature": 0, "max_tokens": 30,
                            "messages": [{"role": "user", "content": prompt}]},
                      timeout=(5, 10))
    r.raise_for_status()
    txt = r.json()["choices"][0]["message"]["content"]
    m = re.search(r'"dirigido_a"\s*:\s*"(\w+)"', txt)
    if not m or m.group(1) not in ("robot", "grupo", "otro"):
        raise ValueError("veredicto ilegible")
    return m.group(1)


def veredicto(texto: str, hablante: str | None = None, contexto: str = "",
              tras_pregunta_robot: bool = False,
              presentes: list[str] | None = None) -> dict:
    """La escalera completa. Devuelve {dirigido_a, puedo_intervenir, via}."""
    d = heuristica(texto, tras_pregunta_robot)
    via = "heuristica"
    if d is None:
        try:
            d = _clasificar_llm(texto, hablante, contexto, presentes or [])
            via = "groq"
        except Exception:                     # noqa: BLE001 — duda → contención
            d, via = "grupo", "contencion"
    return {"dirigido_a": d,
            "puedo_intervenir": d == "robot" or (d == "grupo" and via != "contencion"),
            "via": via}

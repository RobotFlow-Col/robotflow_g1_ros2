#!/usr/bin/env python3
"""M3 — LOS PENSADORES RÁPIDOS: escriben a la pizarra, JAMÁS hablan.

Perfilador + cronista van en UNA llamada combinada y espaciada (precisión 2
del dosier: 6 papeles ≠ 6 llamadas — un turno humano típico dispara 0-2).

⛔ Sin identidad por voz (ficha 140): el perfilador atribuye por NOMBRES
DECLARADOS en la conversación ("soy Álvaro") o por contexto inequívoco.
Si no sabe de quién es el dato, NO lo atribuye — mejor pizarra pobre que
pizarra equivocada.

El documentalista (paquetes grandes) llega con la biblioteca (M3.3).
"""

from __future__ import annotations

import json
import os
import re

import requests

from asistente.config import cargar
from asistente.cerebro.pizarra import Pizarra

cfg = cargar()

URL = "https://api.groq.com/openai/v1/chat/completions"


def perfilar_y_cronicar(pizarra: Pizarra, turnos_recientes: list[str]) -> dict:
    """UNA llamada: extrae datos personales (solo con nombre claro) y
    actualiza el resumen vivo. Escribe en la pizarra y devuelve lo escrito."""
    clave = os.environ.get("GROQ_API_KEY")
    if not clave:
        raise RuntimeError("falta GROQ_API_KEY")
    conocidos = list(pizarra.personas)
    prompt = (
        "Eres un tomador de notas SILENCIOSO de la conversación de un robot "
        "asistente. NO conversas: extraes datos.\n"
        "Del fragmento reciente, devuelve SOLO este JSON:\n"
        '{"personas": [{"nombre": "...", "dato": "..."}], "resumen": "..."}\n'
        "REGLAS DURAS:\n"
        "- Un dato personal útil y CORTO (oficio, interés, hecho declarado) "
        "por persona, y SOLO si el nombre de quien lo dice está claro en el "
        "propio fragmento (se presentó o alguien lo nombró al hablarle). "
        "Si no hay nombre claro: NO lo incluyas.\n"
        "- JAMÁS inventes ni deduzcas datos que no estén dichos.\n"
        "- El resumen: 1-2 frases, qué se está conversando, en español.\n"
        + (f"Personas ya conocidas: {', '.join(conocidos)}.\n" if conocidos else "")
        + "Fragmento:\n" + "\n".join(turnos_recientes))
    r = requests.post(URL, headers={"Authorization": f"Bearer {clave}"},
                      json={"model": str(cfg.cerebro.pensadores.modelo),
                            "temperature": 0, "max_tokens": 200,
                            "messages": [{"role": "user", "content": prompt}]},
                      timeout=(5, 10))
    r.raise_for_status()
    txt = r.json()["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return {}
    dato = json.loads(m.group(0))
    for p in dato.get("personas", []):
        nombre, valor = str(p.get("nombre", "")).strip(), str(p.get("dato", "")).strip()
        if nombre and valor:
            persona = pizarra.persona(nombre)
            if valor not in persona.datos:
                persona.datos.append(valor)
    if dato.get("resumen"):
        pizarra.resumen_vivo = str(dato["resumen"]).strip()
    pizarra.guardar()
    return dato

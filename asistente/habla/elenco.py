#!/usr/bin/env python3
"""El resolvedor del ELENCO: de un nombre humano a la voz del catálogo.

El botón «actualizar el elenco desde Cartesia» reescribe voces_disponibles
con los nombres COMPLETOS de la API («Agustin - Clear Storyteller»), pero la
config habla de personas («Agustin»). Este resolvedor acepta ambos: clave
exacta → empieza-por → contiene. Así un refresco del catálogo no rompe al
cuentero (nos pasó el 02/08: KeyError Agustin con el ensayo recién nacido).
"""

from __future__ import annotations

from asistente.config import cargar

cfg = cargar()


def voz_id(nombre: str) -> str:
    voces = {str(k): str(v)
             for k, v in cfg.habla.voces_disponibles.como_dict().items()}
    if nombre in voces:
        return voces[nombre]
    bajo = nombre.strip().lower()
    for k, v in voces.items():
        if k.lower().startswith(bajo):
            return v
    for k, v in voces.items():
        if bajo in k.lower():
            return v
    raise RuntimeError(
        f"la voz «{nombre}» no está en el elenco; disponibles: "
        + ", ".join(sorted(voces)))

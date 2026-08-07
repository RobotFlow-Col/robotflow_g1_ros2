#!/usr/bin/env python3
"""M3 — EstadoCerebro: las señales observables del cerebro (ficha 83).

La regla consagrada: TODA fase exporta sus estados; la expresión los consume
(la 4ª capa de gestos la dispara el SISTEMA, no el LLM — estados_a_gestos).

  escuchando      reposo activo — el estado por defecto
  pensando        la voz aún no devuelve el primer token (TTFT)
  tarea_compleja  el pensador profundo trabaja detrás (teatro legítimo)
  duda            frontera del saber — se DICE, no se tapa inventando
  recuperandose   fallback del LLM en curso
"""

from __future__ import annotations

import enum

from asistente.eventos import bus


class EstadoCerebro(enum.Enum):
    ESCUCHANDO = "escuchando"
    PENSANDO = "pensando"
    TAREA_COMPLEJA = "tarea_compleja"
    DUDA = "duda"
    RECUPERANDOSE = "recuperandose"


def publicar(estado: EstadoCerebro) -> None:
    bus.publicar("cerebro.estado", estado=estado.value)

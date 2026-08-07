#!/usr/bin/env python3
"""M4.2 — EL COREÓGRAFO: de las etiquetas del cerebro a gestos EN SU PALABRA.

La regla de medir es la partitura (ficha 84): Cartesia entrega el instante de
cada palabra, así que un gesto etiquetado se dispara cuando SUENA la palabra
que acompaña — no al tanteo. La escalera de precisión (ficha 128):

  1. CON partitura (titular): gesto en el instante real de su palabra
     (compas_arranque + ini_s de la palabra que sigue a la etiqueta)
  2. SIN partitura (suplentes: Gemini/Kokoro/aviso): el offset por gesto de
     config — el plan se libera al acabar la síntesis sin palabras vistas

Y la salvaguarda de los estructurados: si la etiqueta no precede a texto
localizable, el gesto NO va (un enumerar desalineado se lee peor que nada).

Uso (la capa de conversación):
    coreografo.arrancar(ejecutor)
    coreografo.decir_con_gestos(habla, respuesta_del_cerebro)
"""

from __future__ import annotations

import re
import threading
import time

from asistente.config import cargar
from asistente.eventos import bus

cfg = cargar()

ETIQUETA = re.compile(r"\[gesto:([a-z_0-9]+)\]")


class Coreografo:
    def __init__(self):
        self._candado = threading.Lock()
        self._plan: list[dict] = []          # [{gesto, indice_palabra}]
        self._t_decir = 0.0
        self._contadas = 0
        self._hubo_partitura = False
        self._ejecutor = None

    def arrancar(self, ejecutor) -> None:
        self._ejecutor = ejecutor
        bus.suscribir("habla.palabra", self._al_llegar_palabra)
        bus.suscribir("habla.estado", self._al_estado_habla)

    # ── la entrada: el texto etiquetado del cerebro ──────────────────
    def decir_con_gestos(self, habla, respuesta: str,
                         voz_id: str | None = None) -> str:
        """Separa etiquetas, arma el plan (gesto → índice de la palabra que
        lo sigue) y lanza el decir(). Devuelve el texto limpio."""
        plan = []
        limpio_partes = []
        indice = 0
        ultimo_fin = 0
        for m in ETIQUETA.finditer(respuesta):
            antes = respuesta[ultimo_fin:m.start()]
            indice += len(antes.split())
            limpio_partes.append(antes)
            plan.append({"gesto": m.group(1), "indice": indice})
            ultimo_fin = m.end()
        limpio_partes.append(respuesta[ultimo_fin:])
        limpio = " ".join("".join(limpio_partes).split())

        with self._candado:
            self._plan = plan
            self._contadas = 0
            self._hubo_partitura = False
            self._t_decir = time.time()
        habla.decir(limpio, voz_id=voz_id)
        return limpio

    def liberar_sin_partitura(self) -> None:
        """La síntesis acabó sin palabras (suplente sin timestamps): los
        gestos pendientes salen por el offset de config (escalón 2)."""
        with self._candado:
            if self._hubo_partitura or not self._plan:
                self._plan = []
                return
            pendientes, self._plan = self._plan, []
        for p in pendientes:
            self._ejecutor.simbolo(p["gesto"])

    # ── la partitura, según llega ─────────────────────────────────────
    def _al_llegar_palabra(self, _, d) -> None:
        with self._candado:
            self._hubo_partitura = True
            self._contadas += 1
            listos = [p for p in self._plan if p["indice"] < self._contadas]
            if not listos:
                return
            self._plan = [p for p in self._plan if p["indice"] >= self._contadas]
            t_decir = self._t_decir
        for p in listos:
            # la palabra sonará en: t_decir + arranque + ini_s
            objetivo = (t_decir + float(cfg.expresion.compas_arranque_s)
                        + float(d["ini_s"]))
            retardo = max(0.0, objetivo - time.time())

            def _programado(g=p["gesto"], r=retardo):
                time.sleep(r)
                self._ejecutor.simbolo(g, offset_s=-float(
                    cfg.expresion.compas_arranque_s))  # ya contamos el arranque

            threading.Thread(target=_programado, daemon=True).start()

    def _al_estado_habla(self, _, d) -> None:
        if d["estado"] == "interrumpido":
            with self._candado:
                self._plan = []              # lo no dicho no se gesticula

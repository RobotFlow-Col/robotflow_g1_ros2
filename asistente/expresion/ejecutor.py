#!/usr/bin/env python3
"""M4.1 — EL EJECUTOR de la expresión: el único dueño del cuerpo en producción.

Dos entradas, un cuerpo:
  · LA 4ª CAPA (perceptiva): los estados del sistema — oido.estado y
    cerebro.estado — disparan gestos de config (estados_a_gestos). El LLM
    no interviene: el SISTEMA gesticula su percepción (fichas 79/83).
  · LOS SÍMBOLOS: las etiquetas [gesto:x] de la voz — simbolo() las ejecuta
    con su offset (voz primero, ficha 128). Sobrios espontáneos; de fábrica
    a petición (con su auto-release, ficha 93).

Políticas (el dosier de expresión, hecho código):
  · UN gesto a la vez — si el cuerpo está ocupado, el perceptivo SE PIERDE
    (un gesto tardío miente); el símbolo reintenta un poco (viene del LLM)
  · ENFRIAMIENTO por estado: "escuchando" no puede ametrallar
  · "pensando" solo gesticula si el pensar SE ALARGA (config): con el TTFT
    normal (~1 s) el gesto llegaría con la respuesta ya sonando
  · INTERRUPCIÓN (contrato ficha 107): al llegar habla.interrumpido —
    ni un gesto nuevo + StopCustomAction al enseñado en curso + quietud;
    el residuo de 1-3 s es humanamente plausible

Publica: expresion.gesto {nombre, origen} · expresion.omitido {motivo}
"""

from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

from asistente.config import cargar
from asistente.eventos import bus
from asistente.expresion import gestos

cfg = cargar()


class Ejecutor:
    def __init__(self):
        self._ocupado = threading.Lock()
        self._ultimo_por_estado: dict[str, float] = {}
        self._sin_gestos_hasta = 0.0        # tras una interrupción
        self._ultimo_simbolo = 0.0          # enfriamiento de los sobrios espontáneos
        self._pensando_desde: float | None = None
        self._generacion_pensar = 0

    # ── ciclo de vida ────────────────────────────────────────────────
    def arrancar(self) -> None:
        bus.suscribir("cerebro.estado", self._al_estado_cerebro)
        bus.suscribir("oido.estado", self._al_estado_oido)
        bus.suscribir("habla.estado", self._al_estado_habla)

    # ── los SÍMBOLOS del LLM (los llama la capa de conversación) ────
    def simbolo(self, nombre: str, offset_s: float | None = None) -> None:
        """Voz primero: espera compas_arranque + offset del gesto y dispara."""
        if offset_s is None:
            offsets = cfg.expresion.offsets_s
            try:
                offset_s = float(offsets[nombre])
            except Exception:                # noqa: BLE001
                offset_s = float(offsets["defecto"])
        espera = float(cfg.expresion.compas_arranque_s) + offset_s

        # solo la fábrica NO-conversacional queda exenta del enfriamiento
        # (a petición explícita); los 8 aptos espontáneos se enfrían como
        # los vz_ — que la promoción no reabra el 'sin control' (ficha 106)
        conversacionales = {str(n) for n in cfg.expresion.fabrica_conversacional}
        es_a_peticion = (nombre in {str(n) for n
                                    in cfg.expresion.fabrica.como_dict()}
                         and nombre not in conversacionales)

        def _lanzar():
            time.sleep(espera)
            if time.time() < self._sin_gestos_hasta:
                bus.publicar("expresion.omitido", gesto=nombre,
                             motivo="interrumpido")
                return
            # 02/08: gesto en cada réplica = "sin control" — los sobrios
            # espontáneos se enfrían; los de fábrica (a petición) no
            if not es_a_peticion:
                if time.time() - self._ultimo_simbolo < float(
                        cfg.expresion.enfriamiento_simbolos_s):
                    bus.publicar("expresion.omitido", gesto=nombre,
                                 motivo="enfriamiento")
                    return
                self._ultimo_simbolo = time.time()
            self._ejecutar(nombre, origen="simbolo", reintentos=3)

        threading.Thread(target=_lanzar, daemon=True).start()

    # ── LA 4ª CAPA: el sistema gesticula su percepción ───────────────
    def _al_estado_cerebro(self, _, d) -> None:
        estado = d["estado"]
        if estado == "pensando":
            # solo si el pensar SE ALARGA (si no, el gesto llega tarde)
            self._generacion_pensar += 1
            gen = self._generacion_pensar

            def _si_se_alarga():
                time.sleep(float(cfg.expresion.pensando_tras_s))
                if gen == self._generacion_pensar:
                    self._perceptivo("pensando")

            self._pensando_desde = time.time()
            threading.Thread(target=_si_se_alarga, daemon=True).start()
            return
        self._generacion_pensar += 1        # cualquier otro estado lo cancela
        self._perceptivo(estado)

    def _al_estado_oido(self, _, d) -> None:
        self._perceptivo(d["estado"])

    def _al_estado_habla(self, _, d) -> None:
        if d["estado"] == "sintetizando":
            self._sin_gestos_hasta = 0.0     # habla nueva = la quietud se levanta
            return
        if d["estado"] == "interrumpido":
            # el contrato de la ficha 107: quietud + frenar el enseñado
            self._sin_gestos_hasta = time.time() + float(
                cfg.expresion.quietud_tras_corte_s)
            threading.Thread(target=self._frenar, daemon=True).start()

    def _perceptivo(self, estado: str) -> None:
        try:
            nombre = str(cfg.expresion.estados_a_gestos[estado])
        except Exception:                    # noqa: BLE001 — estado sin gesto
            return
        ahora = time.time()
        if ahora < self._sin_gestos_hasta:
            return
        if ahora - self._ultimo_por_estado.get(estado, 0) < float(
                cfg.expresion.enfriamiento_s):
            return
        self._ultimo_por_estado[estado] = ahora
        threading.Thread(target=self._ejecutar, args=(nombre,),
                         kwargs={"origen": "estado:" + estado,
                                 "reintentos": 1},
                         daemon=True).start()

    # ── el cuerpo ─────────────────────────────────────────────────────
    def _ejecutar(self, nombre: str, origen: str, reintentos: int) -> None:
        if not self._ocupado.acquire(blocking=False):
            bus.publicar("expresion.omitido", gesto=nombre, motivo="ocupado")
            return                           # un gesto tardío miente
        try:
            if gestos.ejecutar(nombre, reintentos=reintentos):
                bus.publicar("expresion.gesto", nombre=nombre, origen=origen)
            else:
                bus.publicar("expresion.omitido", gesto=nombre,
                             motivo="rechazado")
        finally:
            self._ocupado.release()

    def _frenar(self) -> None:
        """StopCustomAction: corta el enseñado en curso (verificado A14)."""
        subprocess.run(
            [gestos.ARM, "--network", str(cfg.red.interfaz_robot), "--stop"],
            env=gestos.ENTORNO, capture_output=True, timeout=15)
        time.sleep(1.0)
        gestos.reposo()

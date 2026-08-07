#!/usr/bin/env python3
"""M2 — LA FACHADA DEL HABLA: los tres verbos del contrato (03_HABLA.md).

    decir(texto)      streaming: el motor titular produce, el altavoz suena
    callar()          corta A MITAD DE PALABRA (stream cerrado + PlayStop)
    reproducir(wav)   SOLO avisos de sistema pregrabados (ficha 121)

Estados exportados (la expresión y el cerebro los consumen del bus):
  habla.estado    {estado: sintetizando|reproduciendo|interrumpido|cola_vacia}
  habla.palabra   {palabra, ini_s, fin_s}   — la partitura, según llega
  habla.pa        {abierto: bool}           — al abrir el PA el oído SE CIERRA (137)

⚠️ NO se exponen métricas de confianza del TTS: la vara es escucharlo (ficha 73).
"""

from __future__ import annotations

import enum
import subprocess
import threading
import time
import wave
from pathlib import Path

from asistente.config import cargar
from asistente.eventos import bus
from asistente.habla.altavoz import Altavoz
from asistente.habla.motores import avisos, cartesia, gemini_tts, kokoro

cfg = cargar()


class EstadoHabla(enum.Enum):
    CALLADO = "callado"
    SINTETIZANDO = "sintetizando"      # el motor produce, aún no suena
    REPRODUCIENDO = "reproduciendo"    # hay audio camino del altavoz
    INTERRUMPIDO = "interrumpido"      # callar() a media frase
    COLA_VACIA = "cola_vacia"          # la frase terminó de enviarse entera


class Habla:
    def __init__(self):
        self.altavoz = Altavoz()
        self.estado = EstadoHabla.CALLADO
        self._hilo: threading.Thread | None = None
        self._cortar = threading.Event()
        self._cola_textos: list[str] = []    # decir_cola: continuar sin cortar
        self.pcm_enviado = 0        # bytes del ÚLTIMO decir() — da la duración real
        self._ultima_frase = ""     # para reanudar() tras una pausa cortés
        self._ultimas_palabras: list[tuple[str, float]] = []   # (palabra, ini_s)
        self._t_decir = 0.0

    # ── ciclo de vida ────────────────────────────────────────────────
    def arrancar(self, limpiar_huerfanos: bool = True) -> None:
        subprocess.run([str(Path.home() / "robot_tools" / "volumen_poner"),
                        str(cfg.habla.volumen)], check=False,
                       capture_output=True)          # el 80 de la ficha 92
        self.altavoz.arrancar(limpiar=limpiar_huerfanos)

    def cerrar(self) -> None:
        self.callar()
        self.altavoz.cerrar()

    # ── el contrato ──────────────────────────────────────────────────
    def decir(self, texto: str, voz_id: str | None = None,
              velocidad: str | None = None) -> None:
        """No bloquea: sintetiza y reproduce en su hilo. Un decir() nuevo
        interrumpe al anterior (el turno nuevo manda)."""
        self.callar()
        self._cortar.clear()
        self._cola_textos = []
        self._ultima_frase = texto
        self._ultimas_palabras = []
        self._t_decir = time.time()
        self._hilo = threading.Thread(
            target=self._correr, args=(texto, voz_id, velocidad), daemon=True)
        self._hilo.start()

    def decir_cola(self, texto: str, voz_id: str | None = None,
                   velocidad: str | None = None) -> None:
        """Añade texto a la locución EN CURSO sin cortarla: el altavoz no
        rearranca y la síntesis del añadido ocurre mientras suena lo
        anterior — cero hueco audible (auditoría 02/08)."""
        if self._hilo and self._hilo.is_alive():
            self._cola_textos.append(texto)
            self._ultima_frase += " " + texto
        else:
            self.decir(texto, voz_id, velocidad)

    def callar(self) -> None:
        """Corta SIEMPRE el altavoz: el envío acaba mucho antes que el sonido
        y el búfer del robot no es observable — un callar() sobre silencio es
        inofensivo; uno omitido deja la frase vieja sonando (visto en M2.2)."""
        sonaba = self.estado in (EstadoHabla.SINTETIZANDO,
                                 EstadoHabla.REPRODUCIENDO, EstadoHabla.COLA_VACIA)
        self._t_callar = time.time()
        self._cortar.set()
        self.altavoz.callar()
        if self._hilo and self._hilo.is_alive():
            self._hilo.join(2)
        if sonaba:
            self._poner(EstadoHabla.INTERRUMPIDO)

    def reproducir(self, ruta_wav: str | Path) -> None:
        """SOLO avisos de sistema pregrabados — el cuentero narra EN VIVO."""
        with wave.open(str(ruta_wav), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) \
                == (int(cfg.habla.tasa_playstream_hz), 1, 2), \
                "los avisos deben ser 16 kHz · mono · 16 bits"
            pcm = w.readframes(w.getnframes())
        self._poner(EstadoHabla.REPRODUCIENDO)
        self.altavoz.enviar(pcm)

    def espera_fin(self, tope_s: float = 120.0) -> None:
        if self._hilo:
            self._hilo.join(tope_s)

    def dicho_hasta_ahora(self) -> str | None:
        """Las palabras que ALCANZARON A SONAR de la última frase (partitura
        + reloj). None = sonó entera o no hay datos."""
        if not self._ultimas_palabras:
            return None
        corte = getattr(self, "_t_callar", 0) or time.time()
        oido_s = max(0.0, corte - self._t_decir - 1.2)
        dichas = [p for p, ini in self._ultimas_palabras if ini < oido_s]
        if len(dichas) >= len(self._ultimas_palabras):
            return None
        return " ".join(dichas)

    def reanudar(self, muletilla: str = "como decía… ") -> None:
        """La PAUSA CORTÉS (portero, M6): tras un callar() que resultó ser
        charla ajena, retoma la frase DESDE LA PALABRA en la que iba — la
        partitura dice cuándo sonó cada una; lo ya dicho no se repite."""
        if not self._ultima_frase:
            return
        oido_s = max(0.0, self._t_callar - self._t_decir - 1.2)             if getattr(self, "_t_callar", 0) else 0.0
        pendientes = [p for p, ini in self._ultimas_palabras if ini >= oido_s]
        if not pendientes and self._ultimas_palabras:
            return                            # ya lo había dicho todo
        resto = " ".join(pendientes) if pendientes else self._ultima_frase
        self.decir(muletilla + resto)

    def reposar(self) -> None:
        """Tras drenar el audio: COLA_VACIA → CALLADO. Sin esto, el próximo
        decir() cree que interrumpe algo y publica un corte FALSO (visto en
        M4.2: la quietud post-corte mataba los gestos de cada turno)."""
        if self.estado is EstadoHabla.COLA_VACIA:
            self._poner(EstadoHabla.CALLADO)

    # ── por dentro: LA CADENA DE PUERTAS con su vigilante ────────────
    # Regla escrita por M1 (ficha 142): el fallback se dispara por AUSENCIA
    # DE RESULTADOS, no solo por errores — los SDK mienten por omisión.
    # Aquí: excepción O generador que acaba sin UN byte de PCM → puerta
    # siguiente. El timeout de LECTURA de cada motor (15 s entre bytes)
    # convierte al proveedor colgado en excepción.
    MOTORES = {"cartesia": cartesia.sintetizar, "gemini": gemini_tts.sintetizar,
               "kokoro": kokoro.sintetizar, "avisos": avisos.sintetizar}

    def _correr(self, texto: str, voz_id: str | None, velocidad: str | None) -> None:
        self._poner(EstadoHabla.SINTETIZANDO)
        self.pcm_enviado = 0
        for nombre in [str(n) for n in cfg.habla.puertas]:
            if self._cortar.is_set():
                return
            produjo = False
            try:
                for tipo, dato in self.MOTORES[nombre](texto, voz_id, velocidad):
                    if self._cortar.is_set():
                        return              # el finally del motor cierra su stream
                    if tipo == "pcm" and dato:
                        produjo = True
                        self.pcm_enviado += len(dato)
                        if self.estado is not EstadoHabla.REPRODUCIENDO:
                            self._poner(EstadoHabla.REPRODUCIENDO)
                        self.altavoz.enviar(dato)
                    elif tipo == "palabras":
                        for palabra, ini, fin in dato:
                            self._ultimas_palabras.append((palabra, float(ini)))
                            bus.publicar("habla.palabra",
                                         palabra=palabra, ini_s=ini, fin_s=fin)
                if produjo:
                    while self._cola_textos and not self._cortar.is_set():
                        siguiente = self._cola_textos.pop(0)
                        for tipo, dato in self.MOTORES[nombre](siguiente,
                                                               voz_id, velocidad):
                            if self._cortar.is_set():
                                return
                            if tipo == "pcm" and dato:
                                self.pcm_enviado += len(dato)
                                self.altavoz.enviar(dato)
                            elif tipo == "palabras":
                                for palabra, ini, fin in dato:
                                    self._ultimas_palabras.append(
                                        (palabra, float(ini)))
                                    bus.publicar("habla.palabra", palabra=palabra,
                                                 ini_s=ini, fin_s=fin)
                    if not self._cortar.is_set():
                        self._poner(EstadoHabla.COLA_VACIA)
                    return
                motivo = "mudo"             # acabó "bien"… sin un byte: el traidor
            except Exception as e:          # noqa: BLE001
                motivo = str(e)[:120]
            if produjo:
                # murió A MITAD de frase: corte limpio; la puerta siguiente
                # la repetirá ENTERA (mejor repetir que dejarla a medias)
                self.altavoz.callar()
            bus.publicar("habla.fallback", desde=nombre, motivo=motivo)
        bus.publicar("habla.error", motivo="TODAS las puertas fallaron")
        self._poner(EstadoHabla.CALLADO)

    def _poner(self, estado: EstadoHabla) -> None:
        self.estado = estado
        bus.publicar("habla.estado", estado=estado.value)

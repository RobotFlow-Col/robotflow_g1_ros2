"""Transporte del micrófono DJI — la segunda fuente del oído (fichas 69, 136).

El mapa verificado: hablante frontal-cercano → micrófonos del robot; lejos, de
espaldas o con ruido → DJI. Y el hallazgo de C4: **ambas fuentes pueden estar
ABIERTAS A LA VEZ** (el robot llega por multicast, el DJI por ALSA) — así que
conmutar es solo decidir de cuál LEE el pipeline: instantáneo, sin reabrir nada.

Implementación: `arecord` en subproceso (verificado en C4: S16_LE/16k/mono
sobre `plughw:2,0`). Sin dependencias de Python de audio.

⚠️ El dispositivo puede no estar enumerado (cable, alimentación — ficha 136):
`disponible()` lo comprueba antes de abrir, y el panel lo refleja.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Iterator

TROZO_BYTES = 5120        # mismo tamaño que el paquete multicast: 160 ms a 16 kHz


def disponible(dispositivo: str) -> bool:
    """¿Está el DJI enumerado como tarjeta de captura? (ficha 136: puede no estarlo).

    Se comprueba por el NOMBRE de la tarjeta ("DJI" en /proc/asound/cards), no
    por índice: los índices son subcadenas de cualquier cosa (el bug del panel
    que aceptaba dji sin receptor venía de buscar "2" en un texto con "irq 112").
    """
    try:
        tarjetas = Path("/proc/asound/cards").read_text()
    except OSError:
        return False                       # sin ALSA (p. ej. el Mac de desarrollo)
    return "DJI" in tarjetas.upper()


class TransporteDJI:
    """Captura PCM 16 kHz/16 bit/mono del receptor DJI vía arecord."""

    def __init__(self, dispositivo: str, tasa_hz: int = 16000):
        self.dispositivo = dispositivo
        self.tasa_hz = tasa_hz
        self._proc: subprocess.Popen | None = None

    def abrir(self) -> None:
        if self._proc:
            return
        self._proc = subprocess.Popen(
            ["arecord", "-D", self.dispositivo, "-f", "S16_LE",
             "-r", str(self.tasa_hz), "-c", "1", "-t", "raw", "-q"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )

    def trozos(self) -> Iterator[bytes]:
        """Itera trozos de PCM crudo (160 ms). Termina si el proceso muere
        (p. ej. el receptor se desconecta) — el pipeline decide qué hacer."""
        assert self._proc and self._proc.stdout
        while True:
            datos = self._proc.stdout.read(TROZO_BYTES)
            if not datos:
                return
            yield datos

    def cerrar(self) -> None:
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None

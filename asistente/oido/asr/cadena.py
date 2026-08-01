"""La CADENA de puertas del ASR — el titular y su suplente (fichas 66, 70, 87).

Deepgram nova-3 (titular, 179 ms) → AssemblyAI (fallback, 155 ms) → sin_internet.

Lecciones que este módulo encarna:
  · La caída del titular se detecta en ~260 ms (timeout de primer resultado) y
    conmutar cuesta 100-270 ms: la avería queda DENTRO del ruido del TTFT (A7).
  · `ret=0`/HTTP 200 no prueban nada: la puerta se juzga por RESULTADOS que
    llegan, no por conexiones que abren.
  · Cuando el titular vuelve, se reintenta con paciencia (no ping-pong).

El proveedor concreto (cliente streaming de Deepgram/AssemblyAI vía Pipecat)
se inyecta: esta clase solo gobierna QUIÉN está de guardia. Así la lógica de
conmutación se prueba en seco, sin nube (test_m1.py).
"""

from __future__ import annotations

import time
from typing import Callable, Protocol

from asistente.eventos import bus


class ProveedorASR(Protocol):
    """Lo mínimo que la cadena exige a un proveedor de ASR en streaming."""
    nombre: str

    def abrir(self) -> None: ...
    def cerrar(self) -> None: ...
    def enviar_audio(self, pcm: bytes) -> None: ...
    # El proveedor llama a este callback con cada resultado (parcial o final)
    def al_resultado(self, cb: Callable[[str, bool], None]) -> None: ...


class CadenaASR:
    def __init__(self, proveedores: list[ProveedorASR],
                 timeout_primer_resultado_s: float = 0.26,
                 reintento_titular_s: float = 30.0):
        if not proveedores:
            raise ValueError("la cadena necesita al menos un proveedor")
        self.proveedores = proveedores
        self.timeout = timeout_primer_resultado_s
        self.reintento_titular_s = reintento_titular_s
        self.indice = 0                       # 0 = titular
        self._resultado_cb: Callable[[str, bool], None] | None = None
        self._audio_desde: float | None = None   # cuándo empezó a fluir audio sin respuesta
        self._ultima_caida: float = 0.0
        self._activo: ProveedorASR | None = None

    # ── API hacia el pipeline ──────────────────────────────────────────────
    def abrir(self) -> None:
        self._activar(self.indice)

    def al_resultado(self, cb: Callable[[str, bool], None]) -> None:
        self._resultado_cb = cb

    def enviar_audio(self, pcm: bytes) -> None:
        # ¿toca reintentar al titular? (con paciencia: nada de ping-pong)
        if (self.indice > 0
                and time.monotonic() - self._ultima_caida > self.reintento_titular_s):
            self._conmutar(0, motivo="reintento_titular")
        if self._audio_desde is None:
            self._audio_desde = time.monotonic()
        assert self._activo is not None
        self._activo.enviar_audio(pcm)
        # vigilancia: audio fluyendo sin UN SOLO resultado = titular roto
        # (_recibir pone el reloj a None: si ya hubo respuesta, no hay nada que vigilar)
        if self._audio_desde is not None and \
                time.monotonic() - self._audio_desde > self.timeout:
            self._caer(motivo="sin_resultados")

    def cerrar(self) -> None:
        if self._activo:
            self._activo.cerrar()
            self._activo = None

    # ── interior ───────────────────────────────────────────────────────────
    def _activar(self, indice: int) -> None:
        if self._activo:
            self._activo.cerrar()
        self.indice = indice
        self._activo = self.proveedores[indice]
        self._activo.al_resultado(self._recibir)
        self._activo.abrir()
        self._audio_desde = None

    def _recibir(self, texto: str, final: bool) -> None:
        self._audio_desde = None              # hay vida: el vigilante descansa
        if self._resultado_cb:
            self._resultado_cb(texto, final)

    def _caer(self, motivo: str) -> None:
        if self.indice + 1 >= len(self.proveedores):
            bus.publicar("oido.estado", estado="sin_internet", motivo=motivo)
            self._audio_desde = None          # no martillear: se reintenta por tiempo
            self._ultima_caida = time.monotonic()
            return
        self._conmutar(self.indice + 1, motivo=motivo)
        self._ultima_caida = time.monotonic()

    def _conmutar(self, a: int, motivo: str) -> None:
        de = self.proveedores[self.indice].nombre
        self._activar(a)
        bus.publicar("oido.fallback", de=de, a=self.proveedores[a].nombre, motivo=motivo)

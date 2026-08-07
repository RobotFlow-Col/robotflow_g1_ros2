"""Transport de entrada de Pipecat que lee el micrófono DJI (vía arecord).

Gemelo de `transporte_multicast`: mismas reglas de troceo (Silero exige 1024 B
= 32 ms) y mismo ciclo de vida. La fuente es el subproceso `arecord` sobre la
tarjeta ALSA del receptor (C4: `plughw:2,0`, S16_LE/16 kHz/mono verificados).

⚠️ Si el receptor se desconecta a mitad, arecord muere: el bucle lo detecta,
publica el aviso y REINTENTA cada 2 s — el operador puede reconectar en caliente.
"""

from __future__ import annotations

import asyncio

from loguru import logger
from pipecat.frames.frames import InputAudioRawFrame, StartFrame
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_transport import TransportParams

TROZO = 1024        # 32 ms a 16 kHz — lo que Silero VAD necesita (ver multicast)


class DJIParams(TransportParams):
    dispositivo: str = "plughw:2,0"


class DJIInputTransport(BaseInputTransport):
    """Entrada de Pipecat alimentada por el receptor DJI."""

    _params: DJIParams

    def __init__(self, params: DJIParams):
        super().__init__(params)
        self._proc: asyncio.subprocess.Process | None = None
        self._tarea: asyncio.Task | None = None
        self._tasa = 16000
        self.trozos = 0

    async def start(self, frame: StartFrame):
        await super().start(frame)
        if self._tarea:
            return
        self._tasa = self._params.audio_in_sample_rate or 16000
        logger.info(f"DJI: capturando de {self._params.dispositivo} a {self._tasa} Hz")
        self._tarea = self.create_task(self._bucle(), name="dji_input")
        await self.set_transport_ready(frame)

    async def stop(self, frame):
        await super().stop(frame)
        await self._cerrar()

    async def cancel(self, frame):
        await super().cancel(frame)
        await self._cerrar()

    async def cleanup(self):
        await super().cleanup()
        await self._cerrar()

    async def _arrancar_arecord(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "arecord", "-D", self._params.dispositivo, "-f", "S16_LE",
            "-r", str(self._tasa), "-c", "1", "-t", "raw", "-q",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )

    async def _cerrar(self):
        if self._tarea:
            await self.cancel_task(self._tarea)
            self._tarea = None
        if self._proc and self._proc.returncode is None:
            self._proc.terminate()
        self._proc = None

    async def _bucle(self):
        while True:
            try:
                if self._proc is None or self._proc.returncode is not None:
                    await self._arrancar_arecord()
                datos = await self._proc.stdout.readexactly(TROZO)
            except asyncio.CancelledError:
                raise
            except (asyncio.IncompleteReadError, Exception) as e:
                logger.warning(f"DJI: captura interrumpida ({e}) — reintento en 2 s")
                self._proc = None
                await asyncio.sleep(2)
                continue
            await self.push_audio_frame(InputAudioRawFrame(
                audio=datos, sample_rate=self._tasa, num_channels=1))
            self.trozos += 1

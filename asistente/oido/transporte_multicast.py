"""Transport de entrada de Pipecat que lee los micrófonos del G1.

Pipecat espera un micrófono del sistema. El G1 no ofrece eso: publica el audio
de sus cuatro micrófonos por **multicast UDP**. Este módulo es el adaptador.

── Por qué hace falta ──────────────────────────────────────────────────────
Es la pieza que decide si podemos usar Pipecat (prueba A20). Sin ella, todo lo
que el framework resuelve de serie —VAD, fin de turno, interrupciones,
streaming— quedaría fuera de nuestro alcance y habría que reimplementarlo.

── Datos verificados del multicast (29/07/2026) ────────────────────────────
  grupo   239.168.123.161:5555   ·   16 kHz · 16 bits · mono · PCM crudo
  paquete 5120 bytes exactos     ·   160 ms de audio   ·   ~6,3 paq/s

🔴 **El buffer de recepción debe ser ≥ 8192.** Con `recvfrom(4096)` UDP
   **descarta el resto del datagrama sin dar ningún error**: se pierde el 20 %
   del audio en silencio. Solo se nota en transcripciones peores sin causa
   aparente.

🔴 **Hay que unirse al grupo por la IP de `eth0`**, nunca `INADDR_ANY`: si la
   Jetson tiene wifi y ethernet a la vez, el multicast deja de llegar **sin
   error** (ficha 23).

⚠️ **Dos condiciones del robot** sin las cuales no hay audio (ficha 25):
   1. PC1 en **modo AP**
   2. Asistente de fábrica en **modo «palabra clave»** — en modo botón captura
      pero **no publica**
"""

import asyncio
import socket
import struct

from loguru import logger
from pipecat.frames.frames import InputAudioRawFrame, StartFrame
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_transport import TransportParams

# Verificados el 29/07/2026 — no cambiar sin volver a medir.
GRUPO = "239.168.123.161"
PUERTO = 5555
IFAZ_IP = "192.168.123.164"
TASA = 16000
CANALES = 1
BUFFER = 8192            # 🔴 nunca 4096: los paquetes son de 5120 B

# 🔴 Silero VAD exige EXACTAMENTE 512 muestras a 16 kHz = 1024 bytes (32 ms).
#    Los paquetes del G1 son de 5120 B (160 ms): CINCO veces más grandes.
#    Si se empujan enteros, el VAD no se activa nunca — no da error, sencillamente
#    no emite eventos de inicio/fin de habla, y el pipeline se queda sin detección
#    de turno. Comprobado el 29/07/2026.
#    5120 / 1024 = 5 exacto, así que el troceado es limpio y sin restos.
TROZO = 1024


class MulticastG1Params(TransportParams):
    """Parámetros del transport, con los valores del robot por defecto."""

    grupo: str = GRUPO
    puerto: int = PUERTO
    ifaz_ip: str = IFAZ_IP


class MulticastG1InputTransport(BaseInputTransport):
    """Entrada de Pipecat alimentada por el multicast de los micrófonos del G1."""

    _params: MulticastG1Params

    def __init__(self, params: MulticastG1Params):
        super().__init__(params)
        self._sock: socket.socket | None = None
        self._tarea: asyncio.Task | None = None
        self._tasa = TASA
        self.paquetes = 0        # para diagnóstico
        self.trozos = 0
        self.bytes_recibidos = 0
        self._resto = b""

    # ── ciclo de vida ──────────────────────────────────────────────────────

    async def start(self, frame: StartFrame):
        await super().start(frame)
        if self._sock:
            return

        self._tasa = self._params.audio_in_sample_rate or TASA

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", self._params.puerto))
        # Unirse al grupo POR LA IP DE eth0 — con INADDR_ANY y dos interfaces
        # el audio deja de llegar sin dar error.
        mreq = struct.pack(
            "4s4s",
            socket.inet_aton(self._params.grupo),
            socket.inet_aton(self._params.ifaz_ip),
        )
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        s.setblocking(False)
        self._sock = s

        logger.info(
            f"Multicast G1: escuchando {self._params.grupo}:{self._params.puerto} "
            f"por {self._params.ifaz_ip} a {self._tasa} Hz"
        )
        self._tarea = self.create_task(self._bucle(), name="multicast_g1")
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

    async def _cerrar(self):
        if self._tarea:
            await self.cancel_task(self._tarea)
            self._tarea = None
        if self._sock:
            self._sock.close()
            self._sock = None

    # ── bucle de lectura ───────────────────────────────────────────────────

    async def _bucle(self):
        """Lee del multicast y empuja cada paquete al pipeline."""
        bucle = asyncio.get_running_loop()
        while True:
            try:
                datos = await bucle.sock_recv(self._sock, BUFFER)
            except asyncio.CancelledError:
                raise
            except Exception as e:                      # socket cerrado, red caída…
                logger.warning(f"Multicast G1: lectura interrumpida ({e})")
                await asyncio.sleep(0.1)
                continue

            if self._resto:                             # completar el trozo previo
                datos = self._resto + datos
                self._resto = b""

            if not datos:
                continue
            self.paquetes += 1
            self.bytes_recibidos += len(datos)

            # Trocear en unidades de 32 ms: es lo que Silero VAD necesita.
            # Un paquete entero de 160 ms deja el VAD mudo (ver TROZO arriba).
            for i in range(0, len(datos), TROZO):
                trozo = datos[i:i + TROZO]
                if len(trozo) < TROZO:
                    # Resto incompleto: se guarda para el siguiente paquete en
                    # lugar de empujarlo corto, que también rompería el VAD.
                    self._resto = trozo
                    break
                await self.push_audio_frame(
                    InputAudioRawFrame(
                        audio=trozo,
                        sample_rate=self._tasa,
                        num_channels=CANALES,
                    )
                )
                self.trozos += 1

#!/usr/bin/env python3
"""M1 — EL PIPELINE DEL OÍDO en producción.

    micrófono (robot o DJI, según config) → Silero VAD → Deepgram nova-3 → bus

Ensamblado sobre el patrón VERIFICADO de A20 (29/07), con sus trampas:
  · el VAD es un PROCESADOR, no un parámetro del transport (se ignora en silencio)
  · Silero exige trozos de 1024 B — los transportes ya trocean
  · SDK Deepgram 7.x: configurar por `DeepgramSTTSettings`, no `LiveOptions`
  · escuchar `VADUserStarted/Stopped`, no las gemelas sin prefijo

⛔ La identidad por voz se ABANDONÓ (ficha 140, 02/08) — LAS RAZONES, medidas:
   1. CAM++ solo es fiable con ≥2 s de voz (turnos cortos: 0,21-0,33 con la
      MISMA voz) y en conversación casi ningún turno los tiene.
   2. La herencia de hablante produce falsos positivos con voces mezcladas
      en un mismo segmento del VAD (0,77 de otra persona).
   3. La diarización de Deepgram en streaming (A36) colapsa con el audio de
      los 4 micrófonos: separa al inicio y acaba fundiendo a todos en uno.
   4. La nube ya no ofrece reconocimiento por nombre (ficha 72: Azure y AWS
      lo retiraron).
   El «quién» es SOCIAL: la ronda recoge nombres y el robot DA la palabra
   (estructura de turnos). `quien` viaja None desde el oído; lo rellenará el
   CEREBRO por contexto (M3). Código latente en `_latente/`.

Publica en el bus:
  oido.vad         {hablando: bool}
  oido.transcrito  {texto, final, quien: None}
  oido.estado      vía la fachada Oido (no_entendi, cerrado por PA, …)

Uso:  pipeline.py [segundos]     (sin argumento: corre indefinido)
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import (
    EndFrame,
    InputAudioRawFrame,
    Frame,
    InterimTranscriptionFrame,
    TranscriptionFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineTask
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.pipeline.service_switcher import (ManuallySwitchServiceFrame,
                                                ServiceSwitcher,
                                                ServiceSwitcherStrategyFailover)
from pipecat.services.assemblyai.stt import AssemblyAISTTService
from pipecat.services.deepgram.stt import DeepgramSTTService, DeepgramSTTSettings

from asistente.config import cargar                              # noqa: E402
from asistente.eventos import bus                                # noqa: E402
from asistente.oido.estados import Oido                          # noqa: E402
from asistente.oido.transporte_multicast import (                # noqa: E402
    MulticastG1InputTransport, MulticastG1Params)
from asistente.oido.transporte_dji_pipecat import (              # noqa: E402
    DJIInputTransport, DJIParams)

cfg = cargar()


class CompuertaAudio(FrameProcessor):
    """🥇 LA COMPUERTA (tarea 1, 03/08): sin F1, el audio del micrófono NO
    sale de la Jetson — Deepgram cobra por minuto de audio, y un servicio
    24/7 con la compuerta abierta paga por transcribir silencio todo el
    día. El estado llega por el bus (conversacion.escucha, lo publica el
    servicio con el mando). Los demás frames pasan intactos."""

    def __init__(self):
        super().__init__()
        # el estado puede haberse publicado ANTES de nacer esta compuerta
        # (el servicio arranca su vigía primero): la cuna lee la pizarra
        previo = bus.ultimo("conversacion.escucha")
        self.abierta = bool(previo["abierta"]) if previo else True
        bus.suscribir("conversacion.escucha",
                      lambda t, d: setattr(self, "abierta", d["abierta"]))

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and not self.abierta:
            return                           # el silencio no viaja ni se cobra
        await self.push_frame(frame, direction)


class PublicadorOido(FrameProcessor):
    """El puente pipeline→bus — y el VIGILANTE de la cadena del ASR.

    La trampa que el failover nativo no cubre (profetizada en el dosier del
    cerebro y confirmada en vivo el 02/08): el SDK de Deepgram se TRAGA el 401
    y reintenta para siempre ("Connection lost, will retry") sin emitir error.
    El vigilante aplica la regla de la cadena en seco: si hay HABLA y el ASR
    no produce NI UN resultado en 2 turnos seguidos → el titular está muerto →
    conmutación manual al suplente."""

    # con PTT, un turno deliberado y mudo = avería (config, 02/08)

    def __init__(self, oido: Oido, escalera: list | None = None):
        super().__init__()
        self.oido = oido
        # la ESCALERA del ASR (02/08): titular → OTRO Deepgram (conexión
        # fresca: la muerte silenciosa es de la conexión, no del proveedor —
        # cada reintento revive) → AssemblyAI (multilingüe, deriva con ruido)
        self.escalera = escalera or []
        self._peldano = 0
        self._t_fin_habla: float | None = None
        self.finales = 0
        self.latencias_ms: list[float] = []
        self._hubo_texto_en_turno = False
        self._turnos_mudos = 0
        self._t_ultimo_texto = 0.0
        self._cerrada_desde: float | None = None
        self._reconectar_pendiente = False
        bus.suscribir("conversacion.escucha", self._al_cambiar_compuerta)

    def _al_cambiar_compuerta(self, _, d) -> None:
        if not d["abierta"]:
            if self._cerrada_desde is None:      # el vigía re-publica cada 3 s:
                self._cerrada_desde = time.time()  # el cronómetro NO se reinicia
            return
        if (self._cerrada_desde and time.time() - self._cerrada_desde
                > float(cfg.conversacion.reconectar_tras_s)):
            # la conexión ociosa muere sola: reconectar ANTES de perder
            # el primer turno (se ejecuta al llegar el primer frame)
            self._reconectar_pendiente = True
        self._cerrada_desde = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if self._reconectar_pendiente and self.escalera:
            self._reconectar_pendiente = False
            self._peldano = 0
            self._turnos_mudos = 0
            print("  🔀 compuerta reabierta tras ocio: reconecto el titular")
            bus.publicar("oido.fallback", motivo="reconexion_preventiva")
            await self.push_frame(
                ManuallySwitchServiceFrame(service=self.escalera[0]),
                FrameDirection.UPSTREAM)

        if isinstance(frame, VADUserStartedSpeakingFrame):
            self._hubo_texto_en_turno = False
            bus.publicar("oido.vad", hablando=True)
        elif isinstance(frame, VADUserStoppedSpeakingFrame):
            self._t_fin_habla = time.time()
            bus.publicar("oido.vad", hablando=False)
            if not self._hubo_texto_en_turno:
                self._turnos_mudos += 1
                if (self._turnos_mudos >= int(cfg.oido.asr.turnos_mudos_para_caer)
                        and self.escalera
                        and self._peldano < len(self.escalera) - 1):
                    self._peldano += 1
                    self._turnos_mudos = 0
                    destino = self.escalera[self._peldano]
                    print("  🔀 vigilante: turnos con habla y CERO resultados "
                          "→ conmuto al peldaño %d (%s)"
                          % (self._peldano, type(destino).__name__))
                    bus.publicar("oido.fallback", motivo="mudo",
                                 peldano=self._peldano)
                    await self.push_frame(
                        ManuallySwitchServiceFrame(service=destino),
                        FrameDirection.UPSTREAM)
                    if self._peldano == 1:
                        import asyncio as _aio
                        _aio.create_task(self._volver_al_titular())
        elif isinstance(frame, InterimTranscriptionFrame):
            self._hubo_texto_en_turno = True
            self._turnos_mudos = 0
            self._t_ultimo_texto = time.time()
            self.oido.publicar_transcripcion(frame.text, quien=None, final=False)
        elif isinstance(frame, TranscriptionFrame):
            self._hubo_texto_en_turno = True
            self._turnos_mudos = 0
            self._t_ultimo_texto = time.time()
            self.finales += 1
            if self._t_fin_habla:
                self.latencias_ms.append((time.time() - self._t_fin_habla) * 1000)
                self._t_fin_habla = None
            self.oido.publicar_transcripcion(frame.text, quien=None, final=True)

        await self.push_frame(frame, direction)

    async def _volver_al_titular(self):
        """La VUELTA con paciencia: pasado el plazo se reintenta el titular
        (la conexión fresca revive siempre); si sigue muerto, el vigilante
        vuelve a escalar solo."""
        import asyncio as _aio
        espera = float(cfg.oido.asr.reintentar_titular_s)
        await _aio.sleep(espera)
        # solo en REPOSO (02/08): reintentar en plena charla come un turno
        while time.time() - self._t_ultimo_texto < 20:
            await _aio.sleep(10)
        print("  🔀 vigilante: reintento el TITULAR (en reposo)")
        bus.publicar("oido.fallback", motivo="reintento_titular")
        self._turnos_mudos = 0
        self._peldano = 0
        await self.push_frame(
            ManuallySwitchServiceFrame(service=self.escalera[0]),
            FrameDirection.UPSTREAM)


def _stt_titular() -> DeepgramSTTService:
    titular = cfg.oido.asr.titular
    clave = os.environ.get("DEEPGRAM_API_KEY")
    if not clave:
        raise SystemExit("❌ falta DEEPGRAM_API_KEY en el entorno "
                         "(set -a; source ~/.asistente.env; set +a)")
    return DeepgramSTTService(
        api_key=clave,
        encoding="linear16",
        sample_rate=int(cfg.oido.tasa_hz),
        channels=1,
        settings=DeepgramSTTSettings.from_mapping({
            "language": titular.idioma,
            "model": titular.modelo,
            "interim_results": True,
            "endpointing": int(titular.endpointing_ms),
        }),
    )


def _stt_suplente() -> AssemblyAISTTService:
    """AssemblyAI streaming — el patrón EXACTO verificado en A20/A22."""
    clave = os.environ.get("ASSEMBLYAI_API_KEY")
    if not clave:
        raise SystemExit("❌ falta ASSEMBLYAI_API_KEY en el entorno")
    return AssemblyAISTTService(
        api_key=clave, sample_rate=int(cfg.oido.tasa_hz), encoding="pcm_s16le",
        settings=AssemblyAISTTService.Settings(
            language=str(cfg.oido.asr.fallback.idioma)))


def _cadena_asr() -> tuple[ServiceSwitcher, list]:
    """La cadena de puertas del ASR con el conmutador NATIVO de Pipecat:
    titular (Deepgram) → suplente (AssemblyAI) al primer error no fatal.
    El evento de conmutación sale al bus (oido.fallback) — el panel y el
    cerebro se enteran. La vuelta al titular: política pendiente (paciencia
    de la cadena en seco), se añade cuando el asistente corra en continuo."""
    titular = _stt_titular()
    respaldo = _stt_titular()          # OTRO Deepgram: conexión fresca, sin deriva
    suplente = _stt_suplente()
    escalera = [titular, respaldo, suplente]
    conmutador = ServiceSwitcher(
        services=escalera,
        strategy_type=ServiceSwitcherStrategyFailover)

    @conmutador.strategy.event_handler("on_service_switched")
    async def al_conmutar(strategy, *args):
        activo = type(strategy.active_service).__name__
        print(f"  🔀 FALLBACK del ASR → {activo}")
        bus.publicar("oido.fallback", a=activo, motivo="error_del_titular")

    return conmutador, escalera


def _transporte():
    """La FUENTE la manda la config (el selector del panel): robot o DJI."""
    if cfg.oido.fuente == "dji":
        return DJIInputTransport(DJIParams(
            audio_in_enabled=True,
            audio_in_sample_rate=int(cfg.oido.tasa_hz),
            dispositivo=str(cfg.oido.dji_dispositivo),
        ))
    return MulticastG1InputTransport(MulticastG1Params(
        audio_in_enabled=True,
        audio_in_sample_rate=int(cfg.oido.tasa_hz),
        grupo=str(cfg.red.multicast_audio),
        puerto=int(cfg.red.multicast_puerto),
        ifaz_ip=str(cfg.red.jetson_ip),
    ))


async def principal(segundos: float | None) -> None:
    logger.remove()
    logger.add(sys.stderr, level="INFO")   # 🔬 cazando la muerte del ASR (02/08)

    oido = Oido()

    # consola: reflejar el bus (el cerebro se suscribirá a estos mismos eventos)
    bus.suscribir("oido.transcrito", lambda t, d: print(
        ("  ✅ «%s»" % d["texto"]) if d["final"]
        else ("     … %s\r" % d["texto"][:70]),
        end="\n" if d["final"] else ""))
    bus.suscribir("oido.vad", lambda t, d: print(
        "  🎙️ habla…" if d["hablando"] else "  🤐 silencio"))

    cadena, escalera = _cadena_asr()
    publicador = PublicadorOido(oido, escalera)
    tuberia = Pipeline([
        _transporte(),
        CompuertaAudio(),                # 🥇 sin F1 no viaja ni un byte
        VADProcessor(vad_analyzer=SileroVADAnalyzer()),
        cadena,
        publicador,
    ])
    # ⚠️ Task/Runner están deprecados en 1.6 PERO FUNCIONAN (verificado en vivo).
    #    El sustituto (PipelineWorker) es un paradigma por *jobs* que probado a
    #    ciegas NO transcribe — migrar con su documentación delante, antes de
    #    saltar a Pipecat 2.0. Versión ANCLADA en 1.6.0.
    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    tarea = PipelineTask(tuberia)

    async def temporizador():
        if segundos:
            await asyncio.sleep(segundos)
            await tarea.queue_frame(EndFrame())

    print("👂 oído en marcha — fuente: %s · ASR: %s/%s"
          % (cfg.oido.fuente, cfg.oido.asr.titular.proveedor,
             cfg.oido.asr.titular.modelo))
    await asyncio.gather(PipelineRunner().run(tarea), temporizador())

    print("\n── resumen ──")
    print("  turnos finales: %d" % publicador.finales)
    if publicador.latencias_ms:
        lat = sorted(publicador.latencias_ms)
        print("  latencia tras callar: mediana %.0f ms · máx %.0f ms"
              % (lat[len(lat) // 2], lat[-1]))


if __name__ == "__main__":
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else None
    asyncio.run(principal(dur))

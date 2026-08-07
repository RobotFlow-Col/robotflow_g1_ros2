#!/usr/bin/env python3
"""A36 — ¿La diarización de Deepgram separa hablantes con el audio del robot?

Mismo pipeline verificado (multicast → VAD → Deepgram) pero con diarize=true:
cada final imprime el ÍNDICE de hablante que Deepgram asigna por palabra.
Veredicto: ¿dos personas alternando reciben índices distintos y estables?
"""
import asyncio, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import EndFrame, Frame, TranscriptionFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineTask
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.deepgram.stt import DeepgramSTTService, DeepgramSTTSettings

from asistente.config import cargar
from asistente.oido.transporte_multicast import (MulticastG1InputTransport,
                                                 MulticastG1Params)

cfg = cargar()


class Observador(FrameProcessor):
    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame):
            # el índice de hablante viaja en el resultado crudo del proveedor
            crudo = getattr(frame, "result", None)
            hablantes = set()
            try:      # objeto tipado del SDK 7.x: result.channel.alternatives[0].words
                palabras = crudo.channel.alternatives[0].words or []
                hablantes = {w.speaker for w in palabras if w.speaker is not None}
            except (AttributeError, IndexError, TypeError):
                pass
            etiqueta = ("👥 hablante(s) %s" % sorted(hablantes)) if hablantes \
                else "⚠️ sin campo speaker"
            print("  ✅ %s · «%s»" % (etiqueta, frame.text))
        await self.push_frame(frame, direction)


async def principal(segundos: float):
    logger.remove(); logger.add(sys.stderr, level="WARNING")
    import warnings; warnings.filterwarnings("ignore", category=DeprecationWarning)
    stt = DeepgramSTTService(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        encoding="linear16", sample_rate=16000, channels=1,
        settings=DeepgramSTTSettings.from_mapping({
            "language": "es", "model": "nova-3", "interim_results": True,
            "endpointing": 100,
            "diarize": True,                       # ← LA PRUEBA
        }))
    transporte = MulticastG1InputTransport(MulticastG1Params(
        audio_in_enabled=True, audio_in_sample_rate=16000,
        grupo=str(cfg.red.multicast_audio), puerto=int(cfg.red.multicast_puerto),
        ifaz_ip=str(cfg.red.jetson_ip)))
    tarea = PipelineTask(Pipeline([
        transporte, VADProcessor(vad_analyzer=SileroVADAnalyzer()),
        stt, Observador()]))

    async def fin():
        await asyncio.sleep(segundos)
        await tarea.queue_frame(EndFrame())
    print("👥 A36 — diarización en streaming · alternad frases (1 s de pausa entre voces)")
    await asyncio.gather(PipelineRunner().run(tarea), fin())


if __name__ == "__main__":
    asyncio.run(principal(float(sys.argv[1]) if len(sys.argv) > 1 else 60))

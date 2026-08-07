"""M1 — LA IDENTIDAD: ¿quién habla? (CAM++ vía sherpa-onnx, verificado en A3/ficha 67).

El principio de diseño (dosier del oído): *"los humanos primero identificamos
quién habla y luego procesamos lo que nos han dicho"*. La huella se calcula por
TURNO (el audio entre que empieza y deja de hablar) y el turno sale al bus YA
etiquetado con `quien`.

Datos verificados: margen de +0,656 entre misma voz y voces distintas con el
audio real del robot · ~167 ms por huella en la Jetson · ≥2-3 s de voz para una
huella fiable (por eso la ronda de presentación pide nombre + a qué te dedicas).

Las huellas viven en `datos/` (fuera del repo — son de cada robot y su gente).
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

_RAIZ = Path(__file__).resolve().parent.parent.parent


class Identidad:
    def __init__(self, ruta_modelo: str, ruta_huellas: str, umbral: float,
                 tasa_hz: int = 16000, minimo_s: float = 2.0,
                 minimo_embedding_s: float = 0.5):
        import sherpa_onnx                      # import tardío: solo en la Jetson
        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=str(Path(ruta_modelo).expanduser()), num_threads=2)
        self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        self.tasa_hz = tasa_hz
        self.umbral = umbral
        self.minimo_muestras = int(minimo_embedding_s * tasa_hz)   # calcular embedding
        self.minimo_confirmar = int(minimo_s * tasa_hz)             # confirmar identidad
        self.ruta_huellas = Path(ruta_huellas).expanduser()
        if not self.ruta_huellas.is_absolute():
            self.ruta_huellas = _RAIZ / ruta_huellas
        self._huellas: dict[str, np.ndarray] = {}   # SUMA acumulada por persona
        self._conteos: dict[str, int] = {}
        self._cargar()

    # ── huellas conocidas ──────────────────────────────────────────────────
    def _cargar(self) -> None:
        if self.ruta_huellas.exists():
            datos = np.load(self.ruta_huellas)
            for n in datos.files:
                if n.startswith("__n__"):
                    self._conteos[n[5:]] = int(datos[n])
                else:
                    self._huellas[n] = datos[n]
            for n in self._huellas:
                self._conteos.setdefault(n, 1)

    def _guardar(self) -> None:
        self.ruta_huellas.parent.mkdir(parents=True, exist_ok=True)
        conteos = {f"__n__{n}": np.array(c) for n, c in self._conteos.items()}
        np.savez(self.ruta_huellas, **self._huellas, **conteos)

    def _centroide(self, nombre: str) -> np.ndarray:
        v = self._huellas[nombre]
        return v / np.linalg.norm(v)

    @property
    def conocidos(self) -> list[str]:
        return sorted(self._huellas)

    # ── el cálculo ─────────────────────────────────────────────────────────
    def _embedding(self, pcm: bytes) -> np.ndarray | None:
        muestras = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if muestras.size < self.minimo_muestras:
            return None                          # turno demasiado corto para huella
        flujo = self._extractor.create_stream()
        flujo.accept_waveform(self.tasa_hz, muestras)
        flujo.input_finished()
        emb = np.array(self._extractor.compute(flujo), dtype=np.float32)
        norma = np.linalg.norm(emb)
        return emb / norma if norma > 0 else None

    # ── API ────────────────────────────────────────────────────────────────
    def inscribir(self, nombre: str, pcm: bytes) -> bool:
        """Añade una MUESTRA a la huella de `nombre` (centroide acumulativo).

        🔑 Lección del 02/08: inscribir con el MISMO tipo de audio con el que
        luego se identifica — turnos recortados por el VAD, no capturas crudas
        con silencios y ventiladores (comparar peras con manzanas da similitudes
        erráticas: 1,95 s dio −0,05 y 2,14 s dio 0,91 con huella cruda)."""
        emb = self._embedding(pcm)
        if emb is None:
            return False
        if nombre in self._huellas:
            self._huellas[nombre] = self._huellas[nombre] + emb
            self._conteos[nombre] = self._conteos.get(nombre, 1) + 1
        else:
            self._huellas[nombre] = emb
            self._conteos[nombre] = 1
        self._guardar()
        return True

    def muestras_de(self, nombre: str) -> int:
        return self._conteos.get(nombre, 0)

    def identificar(self, pcm: bytes) -> tuple[str | None, float, float]:
        """→ (nombre_más_parecido | None, similitud, ms).

        🔑 Devuelve SIEMPRE a quién se parece más y cuánto — el juicio (confirmar,
        heredar o descartar) lo toma el pipeline con dos umbrales, porque la
        similitud de un turno corto no confirma identidad pero SÍ delata un
        cambio de hablante (medido 02/08: misma voz corta 0,21-0,33 · otra voz
        0,04-0,08 — un abismo aprovechable)."""
        t0 = time.monotonic()
        emb = self._embedding(pcm)
        ms = (time.monotonic() - t0) * 1000
        if emb is None or not self._huellas:
            return None, -1.0, ms
        nombres = list(self._huellas)
        similitudes = np.array([float(np.dot(self._centroide(n), emb)) for n in nombres])
        mejor = int(np.argmax(similitudes))
        return nombres[mejor], float(similitudes[mejor]), ms

    def confirma(self, pcm_duracion_s: float, similitud: float) -> bool:
        """¿Basta para AFIRMAR quién es? (turno largo + similitud alta)"""
        return (pcm_duracion_s * self.tasa_hz >= self.minimo_confirmar
                and similitud >= self.umbral)

    def olvidar(self, nombre: str) -> bool:
        if nombre in self._huellas:
            del self._huellas[nombre]
            self._conteos.pop(nombre, None)
            self._guardar()
            return True
        return False

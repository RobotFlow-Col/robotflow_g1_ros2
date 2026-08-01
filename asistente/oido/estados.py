"""EstadoOido — lo que el oído EXPORTA al resto del sistema (fichas 79/83).

El oído no es un micrófono: es percepción social. Cuando percibe mal no falla
en silencio — publica su estado y el cerebro REPARA conversando ("¿me
repites?", "¿tú quién eres?"). La expresión consume estos mismos estados para
la 4ª capa de gestos (no_entendi → vz_mano_oido, según config).
"""

from __future__ import annotations

from enum import Enum

from asistente.eventos import bus


class EstadoOido(str, Enum):
    ESCUCHANDO = "escuchando"          # en reposo atento (postura vz_escucha)
    NO_ENTENDI = "no_entendi"          # ASR con resultado vacío/ininteligible
    VOZ_DESCONOCIDA = "voz_desconocida"  # huella sin nombre → ronda o "¿quién eres?"
    VOZ_CONOCIDA = "voz_conocida"      # reaparece alguien con nombre
    RUIDO_ALTO = "ruido_alto"          # SNR degradado → sugerir DJI / acercarse
    SIN_INTERNET = "sin_internet"      # sin nube no se escucha (pivote, ficha 65)
    CERRADO = "cerrado"                # PA abierto ⟺ oído cerrado (ficha 137)


class Oido:
    """Fachada de publicación del oído sobre el bus."""

    def __init__(self):
        self._estado = EstadoOido.ESCUCHANDO
        # PA ⟺ oído cerrado: el habla publica habla.pa y aquí se obedece
        bus.suscribir("habla.pa", self._al_cambiar_pa)

    # ── estado ─────────────────────────────────────────────────────────────
    @property
    def estado(self) -> EstadoOido:
        return self._estado

    def publicar_estado(self, estado: EstadoOido, **detalles) -> None:
        self._estado = estado
        bus.publicar("oido.estado", estado=estado.value, **detalles)

    # ── turnos ─────────────────────────────────────────────────────────────
    def publicar_transcripcion(self, texto: str, quien: str | None,
                               final: bool, confianza_identidad: float | None = None) -> None:
        """Un turno (o fragmento) transcrito, YA etiquetado con identidad.

        La identidad va ANTES del ASR (dosier del oído): una voz no autorizada
        ni se transcribe ni se paga. `quien` es None si la huella no tiene
        nombre aún (el cerebro decidirá si pregunta)."""
        bus.publicar("oido.transcrito", texto=texto, quien=quien,
                     final=final, confianza_identidad=confianza_identidad)
        if final and not texto.strip():
            self.publicar_estado(EstadoOido.NO_ENTENDI)

    # ── PA / fork (ficha 137: a volumen de sala los micrófonos saturan) ────
    def _al_cambiar_pa(self, tema: str, datos: dict) -> None:
        if datos.get("abierto"):
            self.publicar_estado(EstadoOido.CERRADO, motivo="pa_abierto")
        else:
            self.publicar_estado(EstadoOido.ESCUCHANDO, motivo="pa_cerrado")

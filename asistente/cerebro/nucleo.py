#!/usr/bin/env python3
"""M3 — EL NÚCLEO del cerebro: el bucle que junta las piezas del bicameral.

Orquestación SIN jefe (dosier: «el pensamiento informa, la voz decide — y por
encima de la voz no hay nadie: hay estructura»):

  turno humano  → árbitro (si hay varias voces) → ¿me hablan? → LA VOZ responde
                → cada N turnos: perfilador+cronista (hilo aparte, mudos)
                → si la voz marcó [profundo]: el especialista escribe a la
                  pizarra y su reflexión entra al turno SIGUIENTE

Estados publicados (cerebro.estado): escuchando · pensando · tarea_compleja ·
duda · recuperandose — la expresión los convierte en gestos (4ª capa).
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

from asistente.config import cargar
from asistente.eventos import bus
from asistente.cerebro import arbitro, pensadores, profundo, prompt, voz
from asistente.cerebro.capacidades import gestos_validos
from asistente.cerebro.estados_cerebro import EstadoCerebro, publicar
from asistente.cerebro.pizarra import Pizarra

cfg = cargar()

DECLARACION = re.compile(
    r"\b(?:soy|me llamo|hablas? con|sigo siendo|te habla)\s+"
    r"([A-ZÁÉÍÓÚ][a-záéíóúñ]+)", re.I)
AFIRMACION = re.compile(
    r"^\s*(sí|si|claro|correcto|así es|el mismo|la misma|sigo yo|soy yo)\b", re.I)

MARCA_PROFUNDO = re.compile(r"\s*\[profundo\]\s*", re.I)
MARCA_CUENTO = re.compile(r"\s*\[cuento:([a-z_0-9]+)\]\s*", re.I)
ETIQUETA_GESTO = re.compile(r"\[gesto:([a-z_0-9]+)\]")


def _sin_marcas(texto: str, relleno: str = " ") -> str:
    return MARCA_CUENTO.sub(relleno, MARCA_PROFUNDO.sub(relleno, texto))


class Cerebro:
    def __init__(self, ruta_pizarra: str | Path | None = None):
        ruta = Path(ruta_pizarra) if ruta_pizarra else \
            Path.home() / "asistente_v2" / "datos" / "pizarra.json"
        self.pizarra = Pizarra.cargar(ruta)
        # sesión nueva (petición del usuario, 02/08): con la persona anterior
        # se CONFIRMA («¿sigo contigo, X?»); si pasó mucho tiempo, se pregunta
        # el nombre sin asumir NADA — el umbral decide cuál de las dos
        self._saludo_pendiente = None
        if self.pizarra.personas:
            minutos = ((time.time() - self.pizarra.guardada) / 60
                       if self.pizarra.guardada else 1e9)
            ultimos = ", ".join(self.pizarra.personas)
            if minutos <= float(cfg.cerebro.memoria_interlocutor_min):
                self._saludo_pendiente = (
                    "ARRANQUE DE SESIÓN: hace poco conversabas con "
                    f"{ultimos}. En tu PRIMERA intervención confirma con "
                    "amabilidad si sigues hablando con la misma persona "
                    "(«¿sigo contigo, …?») — no lo des por hecho; si te dicen "
                    "que es alguien más, pide su nombre y no vuelvas a usar "
                    "el anterior.")
            else:
                self._saludo_pendiente = (
                    "ARRANQUE DE SESIÓN: ha pasado tiempo desde la última "
                    f"conversación (fue con: {ultimos}). NO asumas que hablas "
                    "con la misma persona: en tu primer saludo pregunta con "
                    "amabilidad quién te acompaña, y no uses ningún nombre "
                    "hasta que se presenten o lo confirmen.")
        self.mensajes: list[dict] = []
        self._interlocutor_confirmado = False   # NADIE hasta que se declare
        self._pregunto_identidad = bool(self.pizarra.personas)
        self._turnos_desde_nombre = 99
        self._turnos_desde_pensar = 0
        self._recientes: list[str] = []
        self._ultimo_fue_pregunta = False
        bus.suscribir("cerebro.fallback",
                      lambda t, d: publicar(EstadoCerebro.RECUPERANDOSE))

    # ── el turno: recibe texto humano, produce la réplica en streaming ──
    def turno(self, texto: str, hablante: str | None = None,
              senal_oido: str | None = None):
        """Generador de trozos de texto (para el TTS). Puede producir NADA:
        el árbitro decidió que no era para el robot (callar ES el veredicto)."""
        etiquetado = f"{hablante}: {texto}" if hablante else texto
        self._recientes.append(etiquetado)

        # árbitro — conducta permanente cuando hay varias voces (ficha 141)
        if hablante is not None:
            v = arbitro.veredicto(
                texto, hablante, "\n".join(self._recientes[-4:-1]),
                tras_pregunta_robot=self._ultimo_fue_pregunta,
                presentes=list(self.pizarra.personas))
            self.pizarra.dirigido_a = v["dirigido_a"]
            self.mensajes.append({"role": "user", "content": etiquetado})
            if v["dirigido_a"] != "robot":
                self._pensar_de_fondo()
                self._ultimo_fue_pregunta = False
                return                      # silencio: también es intervención
        else:
            self.mensajes.append({"role": "user", "content": etiquetado})

        if senal_oido:
            self.mensajes[-1]["content"] += f"\n[oido: {senal_oido}]"

        # ¿se identificó? — declaración explícita, o afirmación justo
        # después de que el robot preguntara «¿sigo contigo, X?»
        if not self._interlocutor_confirmado:
            m = DECLARACION.search(texto)
            if m:
                self._interlocutor_confirmado = True
                self.pizarra.persona(m.group(1))
            elif (self._pregunto_identidad and AFIRMACION.search(texto)
                  and len(self.pizarra.personas) == 1):
                self._interlocutor_confirmado = True

        publicar(EstadoCerebro.PENSANDO)
        sistema = prompt.armar(self.pizarra)
        if self._saludo_pendiente:
            sistema += "\n\n" + self._saludo_pendiente
        if not self._interlocutor_confirmado:
            sistema += ("\n\n⚠️ AÚN NO SABES QUIÉN TE HABLA en esta sesión: "
                        "los nombres de tu pizarra son de charlas PASADAS. No "
                        "llames a nadie por ningún nombre hasta que la persona "
                        "se presente o confirme quién es.")
        contexto = [{"role": "system", "content": sistema}]
        contexto += self.mensajes[-24:]

        # las marcas ([profundo], [cuento:x]) llegan PARTIDAS entre trozos:
        # se retiene una cola de 40 caracteres y se limpia — al TTS jamás
        # le llega ni un pedazo de marca
        trozos: list[str] = []
        cola = ""
        for delta in voz.generar(contexto,
                                 max_tokens=int(cfg.cerebro.voz.max_tokens)):
            trozos.append(delta)
            cola += delta
            if len(cola) > 40:
                yield _sin_marcas(cola[:-40])
                cola = cola[-40:]
        resto = _sin_marcas(cola, "").rstrip()
        if resto:
            yield resto
        respuesta = "".join(trozos).strip()

        if MARCA_PROFUNDO.search(respuesta):
            publicar(EstadoCerebro.TAREA_COMPLEJA)
            pregunta = texto
            hilo = threading.Thread(
                target=self._reflexionar, args=(pregunta,), daemon=True)
            hilo.start()
        else:
            publicar(EstadoCerebro.ESCUCHANDO)

        m_cuento = MARCA_CUENTO.search(respuesta)
        if m_cuento:
            bus.publicar("cerebro.cuento", slug=m_cuento.group(1))
        self._saludo_pendiente = None        # solo aplica al primer turno
        respuesta_limpia = _sin_marcas(respuesta).strip()
        # freno DURO del vocativo (02/08: 'aún repite mucho el nombre'):
        # si lo usó hace poco, se poda de la réplica — código, no promesa
        respuesta_limpia = self._podar_nombre(respuesta_limpia)
        self.mensajes.append({"role": "assistant", "content": respuesta_limpia})
        self._recientes.append(f"{cfg.robot.nombre}: {respuesta_limpia}")
        self._ultimo_fue_pregunta = respuesta_limpia.rstrip().endswith("?")
        self._pensar_de_fondo()

    def _podar_nombre(self, texto: str) -> str:
        nombres = [n for n in self.pizarra.personas if n and n in texto]
        if not nombres:
            self._turnos_desde_nombre += 1
            return texto
        if self._turnos_desde_nombre >= 4:
            self._turnos_desde_nombre = 0      # esta mención se permite
            return texto
        for n in nombres:                      # poda: «, Álvaro» y «Álvaro, »
            texto = re.sub(rf",\s*{re.escape(n)}(?=[\s.,;:!?])", "", texto)
            texto = re.sub(rf"^{re.escape(n)},\s*", "", texto)
        self._turnos_desde_nombre += 1
        return texto

    def marcar_interrumpido(self, dicho: str | None) -> None:
        """Tras un corte: el historial guarda SOLO lo que sonó (02/08 —
        'respuestas raras': el cerebro creía haber dicho todo)."""
        if not self.mensajes or self.mensajes[-1]["role"] != "assistant":
            return
        if dicho:
            self.mensajes[-1]["content"] = (
                dicho + " …(me interrumpieron aquí; el resto no lo oyeron)")
        else:
            self.mensajes[-1]["content"] += " (me interrumpieron al final)"

    # ── los pensadores de fondo (mudos, espaciados) ──
    def _pensar_de_fondo(self) -> None:
        self._turnos_desde_pensar += 1
        if self._turnos_desde_pensar < int(cfg.cerebro.pensadores_cada_turnos):
            return
        self._turnos_desde_pensar = 0
        recientes = self._recientes[-6:]
        threading.Thread(
            target=self._perfilar_seguro, args=(recientes,), daemon=True).start()

    def _perfilar_seguro(self, recientes: list[str]) -> None:
        try:
            pensadores.perfilar_y_cronicar(self.pizarra, recientes)
        except Exception:                    # noqa: BLE001 — mudo también al fallar
            pass

    def _reflexionar(self, pregunta: str) -> None:
        try:
            profundo.reflexionar(pregunta, self.pizarra,
                                 "\n".join(self._recientes[-6:]))
        except Exception:                    # noqa: BLE001
            self.pizarra.reflexion = ""
        publicar(EstadoCerebro.ESCUCHANDO)

    # ── higiene de salida (la expresión validará también) ──
    def gestos_de(self, respuesta: str) -> tuple[list[str], list[str]]:
        usados = ETIQUETA_GESTO.findall(respuesta)
        validos = gestos_validos()
        return usados, [g for g in usados if g not in validos]

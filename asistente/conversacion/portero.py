#!/usr/bin/env python3
"""M6.1 — EL PORTERO DEL TURNO: el problema central de la integración (f.147).

⚠️ AUDITORÍA 03/08 (tarea 3): el asistente vive en PUSH-TO-TALK (F1; el
continuo F3 quedó desactivado por config — ficha 151). En PTT, la ESCALERA
de interinos (niveles 0-4) casi no interviene: el F1 sobre la voz del robot
corta ANTES de que llegue interino alguno. La escalera queda VIVA y probada
(banco 11/11) para el día que el continuo se reabra con mejor micrófono —
código latente a conciencia, no huérfano. Lo que SÍ trabaja a diario en
PTT: el modo manual (el dedo delimita), el cierre ágil, el dedupe de
fantasmas y la orden de paro que se traga el turno.

Dos oficios en la puerta entre el oído y el cerebro:

1. AGREGAR los fragmentos del MISMO hablante (usuario, 02/08): los finales
   del ASR llegan partidos («¿Puedes darme» + «tres ejemplos»…) — un turno
   se cierra solo cuando pasa la VENTANA sin más voz. Quien se interrumpe a
   sí mismo sigue teniendo UN turno.

2. DECIDIR qué hacer con la voz ajena mientras el robot habla — la escalera
   (cada interino sube solo hasta donde necesita):
     0. vocativo u orden de paro (regex, gratis)         → CORTAR ya
     1. acompañamiento («sí», «ajá», ≤2 palabras)        → IGNORAR
     2. eco (≈ las últimas palabras dichas por el robot) → IGNORAR
     3. habla sostenida (≥4 palabras)                    → PAUSA CORTÉS:
        callar SIN rendirse; el árbitro clasifica: «a mí» → turno nuevo ·
        «entre ellos» → esperar y REANUDAR donde iba (Habla.reanudar)
     4. duda del árbitro                                 → CONTENCIÓN:
        seguir callado; si nadie sigue en la ventana, reanudar

La vara del banco (estilo A32): CERO cortes indebidos — una pausa de más
se perdona; una tijera injusta no.
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata

from asistente.config import cargar

cfg = cargar()

ACOMPANAMIENTOS = {"si", "sí", "ajá", "aja", "mmm", "ok", "okey", "claro",
                   "ya", "bueno", "vale", "jaja", "jajaja", "eso", "exacto",
                   "mm", "uy", "ah", "oh"}
COLGADAS = {"y", "e", "o", "u", "que", "de", "del", "la", "el", "los",
            "las", "mi", "tu", "su", "un", "una", "para", "por", "con",
            "sin", "cuando", "como", "donde", "quisiera", "quiero",
            "puedes", "podrias", "me", "te", "le", "se", "en", "a", "al",
            "pero", "porque", "entonces", "este", "esta", "es", "muy"}
ORDENES_DE_PARO = re.compile(
    r"\b(espera|esperate|espérate|para|cállate|callate|un momento|"
    r"momento|alto|stop|silencio)\b", re.I)


def _normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


class Portero:
    """Sin hilos propios de audio: recibe eventos (interinos y finales) y
    decide. El dueño del bucle le inyecta lo que necesita saber."""

    def __init__(self, robot_hablando, ultimas_del_robot, arbitro_interino,
                 al_cerrar_turno, cortar, pausar, reanudar):
        """robot_hablando() -> bool · ultimas_del_robot() -> str ·
        arbitro_interino(texto) -> 'robot'|'grupo'|'otro'|'duda' ·
        al_cerrar_turno(texto) · cortar() · pausar() · reanudar()"""
        self.robot_hablando = robot_hablando
        self.ultimas_del_robot = ultimas_del_robot
        self.arbitro_interino = arbitro_interino
        self.al_cerrar_turno = al_cerrar_turno
        self.cortar, self.pausar, self.reanudar = cortar, pausar, reanudar
        self._fragmentos: list[str] = []
        self._reloj_cierre: threading.Timer | None = None
        self._pausado = False
        self._candado = threading.Lock()
        self._ultimo_final = ("", 0.0)       # dedupe: el ASR repite finales
        self._ultimo_interino = ""
        self.manual = False                  # PTT: el turno lo cierra el DEDO,
                                             # no el reloj (02/08)
        self._cerrando = False               # soltó F1: el próximo final cierra YA

    # ── entrada 1: INTERINOS (la escalera, solo si el robot habla) ────
    def interino(self, texto: str) -> str:
        """Devuelve el veredicto (para el banco y el registro)."""
        if texto == self._ultimo_interino:
            return "duplicado"                # el ASR re-emite el mismo parcial
        self._ultimo_interino = texto
        if not self.robot_hablando():
            return "libre"                    # nadie que proteger
        n = _normal(texto).strip(" .,!?¿¡")
        palabras = n.split()
        if re.search(rf"\b{_normal(str(cfg.robot.nombre))}\b", n) \
                or ORDENES_DE_PARO.search(n):
            self.cortar()
            return "corte"                    # nivel 0
        if len(palabras) <= 2 and all(p in ACOMPANAMIENTOS for p in palabras):
            return "acompanamiento"           # nivel 1
        eco = _normal(self.ultimas_del_robot())
        if len(palabras) >= 2 and n in eco:
            return "eco"                      # nivel 2
        if len(palabras) >= 4 and not self._pausado:
            self._pausado = True              # nivel 3: pausa cortés
            self.pausar()
            veredicto = self.arbitro_interino(texto)
            if veredicto == "robot":
                self._pausado = False
                self.cortar()
                return "corte_arbitro"
            # «entre ellos» o duda → contención: el final del turno ajeno
            # (o la ventana vacía) decidirá reanudar — lo arma el final()
            return "pausa_" + veredicto
        return "espera"

    # ── entrada 2: FINALES (agregación de fragmentos) ─────────────────
    def final(self, texto: str) -> None:
        texto = texto.strip()
        if not texto:
            return
        # DEDUPE (02/08): tras las conmutaciones del ASR llegan finales
        # REPETIDOS — el mismo texto en <2,5 s es un fantasma, no un turno
        ahora = time.time()
        t_ant, cuando = self._ultimo_final
        if texto == t_ant and ahora - cuando < 2.5:
            return
        self._ultimo_final = (texto, ahora)
        # un final en alfabeto imposible es el suplente DERIVANDO de idioma
        # con ruido (02/08: «ダメドシンコ») — no es un turno de nadie
        letras = [c for c in texto if c.isalpha()]
        if letras and sum(ord(c) > 0x2E80 for c in letras) / len(letras) > 0.3:
            return
        n = _normal(texto).strip(" .,!?¿¡")
        palabras = n.split()
        # una orden de paro PURA produce SILENCIO, no una frase sobre el
        # silencio (02/08: «¡para, para!» → «he parado» con gesto…)
        if len(palabras) <= 5 and ORDENES_DE_PARO.search(n):
            self.cortar()
            with self._candado:
                self._fragmentos = []
                if self._reloj_cierre:
                    self._reloj_cierre.cancel()
            self._pausado = False
            return
        if self.robot_hablando() and not self._pausado:
            # la escalera también filtra finales cortos que no cortaron
            if len(palabras) <= 2 and all(p in ACOMPANAMIENTOS for p in palabras):
                return
            if len(palabras) >= 2 and n in _normal(self.ultimas_del_robot()):
                return
        if self._pausado:
            # el turno ajeno terminó: ¿era para el robot al final?
            self._pausado = False
            veredicto = self.arbitro_interino(texto)
            if veredicto == "robot":
                self.cortar()
            else:
                self.reanudar()               # «como decía…»
                return
        if self.manual:
            with self._candado:              # F1 sostenido: solo acumular
                self._fragmentos.append(texto)
                if self._reloj_cierre:
                    self._reloj_cierre.cancel()
            return
        if self._cerrando:
            with self._candado:              # el final que faltaba: cierre YA
                self._fragmentos.append(texto)
            self._cerrando = False
            self.cerrar_ahora()
            return
        # la ventana ADAPTATIVA (02/08): una frase que SUENA sin terminar
        # (coma final, palabra colgada, muy corta) espera más — pensar en
        # voz alta no fracciona la pregunta
        crudo = texto.rstrip()
        incompleta = (crudo.endswith((",", ";", "…", "-", "—"))
                      or (palabras and palabras[-1] in COLGADAS)
                      or (len(palabras) < 3
                          and not crudo.endswith(("?", ".", "!"))))
        ventana = float(cfg.conversacion.ventana_incompleta_s) if incompleta             else float(cfg.conversacion.ventana_fragmentos_s)
        with self._candado:
            self._fragmentos.append(texto)
            if self._reloj_cierre:
                self._reloj_cierre.cancel()
            self._reloj_cierre = threading.Timer(ventana, self._cerrar)
            self._reloj_cierre.daemon = True
            self._reloj_cierre.start()

    def descartar(self) -> None:
        """Vaciar sin responder (el acorde del parte médico no es un turno)."""
        self._cerrando = False
        with self._candado:
            self._fragmentos = []
            if self._reloj_cierre:
                self._reloj_cierre.cancel()

    def cerrar_ahora(self) -> None:
        """PTT: al soltar F1 (tras la cola del ASR), el turno se cierra YA."""
        self._cerrando = False
        with self._candado:
            if self._reloj_cierre:
                self._reloj_cierre.cancel()
        self._cerrar()

    def soltaron_el_boton(self, cola_s: float) -> None:
        """Cierre ágil (02/08, 'va muy lenta'): si ya hay texto, 0,3 s de
        gracia; si aún no, el PRÓXIMO final cierra al llegar — la cola
        completa queda solo como tope."""
        self.manual = False
        with self._candado:
            hay_texto = bool(self._fragmentos)
        if hay_texto:
            threading.Timer(0.3, self.cerrar_ahora).start()
        else:
            self._cerrando = True
            threading.Timer(cola_s, self.cerrar_ahora).start()

    def _cerrar(self) -> None:
        with self._candado:
            turno = " ".join(self._fragmentos).strip()
            self._fragmentos = []
        if turno:
            self.al_cerrar_turno(turno)

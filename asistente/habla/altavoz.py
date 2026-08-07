#!/usr/bin/env python3
"""M2 — EL ALTAVOZ: envoltorio del demonio C++ `altavoz` (PlayStream en vivo).

El demonio (herramientas/altavoz.cpp, compilado en ~/robot_tools/altavoz)
mantiene la conexión con el servicio de audio del robot y recibe PCM por
stdin en streaming. Este envoltorio le da al resto del habla una interfaz
de tres verbos: enviar() · callar() · cerrar().

Trampas que este módulo absorbe (fichas 39/44/90/91):
  · PlayStream exige 16 kHz · mono · 16 bits — aquí NO se convierte nada:
    quien llama entrega ya ese formato (los motores remuestrean si hace falta)
  · PlayStop corta en 1-2 ms — callar() es fiable a mitad de palabra
  · el flujo perpetuo quedó REFUTADO (ficha 143: retrasa y traga audio;
    el arranque real en ráfaga es ~250 ms) — el parámetro vive latente
  · limpieza de huérfanos al arrancar: un demonio anterior colgado se mata
    antes de lanzar el nuevo (dos demonios = dos streams pisándose)

Eventos que publica en el bus:
  habla.altavoz  {evento: listo|primer_trozo|callado|cola_vacia, t_ms}
"""

from __future__ import annotations

import os
import struct
import subprocess
import threading
from pathlib import Path

from asistente.config import cargar
from asistente.eventos import bus

cfg = cargar()

BIN = Path.home() / "robot_tools" / "altavoz"
LIBS = str(Path.home() / "sdk_arm" / "thirdparty" / "lib" / "aarch64")
FORK_FIFO = Path("/tmp/asistente_fork.pcm")   # el panel la crea y la lee;
                                              # sin lector, el tee no cuesta nada


def limpiar_huerfanos() -> None:
    """Mata demonios de altavoz de sesiones anteriores (patrón sin auto-match)."""
    subprocess.run(["pkill", "-f", "robot_tools/altavo[z]"], check=False)


class Altavoz:
    def __init__(self, perpetuo: bool | None = None):
        self._perpetuo = (bool(cfg.habla.flujo_perpetuo)
                          if perpetuo is None else perpetuo)
        self._proceso: subprocess.Popen | None = None
        self._listo = threading.Event()
        self._candado = threading.Lock()

    # ── ciclo de vida ────────────────────────────────────────────────
    def arrancar(self, espera_s: float = 10.0,
                 limpiar: bool = True) -> None:
        if limpiar:
            limpiar_huerfanos()
        entorno = dict(os.environ, LD_LIBRARY_PATH=LIBS)
        self._proceso = subprocess.Popen(
            [str(BIN), str(cfg.red.interfaz_robot),
             "1" if self._perpetuo else "0", str(cfg.robot.app_audio)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=entorno)
        threading.Thread(target=self._escuchar_eventos, daemon=True).start()
        if not self._listo.wait(espera_s):
            raise RuntimeError("el demonio del altavoz no dijo LISTO — "
                               "¿está compilado ~/robot_tools/altavoz? ¿robot encendido?")

    def cerrar(self) -> None:
        if self._proceso and self._proceso.poll() is None:
            self._mandar(b"Q")
            try:
                self._proceso.wait(3)
            except subprocess.TimeoutExpired:
                self._proceso.kill()
        self._proceso = None

    # ── los tres verbos ──────────────────────────────────────────────
    def enviar(self, pcm: bytes) -> None:
        """PCM 16 kHz/mono/16 bits, del tamaño que sea — el demonio marca el ritmo."""
        self._mandar(b"A", pcm)
        self._bifurcar(pcm)

    _fork_fd: int | None = None

    def _bifurcar(self, pcm: bytes) -> None:
        """EL FORK DE AUDIO (03/08): copia del PCM a la tubería que el panel
        sirve por HTTP — oír al robot en computador/tablet/celular. Sin
        lector (ENXIO) no cuesta nada; jamás bloquea al altavoz real."""
        try:
            if self._fork_fd is None:
                self._fork_fd = os.open(str(FORK_FIFO),
                                        os.O_WRONLY | os.O_NONBLOCK)
            os.write(self._fork_fd, pcm)
        except OSError:
            if self._fork_fd is not None:
                try:
                    os.close(self._fork_fd)
                except OSError:
                    pass
            self._fork_fd = None

    def callar(self) -> None:
        """Vacía la cola y corta EN CURSO (PlayStop, 1-2 ms) — a mitad de palabra."""
        self._mandar(b"C")

    def flujo_perpetuo(self, encendido: bool) -> None:
        self._perpetuo = encendido
        self._mandar(b"P", b"\x01" if encendido else b"\x00")

    # ── tuberías ─────────────────────────────────────────────────────
    def _mandar(self, tipo: bytes, carga: bytes = b"") -> None:
        if not self._proceso or self._proceso.poll() is not None:
            if tipo in (b"C", b"Q"):
                return                       # callar/cerrar sobre un muerto: nada
            raise RuntimeError("el demonio del altavoz no está en marcha")
        with self._candado:
            self._proceso.stdin.write(tipo + struct.pack("<I", len(carga)) + carga)
            self._proceso.stdin.flush()

    def _escuchar_eventos(self) -> None:
        for linea in self._proceso.stdout:
            partes = linea.decode(errors="replace").split()
            if not partes:
                continue
            evento = partes[0].lower()
            t_ms = int(partes[1]) if len(partes) > 1 else None
            if evento == "listo":
                self._listo.set()
            bus.publicar("habla.altavoz", evento=evento, t_ms=t_ms)

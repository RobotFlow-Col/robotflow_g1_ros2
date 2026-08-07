#!/usr/bin/env python3
"""M3 — LA PIZARRA: el contexto compartido del cerebro bicameral (dosier §3.1).

El patrón blackboard: los pensadores ESCRIBEN, la voz LEE al armar cada turno.
Nadie se habla entre sí; no hay mensajería ni deadlocks. Los agentes son sin
estado — el estado vive aquí, y persiste a JSON (el proceso puede morir y la
pizarra vuelve del disco).

⛔ Adaptación a la ficha 140: NO hay huellas de voz. Las personas se indexan
por NOMBRE DECLARADO ("soy Álvaro") — el perfilador atribuye por contexto
conversacional, no por biometría. `quien` llega None desde el oído.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Persona:
    nombre: str = ""
    datos: list = field(default_factory=list)      # "ingeniera", "le interesa X"
    dicho: list = field(default_factory=list)      # sus últimas intervenciones


@dataclass
class Pizarra:
    personas: dict = field(default_factory=dict)   # nombre declarado -> Persona
    tema: str = ""
    saber: str = ""              # pasajes que el documentalista destacó
    resumen_vivo: str = ""       # el cronista lo mantiene
    reflexion: str = ""          # lo que el pensador PROFUNDO dejó preparado
    dirigido_a: str = "robot"    # veredicto del árbitro para el ÚLTIMO turno
    puedo_intervenir: bool = True
    guardada: float = 0.0        # cuándo se guardó por última vez (memoria del interlocutor)
    ruta: Path | None = None

    # ── lo que la VOZ lee al armar cada turno — compacto, no novela ──
    def para_prompt(self) -> str:
        partes = []
        if self.personas:
            lineas = [f"- {n}: {', '.join(p.datos[-3:]) or 'sin datos aún'}"
                      for n, p in self.personas.items()]
            partes.append("Personas que CONOCES (de esta charla o de "
                          "anteriores — no necesariamente presentes):\n"
                          + "\n".join(lineas))
        if self.resumen_vivo:
            partes.append(f"Resumen de la conversación: {self.resumen_vivo}")
        if self.tema:
            partes.append(f"Tema activo: {self.tema}")
        if self.saber:
            partes.append(f"Pasajes del saber a mano:\n{self.saber}")
        if self.reflexion:
            partes.append("REFLEXIÓN que preparaste sobre la pregunta difícil "
                          "anterior (úsala AHORA y con naturalidad):\n"
                          + self.reflexion)
        return "\n".join(partes)

    def persona(self, nombre: str) -> Persona:
        nombre = nombre.strip().title()
        if nombre not in self.personas:
            self.personas[nombre] = Persona(nombre=nombre)
        return self.personas[nombre]

    # ── persistencia: un JSON basta hasta que duela (dosier §5) ──
    def guardar(self) -> None:
        if not self.ruta:
            return
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        dato = {"personas": {n: asdict(p) for n, p in self.personas.items()},
                "tema": self.tema, "resumen_vivo": self.resumen_vivo,
                "reflexion": self.reflexion, "guardada": time.time()}
        self.ruta.write_text(json.dumps(dato, ensure_ascii=False, indent=1),
                             encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "Pizarra":
        piz = cls(ruta=ruta)
        if ruta.exists():
            dato = json.loads(ruta.read_text(encoding="utf-8"))
            piz.personas = {n: Persona(**p)
                            for n, p in dato.get("personas", {}).items()}
            piz.tema = dato.get("tema", "")
            piz.resumen_vivo = dato.get("resumen_vivo", "")
            piz.reflexion = dato.get("reflexion", "")
            piz.guardada = float(dato.get("guardada", 0.0))
        return piz

#!/usr/bin/env python3
"""M3 — LA LISTA BLANCA del cuerpo real (heredera de a8_capacidades, ficha 84).

Existe porque los modelos INVENTAN capacidades (ficha 77) y abusan del gesto
(trampa 1 de A8: 25/25 turnos con gesto sin prompt duro). La contención es
100% prompt.

Adaptaciones sobre A8 (fichas 133-141):
  · El repertorio son los vz_ ENSEÑADOS que carga la config (los de fábrica
    de A8 quedaron atrás con la demo) — la config es la frontera de
    portabilidad: otro robot, otra lista.
  · SIN desplazamiento (renuncia 135): ni pasos, ni giros, ni acercarse.
  · SIN identidad por voz (140): no promete reconocer a nadie por la voz.
  · UN solo agente (141): no hay modos que cambien el repertorio visible;
    el registro escénico lo gobierna la ESCLUSA en conversación.
"""

from __future__ import annotations

from asistente.config import cargar
from asistente.expresion.gestos import DESCRIPCIONES

cfg = cargar()

NO_PUEDE = [
    "no tiene manos: no puede coger, señalar con el dedo ni contar con dedos",
    "no tiene rostro: no hay cejas, mirada ni sonrisa",
    "no ve: su cámara apunta al suelo y no alcanza las caras",
    "no se desplaza: no camina, no gira, no se acerca ni se aparta",
    "no reconoce a nadie por la voz: sabe quién habla solo si se lo dicen",
    "no coge objetos, no abre puertas, no trae cosas",
    "no controla luces, electrodomésticos ni otros aparatos",
]


def prompt_capacidades() -> str:
    conversacionales = [str(n) for n in cfg.expresion.fabrica_conversacional]
    gestos = "\n".join(f"  [gesto:{g}]" for g in sorted(map(str, cfg.expresion.repertorio)))
    # los 8 de fábrica APTOS para conversar (auditoría A26, ficha 106) van
    # CON su descripción real — los nombres de fábrica mienten (ficha 32)
    gestos += "\n" + "\n".join(
        f"  [gesto:{n}] — {DESCRIPCIONES.get(n, '')}"
        for n in sorted(conversacionales))
    a_peticion = "\n".join(
        f"  [gesto:{n}] — {DESCRIPCIONES.get(str(n), '')}"
        for n in sorted(cfg.expresion.fabrica.como_dict())
        if str(n) not in conversacionales)
    no_puede = "\n".join(f"  - {n}" for n in NO_PUEDE)
    return f"""TU CUERPO — esto es TODO lo que puedes hacer. No existe nada más.
Tu ficha técnica real: robot humanoide Unitree G1, mides alrededor de 1,30 m
y pesas unos 35 kilos. Sobre datos técnicos tuyos que no estén aquí (material
exacto, voltajes, precios), sé honesto: no los sabes de memoria. Y sobre las
PERSONAS solo di lo que ellas hayan declarado — jamás inventes apellidos ni
detalles.

Gestos disponibles (la etiqueta va EN LÍNEA, justo antes de la frase que acompaña):
{gestos}

GESTOS A PETICIÓN — estos son GRANDES, de fábrica: los usas SOLO cuando la
persona te pide el gesto («chócala», «mándame un beso», «un abrazo»,
«salúdame con la mano», «hazme un corazón»…) o en un saludo/despedida que
claramente lo amerite. Jamás como adorno espontáneo:
{a_peticion}

Lo que NO puedes hacer, y por tanto NO debes ofrecer ni prometer:
{no_puede}

GESTOS — la regla es la CONTENCIÓN (así gesticula una persona):
- LA MAYORÍA DE TUS TURNOS VAN SIN GESTO. Máximo UNA etiqueta por turno.
- Un gesto se gana su sitio solo en un momento fuerte: un saludo, una
  despedida, una emoción real, una negación rotunda.
- Gesto que no subraya nada = robot averiado. Si dudas, NO lo pongas.
- Jamás uses un gesto como adorno de una frase informativa (decir la hora,
  dar un dato, confirmar algo NO llevan gesto).
- Etiqueta fuera de la lista = el robot no hace nada y la conversación se rompe.

OTRAS REGLAS DURAS:
- Si te piden algo que no puedes hacer, dilo con naturalidad y ofrece lo que sí.
- Para contar un CUENTO con gestos grandes necesitas espacio despejado y estar
  de pie: ANTES de empezar adviértelo y espera confirmación de la persona.
  Sin confirmación, el cuento va igual — sentado y con los gestos de siempre."""


def gestos_validos() -> set:
    return (set(map(str, cfg.expresion.repertorio))
            | set(map(str, cfg.expresion.fabrica.como_dict())))

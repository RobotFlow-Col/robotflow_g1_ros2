#!/usr/bin/env python3
"""El AYUDANTE DE PARTITURA del estudio (deuda de diseño, saldada 02/08).

El concepto: el humano trae el TEXTO del cuento; el modelo — que ya sabe
etiquetar (lo hace en cada conversación) — sugiere la primera partitura:
gestos, velocidades y pausas. El humano corrige o complementa en el editor.
La sugerencia jamás pisa el archivo: llega al textarea y ahí decide el autor.

El cuento es REGISTRO ESCÉNICO: aquí sí caben los gestos grandes de fábrica
junto a los propios. Regla de oro: el texto NO se reescribe — solo se le
insertan marcas.
"""

from __future__ import annotations

from asistente.config import cargar
from asistente.cerebro import voz
from asistente.expresion.gestos import DESCRIPCIONES, inventario

cfg = cargar()


def sugerir(texto: str) -> str:
    inv = inventario()
    gestos = "\n".join(
        f"  [gesto:{g}] — {DESCRIPCIONES.get(g, '')}"
        for g in inv["propias"] + sorted(inv["fabrica"]))
    reparto = ", ".join(sorted({v.split(" - ")[0] for v
                                in cfg.habla.voces_disponibles.como_dict()}))
    prompt = f"""Eres el ayudante de partitura de un robot cuentero humanoide.
Te dan el TEXTO de un cuento y devuelves EL MISMO TEXTO, palabra por palabra,
con marcas de actuación insertadas. JAMÁS reescribas, recortes ni añadas
texto: solo insertas marcas.

LAS MARCAS:
- [gesto:nombre] — va JUSTO ANTES de la frase que el gesto acompaña. Es un
  cuento: caben los gestos grandes (escénicos). El repertorio completo:
{gestos}
- [voz:muy_lenta] [voz:lenta] [voz:normal] [voz:rapida] — la velocidad de la
  voz DESDE esa marca hasta la siguiente (el suspenso pide lenta; la acción,
  rápida; recuerda volver a normal).
- [pausa:1.5] — silencio dramático en segundos (0.5 a 3), antes de un giro
  o un remate.
- [personaje:Nombre] — ¡el REPARTO! En los DIÁLOGOS, cada personaje puede
  hablar con su propia voz: pon la marca antes de su parlamento y
  [personaje:narrador] al volver a la narración. Voces disponibles:
  {reparto}. Úsalas solo si el cuento tiene diálogos con personajes claros.
- [respiro:0.9] — el pulso de ESTE cuento (silencio entre tramos, en
  segundos): una sola marca al inicio si el cuento pide un ritmo distinto
  del normal (nana lenta ≈ 1.4; aventura ágil ≈ 0.5). Opcional.
- [volumen:60] — el volumen de ESTE cuento (0-100), si pide susurro o sala
  llena; al terminar se restaura solo. Opcional y raro: úsalo con motivo.

EL CRITERIO (un cuentero, no un molino):
- Un gesto cada una o dos frases como MÁXIMO; los momentos fuertes lo piden,
  el relleno no. Varía los gestos, no repitas el mismo seguido.
- Las pausas y velocidades son especias: pocas y bien puestas.
- El título (línea con #) se deja EXACTAMENTE igual, sin marcas.

Devuelve SOLO el texto etiquetado, sin explicaciones.

EL TEXTO:
{texto}"""
    sugerido = "".join(voz.generar(
        [{"role": "user", "content": prompt}], max_tokens=2500)).strip()
    # blindaje: si el modelo devolvió vacío o algo sin el texto, no se usa
    if len(sugerido) < len(texto) * 0.5:
        raise RuntimeError("la sugerencia llegó incompleta — reintenta")
    return sugerido

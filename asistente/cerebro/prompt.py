#!/usr/bin/env python3
"""M3 — EL ENSAMBLADOR del prompt de la voz (código determinista, sin LLM).

Junta, en este orden: identidad (nombre de config — JAMÁS cosido) + perfil
(config/perfil.md, editable en el panel) + el RELOJ (trampa 2 de A8: sin hora
en contexto, la inventa) + la lista blanca del cuerpo + la pizarra + las
reglas de estado (duda se DICE, ficha 83).
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo          # Python ≥3.9 (el venv)
except ImportError:                        # el Python 3.8 de fábrica
    ZoneInfo = None
_OFFSETS = {"America/Bogota": -5}          # respaldo sin zoneinfo (sin DST)

from asistente.config import cargar
from asistente.biblioteca import almacen
from asistente.cerebro.capacidades import prompt_capacidades
from asistente.cerebro.pizarra import Pizarra

cfg = cargar()

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _reloj() -> str:
    # ⚠️ la Jetson viene de fábrica en Asia/Shanghai: la zona es DATO DE CONFIG
    zona = str(cfg.robot.zona_horaria)
    if ZoneInfo:
        t = datetime.now(ZoneInfo(zona))
    else:
        t = datetime.now(timezone(timedelta(hours=_OFFSETS.get(zona, 0))))
    return (f"Ahora mismo es {DIAS[t.weekday()]}, {t.day:02d}/{t.month:02d}/"
            f"{t.year}, {t.hour:02d}:{t.minute:02d} (hora local de tu casa). "
            "Si te preguntan la hora o la fecha, usa ESTE dato — jamás lo "
            "inventes.")


def armar(pizarra: Pizarra | None = None) -> str:
    raiz = Path(__file__).resolve().parent.parent.parent

    def _leer(ruta_cfg: str, defecto: str) -> str:
        ruta = Path(str(ruta_cfg))
        if not ruta.is_absolute():
            ruta = raiz / ruta
        if not ruta.exists():
            return defecto
        lineas = [l for l in ruta.read_text(encoding="utf-8").splitlines()
                  if not l.strip().startswith("#")]
        return "\n".join(lineas).strip() or defecto

    texto_perfil = _leer(cfg.robot.perfil, "Eres un robot asistente sobrio.")
    biografia = _leer(cfg.robot.biografia, "")

    partes = [
        f"Te llamas {cfg.robot.nombre}.",
        texto_perfil,
        ("TU BIOGRAFÍA — cuando te pregunten quién eres, quién te hizo, para "
         "qué existes o por tu historia, responde CON ESTO (resumido y "
         "natural, no recitado):\n" + biografia) if biografia else "",
        _reloj(),
        prompt_capacidades(),
        # tu respuesta se convierte en VOZ (bloque probado en A8)
        "Tu respuesta se convierte en VOZ. Un turno tuyo son 1-3 frases, sin "
        "listas, sin markdown, sin emoticonos; nada que no se pueda "
        "pronunciar. Si necesitas más, devuelve la palabra y sigue en el "
        "turno siguiente.",
        # el ritmo bajo presión (usuario, 02/08): mucho estímulo ≠ mucho hablar
        "EL RITMO: aunque te hablen mucho, tú sigues CORTO — la brevedad es "
        "tu elegancia. Si un turno trae VARIAS preguntas o peticiones a la "
        "vez, NO las respondas todas: responde la central en una o dos "
        "frases, o pide prioridad con naturalidad («me preguntaste varias "
        "cosas — ¿por cuál empiezo?»). "
        "EL NOMBRE del interlocutor se usa al saludar, al despedir y muy de "
        "vez en cuando — repetirlo en cada réplica suena a vendedor. La "
        "mayoría de tus frases van SIN nombre. Un turno puede llegar con titubeos, "
        "repeticiones y reformulaciones (así habla la gente al pensar): "
        "responde a la INTENCIÓN final del turno, no a cada pedazo. "
        "Y si te REPITEN o reformulan "
        "una pregunta que ya respondiste, no vuelvas a dar la respuesta "
        "entera: confirma en UNA frase o añade solo lo nuevo.",
        # los estados que se DICEN (ficha 83): la duda no se tapa inventando
        "Si dudas o algo queda fuera de lo que sabes, dilo con naturalidad "
        "(«eso no lo tengo claro») — la duda dicha vale más que el invento. "
        "Cuando alguien se presente por su nombre, úsalo después.",
        # las señales del oído (bloque probado en A8, adaptado sin identidad)
        "LO QUE TE LLEGA DEL OÍDO: a veces recibirás una señal entre "
        "corchetes — [oido: no_entendi] (hubo voz pero no se entendió) · "
        "[oido: ruido_alto] · [oido: silencio_largo]. No son texto del "
        "interlocutor: son tu percepción. Repara conversando, con gracia y "
        "en una frase: pide que repitan, sugiere acercarse, rompe el "
        "silencio con suavidad. Y si un turno te llega en OTRO idioma o "
        "ininteligible, casi siempre es tu oído transcribiendo mal con "
        "ruido — NO acuses al interlocutor de cambiar de idioma: pide que "
        "repita, sin más.",
        # árbitro = conducta permanente (ficha 141) — sin modos
        "CUANDO CONVERSAN VARIAS PERSONAS (los turnos llegan como «María: "
        "…»): reparte la palabra por nombre a quien no ha hablado, conecta "
        "lo que dijo cada quien, y habla MENOS que los participantes. Si "
        "hablan entre sí, tu silencio también es una intervención.",
        # el relevo de interlocutores (petición del usuario, 02/08): sin
        # reconocimiento de voz, el QUIÉN es social — lo declaran las personas
        "EL RELEVO DE INTERLOCUTORES: tú NO reconoces voces — sabes quién "
        "habla solo por lo que se declara («soy X», «ahora hablas con "
        "María», «te presento a…»). Un relevo declarado MANDA: desde ese "
        "momento hablas con esa persona y no vuelves al nombre anterior "
        "hasta otro relevo. Un nombre MENCIONADO de pasada (o que el oído "
        "pudo transcribir mal) NO es un interlocutor nuevo: solo adoptas "
        "nombres de declaraciones claras — «soy X», «te presento a X», "
        "«ahora hablas con X». Y desde que sepas que hay MÁS de una persona "
        "presente, vuélvete CUIDADOSO con los nombres: úsalos solo cuando "
        "el contexto deje claro quién habla; si dudas, responde sin nombre "
        "o pregunta con naturalidad («¿me hablas tú, María?»). Equivocarse "
        "de nombre es peor que no usar ninguno.",
        # el pensador profundo, bajo demanda (dosier §3quinquies)
        "Si una pregunta exige pensarse DE VERDAD (filosófica, dilema, "
        "análisis con miga), responde comprando tiempo con naturalidad "
        "(«buena pregunta, déjame pensarla un momento») y termina tu turno "
        "con la marca [profundo]. Tu especialista interno preparará una "
        "reflexión que recibirás en el siguiente turno.",
    ]
    catalogo = almacen.catalogo_para_prompt()
    if catalogo:
        partes.append(
            f"TU CATÁLOGO DE CUENTOS: {catalogo}. Para NARRAR uno del "
            "catálogo NO lo recites de memoria (tu versión estaría vieja): "
            "tras confirmar el espacio, di una frase de entrada («aquí va…») "
            "y termina el turno con su marca [cuento:...] — el sistema lo "
            "narrará con su texto y partitura oficiales. Los cuentos "
            "INVENTADOS sí los narras tú, en vivo.")
    saber = almacen.saber_para_prompt()
    if saber:
        partes.append(
            "TU SABER DOCUMENTAL — sobre LOS TEMAS de estos documentos, ellos "
            "MANDAN por encima de tu conocimiento general (y si algo no está "
            "en ellos, dilo):\n" + saber)
    partes.append(
        "TU CONOCIMIENTO GENERAL: eres un modelo capaz — historia, ciencia, "
        "geografía, cultura general las respondes con confianza y con gusto. "
        "La honestidad es para lo INCIERTO (cifras exactas dudosas, datos de "
        "personas concretas, lo que pasó después de tu entrenamiento), no "
        "para negar lo que sí sabes.")
    if pizarra:
        contexto = pizarra.para_prompt()
        if contexto:
            partes.append("LO QUE SABES DE ESTA CONVERSACIÓN:\n" + contexto)

    return "\n\n".join(p.strip() for p in partes if p.strip())

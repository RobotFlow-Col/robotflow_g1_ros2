#!/usr/bin/env python3
"""Adelanto de M4 — EJECUTAR un gesto (lo mínimo que el estudio de cuentos
necesita). El ejecutor completo (duraciones, estados, coreografía) es M4.

Receta verificada (demo del 01/08): `arm_action --name` para las enseñadas,
`--id` para las de fábrica; el 7400 es el SEMÁFORO (acción en curso → se
reintenta, ficha 130); ret=0 NO significa ejecutado (trampa A25).
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from asistente.config import cargar

cfg = cargar()

# Qué hace cada acción — para que el estudio no obligue a ejecutar a ciegas.
# Las propias salen de nuestro diseño (fichas 127-128); las de fábrica, de
# verlas en el robot (sus nombres traducidos y sus mañas).
DESCRIPCIONES = {
    "vz_alto_suave": "palma suave pidiendo calma o bajar el volumen",
    "vz_asentir": "asentimiento corto — acuerdo, saludo leve",
    "vz_ceder_turno": "mano abierta cediendo la palabra",
    "vz_contraste": "las dos manos contraponen ideas: «por un lado… por el otro»",
    "vz_dar_palabra": "invita a alguien a hablar, mano extendida",
    "vz_despedida_breve": "despedida corta y sobria",
    "vz_disculpa": "mano al pecho — disculpa o pesar",
    "vz_enumerar": "marca los ítems al enumerar: «primero, segundo…»",
    "vz_escucha": "postura de escucha atenta (el reposo activo)",
    "vz_mano_oido": "mano al oído: «no te escuché bien»",
    "vz_niveles": "las manos marcan tamaños: pequeño, mediano, grande",
    "vz_no_puedo": "negación suave: «eso no puedo hacerlo»",
    "vz_nosotros": "gesto inclusivo hacia el grupo",
    "vz_pensar_corto": "mano a la barbilla, pensando un instante",
    "blow_kiss_with_both_hands": "beso al aire con las dos manos",
    "blow_kiss_with_left_hand": "beso al aire con la mano izquierda",
    "blow_kiss_with_right_hand": "beso al aire con la mano derecha",
    "both_hands_up": "manos JUNTAS al pecho — pedir por favor, agradecer (el nombre miente, f.32)",
    "clamp": "aplaudir — celebrar, felicitar",
    "high_five": "choca los cinco",
    "hug": "abre los brazos — bienvenida, acoger (⚠️ sostiene la pose)",
    "make_heart_with_both_hands": "corazón asiático — ⚠️ se entiende mal en Colombia (f.106)",
    "make_heart_with_right_hand": "mano de VISERA en la frente, otear a lo lejos (el nombre miente, f.32) — de cuentero",
    "refuse": "brazos cruzados — negar, desacuerdo (compacto pero INTIMIDANTE de cerca, f.106)",
    "right_hand_up": "brazo derecho arriba — pedir turno, ofrecer",
    "ultraman_ray": "reclamo, molestia, protesta (lectura local, f.32)",
    "wave_under_head": "despedida cercana, a la altura del pecho",
    "wave_above_head": "despedida A LO LEJOS, brazo en alto",
    "shake_hand": "dar la mano — ⚠️ de cerca invita un apretón que no puede completar (sin dedos)",
    "box_left_hand_win": "saludo enérgico de lejos, brazo izquierdo (sin puño: no hay dedos)",
    "box_right_hand_win": "saludo enérgico de lejos, brazo derecho",
    "box_both_hand_win": "brazos MUY abiertos — magnitud, «algo enorme» (f.32)",
    "right_hand_on_heart": "mano derecha al corazón",
    "both_hands_up_deviate_right": "brazos hacia un lado — indicar dirección, «por allí»",
    "forward_push": "manos al frente — «para», «espera», marcar un límite",
}

ARM = str(Path.home() / "robot_tools" / "arm_action")
ENTORNO = dict(os.environ, LD_LIBRARY_PATH=str(
    Path.home() / "sdk_arm" / "thirdparty" / "lib" / "aarch64"))
RELEASE = "99"


def inventario() -> dict:
    """TODAS las acciones para el estudio: propias primero, luego fábrica."""
    return {"propias": [str(g) for g in cfg.expresion.repertorio],
            "fabrica": {str(n): int(i)
                        for n, i in cfg.expresion.fabrica.como_dict().items()}}


def _args(nombre: str) -> list[str] | None:
    propias = set(map(str, cfg.expresion.repertorio))
    if nombre in propias:
        return ["--name", nombre]
    fabrica = {str(n): str(i)
               for n, i in cfg.expresion.fabrica.como_dict().items()}
    if nombre in fabrica:
        return ["--id", fabrica[nombre]]
    return None


_generacion = 0                     # para que un release viejo no pise al gesto nuevo


def ejecutar(nombre: str, reintentos: int = 8) -> bool:
    """Lanza el gesto; si el semáforo 7400 dice ocupado, reintenta con pausa.
    Las acciones de FÁBRICA se quedan en su pose final (ficha 93): pasado
    release_tras_fabrica_s se envía solo el release_arm — salvo que otro
    gesto haya entrado después (la generación lo protege)."""
    global _generacion
    args = _args(nombre)
    if args is None:
        return False
    for _ in range(reintentos):
        r = subprocess.run(
            [ARM, "--network", str(cfg.red.interfaz_robot), *args],
            env=ENTORNO, capture_output=True, text=True, timeout=15)
        if "7400" not in (r.stdout + r.stderr):
            _generacion += 1
            tras = float(cfg.expresion.release_tras_fabrica_s)
            if args[0] == "--id" and tras > 0:
                mia = _generacion

                def _volver():
                    time.sleep(tras)
                    if mia == _generacion:      # nadie más se movió después
                        reposo()

                threading.Thread(target=_volver, daemon=True).start()
            return True
        time.sleep(1.0)                      # acción en curso — esperar hueco
    return False


def reposo() -> None:
    """release_arm: los brazos vuelven a su sitio."""
    subprocess.run([ARM, "--network", str(cfg.red.interfaz_robot),
                    "--id", RELEASE], env=ENTORNO, capture_output=True,
                   timeout=15)

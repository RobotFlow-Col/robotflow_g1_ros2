#!/usr/bin/env python3
"""M3.3 — EL ENSAYO del cuento: texto + partitura → voz EN VIVO + gestos.

El botón «ensayar» del estudio lanza este guion (bajo el venv); «detener»
manda SIGTERM — aquí se corta la voz (callar) y los brazos vuelven (99).

Sincronía de ensayo (la fina es de M4): el texto se parte por etiquetas;
cada tramo se DICE con la voz del cuentero, y su gesto sale con el offset
de config (voz_primero, ficha 128). La duración real del audio la da el
propio decir() (bytes de PCM), no una estimación.

LA PARTITURA (lo que el estudio inserta):
  [gesto:x]        un gesto del inventario, al tramo que sigue
  [voz:lenta]      modulación por VELOCIDAD — la única verificada (ficha 95).
                   muy_lenta · lenta · normal · rapida · muy_rapida
  [pausa:1.5]      silencio dramático de N segundos
  [personaje:X]    ¡EL REPARTO! (ficha 89: voces por personaje) — la voz
                   cambia a la de X (elenco de Cartesia, resolvedor
                   tolerante) hasta la próxima marca; [personaje:narrador]
                   vuelve a la voz del cuentero
  [respiro:0.9]    el pulso de ESTE cuento (03/08): la respiración entre
                   tramos, por encima del compás general del panel — una
                   nana no respira como una aventura
  [volumen:60]     el volumen de ESTE cuento (0-100): susurro de nana o
                   sala llena — al terminar (o al detener) se RESTAURA el
                   volumen general de config

⚠️ Mueve el robot (brazos/torso). El operador lo sabe: él pulsó ensayar.

Uso:  ensayo.py <slug>
"""

import re
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from asistente.config import cargar                   # noqa: E402
from asistente.biblioteca import almacen              # noqa: E402
from asistente.expresion import gestos                # noqa: E402
from asistente.habla.elenco import voz_id as _voz_id  # noqa: E402
from asistente.habla.estados import Habla             # noqa: E402

cfg = cargar()

PIDFILE = Path(str(cfg.rutas.avisos)).expanduser().parent / "ensayo.pid"

# El compás del cuentero — vive en config (mandos en el panel, §Expresión):
ARRANQUE_S = float(cfg.expresion.compas_arranque_s)
RESPIRO_S = float(cfg.expresion.compas_respiro_s)


def main() -> None:
    dato = almacen.cuento(sys.argv[1])
    if not dato:
        raise SystemExit(f"cuento no hallado: {sys.argv[1]}")

    PIDFILE.parent.mkdir(parents=True, exist_ok=True)
    PIDFILE.write_text(str(__import__("os").getpid()))

    h = Habla()

    def parar(*_):
        h.callar()
        h.cerrar()
        gestos.reposo()
        PIDFILE.unlink(missing_ok=True)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, parar)
    signal.signal(signal.SIGINT, parar)

    h.arrancar(limpiar_huerfanos=False)   # convive con el altavoz de la conversación
    voz_id = _voz_id(str(cfg.habla.elenco.cuentero))
    offsets = cfg.expresion.offsets_s

    # cuerpo sin el título; partir por etiquetas conservándolas
    cuerpo = "\n".join(l for l in dato["texto"].splitlines()
                       if not l.startswith("# "))
    piezas = re.split(
        r"(\[(?:gesto|voz|pausa|personaje|respiro|volumen):[A-Za-zÁÉÍÓÚáéíóúñ_0-9.]+\])",
        cuerpo)

    VELOCIDADES = {"muy_lenta": "slowest", "lenta": "slow", "normal": None,
                   "rapida": "fast", "muy_rapida": "fastest"}
    gesto_pendiente = None
    velocidad = None
    voz_actual = voz_id                      # arranca con el cuentero
    respiro = RESPIRO_S                      # el general, salvo marca propia
    volumen_tocado = False

    def _volumen(n: int) -> None:
        import subprocess
        subprocess.run([str(Path.home() / "robot_tools" / "volumen_poner"),
                        str(max(0, min(100, n)))], check=False,
                       capture_output=True, timeout=10)
    try:
        for pieza in piezas:
            m = re.fullmatch(r"\[volumen:([0-9]+)\]", pieza)
            if m:
                _volumen(int(m.group(1)))
                volumen_tocado = True
                continue
            m = re.fullmatch(r"\[respiro:([0-9.]+)\]", pieza)
            if m:
                respiro = min(float(m.group(1)), 5.0)
                continue
            m = re.fullmatch(r"\[personaje:([A-Za-zÁÉÍÓÚáéíóúñ_]+)\]", pieza)
            if m:
                nombre = m.group(1)
                if nombre.lower() in ("narrador", "cuentero"):
                    voz_actual = voz_id
                else:
                    try:
                        voz_actual = _voz_id(nombre)
                    except Exception:        # noqa: BLE001 — sin drama:
                        pass                 # voz desconocida = sigue la actual
                continue
            m = re.fullmatch(r"\[voz:([a-z_]+)\]", pieza)
            if m:
                velocidad = VELOCIDADES.get(m.group(1))
                continue
            m = re.fullmatch(r"\[pausa:([0-9.]+)\]", pieza)
            if m:
                time.sleep(min(float(m.group(1)), 10.0))
                continue
            m = re.fullmatch(r"\[gesto:([a-z_0-9]+)\]", pieza)
            if m:
                gesto_pendiente = m.group(1)
                continue
            tramo = " ".join(pieza.split())
            if not tramo:
                continue
            t0 = time.time()
            h.decir(tramo, voz_id=voz_actual, velocidad=velocidad)
            if gesto_pendiente:
                try:
                    espera = float(offsets[gesto_pendiente])
                except Exception:                     # noqa: BLE001
                    espera = float(offsets["defecto"])
                # el offset se cuenta desde que la voz SUENA, no desde el
                # envío — si no, el gesto se adelanta a su frase (visto 02/08)
                time.sleep(ARRANQUE_S + espera)
                gestos.ejecutar(gesto_pendiente, reintentos=3)
                gesto_pendiente = None
            h.espera_fin(120)
            # el audio EMPIEZA a sonar ~ARRANQUE_S después de t0: si el tramo
            # siguiente entra antes de que el actual TERMINE de sonar, lo pisa
            # (decir() corta siempre) — eso sonaba "a la carrera"
            resto = h.pcm_enviado / 32000.0 - (time.time() - t0) + ARRANQUE_S
            if resto > 0:
                time.sleep(resto)
            time.sleep(respiro)
    finally:
        if volumen_tocado:                   # el general vuelve SIEMPRE
            _volumen(int(cfg.habla.volumen))
        h.cerrar()
        gestos.reposo()
        PIDFILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

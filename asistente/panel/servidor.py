#!/usr/bin/env python3
"""El PANEL DE CONTROL del asistente — todas las secciones del diseño, en pestañas.

Estructura anticipada COMPLETA (dosier de control, para que no crezca caótico):
  🤖 Asistente · 🎤 Micrófono · 🧠 Servicios · 🔊 Habla · 🎭 Expresión ·
  📚 Biblioteca (M3) · 📏 Límites (parcial) · 📊 Estado (parcial) · 📡 Red

Reglas de la casa (ensayos C1-C3 + verificación del 02/08):
  · charset=utf-8 SIEMPRE · claves jamás mostradas ni registradas
  · NO registrar estados imposibles (409) · idioma de OPERADOR en la interfaz
  · el nombre del robot es CONFIGURABLE — nunca cosido en código
  · tras escribir, recargar EN EL ACTO (nada de esperar al vigilante)

Solo red local. Stdlib + pyyaml.
"""

from __future__ import annotations

import html
import json
import socket
import struct
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from asistente.config import (cargar, claves_presentes, editar_yaml,   # noqa: E402
                              escribir_clave, reemplazar_bloque_yaml,
                              NOMBRES_DE_CLAVES)

cfg = cargar()
_RAIZ = Path(__file__).resolve().parent.parent.parent


# ═══════════════════════════════════════════════════════════════════════════
#  LOS SERVICIOS — descripción, prueba real y opciones de cada uno
# ═══════════════════════════════════════════════════════════════════════════
def _leer_clave(nombre: str) -> str | None:
    """Lee UNA clave del fichero para hacer una prueba real. El valor no sale
    de esta función salvo hacia el proveedor por HTTPS — jamás a la página."""
    ruta = Path(str(cfg.rutas.claves)).expanduser()
    if not ruta.exists():
        return None
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip().removeprefix("export ").strip()
        if limpia.startswith(nombre + "="):
            valor = limpia.split("=", 1)[1].strip()
            # el shell se come las comillas al hacer source; aquí también
            return valor.strip("'\"") or None
    return None


def _http(url: str, cabeceras: dict) -> tuple[bool, str]:
    try:
        cabeceras = {"User-Agent": "asistente-g1/panel", **cabeceras}
        pet = urllib.request.Request(url, headers=cabeceras)
        with urllib.request.urlopen(pet, timeout=8) as r:
            cuerpo = r.read(4096)
            try:
                dato = json.loads(cuerpo)
                n = len(dato) if isinstance(dato, list) else \
                    len(dato.get("models", dato.get("data", dato.get("voices", []))) or [])
            except Exception:
                n = 0
            return True, f"HTTP {r.status}" + (f" · {n} elementos" if n else "")
    except Exception as e:
        return False, str(e)[:120]


def _probar_kokoro(_: str) -> tuple[bool, str]:
    modelo = Path("/home/unitree/kokoro/kokoro-v1.0.onnx")
    voces = Path("/home/unitree/kokoro/voices-v1.0.bin")
    if not modelo.exists():
        return False, "modelo no encontrado (vive en la Jetson: ~/kokoro/)"
    mb = modelo.stat().st_size // 1_000_000
    return voces.exists(), \
        f"modelo presente ({mb} MB) · voces {'OK' if voces.exists() else 'FALTAN'}"


SERVICIOS = {
    "deepgram": {
        "que_es": "API de voz-a-texto en la nube: streaming por WebSocket, cobra por minuto de audio.",
        "titulo": "Deepgram", "clave": "DEEPGRAM_API_KEY",
        "que_hace": "El oído titular: convierte tu voz en texto al instante (~180 ms).",
        "probar": lambda k: _http("https://api.deepgram.com/v1/projects",
                                  {"Authorization": f"Token {k}"}),
        "opciones": ("oido.asr.titular.modelo", "catalogo:deepgram",
                     "modelo de reconocimiento"),
        "descubrir": "deepgram",
        "nota": "⚠️ nova-3 es el VERIFICADO (nova-2 falla con ruido — medido); cambiarlo pide re-validar",
    },
    "assemblyai": {
        "que_es": "API de voz-a-texto en la nube (streaming v3 y por lotes).",
        "titulo": "AssemblyAI", "clave": "ASSEMBLYAI_API_KEY",
        "que_hace": "El oído suplente: entra solo si Deepgram falla.",
        "probar": lambda k: _http("https://api.assemblyai.com/v2/transcript?limit=1",
                                  {"Authorization": k}),
        "opciones": None,
        "nota": ("sin catálogo que descubrir: AssemblyAI no expone listado de modelos "
                 "por API — su streaming (lo que usamos) corre sobre su modelo "
                 "universal único, sin elección"),
    },
    "gemini": {
        "que_es": "La API de modelos de Google (familia Gemini): conversación, visión y TTS.",
        "titulo": "Google Gemini", "clave": "GEMINI_API_KEY",
        "que_hace": "El cerebro que conversa (la voz del asistente) y el segundo TTS.",
        "probar": lambda k: _http(
            "https://generativelanguage.googleapis.com/v1beta/models?key=" + k, {}),
        "opciones": [("cerebro.voz.titular.modelo", "catalogo:gemini",
                      "modelo de conversación"),
                     ("habla.motores.gemini.modelo", "catalogo:gemini:tts",
                      "modelo del TTS suplente")],
        "descubrir": "gemini",
        "nota": None,
    },
    "openrouter": {
        "que_es": "Pasarela que expone cientos de modelos de muchos proveedores bajo una sola API.",
        "titulo": "OpenRouter", "clave": "OPENROUTER_API_KEY",
        "que_hace": "Pasarela suplente de modelos: si Google falla, el cerebro sigue.",
        "probar": lambda k: _http("https://openrouter.ai/api/v1/key",
                                  {"Authorization": f"Bearer {k}"}),
        "opciones": None,
        "verificar": "openrouter",
        "en_uso": lambda: ["(suplente dinámico — lo elige el cerebro entre el catálogo, M3)"],
        "nota": None,
    },
    "groq": {
        "que_es": "Inferencia de modelos abiertos (Llama y otros) sobre hardware LPU: latencias mínimas.",
        "titulo": "Groq", "clave": "GROQ_API_KEY",
        "que_hace": "Los pensadores rápidos: árbitro, perfiles y crónica de la conversación.",
        "probar": lambda k: _http("https://api.groq.com/openai/v1/models",
                                  {"Authorization": f"Bearer {k}"}),
        "opciones": None,
        "verificar": "groq",
        "en_uso": lambda: [str(cfg.cerebro.pensadores.modelo)],
        "nota": "lo usan los pensadores: árbitro, perfilador, cronista y documentalista",
    },
    "cartesia": {
        "que_es": "API de texto-a-voz en streaming con marcas de tiempo por palabra (modelo sonic).",
        "titulo": "Cartesia", "clave": "CARTESIA_API_KEY",
        "que_hace": "La voz del robot: habla natural en español, interrumpible al instante.",
        "probar": lambda k: _http("https://api.cartesia.ai/voices",
                                  {"X-API-Key": k, "Cartesia-Version": "2025-04-16"}),
        "opciones": None,
        "nota": "su voz se elige en la pestaña Habla",
    },
    "kokoro": {
        "que_es": "Modelo abierto de texto-a-voz (82M, ONNX) que corre en la propia Jetson.",
        "titulo": "Kokoro (local)", "clave": None,
        "que_hace": "La voz de emergencia SIN internet — vive dentro del robot.",
        "probar": _probar_kokoro,
        "opciones": None,
        "nota": "no necesita clave · su voz se elige en la pestaña Habla",
    },
}

_resultados_prueba: dict[str, tuple[bool, str, float]] = {}

# ═══ EL FORK DE AUDIO (03/08): oír al robot en computador/tablet/celular ═══
# El altavoz bifurca su PCM a una tubería; aquí un difusor la lee y la
# reparte a cada navegador conectado como WAV infinito. En silencio se
# emiten ceros para que el reproductor no se ahogue.
_FORK_FIFO = Path("/tmp/asistente_fork.pcm")
_fork_clientes: list = []
_fork_candado = __import__("threading").Lock()


def _fork_difusor() -> None:
    import os as _os
    import threading as _th
    try:
        if not _FORK_FIFO.exists():
            _os.mkfifo(str(_FORK_FIFO))
    except OSError:
        pass

    def _repartir(trozo: bytes) -> None:
        with _fork_candado:
            for cola in list(_fork_clientes):
                try:
                    cola.put_nowait(trozo)
                except Exception:            # noqa: BLE001 — cliente lento
                    pass

    def _leer_fifo() -> None:
        while True:
            try:
                with open(_FORK_FIFO, "rb") as f:     # bloquea hasta un escritor
                    while True:
                        trozo = f.read(3200)          # 100 ms
                        if not trozo:
                            break                     # el escritor cerró
                        _repartir(trozo)
            except OSError:
                time.sleep(1)

    _th.Thread(target=_leer_fifo, daemon=True).start()



_sugerencias: dict[str, str] = {}      # sugerencias del ayudante, POR REVISAR


def _json(url: str, cabeceras: dict) -> object:
    cabeceras = {"User-Agent": "asistente-g1/panel", **cabeceras}
    pet = urllib.request.Request(url, headers=cabeceras)
    with urllib.request.urlopen(pet, timeout=15) as r:
        return json.loads(r.read())


def _descubrir_modelos(sid: str, clave: str) -> list[str]:
    """Pregunta al proveedor qué modelos ofrece HOY (la lección ministral)."""
    if sid == "gemini":
        dato = _json("https://generativelanguage.googleapis.com/v1beta/models?key="
                     + clave, {})
        return sorted(m["name"].removeprefix("models/")
                      for m in dato.get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))
    if sid == "groq":
        dato = _json("https://api.groq.com/openai/v1/models",
                     {"Authorization": f"Bearer {clave}"})
        return sorted(m["id"] for m in dato.get("data", []))
    if sid == "openrouter":
        dato = _json("https://openrouter.ai/api/v1/models",
                     {"Authorization": f"Bearer {clave}"})
        return sorted(m["id"] for m in dato.get("data", []))
    if sid == "deepgram":
        dato = _json("https://api.deepgram.com/v1/models",
                     {"Authorization": f"Token {clave}"})
        nombres = {m.get("canonical_name") or m.get("name")
                   for m in dato.get("stt", [])}
        return sorted(n for n in nombres if n)
    raise KeyError(sid)


def _catalogo(sid: str) -> list[str]:
    lista = cfg.get("catalogos", None)
    if lista is None:
        return []
    valores = lista.get(sid, [])
    return list(valores) if isinstance(valores, list) else []


# ═══════════════════════════════════════════════════════════════════════════
#  ESCRITURA — todo pasa por el editor anidado (comentarios intactos)
# ═══════════════════════════════════════════════════════════════════════════
def _voces_cartesia() -> list[str]:
    return list(cfg.habla.voces_disponibles.como_dict().keys())


EDITABLES = {
    "robot.nombre": (lambda v: 0 < len(v.strip()) <= 30
                     and not any(c in v for c in '"#\n\r'), True),
    "oido.fuente": (lambda v: v in ("robot", "dji"), False),
    "habla.volumen": (lambda v: v.isdigit() and 0 <= int(v) <= 100, False),
    "habla.voz": (lambda v: v in _voces_cartesia(), True),
    "habla.kokoro_voz": (lambda v: v in ("em_alex", "ef_dora", "em_santa"), True),
    "cerebro.voz.titular.modelo": (lambda v: bool(v) and " " not in v, True),
    "oido.asr.titular.modelo": (lambda v: bool(v) and " " not in v, True),
    "habla.motores.gemini.modelo": (lambda v: bool(v) and " " not in v, True),
    "habla.motores.gemini.voz": (lambda v: v.isalpha() and len(v) <= 30, True),
    "expresion.compas_arranque_s": (lambda v: v.replace(".", "", 1).isdigit()
                                    and 0 <= float(v) <= 5, False),
    "expresion.compas_respiro_s": (lambda v: v.replace(".", "", 1).isdigit()
                                   and 0 <= float(v) <= 5, False),
    "expresion.release_tras_fabrica_s": (lambda v: v.replace(".", "", 1).isdigit()
                                         and 0 <= float(v) <= 15, False),
    "cerebro.profundo.tope_por_hora": (lambda v: v.isdigit() and 0 <= int(v) <= 60, False),
    "cerebro.profundo.tope_por_dia": (lambda v: v.isdigit() and 0 <= int(v) <= 500, False),
    "cerebro.saber_tope_palabras": (lambda v: v.isdigit()
                                    and 500 <= int(v) <= 30000, False),
    "diagnostico.al_arrancar": (lambda v: v in ("true", "false"), False),
}


def _escribir(clave: str, valor: str) -> None:
    _, entrecomillar = EDITABLES[clave]
    editar_yaml(cfg.ruta, clave, valor.strip(), entrecomillar=entrecomillar)
    cfg.recargar()      # EN EL ACTO — que la página vuelva ya con lo nuevo
    if clave == "habla.volumen":         # y al altavoz también en el acto
        import subprocess
        subprocess.run([str(Path.home() / "robot_tools" / "volumen_poner"),
                        valor.strip()], check=False, capture_output=True)


def _selector_habla(ruta: str, valores: list, etiqueta: str) -> str:
    actual = cfg
    for parte in ruta.split("."):
        actual = actual[parte]
    valores = [str(v) for v in valores]
    if str(actual) not in valores:
        valores = [str(actual)] + valores
    ops = "".join(
        f'<option value="{v}" {"selected" if str(actual) == v else ""}>{v}</option>'
        for v in valores)
    return f"""
        <form method="post" action="/ajustar">
          <input type="hidden" name="clave" value="{ruta}">
          <input type="hidden" name="volver" value="habla">
          {etiqueta}: <select name="valor">{ops}</select>
          <button>cambiar</button>
        </form>"""


def _lanzar_ensayo(slug: str) -> None:
    """Un ensayo a la vez: si hay uno vivo, se detiene antes."""
    import os
    import signal as _senal
    import subprocess
    pid = _pid_ensayo()
    if pid:
        os.kill(pid, _senal.SIGTERM)
        time.sleep(1.0)
    registro = open(_RAIZ / "datos" / "ensayo.log", "ab", buffering=0)
    subprocess.Popen(
        ["/home/unitree/pipecat_prueba/.venv/bin/python",
         str(_RAIZ / "asistente" / "biblioteca" / "ensayo.py"), slug],
        env={**os.environ, **_entorno_claves()},
        stdout=registro, stderr=registro,
        start_new_session=True)


def _conversacion_en_vivo() -> str:
    import json as _json
    ruta = Path.home() / "asistente_v2" / "datos" / "estado_vivo.json"
    if not _pid_servicio() or not ruta.exists():
        return ('<p class="aviso">el asistente está apagado — aquí verás sus '
                "estados, el último turno y la latencia cuando esté en "
                "servicio</p>")
    try:
        v = _json.loads(ruta.read_text())
    except Exception:                        # noqa: BLE001
        return '<p class="aviso">leyendo…</p>'
    if time.time() - v.get("actualizado", 0) > 10:
        return '<p class="mal">el servicio no publica desde hace un rato</p>'
    filas = [
        ("escucha", "<span class='ok'>● ABIERTA (F1)</span>"
         if v.get("escucha") else "<span class='aviso'>○ cerrada (sordo)</span>"),
        ("habla", html.escape(str(v.get("habla", "")))),
        ("cerebro", html.escape(str(v.get("cerebro", "")))),
        ("último gesto", html.escape(str(v.get("gesto", "") or "—"))),
        ("latencia al sonido", (f"{v['latencia_sonido_s']} s"
                                if v.get("latencia_sonido_s") else "—")),
    ]
    t = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in filas)
    extra = ""
    if v.get("ultimo_turno"):
        extra += (f"<p>👤 <i>{html.escape(v['ultimo_turno'])}</i></p>")
    if v.get("ultima_respuesta"):
        extra += (f"<p>🤖 {html.escape(v['ultima_respuesta'])}</p>")
    return (f"<table>{t}</table>{extra}"
            '<p class="aviso">se actualiza al recargar la página</p>')


def _gasto_de_hoy() -> str:
    import json as _json
    ruta = Path.home() / "asistente_v2" / "datos" / "gasto.json"
    if not ruta.exists():
        return '<p class="aviso">aún sin datos — se acumulan con el uso</p>'
    try:
        g = _json.loads(ruta.read_text())
    except Exception:                        # noqa: BLE001
        return '<p class="aviso">leyendo…</p>'
    return (f"<table>"
            f"<tr><td>oído (audio facturable)</td>"
            f"<td><b>{g.get('oido_s', 0)/60:.1f} min</b></td></tr>"
            f"<tr><td>voz (audio sintetizado)</td>"
            f"<td><b>{g.get('voz_s', 0)/60:.1f} min</b></td></tr>"
            f"<tr><td>turnos de conversación</td>"
            f"<td><b>{g.get('turnos', 0)}</b></td></tr></table>"
            f'<p class="aviso">del día {g.get("fecha", "")} — aproximado y '
            "honesto: el oído solo cuenta con la compuerta abierta (F1); "
            "las consultas premium tienen su propia tarjeta</p>")


def _pid_servicio() -> int | None:
    import os
    pidfile = Path.home() / "asistente_v2" / "datos" / "servicio.pid"
    try:
        pid = int(pidfile.read_text())
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        return None


def _pid_ensayo() -> int | None:
    """El PID del ensayo en curso, si sigue vivo."""
    import os
    pidfile = Path(str(cfg.rutas.avisos)).expanduser().parent / "ensayo.pid"
    try:
        pid = int(pidfile.read_text())
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        return None


def _entorno_claves() -> dict:
    """Carga ~/.asistente.env para un subproceso — los valores no se muestran."""
    entorno = {}
    ruta = Path(str(cfg.rutas.claves)).expanduser()
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            limpia = linea.strip().removeprefix("export ").strip()
            if "=" in limpia and not limpia.startswith("#"):
                nombre, valor = limpia.split("=", 1)
                entorno[nombre.strip()] = valor.strip().strip("'\"")
    return entorno


def _dji_disponible() -> bool:
    try:
        from asistente.oido.transporte_dji import disponible
        return disponible(str(cfg.oido.dji_dispositivo))
    except Exception:
        return False


def _audio_robot_fluye() -> bool:
    """¿Llega el multicast de los micrófonos AHORA? (sondeo de 0,6 s)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", int(cfg.red.multicast_puerto)))
        mreq = struct.pack("4s4s",
                           socket.inet_aton(str(cfg.red.multicast_audio)),
                           socket.inet_aton(str(cfg.red.jetson_ip)))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        s.settimeout(0.6)
        s.recvfrom(8192)
        s.close()
        return True
    except Exception:
        return False


def _ruta_perfil() -> Path:
    ruta = Path(str(cfg.robot.get("perfil", "config/perfil.md")))
    return ruta if ruta.is_absolute() else _RAIZ / ruta


# ═══════════════════════════════════════════════════════════════════════════
#  LA PÁGINA
# ═══════════════════════════════════════════════════════════════════════════
TABS = [("asistente", "🤖", "Asistente"), ("microfono", "🎤", "Micrófono"),
        ("servicios", "🧠", "Servicios"), ("habla", "🔊", "Habla"),
        ("expresion", "🎭", "Expresión"), ("biblioteca", "📚", "Biblioteca"),
        ("limites", "📏", "Límites"), ("estado", "📊", "Estado"),
        ("red", "📡", "Red")]

ESTILO = """
 :root{--fondo:#0b0e14;--panel:#151a24;--tarjeta:#1c2230;--borde:#2a3244;
       --texto:#e7eaf0;--tenue:#8b93a7;--acento:#3b82f6;--ok:#34d399;--mal:#f87171}
 *{box-sizing:border-box} body{margin:0;font-family:-apple-system,'Segoe UI',sans-serif;
   background:var(--fondo);color:var(--texto);display:flex;min-height:100vh}
 aside{width:220px;background:var(--panel);padding:1.2em .8em;flex-shrink:0}
 aside h1{font-size:1.05em;margin:.2em .4em 1.2em}
 aside .sub{color:var(--tenue);font-size:.75em;display:block;font-weight:400}
 .nav{display:flex;flex-direction:column;gap:.25em}
 .nav a{color:var(--tenue);text-decoration:none;padding:.55em .7em;border-radius:.5em;
   font-size:.95em;display:block}
 .nav a.activa{background:var(--acento);color:#fff}
 .nav a:hover{background:var(--tarjeta);color:var(--texto)}
 .nav a.activa:hover{background:var(--acento);color:#fff}
 main{flex:1;padding:1.6em 2em;max-width:1200px}
 main:has(.estudio){max-width:none}
 main h2{font-size:1.25em;margin:.1em 0 1em}
 .tarjetas{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:1em}
 .tarjeta{background:var(--tarjeta);border:1px solid var(--borde);border-radius:.8em;
   padding:1em 1.1em}
 .tarjeta h3{margin:.1em 0 .35em;font-size:1.02em}
 .tarjeta p{margin:.25em 0;font-size:.88em;color:var(--tenue)}
 .ancha{grid-column:1/-1}
 table{border-collapse:collapse;width:100%;font-size:.92em}
 td{padding:.35em .5em;border-bottom:1px solid var(--borde)}
 input,button,select,textarea{font-size:.95em;padding:.45em .65em;border-radius:.45em;
   border:1px solid var(--borde);background:#10141d;color:var(--texto)}
 button{background:var(--acento);border:none;cursor:pointer;color:#fff}
 button.suave{background:#2a3244} button.peligro{background:#5a2430}
 .estudio{display:grid;grid-template-columns:1fr 26em;gap:1.2em;align-items:stretch}
 @media(max-width:900px){.estudio{grid-template-columns:1fr}}
 .editor{display:flex;flex-direction:column}
 .editor textarea{flex:1;min-height:calc(100vh - 16em);line-height:1.6;font-size:1.02em}
 .fila-botones{display:flex;gap:.6em;margin-top:.5em}
 .inventario{background:var(--tarjeta,#1a2130);border-radius:.6em;padding:.8em 1em;
   max-height:calc(100vh - 12em);overflow-y:auto}
 .inventario h4{margin:.8em 0 .35em;color:var(--acento)}
 .accion{display:flex;gap:.4em;align-items:center;margin:.5em 0 0}
 .accion code{flex:1;overflow:hidden;text-overflow:ellipsis}
 .accion button{padding:.2em .5em;font-size:.85em;flex-shrink:0}
 .que-hace{margin:.05em 0 .45em;font-size:.82em;color:#8b93a7;line-height:1.35}
 details.ayuda{background:var(--tarjeta,#1c2230);border-radius:.6em;
   padding:.6em 1em;margin:.4em 0 .8em}
 details.ayuda summary{cursor:pointer;color:var(--acento);font-weight:600}
 details.ayuda table{margin:.4em 0}
 details.ayuda td{padding:.25em .6em .25em 0;vertical-align:top}
 details.ayuda td:first-child{white-space:nowrap}
 details.ayuda ol{margin:.3em 0 .5em 1.3em}
 details.ayuda li{margin:.25em 0}
 .ok{color:var(--ok)} .mal{color:var(--mal)}
 .aviso{color:var(--tenue);font-size:.83em}
 .pendiente{opacity:.65}
 form{margin:.45em 0} textarea{width:100%;font-family:ui-monospace,monospace}
 @media(max-width:760px){body{flex-direction:column}aside{width:100%}
   .nav{flex-direction:row;flex-wrap:wrap}main{padding:1em}}
"""


def _tarjeta_servicio(sid: str, s: dict) -> str:
    if s["clave"]:
        ok = claves_presentes(cfg.rutas.claves).get(s["clave"], False)
        presencia = (f'<span class="{"ok" if ok else "mal"}">'
                     f'{"● clave presente" if ok else "○ clave ausente"}</span>')
    else:
        presencia = '<span class="aviso">sin clave (corre en el robot)</span>'

    prueba = _resultados_prueba.get(sid)
    res = ""
    if prueba:
        ok, detalle, t = prueba
        res = (f'<p class="{"ok" if ok else "mal"}">'
               f'{"✅" if ok else "❌"} {html.escape(detalle)}'
               f' <span class="aviso">({time.strftime("%H:%M:%S", time.localtime(t))})</span></p>')

    selector = ""
    opciones = s["opciones"] or []
    if isinstance(opciones, tuple):
        opciones = [opciones]
    for ruta, valores, etiqueta in opciones:
        if valores is None:                       # las voces salen de la config
            valores = _voces_cartesia()
        elif isinstance(valores, str) and valores.startswith("catalogo:"):
            partes = valores.split(":")
            valores = _catalogo(partes[1])
            if len(partes) > 2:                   # catalogo:nombre:filtro
                valores = [v for v in valores if partes[2] in v]
            if not valores:
                selector += (f'<p class="aviso">{etiqueta}: catálogo vacío — '
                             'pulsa «descubrir modelos»</p>')
                continue
        actual = cfg
        for parte in ruta.split("."):
            actual = actual[parte]
        if str(actual) not in valores and valores:
            valores = [str(actual)] + valores      # el valor activo siempre elegible
        ops = "".join(
            f'<option value="{v}" {"selected" if str(actual) == v else ""}>{v}</option>'
            for v in valores)
        selector += f"""
        <form method="post" action="/ajustar">
          <input type="hidden" name="clave" value="{ruta}">
          <input type="hidden" name="volver" value="servicios">
          {etiqueta}: <select name="valor">{ops}</select>
          <button>cambiar</button>
        </form>"""

    clave_form = ""
    if s["clave"]:
        clave_form = f"""
        <form method="post" action="/clave" autocomplete="off">
          <input type="hidden" name="nombre" value="{s['clave']}">
          <input name="valor" type="password" placeholder="clave nueva"
                 style="width:11em" autocomplete="new-password">
          <button class="suave">rotar clave</button>
        </form>"""

    nota = f'<p class="aviso">{s["nota"]}</p>' if s["nota"] else ""
    extra = s.get("extra", "")
    if s.get("en_uso"):
        usados = "".join(f"<li><code>{html.escape(m)}</code></li>" for m in s["en_uso"]())
        extra += f'<p>modelos en uso:</p><ul style="margin:.2em 0 .4em 1.2em">{usados}</ul>'
    if s.get("verificar"):
        extra += f"""
        <form method="post" action="/verificar_modelos" style="display:inline">
          <input type="hidden" name="servicio" value="{s['verificar']}">
          <button class="suave">¿siguen existiendo?</button>
        </form>"""
    if s.get("descubrir"):
        n_cat = len(_catalogo(s["descubrir"]))
        extra += f"""
        <form method="post" action="/descubrir" style="display:inline">
          <input type="hidden" name="servicio" value="{s['descubrir']}">
          <button class="suave">descubrir modelos</button>
        </form> <span class="aviso">{f"{n_cat} en catálogo" if n_cat else ""}</span>"""
    que_es = f'<p class="aviso">{s.get("que_es", "")}</p>' if s.get("que_es") else ""
    return f"""
    <div class="tarjeta">
      <h3>{s['titulo']}</h3>
      <p>{s['que_hace']}</p>
      {que_es}
      <p>{presencia}</p>
      {res}
      <form method="post" action="/probar" style="display:inline">
        <input type="hidden" name="servicio" value="{sid}">
        <button>probar</button>
      </form>
      {extra}{selector}{clave_form}{nota}
    </div>"""


def _cuerpo(activa: str, parametros: dict | None = None) -> str:
    nombre = html.escape(str(cfg.robot.nombre))

    if activa == "asistente":
        perfil = html.escape(_ruta_perfil().read_text(encoding="utf-8")) \
            if _ruta_perfil().exists() else ""
        ruta_bio = Path(str(cfg.robot.biografia))
        if not ruta_bio.is_absolute():
            ruta_bio = _RAIZ / ruta_bio
        biografia = html.escape(ruta_bio.read_text(encoding="utf-8")) \
            if ruta_bio.exists() else ""
        return f"""<h2>🤖 Asistente</h2>
        <div class="tarjetas">
        <div class="tarjeta"><h3>Nombre</h3>
          <p>Lo usan la personalidad, el vocativo en grupo y los avisos.</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="robot.nombre">
            <input type="hidden" name="volver" value="asistente">
            <input name="valor" value="{nombre}" maxlength="30" style="width:11em">
            <button>guardar</button>
          </form></div>
        <div class="tarjeta"><h3>🧽 Olvidar a los interlocutores</h3>
          <p>Borra los nombres y datos de personas que el robot recuerda de
          charlas anteriores (la pizarra) y reinicia el asistente si está en
          servicio. El perfil y la biografía NO se tocan.</p>
          <form method="post" action="/olvidar_personas"
                onsubmit="return confirm('¿Olvidar a todas las personas?')">
            <button class="peligro">olvidar y reiniciar</button>
          </form></div>
        <div class="tarjeta ancha"><h3>Perfil — CÓMO se comporta</h3>
          <p>Personalidad e instrucciones. El nombre NO va aquí: llega de la config.</p>
          <form method="post" action="/perfil">
            <textarea name="texto" rows="12">{perfil}</textarea><br>
            <button>guardar perfil</button>
          </form></div>
        <div class="tarjeta ancha"><h3>Biografía — QUIÉN es</h3>
          <p>Quién lo desarrolló, su propósito, su historia. Con esto responde
          cuando le preguntan por él.</p>
          <form method="post" action="/biografia">
            <textarea name="texto" rows="10">{biografia}</textarea><br>
            <button>guardar biografía</button>
          </form></div></div>"""

    if activa == "microfono":
        dji_ok = _dji_disponible()
        return f"""<h2>🎤 Micrófono</h2>
        <div class="tarjetas"><div class="tarjeta">
          <h3>Fuente de escucha</h3>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="oido.fuente">
            <input type="hidden" name="volver" value="microfono">
            <select name="valor">
              <option value="robot" {"selected" if cfg.oido.fuente == "robot" else ""}>robot — para hablarle de frente y cerca</option>
              <option value="dji" {"selected" if cfg.oido.fuente == "dji" else ""} {"" if dji_ok else "disabled"}>DJI — de lejos, de espaldas o con ruido{"" if dji_ok else " (no conectado)"}</option>
            </select>
            <button>aplicar</button>
          </form>
          <p class="aviso">{"El cambio es inmediato, sin cortes." if dji_ok else "⚠️ El DJI no está conectado."}</p>
        </div></div>"""

    if activa == "servicios":
        tarjetas = "".join(_tarjeta_servicio(sid, s) for sid, s in SERVICIOS.items())
        return f"""<h2>🧠 Servicios de voz e inteligencia</h2>
        <p class="aviso">«Probar» hace una petición mínima real al proveedor.
        Las claves jamás se muestran; tras rotar una, reinicia el asistente.</p>
        <div class="tarjetas">{tarjetas}</div>"""

    if activa == "habla":
        detalle_motor = {
            "cartesia": f"la voz titular (<b>{cfg.habla.voz}</b>, en streaming, "
                        "con partitura de palabras)",
            "gemini": f"el primer suplente (voz <b>{cfg.habla.motores.gemini.voz}</b>, "
                      "otra pasarela: si Cartesia cae, no arrastra a nadie)",
            "kokoro": f"la voz local sin internet (<b>{cfg.habla.kokoro_voz}</b>, "
                      "corre en el propio robot)",
            "avisos": "el último recurso: un aviso pregrabado de «me quedé sin voz»",
        }
        aviso_wav = (Path(str(cfg.rutas.avisos)).expanduser() / "sin_voz.wav")
        aviso_ok = ('<span class="ok">● pregenerado</span>' if aviso_wav.exists()
                    else '<span class="mal">○ FALTA — se genera con internet '
                         'desde la voz titular</span>')
        pasos = "".join(
            f"<li><b>{n}</b> — {detalle_motor.get(str(n), '')}"
            + (f" {aviso_ok}" if str(n) == "avisos" else "") + "</li>"
            for n in cfg.habla.puertas)
        res_frase = _resultados_prueba.get("habla_frase")
        aviso_frase = ""
        if res_frase:
            ok, det, t = res_frase
            aviso_frase = (f'<p class="{"ok" if ok else "mal"}">{det} '
                           f'<span class="aviso">({time.strftime("%H:%M:%S", time.localtime(t))})'
                           '</span></p>')
        return f"""<h2>🔊 Habla</h2>
        <div class="tarjetas">
        <div class="tarjeta"><h3>Probar la voz</h3>
          <p>Dice la frase por el altavoz del robot usando la cadena real
          (si la titular fallara, se oiría a un suplente).</p>
          <form method="post" action="/habla_probar">
            <input name="texto" style="width:min(28em,90%)" maxlength="200"
                   value="Hola, soy {cfg.robot.nombre}. Así suena mi voz ahora mismo.">
            <button>decirla</button>
          </form>{aviso_frase}</div>
        <div class="tarjeta"><h3>Volumen</h3>
          <p>Se aplica al altavoz EN EL ACTO y queda como valor de arranque.</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="habla.volumen">
            <input type="hidden" name="volver" value="habla">
            <input name="valor" type="number" min="0" max="100"
                   value="{cfg.habla.volumen}" style="width:5.5em"> / 100
            <button>aplicar</button>
          </form>
          <p class="aviso">80 = sala de conversación (el valor probado a 1 m)</p></div>
        <div class="tarjeta"><h3>📻 Oír al robot aquí (fork de audio)</h3>
          <p>Lo que el robot dice, EN VIVO en este dispositivo — con un
          colchón de solo ~0,3 s (Web Audio, no el reproductor lento del
          navegador).</p>
          <button type="button" id="fork_btn" onclick="forkAlternar()">▶ escuchar</button>
          <span id="fork_estado" class="aviso"></span>
          <p class="aviso">si el parlante externo suena CERCA del robot con la
          escucha abierta podría oírse a sí mismo — con el botón F1 (sordo
          por defecto) no hay riesgo.</p>
          <script>
          let forkCtx = null, forkAbort = null, forkCabeza = 0;
          async function forkAlternar() {{
            const btn = document.getElementById("fork_btn");
            const est = document.getElementById("fork_estado");
            if (forkCtx) {{
              forkAbort.abort(); forkCtx.close();
              forkCtx = null; btn.textContent = "▶ escuchar";
              est.textContent = ""; return;
            }}
            forkCtx = new (window.AudioContext || window.webkitAudioContext)();
            forkAbort = new AbortController();
            forkCabeza = 0;
            btn.textContent = "⏹ dejar de escuchar";
            est.textContent = "conectando…";
            try {{
              const r = await fetch("/fork.raw", {{signal: forkAbort.signal}});
              const lector = r.body.getReader();
              est.textContent = "● en vivo";
              let resto = new Uint8Array(0);
              while (forkCtx) {{
                const {{value, done}} = await lector.read();
                if (done) break;
                let datos = new Uint8Array(resto.length + value.length);
                datos.set(resto); datos.set(value, resto.length);
                const nMuestras = Math.floor(datos.length / 2);
                resto = datos.slice(nMuestras * 2);
                if (nMuestras < 160) continue;
                const enteros = new Int16Array(datos.buffer, 0, nMuestras);
                const buf = forkCtx.createBuffer(1, nMuestras, 16000);
                const canal = buf.getChannelData(0);
                for (let i = 0; i < nMuestras; i++) canal[i] = enteros[i] / 32768;
                const fuente = forkCtx.createBufferSource();
                fuente.buffer = buf; fuente.connect(forkCtx.destination);
                const ahora = forkCtx.currentTime;
                if (forkCabeza < ahora + 0.08) forkCabeza = ahora + 0.15;
                fuente.start(forkCabeza);
                forkCabeza += buf.duration;
              }}
            }} catch (e) {{}}
            if (forkCtx) {{ forkCtx.close(); forkCtx = null; }}
            btn.textContent = "▶ escuchar"; est.textContent = "";
          }}
          </script></div>
        <div class="tarjeta"><h3>La cadena de voces</h3>
          <p>Si una falla o se queda muda, entra la siguiente sola —
          probado en vivo, sin silencios:</p>
          <ol style="margin:.3em 0 .3em 1.4em">{pasos}</ol></div>
        <div class="tarjeta"><h3>Voces</h3>
          <p>Quién habla en cada puerta de la cadena:</p>
          {_selector_habla("habla.voz", _voces_cartesia(), "titular (Cartesia)")}
          {_selector_habla("habla.motores.gemini.voz", _catalogo("gemini_voces_tts"),
                           "suplente (Gemini)")}
          {_selector_habla("habla.kokoro_voz", ["em_alex", "ef_dora", "em_santa"],
                           "local sin internet (Kokoro)")}
          <form method="post" action="/voces_cartesia" style="margin-top:.4em">
            <button class="suave">actualizar el elenco (es) desde Cartesia</button>
          </form></div>
        <div class="tarjeta"><h3>Estado en vivo</h3>
          <p>Vive en <a href="/?tab=estado" style="color:var(--acento)">📊
          Estado → Conversación en vivo</a> (estados, último turno y
          latencia, con el asistente en servicio).</p></div>
        </div>"""

    if activa == "expresion":
        from asistente.biblioteca import almacen
        from asistente.expresion import gestos as _gestos
        editar = (parametros or {}).get("cuento", [None])[0]
        ensayando = _pid_ensayo() is not None

        if editar is not None:                      # ── EL EDITOR (el estudio) ──
            dato = almacen.cuento(editar) if editar != "nuevo" else None
            texto = dato["texto"] if dato else "# Título del cuento\n\nEscribe aquí…"
            slug = dato["slug"] if dato else ""
            aviso_sugerencia = ""
            sugerido = _sugerencias.pop(editar, None)
            if sugerido:
                texto = sugerido
                aviso_sugerencia = ('<p class="ok">✨ Esta es la SUGERENCIA del '
                                    "asistente — revísala, corrígela a tu gusto "
                                    "y solo entonces guarda.</p>")
            elif _sugerencias.pop("error:" + editar, None):
                aviso_sugerencia = ('<p class="mal">la sugerencia falló o llegó '
                                    "incompleta — vuelve a intentarlo</p>")
            inv = _gestos.inventario()
            filas_propias = "".join(
                f"""<div class="accion"><code>{g}</code>
                  <button type="button" onclick="insertar('[gesto:{g}]')">insertar</button>
                  <button type="button" class="suave" title="ejecutar en el robot"
                          onclick="probar('{g}')">▶</button></div>
                <p class="que-hace">{_gestos.DESCRIPCIONES.get(g, "")}</p>"""
                for g in inv["propias"])
            filas_reparto = "".join(
                f"""<div class="accion"><code>{html.escape(v.split(" - ")[0])}</code>
                  <button type="button"
                    onclick="insertar('[personaje:{html.escape(v.split(" - ")[0])}]')">insertar</button></div>"""
                for v in _voces_cartesia())
            filas_fabrica = "".join(
                f"""<div class="accion"><code>{n}</code>
                  <button type="button" onclick="insertar('[gesto:{n}]')">insertar</button>
                  <button type="button" class="suave" title="ejecutar en el robot"
                          onclick="probar('{n}')">▶</button></div>
                <p class="que-hace">{_gestos.DESCRIPCIONES.get(n, "")}</p>"""
                for n in sorted(inv["fabrica"]))
            return f"""<h2>🎭 El estudio — {"editar" if dato else "nuevo"} cuento</h2>
        <p><a href="/?tab=expresion" style="color:var(--acento)">← volver al estudio</a></p>
        <details class="ayuda">
          <summary>❓ ¿Cómo funciona el estudio? (guía para empezar)</summary>
          <div>
          <p><b>Un cuento aquí es texto normal con MARCAS entre corchetes.</b>
          El robot lee el texto en voz alta y las marcas le dicen cómo
          actuarlo: qué gesto hacer, con qué voz hablar, cuándo pausar.
          Las marcas no se pronuncian nunca — son instrucciones.</p>

          <p><b>El camino fácil, paso a paso:</b></p>
          <ol>
            <li><b>Pega tu cuento</b> en el cuadro grande (la primera línea
              con <code># Título</code> es el nombre del cuento).</li>
            <li>Pulsa <b>«✨ sugerir partitura»</b>: el asistente propone
              gestos, voces y pausas SIN cambiar ni una palabra de tu texto.
              Es una sugerencia — tú mandas.</li>
            <li><b>Revisa y ajusta</b>: borra las marcas que no te gusten,
              añade otras poniendo el cursor donde quieras y pulsando
              «insertar» en la lista de la derecha.</li>
            <li><b>«💾 guardar y ▶ ensayar»</b>: el robot cuenta el cuento
              con todo (⚠️ se moverá — despeja sus brazos). Con
              <b>«⏹ detener»</b> paras cuando quieras.</li>
          </ol>

          <p><b>Qué hace cada marca</b> (todas se insertan con los botones):</p>
          <table>
            <tr><td><code>[gesto:nombre]</code></td>
                <td>El robot hace ese gesto junto a la frase que sigue.
                El botón ▶ te lo muestra antes de decidir.</td></tr>
            <tr><td><code>[personaje:Emilio]</code></td>
                <td>Cambia la VOZ: ese personaje habla con su propia voz
                hasta la próxima marca. <code>[personaje:narrador]</code>
                vuelve a la voz que narra.</td></tr>
            <tr><td><code>[voz:lenta]</code></td>
                <td>La velocidad de lectura desde ahí: muy_lenta, lenta,
                normal o rapida. Ideal para el suspenso.</td></tr>
            <tr><td><code>[pausa:1.5]</code></td>
                <td>Un silencio de ese número de segundos — el redoble
                antes del giro.</td></tr>
            <tr><td><code>[respiro:0.9]</code></td>
                <td>El ritmo general de ESTE cuento: cuánto respira entre
                frases (una nana ≈ 1.4, una aventura ≈ 0.5). Una sola
                marca al principio basta.</td></tr>
            <tr><td><code>[volumen:60]</code></td>
                <td>El volumen de ESTE cuento (0 a 100) — susurro o sala
                llena. Al terminar vuelve solo al volumen normal.</td></tr>
          </table>

          <p><b>Consejos de cuentero:</b> menos es más — un gesto cada una o
          dos frases, las pausas contadas; deja que el texto haga su parte.
          Y guarda antes de ensayar: el ensayo lee lo GUARDADO.</p>
          </div>
        </details>
        <div class="estudio">
          {aviso_sugerencia}
          <form method="post" action="/cuento_guardar" class="editor">
            <input type="hidden" name="slug" value="{slug}">
            <input type="hidden" name="editar" value="{editar}">
            <textarea name="texto" id="texto" spellcheck="false">{html.escape(texto)}</textarea>
            <div class="fila-botones">
              <button>💾 guardar</button>
              <button name="ensayar" value="1">💾 guardar y ▶ ensayar</button>
              <button formaction="/cuento_sugerir" class="suave"
                      title="el asistente propone gestos, pausas y velocidades — tú corriges">
                ✨ sugerir partitura</button>
            </div>
          </form>
          <div class="inventario">
            <h3>🫳 Acciones — qué hace cada una</h3>
            <p class="aviso">«insertar» pone la etiqueta donde esté el cursor.
            El ▶ es OPCIONAL: ejecuta la acción en el robot (se moverá) por si
            quieres verla antes de colocarla — la descripción ya te orienta.</p>
            <h4>🎭 El reparto (voces por personaje)</h4>
            <p class="aviso">la voz cambia hasta la próxima marca;
            «narrador» vuelve al cuentero</p>
            <div class="accion"><code>narrador</code>
              <button type="button" onclick="insertar('[personaje:narrador]')">insertar</button></div>
            {filas_reparto}
            <h4>🎚 La voz del cuentero</h4>
            <p class="aviso">velocidad (lo único que NO sobreactúa — ficha 95)
            y pausas dramáticas; valen hasta la próxima marca</p>
            <div class="accion"><code>voz muy lenta</code>
              <button type="button" onclick="insertar('[voz:muy_lenta]')">insertar</button></div>
            <div class="accion"><code>voz lenta</code>
              <button type="button" onclick="insertar('[voz:lenta]')">insertar</button></div>
            <div class="accion"><code>voz normal</code>
              <button type="button" onclick="insertar('[voz:normal]')">insertar</button></div>
            <div class="accion"><code>voz rápida</code>
              <button type="button" onclick="insertar('[voz:rapida]')">insertar</button></div>
            <div class="accion"><code>pausa dramática 1,5 s</code>
              <button type="button" onclick="insertar('[pausa:1.5]')">insertar</button></div>
            <div class="accion"><code>pulso de ESTE cuento (respiro 0,9 s)</code>
              <button type="button" onclick="insertar('[respiro:0.9]')">insertar</button></div>
            <div class="accion"><code>volumen de ESTE cuento (60)</code>
              <button type="button" onclick="insertar('[volumen:60]')">insertar</button></div>
            <h4>Propias (enseñadas)</h4>{filas_propias}
            <h4>De fábrica (SDK)</h4>{filas_fabrica}
          </div>
        </div>
        <form method="post" action="/ensayo_detener" style="margin-top:.6em">
          <button class="peligro">⏹ detener ensayo</button>
          {"<span class='ok'>● ensayando ahora</span>" if ensayando else ""}
        </form>
        <script>
        function insertar(marca) {{
          const t = document.getElementById("texto");
          const a = t.selectionStart, b = t.selectionEnd;
          t.value = t.value.slice(0, a) + marca + " " + t.value.slice(b);
          t.selectionStart = t.selectionEnd = a + marca.length + 1;
          t.focus();
        }}
        function probar(g) {{
          fetch("/gesto_probar", {{method: "POST",
            headers: {{"Content-Type": "application/x-www-form-urlencoded"}},
            body: "gesto=" + encodeURIComponent(g)}});
        }}
        </script>"""

        # ── LA LISTA del estudio ──
        filas = "".join(f"""
          <div class="tarjeta"><h3>📖 {html.escape(c["titulo"])}</h3>
            <p class="aviso">{c["palabras"]} palabras · {c["gestos"]} gestos marcados</p>
            <a href="/?tab=expresion&cuento={c["slug"]}"><button type="button">✏️ editar</button></a>
            <form method="post" action="/cuento_ensayar" style="display:inline">
              <input type="hidden" name="slug" value="{c["slug"]}">
              <button>▶ ensayar</button></form>
            <form method="post" action="/cuento_borrar" style="display:inline"
                  onsubmit="return confirm('¿Borrar este cuento?')">
              <input type="hidden" name="slug" value="{c["slug"]}">
              <button class="peligro">🗑</button></form>
          </div>""" for c in almacen.cuentos())
        return f"""<h2>🎭 Expresión — el estudio de cuentos</h2>
        <p>Cada cuento es TEXTO con su partitura de gestos (etiquetas en línea).
        La voz nace en vivo al contarlo — jamás se pregraba.
        {"<span class='ok'>● ensayando ahora</span>" if ensayando else ""}</p>
        <p><a href="/?tab=expresion&cuento=nuevo"><button type="button">➕ nuevo cuento</button></a>
        <form method="post" action="/ensayo_detener" style="display:inline">
          <button class="peligro">⏹ detener ensayo</button></form></p>
        <div class="tarjetas">{filas or '<p class="aviso">no hay cuentos aún</p>'}
        <div class="tarjeta"><h3>🥁 El compás del cuentero</h3>
          <p>Los tiempos que marcan el ritmo del ensayo.</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="expresion.compas_arranque_s">
            <input type="hidden" name="volver" value="expresion">
            arranque de la voz: <input name="valor" type="number" step="0.1"
              min="0" max="5" value="{cfg.expresion.compas_arranque_s}"
              style="width:5em"> s <button>aplicar</button>
          </form>
          <p class="aviso">cuánto tarda la voz en oírse tras cada orden — los
          gestos se sincronizan contando desde ahí</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="expresion.compas_respiro_s">
            <input type="hidden" name="volver" value="expresion">
            respiración entre tramos: <input name="valor" type="number" step="0.1"
              min="0" max="5" value="{cfg.expresion.compas_respiro_s}"
              style="width:5em"> s <button>aplicar</button>
          </form>
          <p class="aviso">el silencio GENERAL entre frases — cada cuento puede
          fijar el suyo con la marca [respiro:N] en su partitura</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="expresion.release_tras_fabrica_s">
            <input type="hidden" name="volver" value="expresion">
            regreso tras acción de fábrica: <input name="valor" type="number"
              step="0.5" min="0" max="15"
              value="{cfg.expresion.release_tras_fabrica_s}"
              style="width:5em"> s <button>aplicar</button>
          </form>
          <p class="aviso">las acciones del SDK se quedan en su pose; pasado este
          tiempo los brazos vuelven solos (0 = no volver)</p>
        </div></div>"""

    if activa == "biblioteca":
        from asistente.biblioteca import almacen
        editar = (parametros or {}).get("saber", [None])[0]
        if editar is not None:
            dato = almacen.saber(editar) if editar != "nuevo" else None
            texto = dato["texto"] if dato else "# Título del documento\n\nEscribe aquí…"
            slug = dato["slug"] if dato else ""
            return f"""<h2>📚 Biblioteca — {"editar" if dato else "nuevo"} documento</h2>
        <p><a href="/?tab=biblioteca" style="color:var(--acento)">← volver</a></p>
        <form method="post" action="/saber_guardar" class="editor">
          <input type="hidden" name="slug" value="{slug}">
          <textarea name="texto" spellcheck="false"
            style="width:100%;min-height:22em">{html.escape(texto)}</textarea>
          <div class="fila-botones"><button>💾 guardar</button></div>
        </form>"""
        filas = "".join(f"""
          <div class="tarjeta"><h3>📄 {html.escape(d["titulo"])}</h3>
            <p class="aviso">{d["palabras"]} palabras ·
              {"<span class='ok'>● activo — el robot conversa con esto</span>" if d["activo"]
               else "<span class='mal'>○ apagado — el robot NO lo menciona</span>"}</p>
            <form method="post" action="/saber_activo" style="display:inline">
              <input type="hidden" name="slug" value="{d["slug"]}">
              <input type="hidden" name="activo" value="{"0" if d["activo"] else "1"}">
              <button>{"apagar" if d["activo"] else "activar"}</button></form>
            <a href="/?tab=biblioteca&saber={d["slug"]}"><button type="button">✏️ editar</button></a>
            <form method="post" action="/saber_borrar" style="display:inline"
                  onsubmit="return confirm('¿Borrar este documento?')">
              <input type="hidden" name="slug" value="{d["slug"]}">
              <button class="peligro">🗑</button></form>
          </div>""" for d in almacen.saberes())
        from asistente.biblioteca.almacen import palabras_activas
        usadas = palabras_activas()
        tope = int(cfg.cerebro.saber_tope_palabras)
        pct = min(100, round(usadas * 100 / tope)) if tope else 0
        color = "var(--ok)" if pct < 80 else "#f59e0b" if pct <= 100 else "var(--mal)"
        aviso_tope = ("" if usadas <= tope else
                      '<p class="mal">⚠️ Te pasaste: los documentos que no quepan '
                      "QUEDAN FUERA de la cabeza del robot — apaga alguno o sube "
                      "el tope en 📏 Límites.</p>")
        return f"""<h2>📚 Biblioteca — el saber del asistente</h2>
        <p>Documentos con los que el robot conversa CON propiedad (y fuera de
        ellos admite que no sabe). Lo APAGADO no llega a su cabeza: así no
        mezcla temas que no quieres mezclar.</p>
        <div class="tarjeta" style="margin-bottom:1em">
          <h3>📐 Presupuesto del saber activo</h3>
          <p><b>{usadas:,}</b> de <b>{tope:,}</b> palabras
             <span class="aviso">— lo activo viaja a la cabeza del robot en
             CADA turno: mantenerlo corto ahorra dinero y foco</span></p>
          <div style="background:#0b0e14;border-radius:.4em;height:.7em;overflow:hidden">
            <div style="width:{pct}%;height:100%;background:{color}"></div></div>
          {aviso_tope}
        </div>
        <p><a href="/?tab=biblioteca&saber=nuevo"><button type="button">➕ nuevo documento</button></a></p>
        <div class="tarjetas">{filas or '<p class="aviso">no hay documentos aún</p>'}</div>"""

    if activa == "limites":
        import json as _json
        uso_f = Path.home() / "asistente_v2" / "datos" / "profundo_uso.json"
        marcas = []
        if uso_f.exists():
            ahora = time.time()
            marcas = [t for t in _json.loads(uso_f.read_text())
                      if ahora - t < 86400]
        ultima_hora = sum(1 for t in marcas if time.time() - t < 3600)
        return f"""<h2>📏 Límites</h2>
        <div class="tarjetas">
        <div class="tarjeta"><h3>🧠 Preguntas difíciles (modelo premium)</h3>
          <p>Cuando le hacen una pregunta que exige pensar a fondo, el robot
          consulta por dentro un modelo más potente — que cuesta más dinero
          por consulta. Aquí decides cuántas consultas se permiten como
          máximo, para que la factura nunca crezca sin control.</p>
          <p>Si se llega al límite no pasa nada grave: el robot sigue
          conversando con normalidad, solo que responde con lo que sabe,
          sin esa consulta extra.</p>
          <p>consultas hechas hoy: <b>{ultima_hora}</b> en la última hora ·
             <b>{len(marcas)}</b> en todo el día</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="cerebro.profundo.tope_por_hora">
            <input type="hidden" name="volver" value="limites">
            máximo por hora: <input name="valor" type="number" min="0" max="60"
              value="{cfg.cerebro.profundo.tope_por_hora}" style="width:4.5em">
            <button>aplicar</button></form>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="cerebro.profundo.tope_por_dia">
            <input type="hidden" name="volver" value="limites">
            máximo por día: <input name="valor" type="number" min="0" max="500"
              value="{cfg.cerebro.profundo.tope_por_dia}" style="width:4.5em">
            <button>aplicar</button></form>
          <p class="aviso">con 0, el robot nunca consulta el modelo premium</p></div>
        <div class="tarjeta"><h3>📚 Tope del saber activo</h3>
          <p>Cuántas palabras de la Biblioteca pueden viajar al prompt en cada
          turno (los documentos que no quepan quedan fuera).</p>
          <form method="post" action="/ajustar">
            <input type="hidden" name="clave" value="cerebro.saber_tope_palabras">
            <input type="hidden" name="volver" value="limites">
            tope: <input name="valor" type="number" min="500" max="30000" step="500"
              value="{cfg.cerebro.saber_tope_palabras}" style="width:6em"> palabras
            <button>aplicar</button></form></div>
        <div class="tarjeta"><h3>💸 Gasto de hoy</h3>
          {_gasto_de_hoy()}</div>
        <div class="tarjeta"><h3>Tiempos de conducta</h3>
          <p>Ya existen y viven donde se usan: el compás del cuentero y el
          regreso tras acción están en <a href="/?tab=expresion"
          style="color:var(--acento)">🎭 Expresión</a>; los enfriamientos de
          gestos y el ritmo del turno, en config (sección expresion /
          conversacion).</p></div>
        <div class="tarjeta"><h3>Seguridad física</h3>
          <p>Lo que el robot puede hacer con el cuerpo NO se edita desde aquí —
          es techo de hardware. El paro del mando siempre manda.</p></div></div>"""

    if activa == "estado":
        fluye = _audio_robot_fluye()
        dji_ok = _dji_disponible()
        pid_srv = _pid_servicio()
        log_srv = Path.home() / "asistente_v2" / "datos" / "servicio.log"
        colas = ""
        if log_srv.exists():
            lineas = log_srv.read_text(encoding="utf-8",
                                       errors="replace").splitlines()[-12:]
            colas = "\n".join(html.escape(l) for l in lineas)
        return f"""<h2>📊 Estado</h2>
        <div class="tarjetas">
        <div class="tarjeta ancha"><h3>🤖 El asistente</h3>
          <p>{"<span class='ok'>● EN SERVICIO</span> — conversando por «"
             + str(cfg.oido.fuente) + "» (PID " + str(pid_srv) + ")"
             if pid_srv else
             "<span class='mal'>○ apagado</span> — nadie escucha ahora"}</p>
          <form method="post" action="/servicio_arrancar" style="display:inline">
            <button {"disabled" if pid_srv else ""}>▶ poner en servicio</button>
          </form>
          <form method="post" action="/servicio_detener" style="display:inline">
            <button class="peligro" {"" if pid_srv else "disabled"}>⏹ despedirlo</button>
          </form>
          <p class="aviso">al ponerse en servicio, el robot escucha y conversa
          hasta que lo despidas — el paro físico sigue siendo L2+B</p>
          <form method="post" action="/ajustar" style="display:inline">
            <input type="hidden" name="clave" value="diagnostico.al_arrancar">
            <input type="hidden" name="volver" value="estado">
            <input type="hidden" name="valor"
                   value="{"false" if cfg.diagnostico.al_arrancar else "true"}">
            <button class="suave">🩺 parte al arrancar:
              {"SÍ — pulsar para apagarlo" if cfg.diagnostico.al_arrancar
               else "no — pulsar para activarlo"}</button>
          </form>
          <form method="post" action="/parte_medico" style="display:inline">
            <button class="suave" {"disabled" if pid_srv else ""}
              title="{"con el asistente en servicio: acorde F1+F3 del mando"
                      if pid_srv else "el robot dice su estado por voz"}">
              🩺 parte médico por voz</button>
          </form>
          {"<span class='aviso'>en servicio: usa el acorde F1+F3 del mando</span>"
           if pid_srv else ""}
          {"<pre style='background:#0b0e14;border-radius:.5em;padding:.7em;"
           "font-size:.78em;overflow-x:auto;max-height:16em;overflow-y:auto'>"
           + colas + "</pre>" if colas else ""}
        </div>
        <div class="tarjeta"><h3>💬 Conversación en vivo</h3>
          {_conversacion_en_vivo()}</div>
        <div class="tarjeta"><h3>Audio</h3>
          <table>
          <tr><td>micrófonos del robot</td>
              <td class="{'ok' if fluye else 'mal'}">{"● fluyendo" if fluye else "○ sin señal (¿robot apagado?)"}</td></tr>
          <tr><td>micrófono DJI</td>
              <td class="{'ok' if dji_ok else 'aviso'}">{"● conectado" if dji_ok else "○ no conectado"}</td></tr>
          <tr><td>fuente activa</td><td><b>{cfg.oido.fuente}</b></td></tr>
          </table></div>
        <div class="tarjeta pendiente"><h3>Conversación en vivo</h3>
          <p>Estados del oído/cerebro/habla, últimas transcripciones y latencias.
          <b>Disponible cuando el asistente esté en marcha.</b></p></div></div>"""

    if activa == "red":
        from asistente.diagnostico import _ip_wifi
        salida = _ip_wifi() or "sin salida al mundo"
        vel = _resultados_prueba.get("red")
        resultado_vel = ""
        if vel:
            ok, detalle, t = vel
            resultado_vel = (f'<p class="{"ok" if ok else "mal"}">{detalle} '
                             f'<span class="aviso">({time.strftime("%H:%M:%S", time.localtime(t))})'
                             "</span></p>")
        return f"""<h2>📡 Red</h2>
        <div class="tarjetas"><div class="tarjeta">
          <table>
          <tr><td>interfaz robot</td><td><code>{cfg.red.interfaz_robot}</code> · {cfg.red.jetson_ip}</td></tr>
          <tr><td>audio del robot</td><td><code>{cfg.red.multicast_audio}:{cfg.red.multicast_puerto}</code></td></tr>
          <tr><td>salida al mundo (wifi)</td><td><b>{salida}</b></td></tr>
          </table>
          <p class="aviso">Solo lectura — la red se configura desde la app de Unitree.</p>
        </div>
        <div class="tarjeta"><h3>⚡ Velocidad de la conexión</h3>
          <p>Lo que le importa al asistente: la LATENCIA hasta sus
          proveedores (cada milisegundo de ida y vuelta se suma al silencio
          entre tu frase y su respuesta) y el ancho de bajada.</p>
          <form method="post" action="/red_probar">
            <button>probar velocidad (~10 s)</button>
          </form>{resultado_vel}</div></div>"""

    return "<h2>…</h2>"


def _pagina(activa: str, parametros: dict | None = None) -> str:
    nombre = html.escape(str(cfg.robot.nombre))
    nav = "".join(
        f'<a href="/?tab={t}" class="{"activa" if t == activa else ""}">{e} {titulo}</a>'
        for t, e, titulo in TABS)
    return f"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{nombre} — panel</title>
<style>{ESTILO}</style>
<aside>
  <h1>🤖 {nombre}<span class="sub">panel de control</span></h1>
  <div class="nav">{nav}</div>
</aside>
<main>{_cuerpo(activa, parametros)}</main>
"""


# ═══════════════════════════════════════════════════════════════════════════
#  EL SERVIDOR
# ═══════════════════════════════════════════════════════════════════════════
class Manejador(BaseHTTPRequestHandler):
    def _responder(self, cuerpo: str, codigo: int = 200,
                   destino: str | None = None) -> None:
        datos = cuerpo.encode("utf-8")
        self.send_response(codigo)
        if destino:
            self.send_header("Location", destino)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def _rechazo(self, mensaje: str, codigo: int = 400) -> None:
        self._responder(
            "<meta charset=utf-8><body style='font-family:sans-serif;background:#0b0e14;"
            f"color:#e7eaf0;text-align:center;padding:3em'><h1>⛔ {html.escape(mensaje)}</h1>"
            "<a href='/' style='color:#3b82f6'>← volver</a>", codigo)

    def _campos(self) -> dict:
        largo = int(self.headers.get("Content-Length", 0))
        return parse_qs(self.rfile.read(largo).decode("utf-8"))

    def do_GET(self):  # noqa: N802
        if self.path == "/fork.raw":
            import queue as _q
            cola: "_q.Queue[bytes]" = _q.Queue(maxsize=100)
            with _fork_candado:
                _fork_clientes.append(cola)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while True:
                    try:
                        trozo = cola.get(timeout=25)
                    except Exception:        # noqa: BLE001 — latido de vida
                        trozo = b"\x00\x00"
                    if trozo:
                        self.wfile.write(trozo)
                        self.wfile.flush()
            except Exception:                # noqa: BLE001 — se fue el oyente
                pass
            finally:
                with _fork_candado:
                    if cola in _fork_clientes:
                        _fork_clientes.remove(cola)
            return

        if self.path == "/" or self.path.startswith("/?"):
            activa = "asistente"
            if "tab=" in self.path:
                activa = self.path.split("tab=")[1].split("&")[0]
            if activa not in [t for t, _, _ in TABS]:
                activa = "asistente"
            try:
                parametros = parse_qs(self.path.split("?", 1)[1]) \
                    if "?" in self.path else {}
                self._responder(_pagina(activa, parametros))
            except Exception as e:               # noqa: BLE001 — página caída ≠ panel caído
                self._rechazo(f"error al construir la página: {type(e).__name__}: {e}", 500)
        else:
            self._rechazo("no existe", 404)

    def do_POST(self):  # noqa: N802
        campos = self._campos()
        volver = campos.get("volver", ["asistente"])[0]

        if self.path == "/probar":
            sid = campos.get("servicio", [""])[0]
            if sid not in SERVICIOS:
                self._rechazo("servicio desconocido")
                return
            servicio = SERVICIOS[sid]
            clave = _leer_clave(servicio["clave"]) if servicio["clave"] else ""
            if servicio["clave"] and not clave:
                _resultados_prueba[sid] = (False, "clave ausente", time.time())
            else:
                ok, detalle = servicio["probar"](clave)
                _resultados_prueba[sid] = (ok, detalle, time.time())
            self._responder("", 303, destino="/?tab=servicios")
            return

        if self.path == "/verificar_modelos":
            sid = campos.get("servicio", [""])[0]
            servicio = SERVICIOS.get(sid, {})
            clave = _leer_clave(servicio.get("clave", "")) or ""
            try:
                catalogo = set(_descubrir_modelos(sid, clave))
                usados = [m for m in servicio.get("en_uso", lambda: [])()
                          if not m.startswith("(")]
                perdidos = [m for m in usados if m not in catalogo]
                if not usados:
                    detalle = f"catálogo vivo: {len(catalogo)} modelos (ninguno fijado aún)"
                elif perdidos:
                    detalle = "🚨 YA NO EXISTEN: " + ", ".join(perdidos)
                else:
                    detalle = f"los {len(usados)} modelos en uso siguen existiendo"
                _resultados_prueba[sid] = (not perdidos, detalle, time.time())
            except Exception as e:               # noqa: BLE001
                _resultados_prueba[sid] = (False, str(e)[:120], time.time())
            self._responder("", 303, destino="/?tab=servicios")
            return

        if self.path == "/olvidar_personas":
            import os
            import signal as _senal
            import subprocess
            (Path.home() / "asistente_v2" / "datos" / "pizarra.json").unlink(
                missing_ok=True)
            pid = _pid_servicio()
            if pid:
                os.kill(pid, _senal.SIGTERM)
                time.sleep(2.5)
                registro = open(_RAIZ / "datos" / "servicio.log", "ab",
                                buffering=0)
                subprocess.Popen(
                    ["/home/unitree/pipecat_prueba/.venv/bin/python", "-u",
                     str(_RAIZ / "asistente" / "servicio.py")],
                    env={**os.environ, **_entorno_claves()},
                    stdout=registro, stderr=registro, start_new_session=True)
            self._responder("", 303, destino="/?tab=asistente")
            return

        if self.path == "/red_probar":
            import urllib.request as _ur
            resultados = []
            for nombre, url in [("Deepgram", "https://api.deepgram.com"),
                                ("Google", "https://generativelanguage.googleapis.com"),
                                ("Cartesia", "https://api.cartesia.ai")]:
                marcas = []
                for _ in range(3):
                    t0 = time.time()
                    try:
                        pet = _ur.Request(url, method="HEAD",
                                          headers={"User-Agent": "asistente-g1"})
                        try:
                            _ur.urlopen(pet, timeout=5)
                        except _ur.HTTPError:
                            pass             # 4xx también mide el RTT
                        marcas.append((time.time() - t0) * 1000)
                    except Exception:        # noqa: BLE001
                        pass
                resultados.append(
                    f"{nombre} {sorted(marcas)[len(marcas)//2]:.0f} ms"
                    if marcas else f"{nombre} ✗")
            try:
                t0 = time.time()
                pet_v = _ur.Request(
                    "https://speed.cloudflare.com/__down?bytes=3000000",
                    headers={"User-Agent": "asistente-g1/panel"})
                with _ur.urlopen(pet_v, timeout=20) as r:
                    n = len(r.read())
                mbps = n * 8 / (time.time() - t0) / 1e6
                bajada = f"bajada {mbps:.0f} Mbps"
            except Exception:                # noqa: BLE001
                bajada = "bajada ✗"
            _resultados_prueba["red"] = (
                True, "latencia: " + " · ".join(resultados) + f" — {bajada}",
                time.time())
            self._responder("", 303, destino="/?tab=red")
            return

        if self.path == "/servicio_arrancar":
            import os
            import subprocess
            if not _pid_servicio():
                registro = open(_RAIZ / "datos" / "servicio.log", "ab", buffering=0)
                subprocess.Popen(
                    ["/home/unitree/pipecat_prueba/.venv/bin/python", "-u",
                     str(_RAIZ / "asistente" / "servicio.py")],
                    env={**os.environ, **_entorno_claves()},
                    stdout=registro, stderr=registro, start_new_session=True)
                time.sleep(1.5)
            self._responder("", 303, destino="/?tab=estado")
            return

        if self.path == "/parte_medico":
            import os
            import subprocess
            if not _pid_servicio():
                registro = open(_RAIZ / "datos" / "servicio.log", "ab", buffering=0)
                subprocess.Popen(
                    ["/home/unitree/pipecat_prueba/.venv/bin/python", "-u",
                     str(_RAIZ / "asistente" / "diagnostico.py")],
                    env={**os.environ, **_entorno_claves()},
                    stdout=registro, stderr=registro, start_new_session=True)
            self._responder("", 303, destino="/?tab=estado")
            return

        if self.path == "/servicio_detener":
            import os
            import signal as _senal
            pid = _pid_servicio()
            if pid:
                os.kill(pid, _senal.SIGTERM)
                time.sleep(1.0)
            self._responder("", 303, destino="/?tab=estado")
            return

        if self.path == "/cuento_sugerir":
            import os
            editar = campos.get("editar", ["nuevo"])[0]
            texto = campos.get("texto", [""])[0]
            try:
                os.environ.update(_entorno_claves())
                from asistente.biblioteca import etiquetador
                _sugerencias[editar] = etiquetador.sugerir(texto)
            except Exception:                # noqa: BLE001
                _sugerencias["error:" + editar] = "1"
            self._responder("", 303,
                            destino=f"/?tab=expresion&cuento={editar}")
            return

        if self.path == "/cuento_guardar":
            from asistente.biblioteca import almacen
            slug = almacen.guardar_cuento(campos.get("slug", [""])[0],
                                          campos.get("texto", [""])[0])
            if campos.get("ensayar"):
                _lanzar_ensayo(slug)
            self._responder("", 303, destino=f"/?tab=expresion&cuento={slug}")
            return

        if self.path == "/cuento_borrar":
            from asistente.biblioteca import almacen
            almacen.borrar_cuento(campos.get("slug", [""])[0])
            self._responder("", 303, destino="/?tab=expresion")
            return

        if self.path == "/cuento_ensayar":
            _lanzar_ensayo(campos.get("slug", [""])[0])
            self._responder("", 303, destino="/?tab=expresion")
            return

        if self.path == "/ensayo_detener":
            import os, signal as _senal
            pid = _pid_ensayo()
            if pid:
                os.kill(pid, _senal.SIGTERM)
            self._responder("", 303, destino="/?tab=expresion")
            return

        if self.path == "/gesto_probar":
            import threading
            from asistente.expresion import gestos as _gestos
            nombre = campos.get("gesto", [""])[0]
            threading.Thread(target=_gestos.ejecutar, args=(nombre,),
                             daemon=True).start()
            self._responder("", 204)
            return

        if self.path == "/saber_guardar":
            from asistente.biblioteca import almacen
            almacen.guardar_saber(campos.get("slug", [""])[0],
                                  campos.get("texto", [""])[0])
            self._responder("", 303, destino="/?tab=biblioteca")
            return

        if self.path == "/saber_borrar":
            from asistente.biblioteca import almacen
            almacen.borrar_saber(campos.get("slug", [""])[0])
            self._responder("", 303, destino="/?tab=biblioteca")
            return

        if self.path == "/saber_activo":
            from asistente.biblioteca import almacen
            almacen.activar_saber(campos.get("slug", [""])[0],
                                  campos.get("activo", ["1"])[0] == "1")
            self._responder("", 303, destino="/?tab=biblioteca")
            return

        if self.path == "/habla_probar":
            texto = campos.get("texto", [""])[0].strip()[:200]
            if texto:
                import subprocess
                subprocess.Popen(
                    ["/home/unitree/pipecat_prueba/.venv/bin/python",
                     str(_RAIZ / "asistente" / "habla" / "prueba_frase.py"), texto],
                    env={**__import__("os").environ,
                         **_entorno_claves()},
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
                _resultados_prueba["habla_frase"] = (
                    True, "🔊 sonando por el altavoz del robot…", time.time())
            self._responder("", 303, destino="/?tab=habla")
            return

        if self.path == "/descubrir":
            sid = campos.get("servicio", [""])[0]
            clave = _leer_clave(SERVICIOS.get(sid, {}).get("clave", "")) or ""
            try:
                modelos = _descubrir_modelos(sid, clave)
                if not modelos:
                    raise ValueError("el proveedor no devolvió modelos")
                reemplazar_bloque_yaml(cfg.ruta, f"catalogos.{sid}", modelos)
                cfg.recargar()
                _resultados_prueba[sid] = (
                    True, f"catálogo actualizado: {len(modelos)} modelos", time.time())
            except Exception as e:               # noqa: BLE001
                _resultados_prueba[sid] = (False, str(e)[:120], time.time())
            self._responder("", 303, destino="/?tab=servicios")
            return

        if self.path == "/voces_cartesia":
            clave = _leer_clave("CARTESIA_API_KEY")
            if not clave:
                _resultados_prueba["cartesia"] = (False, "clave ausente", time.time())
                self._responder("", 303, destino="/?tab=habla")
                return
            try:
                pet = urllib.request.Request(
                    "https://api.cartesia.ai/voices?limit=100",
                    headers={"X-API-Key": clave, "Cartesia-Version": "2025-04-16",
                             "User-Agent": "asistente-g1/panel"})
                with urllib.request.urlopen(pet, timeout=15) as r:
                    dato = json.loads(r.read())
                voces = dato if isinstance(dato, list) else \
                    dato.get("voices", dato.get("data", []))
                es = {v["name"]: v["id"] for v in voces
                      if str(v.get("language", "")).startswith("es") and v.get("id")}
                if not es:
                    raise ValueError("el catálogo no devolvió voces en español")
                reemplazar_bloque_yaml(cfg.ruta, "habla.voces_disponibles", es)
                cfg.recargar()
                _resultados_prueba["cartesia"] = (
                    True, f"catálogo actualizado: {len(es)} voces en español", time.time())
            except Exception as e:               # noqa: BLE001
                _resultados_prueba["cartesia"] = (False, str(e)[:120], time.time())
            self._responder("", 303, destino="/?tab=habla")
            return

        if self.path == "/clave":
            nombre = campos.get("nombre", [""])[0]
            valor = campos.get("valor", [""])[0]
            try:
                escribir_clave(cfg.rutas.claves, nombre, valor)
            except (KeyError, ValueError):
                self._rechazo("clave desconocida o valor inválido")
                return
            del valor, campos
            self._responder("", 303, destino="/?tab=servicios")
            return

        if self.path == "/biografia":
            texto = campos.get("texto", [""])[0]
            if len(texto) > 20000:
                self._rechazo("biografía demasiado larga (20k máx.)")
                return
            ruta = Path(str(cfg.robot.biografia))
            if not ruta.is_absolute():
                ruta = _RAIZ / ruta
            ruta.write_text(texto.replace("\r\n", "\n"), encoding="utf-8")
            self._responder("", 303, destino="/?tab=asistente")
            return

        if self.path == "/perfil":
            texto = campos.get("texto", [""])[0]
            if len(texto) > 20000:
                self._rechazo("perfil demasiado largo (20k máx.)")
                return
            _ruta_perfil().write_text(texto.replace("\r\n", "\n"), encoding="utf-8")
            self._responder("", 303, destino="/?tab=asistente")
            return

        if self.path == "/ajustar":
            clave = campos.get("clave", [""])[0]
            valor = campos.get("valor", [""])[0]
            if clave not in EDITABLES or not EDITABLES[clave][0](valor):
                self._rechazo("clave no editable o valor inválido")
                return
            if clave == "oido.fuente" and valor == "dji" and not _dji_disponible():
                self._rechazo("El DJI no está conectado — conéctalo y reintenta", 409)
                return
            _escribir(clave, valor)
            self._responder("", 303, destino=f"/?tab={volver}")
            return

        self._rechazo("no existe", 404)

    def log_message(self, formato, *args):       # sin ruido; y JAMÁS valores de claves
        pass


def main() -> None:
    puerto = int(cfg.panel.puerto)
    servidor = ThreadingHTTPServer(("0.0.0.0", puerto), Manejador)
    print(f"🖥️  panel en http://0.0.0.0:{puerto}  (Ctrl-C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


_fork_difusor()

if __name__ == "__main__":
    main()

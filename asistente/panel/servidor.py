#!/usr/bin/env python3
"""M5 §config — la PRIMERA sección del panel (nace con M0).

Sirve en el puerto de config (8080 — el 80 y el 4000 los ocupa fábrica, C1) y:
  · muestra el estado: nombre del robot, claves presentes (SOLO nombres), config viva
  · permite editar los valores SEGUROS (volumen, cuentero_habilitado) → escribe
    config.yaml PRESERVANDO los comentarios → los módulos recargan en caliente
  · charset=utf-8 SIEMPRE (lección C1: sin él, los acentos salen rotos)

Sin dependencias fuera de la stdlib + pyyaml (el de config.py). Solo red local.
Las claves JAMÁS se muestran ni se registran — solo presencia (C3).
"""

from __future__ import annotations

import html
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from asistente.config import cargar, claves_presentes, escribir_clave  # noqa: E402

cfg = cargar()


def _dji_disponible() -> bool:
    try:
        from asistente.oido.transporte_dji import disponible
        return disponible(str(cfg.oido.dji_dispositivo))
    except Exception:
        return False


# Valores que este panel puede editar, con su validación. Lo demás: solo lectura.
EDITABLES = {
    "habla.volumen": lambda v: 0 <= int(v) <= 100,
    "expresion.cuentero_habilitado": lambda v: v in ("true", "false"),
    "oido.fuente": lambda v: v in ("robot", "dji"),      # §micrófonos (M1) — C4: instantáneo
}


def _escribir_preservando(ruta_puntos: str, valor: str) -> None:
    """Edita UNA clave en config.yaml sin tocar comentarios ni formato.

    Busca la línea de la clave hoja (p. ej. `volumen:`) dentro del fichero y
    sustituye solo el valor. Suficiente para las claves editables del panel;
    el editor completo llegará con secciones posteriores.
    """
    clave_hoja = ruta_puntos.split(".")[-1]
    texto = cfg.ruta.read_text(encoding="utf-8")
    patron = re.compile(rf"^(\s*{re.escape(clave_hoja)}:\s*)([^\s#]+)", re.M)
    if not patron.search(texto):
        raise KeyError(f"no encuentro la clave «{clave_hoja}» en {cfg.ruta}")
    texto = patron.sub(rf"\g<1>{valor}", texto, count=1)
    cfg.ruta.write_text(texto, encoding="utf-8")   # el vigilante de config.py recarga


def _pagina() -> str:
    claves = claves_presentes(cfg.rutas.claves)
    opciones_claves = "".join(f'<option value="{n}">{n}</option>'
                              for n in claves_presentes())
    filas_claves = "".join(
        f"<tr><td><code>{n}</code></td><td>{'✅ presente' if ok else '⚠️ ausente'}</td></tr>"
        for n, ok in claves.items())
    volumen = cfg.habla.volumen
    cuentero = cfg.expresion.cuentero_habilitado
    return f"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(str(cfg.robot.nombre))} — panel</title>
<style>
 body{{font-family:-apple-system,sans-serif;background:#111;color:#eee;max-width:640px;
      margin:0 auto;padding:1.5em 1em}}
 h1{{font-size:1.4em}} h2{{font-size:1.05em;margin-top:1.6em;color:#9ca3af}}
 table{{border-collapse:collapse;width:100%}} td{{padding:.3em .5em;border-bottom:1px solid #333}}
 input,button,select{{font-size:1em;padding:.4em .6em;border-radius:.4em;border:1px solid #555;
      background:#222;color:#eee}}
 button{{background:#2563eb;border:none;cursor:pointer}}
 .aviso{{opacity:.55;font-size:.85em}} form{{margin:.4em 0}}
</style>
<h1>🤖 {html.escape(str(cfg.robot.nombre))} <span class="aviso">· panel de control · §config (M0)</span></h1>

<h2>🎤 Micrófonos <span class="aviso">(§M1 — ambas fuentes abiertas a la vez, C4)</span></h2>
<form method="post" action="/ajustar">
  <input type="hidden" name="clave" value="oido.fuente">
  fuente:
  <select name="valor">
    <option value="robot" {"selected" if cfg.oido.fuente == "robot" else ""}>robot — frontal y cercano (SNR 23 dB en AP)</option>
    <option value="dji" {"selected" if cfg.oido.fuente == "dji" else ""}>DJI — lejos, de espaldas o con ruido</option>
  </select>
  <button>aplicar</button>
  <span class="aviso">{"" if _dji_disponible() else "⚠️ el DJI no está enumerado ahora"}</span>
</form>

<h2>🔊 Habla</h2>
<form method="post" action="/ajustar">
  <input type="hidden" name="clave" value="habla.volumen">
  volumen: <input name="valor" type="number" min="0" max="100" value="{volumen}" style="width:5em">
  <button>aplicar</button>
  <span class="aviso">los módulos lo recargan en caliente</span>
</form>

<h2>🎭 Expresión</h2>
<form method="post" action="/ajustar">
  <input type="hidden" name="clave" value="expresion.cuentero_habilitado">
  cuentero_habilitado:
  <select name="valor">
    <option value="false" {"selected" if not cuentero else ""}>false — vetado</option>
    <option value="true" {"selected" if cuentero else ""}>true — permitido (esclusa aparte)</option>
  </select>
  <button>aplicar</button>
</form>

<h2>🔑 Claves <span class="aviso">(los valores jamás se muestran ni se registran — C3)</span></h2>
<table>{filas_claves}</table>
<form method="post" action="/clave" autocomplete="off">
  <select name="nombre">{opciones_claves}</select>
  <input name="valor" type="password" placeholder="pegar la clave nueva" style="width:14em"
         autocomplete="new-password">
  <button>guardar en {html.escape(str(cfg.rutas.claves))}</button>
</form>
<p class="aviso">El valor viaja de TU navegador al fichero (600) por la red local — no pasa por
ningún registro ni sale de la máquina. Tras rotar una clave, reiniciar el asistente para que los
módulos relean el entorno.</p>

<h2>📡 Red <span class="aviso">(solo lectura — se configura desde la app, C2)</span></h2>
<table>
 <tr><td>interfaz robot</td><td><code>{cfg.red.interfaz_robot}</code> · {cfg.red.jetson_ip}</td></tr>
 <tr><td>audio multicast</td><td><code>{cfg.red.multicast_audio}:{cfg.red.multicast_puerto}</code></td></tr>
</table>

<p class="aviso">config: <code>{cfg.ruta}</code> · cambios manuales al fichero también
se reflejan aquí al recargar la página.</p>
"""


class Manejador(BaseHTTPRequestHandler):
    def _responder(self, cuerpo: str, codigo: int = 200,
                   destino: str | None = None) -> None:
        datos = cuerpo.encode("utf-8")
        self.send_response(codigo)
        if destino:
            self.send_header("Location", destino)
        self.send_header("Content-Type", "text/html; charset=utf-8")   # lección C1
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            self._responder(_pagina())
        else:
            self._responder("<meta charset=utf-8>no existe", 404)

    def do_POST(self):  # noqa: N802
        if self.path == "/clave":
            largo = int(self.headers.get("Content-Length", 0))
            campos = parse_qs(self.rfile.read(largo).decode("utf-8"))
            nombre = campos.get("nombre", [""])[0]
            valor = campos.get("valor", [""])[0]
            try:
                escribir_clave(cfg.rutas.claves, nombre, valor)
            except (KeyError, ValueError):
                self._responder("<meta charset=utf-8>⛔ clave desconocida o valor inválido", 400)
                return
            del valor, campos                    # fuera de memoria cuanto antes
            self._responder("", 303, destino="/")
            return
        if self.path != "/ajustar":
            self._responder("<meta charset=utf-8>no existe", 404)
            return
        largo = int(self.headers.get("Content-Length", 0))
        campos = parse_qs(self.rfile.read(largo).decode("utf-8"))
        clave = campos.get("clave", [""])[0]
        valor = campos.get("valor", [""])[0]
        if clave not in EDITABLES or not EDITABLES[clave](valor):
            self._responder("<meta charset=utf-8>⛔ clave no editable o valor inválido", 400)
            return
        _escribir_preservando(clave, valor)
        self._responder("", 303, destino="/")            # volver al panel

    def log_message(self, formato, *args):               # sin ruido; y JAMÁS valores de claves
        pass


def main() -> None:
    puerto = int(cfg.panel.puerto)
    servidor = ThreadingHTTPServer(("0.0.0.0", puerto), Manejador)
    print(f"🖥️  panel §config en http://0.0.0.0:{puerto}  (Ctrl-C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

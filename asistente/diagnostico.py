#!/usr/bin/env python3
"""M6.3 — 🩺 EL PARTE MÉDICO POR VOZ (plan 02/08, acorde F1+F3).

El robot no tiene tablero: cuando algo falla, ÉL cuenta cómo está — con
las mismas pruebas reales del panel — y dicta despacio la dirección de su
panel de control (la IP cambia según la red: por eso se DICE, no se asume).

Los argumentos que lo parieron, vividos el mismo día: el micrófono elegido
sin señal (el robot esperaba en silencio) y Cartesia sin saldo (voz rara y
lenta sin explicación audible).

Uso standalone (habla por el altavoz):  diagnostico.py
Desde el servicio: generar_parte() → lista de (texto, velocidad).
"""

from __future__ import annotations

import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parent.parent))

import os
import socket
import subprocess
import urllib.request
from pathlib import Path

from asistente.config import cargar

cfg = cargar()

PRUEBAS = [
    ("mi voz principal, Cartesia", "CARTESIA_API_KEY",
     "https://api.cartesia.ai/voices?limit=1",
     lambda k: {"X-API-Key": k, "Cartesia-Version": "2025-04-16"}),
    ("mi oído, Deepgram", "DEEPGRAM_API_KEY",
     "https://api.deepgram.com/v1/projects",
     lambda k: {"Authorization": f"Token {k}"}),
    ("mi cerebro, Gémini", "GEMINI_API_KEY",
     "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1&key={clave}",
     lambda k: {}),
    ("mis pensadores, Grok", "GROQ_API_KEY",
     "https://api.groq.com/openai/v1/models",
     lambda k: {"Authorization": f"Bearer {k}"}),
    # ⚠️ Assembly se sondea por STREAMING (url wss): su API REST responde
    # 200 aunque no haya saldo — solo el websocket confiesa «Insufficient
    # funds» (vivido el 03/08: el parte decía ✓ con la reserva muerta)
    ("mi reserva del oído, Assembly", "ASSEMBLYAI_API_KEY",
     "wss://streaming.assemblyai.com/v3/ws?sample_rate=16000",
     lambda k: {"Authorization": k}),
    # OpenRouter regala lo que casi nadie: el SALDO REAL por API — aquí la
    # sonda no adivina por el código HTTP, RESTA créditos y avisa si escasea
    ("mi pensador profundo y mis suplentes, OpenRouter", "OPENROUTER_API_KEY",
     "https://openrouter.ai/api/v1/credits",
     lambda k: {"Authorization": f"Bearer {k}"}),
]

EXPLICACION = {401: "la clave no sirve", 402: "se acabó el saldo",
               403: "la clave no tiene permiso", 429: "se agotó la cuota"}


def _probar(url: str, cabeceras: dict) -> tuple[bool, str]:
    try:
        pet = urllib.request.Request(
            url, headers={"User-Agent": "asistente-g1/parte", **cabeceras})
        with urllib.request.urlopen(pet, timeout=6) as r:
            return True, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return False, EXPLICACION.get(e.code, f"error {e.code}")
    except Exception:                        # noqa: BLE001
        return False, "no responde"


def _probar_streaming(url: str, cabeceras: dict) -> tuple[bool, str]:
    """Conecta el websocket de verdad y LEE el primer mensaje: el apretón
    de manos sale bien incluso sin saldo — la mala noticia llega dentro."""
    try:
        import asyncio
        import json
        import websockets

        async def _dentro():
            async with websockets.connect(
                    url, additional_headers=cabeceras, open_timeout=6) as ws:
                primer = json.loads(await asyncio.wait_for(ws.recv(), 6))
            if primer.get("type") == "Error":
                texto = str(primer.get("error", ""))
                if "insufficient funds" in texto.lower():
                    return False, "se acabó el saldo"
                return False, texto[:80] or "rechazado"
            return True, primer.get("type", "conectado")

        return asyncio.run(_dentro())
    except ImportError:
        return _probar(url.replace("wss://streaming.assemblyai.com/v3/ws?sample_rate=16000",
                                   "https://api.assemblyai.com/v2/transcript?limit=1"),
                       cabeceras)
    except Exception:                        # noqa: BLE001
        return False, "no responde"


def _probar_saldo_openrouter(url: str, cabeceras: dict) -> tuple[bool, str]:
    """total_credits − total_usage = lo que queda, en dólares y sin gastar."""
    try:
        import json
        pet = urllib.request.Request(
            url, headers={"User-Agent": "asistente-g1/parte", **cabeceras})
        with urllib.request.urlopen(pet, timeout=6) as r:
            d = json.load(r)["data"]
        quedan = float(d["total_credits"]) - float(d["total_usage"])
        if quedan <= 0.05:
            return False, "se acabó el saldo"
        if quedan < 3.0:
            return False, f"queda poco saldo: unos {quedan:.0f} dólares"
        return True, f"{quedan:.0f} dólares de saldo"
    except urllib.error.HTTPError as e:
        return False, EXPLICACION.get(e.code, f"error {e.code}")
    except Exception:                        # noqa: BLE001
        return False, "no responde"


def _ip_wifi() -> str | None:
    """La IP por la que se sale al mundo (la del wifi de la casa) — no la
    primera de la lista: hostname -I también trae la de Docker (172.17…)
    y la LAN del robot. `ip route get` da la fuente real."""
    try:
        salida = subprocess.run(
            ["ip", "route", "get", "1.1.1.1"],
            capture_output=True, text=True, timeout=5).stdout
        import re as _re
        m = _re.search(r"src (\d+\.\d+\.\d+\.\d+)", salida)
        if m:
            return m.group(1)
    except Exception:                        # noqa: BLE001
        pass
    return None


def _dji_conectado() -> bool:
    r = subprocess.run(["arecord", "-l"], capture_output=True, text=True)
    return "MINI" in r.stdout


def _multicast_fluye() -> bool:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", int(cfg.red.multicast_puerto)))
        import struct as st
        mreq = st.pack("4s4s", socket.inet_aton(str(cfg.red.multicast_audio)),
                       socket.inet_aton(str(cfg.red.jetson_ip)))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        s.settimeout(2.0)
        s.recv(2048)
        s.close()
        return True
    except Exception:                        # noqa: BLE001
        return False


def _mic_estado() -> tuple[bool, str]:
    """Nombra EXPLÍCITAMENTE la fuente elegida, su señal — y la alterna
    (corrección del usuario, 02/08: el parte no distinguía cuál se usa)."""
    fuente = str(cfg.oido.fuente)
    dji = _dji_conectado()
    propios = _multicast_fluye()
    if fuente == "dji":
        if dji:
            frase = ("Escucho por el micrófono externo, el DJI, y está "
                     "conectado")
        else:
            frase = ("Estoy configurado para escuchar por el micrófono "
                     "externo DJI, pero NO lo veo conectado — enciéndelo o "
                     "cambia la fuente en el panel")
        frase += ("; mis micrófonos propios también tienen señal, por si "
                  "prefieres cambiar" if propios else
                  "; y ojo: mis micrófonos propios tampoco tienen señal")
        return dji, frase
    if propios:
        frase = "Escucho por mis propios micrófonos, y la señal fluye"
    else:
        frase = ("Estoy configurado para mis propios micrófonos pero NO me "
                 "llega señal — ¿está encendido mi cuerpo?")
    frase += ("; el micrófono externo DJI también está conectado, por si "
              "prefieres usarlo" if dji else "")
    return propios, frase


def _numero_en_palabras(n: int) -> str:
    """0-9999 en español natural — para dictar direcciones como la gente."""
    unidades = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis",
                "siete", "ocho", "nueve", "diez", "once", "doce", "trece",
                "catorce", "quince", "dieciséis", "diecisiete", "dieciocho",
                "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés",
                "veinticuatro", "veinticinco", "veintiséis", "veintisiete",
                "veintiocho", "veintinueve"]
    decenas = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta",
               "setenta", "ochenta", "noventa"]
    centenas = ["", "ciento", "doscientos", "trescientos", "cuatrocientos",
                "quinientos", "seiscientos", "setecientos", "ochocientos",
                "novecientos"]
    if n < 30:
        return unidades[n]
    if n < 100:
        d, u = divmod(n, 10)
        return decenas[d] + (f" y {unidades[u]}" if u else "")
    if n == 100:
        return "cien"
    if n < 1000:
        c, resto = divmod(n, 100)
        return centenas[c] + (f" {_numero_en_palabras(resto)}" if resto else "")
    m, resto = divmod(n, 1000)
    miles = "mil" if m == 1 else f"{_numero_en_palabras(m)} mil"
    return miles + (f" {_numero_en_palabras(resto)}" if resto else "")


def _dictar_ip(ip: str) -> str:
    return " — punto — ".join(_numero_en_palabras(int(o))
                              for o in ip.split("."))


MODOS = {0: "par cero: mis motores están sueltos",
         1: "amortiguación: estoy flojo",
         2: "cuclillas", 3: "sentado", 4: "de pie, bloqueado",
         500: "modo de marcha", 501: "modo de marcha",
         702: "tumbado o incorporándome", 706: "cuclillas con equilibrio",
         801: "modo de carrera", 802: "modo de carrera"}


def _modo_robot() -> tuple[int | None, int | None]:
    try:
        entorno = dict(os.environ, LD_LIBRARY_PATH=str(
            Path.home() / "sdk_arm" / "thirdparty" / "lib" / "aarch64"))
        salida = subprocess.run(
            [str(Path.home() / "robot_tools" / "leer_modo")],
            capture_output=True, text=True, timeout=8, env=entorno).stdout
        fsm = modo = None
        for linea in salida.splitlines():
            partes = linea.split()
            if len(partes) == 2 and partes[1] != "?":
                if partes[0] == "fsm_id":
                    fsm = int(partes[1])
                elif partes[0] == "fsm_mode":
                    modo = int(partes[1])
        return fsm, modo
    except Exception:                        # noqa: BLE001
        return None, None


def _segmentos_arranque() -> list[tuple[str, str | None]]:
    """El estado GENERAL del cuerpo + prevenciones — directo, sin paja."""
    fsm, _ = _modo_robot()
    seg: list[tuple[str, str | None]] = []
    if fsm is None:
        seg.append(("No pude leer el modo de mi cuerpo.", None))
    else:
        seg.append((f"Mi cuerpo está en {MODOS.get(fsm, f'el modo {fsm}')}.",
                    None))
        if fsm in (1, 2, 3, 702, 0):
            seg.append(("Para ponerme en operación: L 2 y flecha arriba; "
                        "luego R 1 con ye, sostenido unos tres segundos.", None))
        elif fsm == 4:
            seg.append(("Estoy listo para pasar a operación: R 1 con ye, "
                        "sostenido unos tres segundos.", None))
        elif fsm in (500, 501, 801, 802):
            seg.append(("Estoy en modo de movimiento: despeja mi espacio.",
                        None))
    seg.append(("Recuerda: mi paro de emergencia es siempre L 2 sostenido "
                "más un toque en B, unos tres segundos.", None))
    return seg


def generar_parte(arranque: bool = False) -> list[tuple[str, str | None]]:
    """Devuelve segmentos (texto, velocidad) listos para decir().
    arranque=True añade el estado del CUERPO y las prevenciones (tarea 2)."""
    if arranque:
        segmentos: list[tuple[str, str | None]] = [
            ("Buenas. Parte de arranque.", None)]
        segmentos += _segmentos_arranque()
        segmentos.append(("Ahora, mis servicios.", None))
    else:
        segmentos = [("Parte médico. Un momento, me reviso.", None)]

    sanos, enfermos = [], []
    for nombre, var, url, cab in PRUEBAS:
        clave = os.environ.get(var, "")
        if not clave:
            enfermos.append(f"{nombre}: sin clave configurada")
            continue
        sonda = (_probar_streaming if url.startswith("wss:")
                 else _probar_saldo_openrouter if "openrouter" in url
                 else _probar)
        ok, detalle = sonda(url.format(clave=clave), cab(clave))
        if ok:
            sanos.append(nombre)
        else:
            enfermos.append(f"{nombre}: {detalle}")

    if not enfermos:
        segmentos.append(("Todos mis servicios están bien: voz, oído, "
                          "cerebro, pensadores y reservas.", None))
    else:
        if sanos:
            segmentos.append(("Funcionan: " + "; ".join(sanos) + ".", None))
        segmentos.append(("Atención: " + ". ".join(enfermos) + ".", None))

    mic_ok, mic_txt = _mic_estado()
    segmentos.append((mic_txt + ".", None))

    ip = _ip_wifi()
    if ip:
        segmentos.append(("Mi panel de control está en la red local. En el "
                          "navegador de tu teléfono o computador escribe "
                          "esta dirección. Apunta:", None))
        dictado = (_dictar_ip(ip) + " — dos puntos — "
                   + _numero_en_palabras(int(cfg.panel.puerto)))
        segmentos.append((dictado + ".", "slow"))
        segmentos.append(("Repito: " + dictado + ".", "slow"))
    else:
        segmentos.append(("No estoy conectado a la red de la casa: el panel "
                          "no está disponible ahora mismo.", None))
    segmentos.append(("Fin del parte. Sigo a la orden.", None))
    return segmentos


def hablar_parte(habla, arranque: bool = False) -> None:
    """Dicta el parte por un Habla YA arrancado (lo usa el servicio)."""
    import time
    for texto, velocidad in generar_parte(arranque):
        t0 = time.time()
        habla.decir(texto, velocidad=velocidad)
        habla.espera_fin(60)
        resto = habla.pcm_enviado / 32000.0 - (time.time() - t0) \
            + float(cfg.expresion.compas_arranque_s)
        if resto > 0:
            time.sleep(resto)
        time.sleep(0.4)


if __name__ == "__main__":
    from asistente.habla.estados import Habla
    h = Habla()
    h.arrancar(limpiar_huerfanos=False)
    try:
        hablar_parte(h)
    finally:
        h.cerrar()

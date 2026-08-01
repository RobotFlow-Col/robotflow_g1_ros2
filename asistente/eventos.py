"""El BUS de eventos — la pizarra ligera que une los módulos (sin jefe).

Del diseño del cerebro (ficha 88): orquestación por EVENTOS + pizarra, ninguna
cámara manda sobre otra. Este bus es la mitad "eventos"; cada módulo publica lo
suyo y se suscribe a lo que le importa:

    oido.estado        {estado: escuchando|no_entendi|ruido_alto|...}
    oido.transcrito    {texto, quien, confianza_identidad, final: bool}
    oido.fallback      {de, a, motivo}
    habla.estado       {estado: sintetizando|reproduciendo|interrumpido|cola_vacia}
    habla.pa           {abierto: bool}          ← PA ⟺ oído cerrado (ficha 137)
    cerebro.estado     {estado: pensando|tarea_compleja|duda|recuperandose|escuchando}
    expresion.gesto    {nombre, origen: estado|etiqueta}

Regla consagrada (ficha 83): TODA fase exporta sus estados; la expresión los
consume todos. Este bus es el cable por el que viajan.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable


class Bus:
    """Pub/sub en proceso, seguro entre hilos. Los suscriptores no se bloquean
    entre sí: un callback roto se reporta y no tumba al resto (misma política
    que config.py)."""

    def __init__(self):
        self._candado = threading.Lock()
        self._suscriptores: list[tuple[str, Callable[[str, dict], None]]] = []
        self._ultimo: dict[str, dict] = {}     # la "pizarra": último evento por tema

    def suscribir(self, prefijo: str, callback: Callable[[str, dict], None]) -> None:
        """`prefijo` filtra por tema: "oido" recibe todo lo del oído;
        "oido.transcrito" solo eso; "" todo el bus."""
        with self._candado:
            self._suscriptores.append((prefijo, callback))

    def publicar(self, tema: str, **datos: Any) -> None:
        datos.setdefault("t", time.time())
        with self._candado:
            self._ultimo[tema] = datos
            destinatarios = [cb for pref, cb in self._suscriptores
                             if tema == pref or tema.startswith(pref + ".") or pref == ""]
        for cb in destinatarios:
            try:
                cb(tema, datos)
            except Exception as e:             # noqa: BLE001 — aislar suscriptores
                print(f"⚠️ bus: suscriptor de «{tema}» falló: {e}")

    def ultimo(self, tema: str) -> dict | None:
        """La pizarra: el último evento publicado en un tema (o None)."""
        with self._candado:
            return self._ultimo.get(tema)


# ── instancia global (un solo proceso, un solo bus) ────────────────────────
bus = Bus()

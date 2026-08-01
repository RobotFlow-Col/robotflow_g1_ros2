"""M0 — El CONTRATO de configuración.

Todo módulo del asistente lee su configuración de aquí; nada se cose en el código.
Tres promesas:
  1. Acceso por puntos:      cfg.habla.volumen  ·  cfg.expresion.offsets_s.vz_enumerar
  2. Recarga EN CALIENTE:    editar config.yaml se refleja sin reiniciar (vigilante por mtime)
  3. Suscripción a cambios:  al_cambiar("habla.volumen", callback) → el módulo reacciona

Las CLAVES no pasan por aquí: viven en ~/.asistente.env (600) y cada módulo las
lee del entorno — este módulo solo conoce los NOMBRES de las variables.
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

import yaml

# El fichero por defecto: config/config.yaml relativo a la raíz del repo
_RAIZ = Path(__file__).resolve().parent.parent
RUTA_DEFECTO = _RAIZ / "config" / "config.yaml"


class _Seccion:
    """Un nodo del árbol de configuración, con acceso por atributo y por clave."""

    def __init__(self, datos: dict):
        self._datos = datos

    def __getattr__(self, nombre: str) -> Any:
        try:
            valor = self._datos[nombre]
        except KeyError:
            raise AtributoDeConfigInexistente(nombre) from None
        return _Seccion(valor) if isinstance(valor, dict) else valor

    def __getitem__(self, clave: str) -> Any:
        valor = self._datos[clave]
        return _Seccion(valor) if isinstance(valor, dict) else valor

    def get(self, clave: str, defecto: Any = None) -> Any:
        valor = self._datos.get(clave, defecto)
        return _Seccion(valor) if isinstance(valor, dict) else valor

    def como_dict(self) -> dict:
        return self._datos

    def __repr__(self) -> str:
        return f"_Seccion({list(self._datos)})"


class AtributoDeConfigInexistente(AttributeError):
    """Se pidió una clave que el contrato no define — error de programación, no de usuario."""

    def __init__(self, nombre: str):
        super().__init__(
            f"La configuración no define «{nombre}». "
            f"Si es nueva, declárala en config.yaml: el contrato manda."
        )


# Claves cuya ausencia hace inviable arrancar (validación mínima del contrato)
_OBLIGATORIAS = [
    "robot.nombre",
    "robot.app_audio",
    "red.interfaz_robot",
    "oido.asr.titular.proveedor",
    "habla.volumen",
    "habla.puertas",
    "expresion.estados_a_gestos",
    "panel.puerto",
]


def _leer(ruta: Path) -> dict:
    with open(ruta, encoding="utf-8") as f:
        datos = yaml.safe_load(f)
    if not isinstance(datos, dict):
        raise ConfigInvalida(f"{ruta} no contiene un mapa YAML")
    faltan = [c for c in _OBLIGATORIAS if _buscar(datos, c) is _NADA]
    if faltan:
        raise ConfigInvalida(f"faltan claves obligatorias: {', '.join(faltan)}")
    return datos


class ConfigInvalida(RuntimeError):
    pass


_NADA = object()


def _buscar(datos: dict, ruta_puntos: str) -> Any:
    nodo: Any = datos
    for parte in ruta_puntos.split("."):
        if not isinstance(nodo, dict) or parte not in nodo:
            return _NADA
        nodo = nodo[parte]
    return nodo


def _aplanar(datos: dict, prefijo: str = "") -> dict[str, Any]:
    plano: dict[str, Any] = {}
    for clave, valor in datos.items():
        ruta = f"{prefijo}.{clave}" if prefijo else str(clave)
        if isinstance(valor, dict):
            plano.update(_aplanar(valor, ruta))
        else:
            plano[ruta] = valor
    return plano


class Config(_Seccion):
    """La configuración viva: se recarga sola cuando el fichero cambia en disco."""

    def __init__(self, ruta: str | Path = RUTA_DEFECTO, vigilar: bool = True,
                 intervalo_s: float = 1.0):
        self.ruta = Path(ruta).expanduser()
        super().__init__(_leer(self.ruta))
        self._mtime = self.ruta.stat().st_mtime
        self._candado = threading.Lock()
        self._suscriptores: list[tuple[str, Callable[[str, Any, Any], None]]] = []
        self._parar = threading.Event()
        if vigilar:
            hilo = threading.Thread(target=self._vigilante, args=(intervalo_s,),
                                    daemon=True, name="config-vigilante")
            hilo.start()

    # ── suscripción ────────────────────────────────────────────────────────
    def al_cambiar(self, ruta_puntos: str,
                   callback: Callable[[str, Any, Any], None]) -> None:
        """Registra un callback(ruta, valor_viejo, valor_nuevo).

        `ruta_puntos` es un prefijo: "habla.volumen" avisa solo de esa clave;
        "habla" avisa de cualquier cambio bajo esa sección; "" de todos.
        """
        with self._candado:
            self._suscriptores.append((ruta_puntos, callback))

    # ── recarga ────────────────────────────────────────────────────────────
    def recargar(self) -> list[str]:
        """Relee el fichero y notifica. Devuelve las rutas que cambiaron."""
        nuevos = _leer(self.ruta)          # si el YAML está roto, lanza y NO se aplica
        viejos_plano = _aplanar(self._datos)
        nuevos_plano = _aplanar(nuevos)
        cambiadas = [r for r in set(viejos_plano) | set(nuevos_plano)
                     if viejos_plano.get(r, _NADA) != nuevos_plano.get(r, _NADA)]
        with self._candado:
            self._datos = nuevos
            suscriptores = list(self._suscriptores)
        for ruta in sorted(cambiadas):
            for prefijo, cb in suscriptores:
                if ruta == prefijo or ruta.startswith(prefijo + ".") or prefijo == "":
                    try:
                        cb(ruta, viejos_plano.get(ruta), nuevos_plano.get(ruta))
                    except Exception as e:      # un suscriptor roto no tumba al resto
                        print(f"⚠️ config: el suscriptor de «{prefijo}» falló: {e}")
        return cambiadas

    def _vigilante(self, intervalo_s: float) -> None:
        while not self._parar.wait(intervalo_s):
            try:
                mtime = self.ruta.stat().st_mtime
            except FileNotFoundError:
                continue                     # edición en curso (guardado atómico)
            if mtime != self._mtime:
                self._mtime = mtime
                try:
                    self.recargar()
                except ConfigInvalida as e:
                    # YAML roto a mitad de edición: se conserva la config anterior
                    print(f"⚠️ config: recarga rechazada ({e}) — sigo con la anterior")

    def detener(self) -> None:
        self._parar.set()


# ── claves (solo nombres; los valores viven en el entorno) ─────────────────
NOMBRES_DE_CLAVES = [
    "DEEPGRAM_API_KEY", "ASSEMBLYAI_API_KEY", "GEMINI_API_KEY",
    "OPENROUTER_API_KEY", "GROQ_API_KEY", "CARTESIA_API_KEY",
]


def claves_presentes(ruta_env: str | Path | None = None) -> dict[str, bool]:
    """Qué claves existen — mirando el ENTORNO y el FICHERO de claves.

    Devuelve solo presencia (bool). Los valores no salen de aquí: no se
    devuelven, no se imprimen, no se registran.
    """
    presentes = {n: bool(os.environ.get(n)) for n in NOMBRES_DE_CLAVES}
    if ruta_env:
        ruta = Path(ruta_env).expanduser()
        if ruta.exists():
            for linea in ruta.read_text(encoding="utf-8").splitlines():
                if "=" in linea and not linea.lstrip().startswith("#"):
                    nombre, _, valor = linea.partition("=")
                    nombre = nombre.strip().removeprefix("export ").strip()
                    if nombre in presentes and valor.strip():
                        presentes[nombre] = True
    return presentes


def escribir_clave(ruta_env: str | Path, nombre: str, valor: str) -> None:
    """Escribe/rota UNA clave en el fichero de claves, con las reglas de C3:
    el fichero queda con permisos 600 · el valor JAMÁS se imprime ni registra ·
    las demás líneas se conservan tal cual.
    """
    if nombre not in NOMBRES_DE_CLAVES:
        raise KeyError(f"clave desconocida: {nombre}")
    valor = valor.strip()
    if not valor or any(c in valor for c in "\n\r"):
        raise ValueError("valor vacío o con saltos de línea")
    ruta = Path(ruta_env).expanduser()
    lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
    patron = re.compile(rf"^(export\s+)?{re.escape(nombre)}\s*=")
    sustituida = False
    for i, linea in enumerate(lineas):
        if patron.match(linea):
            prefijo = "export " if linea.lstrip().startswith("export") else ""
            lineas[i] = f"{prefijo}{nombre}={valor}"
            sustituida = True
            break
    if not sustituida:
        lineas.append(f"{nombre}={valor}")
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    os.chmod(ruta, 0o600)                      # la regla de oro: 600 SIEMPRE


# ── instancia global perezosa ──────────────────────────────────────────────
_global: Config | None = None


def cargar(ruta: str | Path = RUTA_DEFECTO) -> Config:
    global _global
    if _global is None:
        _global = Config(ruta)
    return _global

#!/usr/bin/env python3
"""M3.3 — EL ALMACÉN de la biblioteca de DOS ESTANTES (fichas 82/121/141).

  📖 historias/  — los CUENTOS: texto + partitura de gestos EN el texto
                   (etiquetas [gesto:x]); jamás audio (se preordena, no se
                   pregraba). El cuento es CONTENIDO, no un modo.
  📚 biblioteca/ — los SABERES: documentos con información y aclaraciones.
                   Cada uno se ACTIVA o DESACTIVA: lo apagado NO llega al
                   prompt — el asistente no mezcla temas que no se quieren.

CRUD completo para el panel; el cerebro solo LEE (escalón 1 del dosier:
los saberes activos van directos al prompt de la voz).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

from asistente.config import cargar

cfg = cargar()

RAIZ_CUENTOS = Path(str(cfg.rutas.historias)).expanduser()
RAIZ_SABERES = Path(str(cfg.rutas.biblioteca)).expanduser()
ACTIVOS = RAIZ_SABERES / "_activos.yaml"
ETIQUETA = re.compile(r"\[gesto:([a-z_0-9]+)\]")
MARCAS = re.compile(r"\[(?:gesto|voz|pausa|personaje|respiro|volumen):[A-Za-zÁÉÍÓÚáéíóúñ_0-9.]+\]")


def _slug(titulo: str) -> str:
    t = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "_", t).strip("_").lower()
    return t[:60] or "sin_titulo"


def _leer_titulo(texto: str, slug: str) -> str:
    for linea in texto.splitlines():
        if linea.startswith("# "):
            return linea[2:].strip()
    return slug.replace("_", " ")


# ═══ el estante de los CUENTOS ═══════════════════════════════════════════
def cuentos() -> list[dict]:
    RAIZ_CUENTOS.mkdir(parents=True, exist_ok=True)
    lista = []
    for f in sorted(RAIZ_CUENTOS.glob("*.md")):
        texto = f.read_text(encoding="utf-8")
        lista.append({"slug": f.stem, "titulo": _leer_titulo(texto, f.stem),
                      "texto": texto,
                      "gestos": len(ETIQUETA.findall(texto)),
                      "palabras": len(MARCAS.sub("", texto).split())})
    return lista


def cuento(slug: str) -> dict | None:
    f = RAIZ_CUENTOS / f"{_slug(slug)}.md"
    if not f.exists():
        return None
    texto = f.read_text(encoding="utf-8")
    return {"slug": f.stem, "titulo": _leer_titulo(texto, f.stem), "texto": texto}


def guardar_cuento(slug: str, texto: str) -> str:
    RAIZ_CUENTOS.mkdir(parents=True, exist_ok=True)
    slug = _slug(slug or _leer_titulo(texto, "cuento_nuevo"))
    (RAIZ_CUENTOS / f"{slug}.md").write_text(texto, encoding="utf-8")
    return slug


def borrar_cuento(slug: str) -> None:
    (RAIZ_CUENTOS / f"{_slug(slug)}.md").unlink(missing_ok=True)


# ═══ el estante del SABER ════════════════════════════════════════════════
def _activos() -> dict:
    if ACTIVOS.exists():
        return yaml.safe_load(ACTIVOS.read_text(encoding="utf-8")) or {}
    return {}


def saberes() -> list[dict]:
    RAIZ_SABERES.mkdir(parents=True, exist_ok=True)
    act = _activos()
    lista = []
    for f in sorted(RAIZ_SABERES.glob("*.md")):
        texto = f.read_text(encoding="utf-8")
        lista.append({"slug": f.stem, "titulo": _leer_titulo(texto, f.stem),
                      "texto": texto, "activo": bool(act.get(f.stem, True)),
                      "palabras": len(texto.split())})
    return lista


def saber(slug: str) -> dict | None:
    f = RAIZ_SABERES / f"{_slug(slug)}.md"
    if not f.exists():
        return None
    texto = f.read_text(encoding="utf-8")
    return {"slug": f.stem, "titulo": _leer_titulo(texto, f.stem),
            "texto": texto, "activo": bool(_activos().get(f.stem, True))}


def guardar_saber(slug: str, texto: str) -> str:
    RAIZ_SABERES.mkdir(parents=True, exist_ok=True)
    slug = _slug(slug or _leer_titulo(texto, "saber_nuevo"))
    (RAIZ_SABERES / f"{slug}.md").write_text(texto, encoding="utf-8")
    return slug


def borrar_saber(slug: str) -> None:
    slug = _slug(slug)
    (RAIZ_SABERES / f"{slug}.md").unlink(missing_ok=True)
    act = _activos()
    act.pop(slug, None)
    ACTIVOS.write_text(yaml.safe_dump(act), encoding="utf-8")


def activar_saber(slug: str, activo: bool) -> None:
    RAIZ_SABERES.mkdir(parents=True, exist_ok=True)
    act = _activos()
    act[_slug(slug)] = bool(activo)
    ACTIVOS.write_text(yaml.safe_dump(act), encoding="utf-8")


# ═══ lo que el CEREBRO lee ═══════════════════════════════════════════════
def palabras_activas() -> int:
    return sum(s["palabras"] for s in saberes() if s["activo"])


def saber_para_prompt() -> str:
    """Escalón 1: los saberes ACTIVOS, directos al prompt — con TOPE duro
    (cerebro.saber_tope_palabras): esto viaja en CADA turno; sin tope, la
    cuenta crece sola. El panel muestra el presupuesto y avisa antes."""
    tope = int(cfg.cerebro.saber_tope_palabras)
    partes, usadas = [], 0
    for s in saberes():
        if not s["activo"]:
            continue
        n = s["palabras"]
        if usadas + n > tope:
            partes.append(f"(⚠️ el documento «{s['titulo']}» quedó FUERA: el "
                          "saber activo supera el tope — apaga documentos o "
                          "sube el tope en el panel)")
            break
        partes.append(s["texto"])
        usadas += n
    return "\n\n---\n\n".join(partes)


def catalogo_para_prompt() -> str:
    """Títulos + su marca — la voz OFRECE lo que hay y el SISTEMA lo narra."""
    return "; ".join(f"«{c['titulo']}» (marca [cuento:{c['slug']}])"
                     for c in cuentos())

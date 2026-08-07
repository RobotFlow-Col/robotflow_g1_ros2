# Asistente conversacional para Unitree G1

Un robot G1 EDU que **conversa en español con naturalidad**: escucha cuando se lo
piden (push-to-talk por el mando), piensa con una mente bicameral, habla con voz
interrumpible a mitad de palabra, gesticula con un vocabulario propio enseñado a
mano, cuenta cuentos con partitura escénica y **confiesa sus averías por voz**.

La filosofía, destilada por semanas de uso real:

> **El robot no hace nada que un humano no haya pedido.**
> Sordo por defecto (el dedo en F1 abre el turno), $0 de costo en reposo
> (compuerta de audio), y cuando algo falla, lo dice — no lo esconde.

## Empezar aquí

| Documento | Para qué |
|---|---|
| [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md) | El plan por módulos, hitos y descartes — el mapa del proyecto |
| [`docs/DECISIONES.md`](docs/DECISIONES.md) | **Por qué se abandonó lo que se abandonó** — leer antes de "mejorar" nada |
| [`docs/REPLICAR.md`](docs/REPLICAR.md) | Montar el asistente en otro robot, paso a paso |
| [`docs/PRUEBAS.md`](docs/PRUEBAS.md) | Los bancos de prueba: cuáles son regresión vigente y cuáles historia |
| [`docs/CONTRIBUIR.md`](docs/CONTRIBUIR.md) | Reglas de la casa para trabajar en este código |
| [`config/config.yaml`](config/config.yaml) | **El contrato**: todo lo específico del robot vive aquí (frontera de portabilidad) |

Las claves de API jamás van en el repo: viven en `~/.asistente.env` (modo 600,
plantilla en `config/ejemplo.env`) y se rotan desde el panel.

## La arquitectura en un vistazo

```
                    micrófonos (robot o DJI, config)
                          │
                    COMPUERTA DE AUDIO ── sin F1 no viaja un byte (costo $0)
                          │
              VAD ─ ASR (Deepgram ×2 → AssemblyAI, con vigilante)
                          │
                    EL PORTERO DEL TURNO ── fragmentos = un turno · «¡para!» = silencio
                          │
              EL CEREBRO BICAMERAL ─────────── la pizarra (JSON persistente)
              · la VOZ (flash-lite, 3 puertas)      ▲
              · perfilador+cronista (Groq)          │ escriben, jamás hablan
              · árbitro (conducta permanente)       │
              · profundo (episódico, con topes de gasto)
                          │
              EL HABLA (Cartesia → Gemini → Kokoro local → aviso)
              · decir()/callar() a mitad de palabra · partitura de palabras
                          │
              LA EXPRESIÓN ── coreógrafo (gesto en su palabra) + 4ª capa
                             (los ESTADOS gesticulan) + ejecutor (un dueño)
```

Todo se comunica por un **bus de eventos** (`asistente/eventos.py`) — sin jefe:
el pensamiento informa, la voz decide, y por encima de la voz hay estructura.

## Operarlo

- **Panel web** (puerto 8080 en la Jetson): estado, arrancar/despedir el servicio,
  micrófonos, claves, modelos y voces, biblioteca del saber, el estudio de
  cuentos, límites de gasto.
- **El mando**: `F1` sostenido = hablar (el turno lo delimita el dedo) ·
  `F1` sobre su voz = interrupción · `F1+F3` = parte médico por voz.
  Ver `Conocimiento/GUIA_MANDO_G1.md` en el repositorio madre.
- **Arranque**: el panel y el servicio se levantan solos al encender el robot
  (`@reboot`); el parte de arranque hablado es opcional (interruptor en §Estado).

## El repositorio

```
asistente/
  config.py · eventos.py        el contrato y el bus
  servicio.py                   EL ASISTENTE (proceso permanente)
  diagnostico.py                el parte médico/de arranque por voz
  oido/                         transportes, VAD, ASR con escalera y compuerta
  habla/                        altavoz (demonio C++), motores TTS, decir/callar
  cerebro/                      voz, pizarra, pensadores, árbitro, profundo, prompt
  conversacion/                 el portero del turno
  expresion/                    gestos, ejecutor, coreógrafo
  biblioteca/                   los dos estantes: cuentos (estudio) y saber
  panel/                        el panel web (stdlib, sin dependencias)
  oido/_latente/                identidad por voz ABANDONADA (ver DECISIONES)
herramientas/                   C++ del robot (ver herramientas/README.md)
config/                         config.yaml (contrato) · perfil · biografía
docs/                           decisiones, réplica, pruebas, contribución
```

## El linaje

Este desarrollo se apoya en una etapa previa de **ensayos sobre capacidades
reales** (150+ fichas de descubrimientos en el repositorio madre,
`Conocimiento/DESCUBRIMIENTOS.md`): aquí no hay suposiciones — cada número está
medido en el robot, y cada abandono tiene su porqué escrito.

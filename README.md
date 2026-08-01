# Asistente conversacional para Unitree G1

Un G1 EDU que **escucha con inteligencia social, conversa, modera grupos, habla con
naturalidad y gesticula** con un vocabulario propio de 14 gestos enseñados a mano.

- **El plan**: [`PLAN_DESARROLLO.md`](PLAN_DESARROLLO.md) — orden de módulos, hitos, descartes.
- **El contrato**: [`config/config.yaml`](config/config.yaml) — todo lo específico del robot
  vive ahí (frontera de portabilidad). Las claves, en `~/.asistente.env` (ver `config/ejemplo.env`).
- **Los porqués**: `docs/00_LIMITACIONES.md` — las limitaciones de hardware/software que
  justifican el diseño. Leerlo antes de "mejorar" nada.
- **Replicar en otro robot**: `docs/REPLICAR.md`.

Diseñado sobre una etapa previa de **ensayos sobre capacidades reales** (137 fichas de
descubrimientos): aquí no hay suposiciones — cada número está medido en el robot.

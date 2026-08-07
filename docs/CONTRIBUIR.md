# 🤝 CONTRIBUIR — las reglas de la casa

Este proyecto está escrito **en español** (código, comentarios, commits,
documentos) y su historia importa tanto como su presente. Antes de tocar nada:

1. **Lee [`DECISIONES.md`](DECISIONES.md)**. Si tu "mejora" reabre algo
   abandonado, ahí está el porqué del abandono — trae datos nuevos o no la
   propongas.
2. **La config es el contrato** (`config/config.yaml`): nada específico del
   robot se cose en el código — ni el nombre, ni las voces, ni los umbrales.
   Clave nueva = declarada en config con comentario, y editable en el panel si
   un operador la va a querer tocar.
3. **Las claves de API jamás entran al repo** ni a los registros. Viven en
   `~/.asistente.env` (600) y se rotan desde el panel.
4. **Todo módulo publica sus estados** en el bus (`eventos.py`) — la expresión
   los consume y el registro los cuenta. Un fallo silencioso es un bug doble.
5. **Los fallbacks se disparan por AUSENCIA de resultados, no solo por
   errores** (ficha 142): los SDK mienten por omisión — timeout de lectura
   entre tokens/bytes, y vigilantes que cuentan turnos mudos.
6. **Seguridad física**: toda ejecución que mueva el robot se ANUNCIA primero
   (qué va a pasar + qué mirar) y espera el «listo» del operador. Bastidor
   como red, correas flojas, y el paro `L2+B` (~3 s) siempre a mano. El G1
   **no esquiva obstáculos**.
7. **Cirugía con humo**: tras cualquier cambio estructural, como mínimo —
   `python -c "import asistente.servicio"` bajo el venv de la Jetson, el
   panel responde, y el banco del área tocada (ver [`PRUEBAS.md`](PRUEBAS.md)).
8. **Despliegue**: `./desplegar.sh` (rsync que EXCLUYE la config y el perfil
   del robot — son suyos). Los C++ se recompilan con
   `herramientas/COMPILAR.md`.
9. **Documenta los porqués, no los qués**: si abandonas un camino, entra a
   `DECISIONES.md` con su evidencia. El código dice qué hace; los documentos
   dicen por qué así.

## El entorno

- **Runtime**: el venv de pipecat en la Jetson (`~/pipecat_prueba/.venv`,
  Python 3.11, `pipecat-ai==1.6.0` ANCLADO). El Python del sistema es de
  fábrica: no se toca.
- **Réplica completa**: [`REPLICAR.md`](REPLICAR.md).

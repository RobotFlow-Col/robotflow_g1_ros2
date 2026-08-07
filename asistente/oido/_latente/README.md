# ⛔ Identidad por voz — módulo LATENTE (ficha 140, 02/08/2026)

El reconocimiento de hablantes se **abandonó para todo** tras tres intentos medidos:
CAM++ solo es fiable con ≥2 s de voz (los turnos reales no los tienen), la herencia
produce falsos positivos, y la diarización de Deepgram en streaming colapsa con el
audio de los 4 micrófonos (A36: arranca separando y acaba fundiendo a todos en uno).

**El «quién» es SOCIAL**: la ronda de presentación recoge los nombres conversando y
el moderador DA la palabra — la estructura de turnos identifica sin biometría.

Aquí queda el código probado por si el estado del arte mejora:
- `identidad.py` — CAM++ vía sherpa-onnx (centroide acumulativo, umbral doble)
- `inscribir.py` — inscripción por captura suelta
- `a36_diarizacion.py` — la prueba de diarización de Deepgram (`diarize: true`)

Para revivirlo: `oido.identidad.activa: true` en config + reconectar el procesador
en `pipeline.py` (ver historia de git, commit de5437d y anteriores).

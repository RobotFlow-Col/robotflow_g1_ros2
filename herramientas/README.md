# 🔧 herramientas/ — el C++ del robot

Se compilan EN LA JETSON según [`COMPILAR.md`](COMPILAR.md) y viven en
`~/robot_tools/`. Dos familias:

## Vivas (el asistente las usa en producción)

| Fuente | Binario | Qué hace |
|---|---|---|
| `altavoz.cpp` | `altavoz` | El demonio del habla: PCM por stdin → PlayStream con ritmo; CALLAR corta en 1-2 ms |
| `ptt_mando.cpp` | `ptt_mando` | El mando: F1 push-to-talk, acorde F1+F3 (parte médico), LED de estado |
| `leer_modo.cpp` | `leer_modo` | fsm_id/fsm_mode en 0,12 s (para el parte de arranque) |
| — | `arm_action` | Ejecuta gestos (enseñadas `--name`, fábrica `--id`, `--stop`) — del SDK de Unitree |
| — | `volumen_poner` | Fija el volumen del altavoz (el habla lo llama al arrancar) |

## De laboratorio (evidencia de los ensayos — no son del asistente)

| Fuente | Para qué sirvió |
|---|---|
| `hablar_robot.cpp` | La receta original WAV→PlayStream (fichas 39/44) — superada por `altavoz` |
| `parar_audio.cpp` | PlayStop suelto — el demonio lo integró |
| `a28.cpp` | Los intentos de movilidad (APLAZADA, ver DECISIONES) |
| `grabar_trayectoria.cpp` | La captura CSV de los gestos enseñados |
| `tts_fabrica.cpp` | Sondeo del TTS de fábrica |
| `vigia_task.cpp` | El vigía de `rt/arm/action/state` (ciclo de vida de gestos) |
| `demo_visita.sh` · `escena_conversacion.sh` | La demo guionada pre-desarrollo (el hito de M4 la hace EN VIVO) |

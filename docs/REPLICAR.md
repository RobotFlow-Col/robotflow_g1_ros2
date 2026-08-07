# 🤖→🤖 Replicar el asistente en otro robot

> La frontera de portabilidad es `config/config.yaml`: lo específico de CADA
> robot vive ahí. Este documento crece con cada módulo; anota TODO paso manual
> que no cubra el repo (la prueba ácida es el robot 2, hito de M6).

## Pasos manuales en la Jetson nueva (fuera del repo)

1. **Claves**: crear `~/.asistente.env` (modo 600) a partir de
   `config/ejemplo.env` — las claves JAMÁS viajan en el repo. Se rotan después
   desde el panel.
2. **Venv de pipecat** (el runtime del asistente): `~/pipecat_prueba/.venv`
   con Python 3.11 y `pipecat-ai==1.6.0` ANCLADO (deuda: migrar Task→Worker
   con la doc delante antes de saltar a 2.0). Kokoro (`kokoro-onnx`) vive
   aquí — el Python del sistema es de fábrica y NO se toca.
3. **Kokoro local**: `~/kokoro/kokoro-v1.0.onnx` + `voices-v1.0.bin`
   (rutas en `config: rutas.kokoro`).
4. **Herramientas C++**: compilar `herramientas/*.cpp` según
   `herramientas/COMPILAR.md` (SDK en `~/sdk_arm`) — como mínimo `altavoz`
   (el demonio del habla) y tener `~/robot_tools/arm_action`,
   `volumen_poner`, `leer_mando`, `leer_loco`.
5. **Autoarranque del panel tras cada reinicio** (02/08: un apagón dejó el
   panel muerto y al operador sin tablero):

   ```
   crontab -e   →   @reboot sleep 20 && bash /home/unitree/asistente_v2/arrancar_panel.sh
                    @reboot sleep 30 && bash /home/unitree/asistente_v2/arrancar_servicio.sh
   ```

   El asistente arranca con el robot y cuesta CERO en reposo (compuerta de
   audio: sordo hasta el F1). Se gobierna igual desde el panel §Estado.

6. **Gestos enseñados**: cargar los `vz_` del repertorio en el robot (app
   Explore: Download/Local/Upload — máximo 15) y declarar la lista real en
   `config: expresion.repertorio`. Los CSV de referencia van en
   `rutas.trayectorias`.
7. **Config**: ajustar `config/config.yaml` al robot (nombre, red, mics,
   voces) — el despliegue (`desplegar.sh`) EXCLUYE config y perfil: los del
   robot son sagrados.
8. **El mando**: leer `Conocimiento/GUIA_MANDO_G1.md` antes de encender nada.
   La variante del modo de trabajo (R1+X vs **R1+Y**) depende del hardware de
   cintura que declare el firmware (ficha 146).

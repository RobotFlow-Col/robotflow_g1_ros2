# 🏗️ PLAN DE DESARROLLO — Asistente conversacional del G1

> **Producto de la REVISIÓN INTEGRAL (02/08/2026)** — el paso 4 del plan sellado el 31/07:
> *"revisar todas las fases y ordenar el desarrollo para evitar reprocesos"*. Consolida los cinco
> dosieres cerrados y las 137 fichas de DESCUBRIMIENTOS. **Con este documento se programa; los
> dosieres son la referencia de detalle; nada se re-experimenta.**
>
> 🧭 **El norte** (usuario): *"un robot capaz de escuchar de forma inteligente, conversar, dialogar
> en grupo, hablar con naturalidad y gesticular como lo haría un humano (más o menos)"*.

---

## 1. ✅ El estado de partida — qué está VERIFICADO (etapa de ensayos, completa)

| Fase | Dosier | Lo esencial verificado |
|---|---|---|
| 👂 Oído | `01_OIDO.md` (29/07) | Multicast 16 kHz · Deepgram nova-3 (179 ms) + AssemblyAI · CAM++ identidad (+0,656) · Silero VAD · smart-turn 141 ms · AEC interno cancela · prosodia 0,012×RT · Pipecat 1.6 corre con uv/Py3.11 |
| 🧠 Cerebro | `02_CEREBRO.md` (30/07) | Bicameral: VOZ flash-lite@Google (583 ms) + pensadores + profundo · árbitro 15/16 (A32) · orquestación sin jefe (eventos+pizarra) · cadena de puertas LLM probada |
| 🗣️ Habla | `03_HABLA.md` (30/07) | Cartesia sonic-3 (TTFB ~390 ms, timestamps) · interrupción a mitad de palabra (1-2 ms) · 5 puertas con Kokoro local · PlayStream 16k/mono/16b · volumen 80 · arranque del altavoz ~1 s FIJO |
| 🕺 Expresión | `04_EXPRESION.md` (02/08) | **14 gestos propios** (yaw ≤ 6,5°) · cero beats · sincronía voz-primero + offset por gesto · demo validada de pie · biblioteca iPad = cargador (15 huecos) |
| ⚙️ Control | `05_CONTROL.md` (despeje 02/08) | Panel alcanzable :8080 (charset utf-8) · claves 600 escribibles · **dos micrófonos abiertos A LA VEZ** (conmutación instantánea) · red en solo lectura · PA ⟺ oído cerrado (A18-PA) |

## 2. 🗑️ El INVENTARIO DE DESCARTES — no re-proponer, no re-litigar

| Descarte | Por qué | Ficha |
|---|---|---|
| Beats / fondo rítmico | Rutina, no naturalidad — "posición natural y solo gestos" | 120 |
| `arm_sdk` en producción | Dos dueños = vibración violenta; queda de laboratorio | 110-111 |
| Gestos direccionales | Sin DOA no hay hacia dónde (`angle`=0 siempre) | 39, 42 |
| Negación gestual · `vz_hombros` · `vz_sigo_aqui` | Confundibles o imposibles (sin escápula) | 126, 133 |
| Pasos y giro del cuentero | `ret=0` y no camina; **renuncia del usuario** — narrador clavado | 135 |
| Inclinación de torso | Fijador de cintura atornillado (roll/pitch bloqueados) | 125 |
| Voz humana grabada · WAV pregenerado de historias | "No se pregraba, se preordena" + "si Kokoro es local no necesitamos WAV" | 121 |
| ASR/LLM locales · Whisper · Parakeet · denoise | Pivote a nube pura; el denoise degrada | 58-65 |
| ElevenLabs | Descartado por el usuario — **no volver a proponerlo** | 94 |
| Módem a bordo (plan 7) · TX audio hardware | Descartados — hotspot y WiFi RTP | mem/105 |
| Bailes/coreografías por voz · sentarse/levantarse | Solo MANDO físico (escalera de gobierno) | 103-104 |
| **Reconocimiento de hablantes** (CAM++, herencia, diarización) | 3 intentos medidos fallaron; el «quién» es social | **140** |
| **Modo reunión · acorde F1+F3 · `REUNION_TOGGLE`** | Sin identidad no tiene sentido; UN solo agente. Mando: solo F1/F3 | **141** |
| Cámara (visión) | Cono bajo el horizonte — aplazada, documentada | 80 |
| Docker | `uv` lo sustituye sin sudo | 01_OIDO |
| Amplificador a bordo | Degradado a última opción (fork WiFi al PA) | 105 |

## 3. 📏 Los NÚMEROS de diseño (la chuleta del programador)

- **Presupuesto de silencio**: oído 179 + cerebro 583 + TTS ~390 + altavoz ~1000 ms fijo → *flujo perpetuo* = hipótesis nº 1
- **Red robot**: multicast audio `239.168.123.161:5555` · Jetson `192.168.123.164` (eth0) + wifi casa (wlan0) · PC1 sin SSH
- **Panel**: puerto **8080** · `charset=utf-8` · red en solo lectura · claves solo en `~/.asistente.env` (600)
- **Audio**: PlayStream 16 kHz/mono/16b · Cartesia entrega 24 kHz → remuestrear · volumen **80** · `PlayStop(app_name)` ¡no stream_id! · limpiar huérfanos al arrancar
- **Gestos**: 15 huecos = cargador (iPad Upload/Download) · yaw ≤ 8° de pie (suelo 6,5° si va al centro) · duraciones 4,6-10,8 s · liberar ≈ +3 s (`release_arm`) · semáforo = reintento sobre 7400 o `rt/arm/action/state` id:0 · offsets: enumerar 0,5 s · niveles 1,2 s · voz PRIMERO
- **Reglas de hierro**: `ret=0` ≠ ejecutado (verificación externa SIEMPRE) · L2+B intocable · PA ⟺ escénico ⟺ oído cerrado · nombre "Viernes" PROVISIONAL (solo en config) · montaje de pie = correas holgadas

## 4. 🧱 El ORDEN de los módulos (por dependencias, con hito verificable)

```
M0 config ──▶ M1 oído ──┐
        └──▶ M2 habla ──┼──▶ M3 cerebro ──▶ M4 expresión ──▶ M6 integración
        └──▶ M5 panel (incremental, una sección por módulo)
```

| # | Módulo | Qué se construye (todo ya verificado en ensayos) | 🎯 Hito de cierre |
|---|---|---|---|
| **M0** | **Contrato de config** (día 1) | `config.yaml` central (nombre, voces, modelos, puertas, volumen, offsets de gesto, umbrales, topics, rutas) + `.env` de claves + carga/recarga en caliente. **Frontera de portabilidad**: lo de ESTE robot vive aquí | Un módulo de ejemplo lee la config y reacciona a un cambio **sin reiniciar** |
| **M1** | **Oído** (Pipecat) | `transporte_multicast` (existe) + `transporte_dji` (ambos ABIERTOS a la vez, C4) · Silero VAD · `LocalSmartTurnAnalyzerV3` · Deepgram nova-3 streaming + fallback AssemblyAI · ~~identidad CAM++~~ ⛔ **ABANDONADA (ficha 140)**: 3 intentos medidos fallaron (CAM++ pide ≥2 s de voz · herencia con falsos positivos · diarización de nube colapsa) — el «quién» es SOCIAL (ronda + turnos del moderador; lo rellena el CEREBRO en M3). Código latente en `_latente/` · prosodia · `ptt_mando` (+ `REUNION_TOGGLE` pendiente en C++) · exporta `EstadoOido` | Conversación real transcrita en vivo; fallback conmutando (~260 ms) |
| **M2 ✅** | **Habla** (cerrado 02/08, fichas 143-145) | `decir()` streaming Cartesia→PlayStream · `callar()` (PlayStop por app_name) · cadena de 4 puertas (Gemini/Puck · **Kokoro local** · avisos — Aura-2 retirada, ficha 144) · ~~flujo perpetuo~~ REFUTADO (ficha 143): arranque real ~250 ms en ráfaga · exporta `EstadoHabla` + timestamps · **avisa al oído al abrir el fork/PA** · limpieza de huérfanos al arrancar | Frase interrumpida a mitad de palabra en vivo + caída de puerta simulada sin mudez |
| **M3 ✅** | **Cerebro** (cerrado 02/08, ficha 147) | VOZ (flash-lite + puertas) · pensadores (perfilador, cronista, documentalista, **árbitro**) · profundo bajo demanda · pizarra + eventos (sin jefe) · biblioteca (paquetes `saber.md`+`guia.md` · historias texto+partitura) · 🎯 **AGENTE ÚNICO sin modos (ficha 141)**: el árbitro como conducta permanente en grupo · biblioteca de DOS estantes (📖 cuentos: catálogo Pombo/Poe + inventados · 📚 saber: paquetes) · exporta `EstadoCerebro`. 📌 **Alimenta el panel §Servicios**: al fijar los modelos de OpenRouter (puerta suplente de la voz + pensador profundo) pasan a la config como «en uso» y el botón «¿siguen existiendo?» los vigila (como ya hace con Groq) | Re-pasar los guiones de A8 y A32 sobre el pipeline REAL con ≥ el mismo acierto (15/16) |
| **M4 ✅** | **Expresión** (cerrado 02/08, ficha 148) | Mapa estados→gestos (`no_entendi`→mano_oido · `pensando`→pensar_corto…) · etiquetas `[gesto:x]` filtradas por REGISTRO · ejecutor de enseñadas (semáforo 7400 + duraciones + StopCustomAction en interrupción) · estructurados SOLO si los ítems son localizables (si no, quieto) · esclusa del cuentero SIN interruptor: la gobierna el cerebro — el robot ADVIERTE (espacio + de pie) y espera la confirmación de la persona (salvaguarda 02/08) | La demo del visitante, pero **generada por el LLM en vivo** en vez de guionada |
| **M5** | **Panel** (transversal) | Nace con M0 y crece UNA sección por módulo: micrófonos (selector C4) · red (solo lectura) · claves (600, sin logs) · modelos/voces · límites+gasto · biblioteca · tablero de estados | Operar una sesión completa **sin abrir SSH** |
| ✅ | 🩺 **El parte médico por voz** (cerrado 02/08, ficha 150) | El robot NO tiene tablero: un botón del mando dispara un AUTODIAGNÓSTICO que el robot INFORMA POR VOZ, pausado — estado de cada API (reutiliza las pruebas reales del panel §Servicios), micrófonos, puertas del habla, y la **URL local del panel** (la IP del wifi dicha despacio, dígito a dígito: cambia según la red). Claves de diseño: ① habla por la CADENA (si no hay internet, lo cuenta la voz local — el parte funciona justo cuando más falta hace); ② disparador: el ACORDE F1+F3 (decidido 02/08) — quedó libre al morir el modo reunión (ficha 141) y un acorde no se pulsa por accidente; ③ mientras no haya mando, el guion `parte_medico.py` se podrá disparar desde el panel y por SSH | Se construye el guion con M3-M4 y se cablea al mando en M6 |
| **M6** | **Integración** | 🔴 **EL PORTERO DEL TURNO** (ficha 147, el problema central) — la escalera diseñada el 02/08: **0** corte inmediato (vocativo/orden de paro, regex) · **1** filtro de acompañamiento («sí», «ajá» ≤2 palabras: ignorar) · **2** filtro de eco (interino ≈ últimas palabras dichas por el robot: ignorar) · **3** PAUSA CORTÉS (≥4 palabras: callar SIN rendirse, árbitro clasifica el interino; «a mí»→turno nuevo · «entre ellos»→REANUDAR desde la palabra exacta con la partitura de Cartesia: «como decía…») · **4** contención (duda→silencio; 2 s sin nadie→reanuda). Piezas nuevas: `Habla.reanudar()` + `portero.py` + banco estilo A32 (verdad conocida; CERO cortes indebidos es la vara). 🔑 **Y el CONTROL DE TURNOS del propio hablante** (usuario, 02/08): los finales del ASR llegan FRAGMENTADOS («¿Puedes darme» + «tres ejemplos» + «de cómo funcionas?») y el robot responde a pedazos — el portero AGREGA los fragmentos del mismo turno (ventana corta tras cada final; el `LocalSmartTurnAnalyzerV3` ya declarado en config `oido.fin_de_turno` es la pieza nativa) antes de despertar al cerebro; quien se interrumpe a sí mismo sigue teniendo UN turno · vuelta al titular del ASR · 🔬 investigar si el ServiceSwitcher de pipecat deja EMITIENDO al servicio viejo tras conmutar (02/08: finales duplicados tras el aleteo — dedupe puesto en el portero como parche) · Micro-bucles de reparación · conversación EN GRUPO (árbitro permanente, sin modos — ficha 141) · un cuento del catálogo con esclusa + fork RTP (H5/H6: latencia real + Haas 15-30 ms) + oído cerrado · **réplica al robot 2** (la prueba ácida del repo). 🎭 **Modos (ficha 138)**: TODOS clavados — se distinguen por REGISTRO (sobrio vs escénico), contenido (diálogo/moderación/historias), audio (interno vs PA+oído cerrado) y esclusa; el desplazamiento ya no distingue a nadie | Una conversación real con ≥2 personas + un cuento del catálogo (esclusa incluida), de punta a punta sin SSH |

**Regla de avance** (del usuario, de siempre): cada módulo se cierra con su hito validado POR EL
USUARIO antes de pasar al siguiente. M5 es la excepción: crece en paralelo, sección a sección.

## 5. 📁 La ESTRUCTURA del repositorio (requisito: limpio y replicable — hay otro robot)

```
asistente_v2/
├── README.md                  ← qué es, cómo se arranca, foto de la arquitectura
├── PLAN_DESARROLLO.md         ← este documento
├── .gitignore                 ← claves JAMÁS · datos/ · __pycache__ · *.wav
├── config/
│   ├── config.yaml            ← TODO lo específico de ESTE robot (nombre provisional
│   │                             "Viernes", IPs, voces, offsets, volumen, umbrales)
│   └── ejemplo.env            ← SOLO nombres de variables (las claves, en ~/.asistente.env)
├── asistente/                 ← el código Python (Pipecat + procesadores propios)
│   ├── config.py              ← M0: carga, validación, recarga
│   ├── oido/                  ← transporte_multicast · transporte_dji · identidad · asr/ · prosodia · estados
│   ├── habla/                 ← tts/ (5 puertas) · playstream · fork_pa
│   ├── cerebro/               ← voz · pensadores/ · arbitro · pizarra · biblioteca/
│   ├── expresion/             ← gestos (mapa+ejecutor) · esclusa
│   └── panel/                 ← web :8080
├── herramientas/              ← los C++ ya probados (fuentes de ~/robot_tools) + receta g++
├── docs/
│   ├── 00_LIMITACIONES.md     ← LOS IMPOSIBLES que justifican el diseño (la petición
│   │                             expresa del usuario): sin dedos/cuello/cintura/escápula/
│   │                             rostro/DOA/pasos · saturación con PA · ret=0 · 15 huecos…
│   ├── 0X_<fase>.md           ← destilado por fase, al cerrar cada módulo
│   └── REPLICAR.md            ← alta de un robot nuevo: app, gestos por Upload, config
└── datos/                     ← (gitignored) WAV y CSV de trayectorias — referencia local
```

Notas de forma: los **CSV de trayectorias no van al repo** (pesados; quedan en la Jetson y en
`datos/` local) · los gestos **se transfieren por la biblioteca del iPad**, no por el repo — el
repo lleva su descripción física y disparadores (catálogo) · commit inicial solo tras `.gitignore`.

## 6. ⏳ Lo aplazado (vivo pero fuera del alcance actual)

A28/A35 movilidad (pista: probar desde `R1+Y` — ficha 146) · C5 failover medido · home base = pose de escucha
(hoy: reposo de fábrica) · cámara/visión (ficha 80) · User Development Mode (130) · correo al
proveedor (enviarlo — pregunta 3b incluida) · limpieza de conexiones nmcli fantasma.

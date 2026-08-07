# 📜 DECISIONES — por qué se abandonó lo que se abandonó

> Cada renglón de este documento costó horas de ensayo, dinero real o un susto
> con el robot. **Leer antes de "mejorar" nada**: si algo parece faltar o
> parece raro, casi seguro está aquí con su porqué. Las fichas citadas viven en
> el repositorio madre (`Conocimiento/DESCUBRIMIENTOS.md`).

## ⛔ Identidad por voz (saber QUIÉN habla por biometría) — ABANDONADA

- **Qué era**: CAM++ (huellas de voz) para reconocer hablantes; el "modo
  reunión" entero dependía de ella.
- **Por qué murió** (ficha 140, medido tres veces): los turnos cortos de
  conversación real (<2 s) no dan huella estable (0,21-0,33 con la MISMA voz);
  la herencia de hablante dio falsos positivos con voces mezcladas; la
  diarización de nube (Deepgram streaming) colapsa con los 4 micrófonos del
  robot; y Azure/AWS retiraron el reconocimiento por nombre.
- **Qué quedó**: el «quién» es **SOCIAL** — los nombres se declaran («soy X»,
  «ahora hablas con María») y el relevo declarado manda. El código vive en
  `asistente/oido/_latente/` con su README, por si el estado del arte mejora.

## ⛔ Los MODOS (reunión / cuentero / normal) — ELIMINADOS

- **Qué eran**: modos conmutables por el mando, con rutinas propias (la ronda
  de la reunión, etc.).
- **Por qué murieron** (ficha 141): el modo reunión presuponía identidad por
  voz (dar la palabra POR NOMBRE) — murió con ella. Y el "cuentero" no era un
  modo: es **contenido** (la biblioteca de cuentos) + **registro gestual**
  gobernado por la esclusa conversacional.
- **Qué quedó**: **UN solo agente**. El árbitro de turnos pasó a ser conducta
  permanente con varias voces. La esclusa del registro escénico es conducta
  del cerebro (advertir espacio + confirmación), no un interruptor.

## ⛔ La escucha continua (F3) — DESACTIVADA POR CONFIG

- **Qué era**: micrófono siempre abierto; el portero del turno decidía qué
  atender.
- **Por qué se apagó** (ficha 151, un día entero de uso real): el micrófono
  abierto fue la fuente de casi todos los males — charla lateral respondida,
  nombres fantasma adoptados, deriva de idioma del ASR con ruido, cortes
  indebidos. Sin identidad de voz ni micrófono direccional, "todo lo que
  suena" siempre será ambiguo.
- **Qué quedó**: **push-to-talk como EL modo** (F1: el turno lo delimita el
  dedo — cero adivinanza de fin de turno). En grupo, el mando circula como
  bastón de la palabra. Se reabre con `conversacion.permitir_continuo: true`
  el día que haya mejor hardware; la escalera del portero (banco 11/11) queda
  viva-latente para ese día.

## ⛔ Los beats (gesticulación rítmica de fondo) — CERO BEATS

- **Qué eran**: movimiento continuo acompañando cada frase, como gesticula la
  gente.
- **Por qué murieron** (ficha 120, dos diseños probados en el robot): la
  repetición idéntica de un clip **lee como rutina, no naturalidad** — "que el
  robot mantenga su posición natural y solo active los gestos".
- **Qué quedó**: quietud digna + gestos simbólicos con significado. El estado
  «escuchando» tampoco gesticula (su pose robaba el cuerpo a gestos útiles).

## ⛔ El flujo perpetuo del altavoz — REFUTADO

- **Qué era**: mantener el stream de audio vivo con silencio continuo para
  "pagar una sola vez" el arranque del altavoz (~1 s, ficha 91).
- **Por qué murió** (ficha 143, medido con el DJI como cronómetro): el
  silencio pre-enviado hace cola DELANTE de la frase real — la retrasa
  (+1,4 s) y hasta la traga. Y el ~1 s "fijo" era un artefacto del método
  (goteo de trozos): **enviando en ráfaga, el arranque real es ~250 ms**.
- **Qué quedó**: envío en ráfaga con adelanto acotado (demonio `altavoz`).
  El parámetro `flujo_perpetuo` vive latente y documentado.

## ⛔ Aura-2 como tercera voz — RETIRADA

- **Por qué** (ficha 144, prueba de fuego con las 5 voces): a juicio del
  usuario no aporta sobre Kokoro, y era la puerta con MENOS independencia
  (comparte clave y proveedor con el oído titular: una caída de Deepgram se
  llevaría oído y voz de reserva a la vez).
- **Qué quedó**: Cartesia → Gemini TTS → Kokoro local → aviso pregrabado.

## ⛔ arm_sdk en producción — RETIRADO (herramienta de laboratorio)

- **Por qué** (fichas 110-111): dos dueños de los brazos = **vibración
  violenta** (el control de fábrica nunca se va, ficha 130 — la doc lo llama
  "conflicting instructions → jitter"). Las acciones ENSEÑADAS arbitran
  nativamente (semáforo 7400), son interrumpibles (StopCustomAction) y
  auto-revierten.
- **Qué quedó**: UN solo mecanismo — acciones enseñadas para todo. Existe la
  vía oficial User Development Mode si algún día hace falta un controlador
  propio (documentada en la ficha 130).

## ⏸️ La movilidad (pasos, giros) — APLAZADA

- **Por qué** (ficha 135): las órdenes se aceptan (`ret=0`) y el robot no
  camina — ni suelto ni colgado; la hipótesis pendiente vive en el plan
  (probar desde el modo de trabajo correcto). Decisión del usuario: el
  cuentero actúa **clavado en su sitio** — el acercamiento se sugiere con los
  brazos.
- **Ojo**: el G1 **no esquiva obstáculos** (a diferencia del Go2, no hay red
  de seguridad automática) — cualquier reapertura de movilidad es protocolo
  serio, no un parámetro.

## ⛔ Los pregrabados para cuentos — "SE PREORDENA, NO SE PREGRABA"

- **Por qué** (ficha 121): un cuentero profesional no reproduce un casete —
  tiene el texto y la partitura ensayados y la voz nace en cada función. Los
  WAV pregrabados quedaron SOLO para los avisos de sistema (la 5ª puerta).

## ⛔ Otras decisiones rápidas con ficha

| Decisión | Ficha | En una línea |
|---|---|---|
| ElevenLabs | — | Descartado por el usuario; no volver a proponerlo |
| Mercury (LLM de difusión) como voz | 86 | 5/25 turnos vacíos, confunde roles |
| Vocabulario del tema inyectado al ASR | dosier oído | Medido: empeora |
| El deletreo letra a letra en el TTS | 03/08 | Suena a robot averiado — se dicta por números |
| Diagnóstico hablado al arrancar por defecto | 03/08 | Muy agresivo — opt-in en el panel |
| `R1+X` como modo de trabajo | 146 | El firmware es cintura 3-DoF: es `R1+Y` (~3 s) |
| Confiar la contención de gestos al prompt | 02/08 | Se rinde en conversación rápida — enfriamiento EN CÓDIGO |

## 🔬 Misterios abiertos (con instrumentación armada)

1. **La muerte silenciosa de la conexión del ASR** (Deepgram muere sin error;
   la conexión fresca siempre revive). Dato del 03/08 que ACOTA el misterio:
   pipecat 1.6 ya envía KeepAlive cada 5 s → la inanición queda DESCARTADA;
   la sospecha se concentra en el ServiceSwitcher con conexiones paralelas.
   La API en sí es confiable (sus pruebas REST jamás fallan) — por eso el
   aviso hablado de degradación del oído VERIFICA al proveedor antes de
   alarmar (parpadeo ≠ avería).
2. **¿El ServiceSwitcher de pipecat deja emitiendo al servicio viejo?**
   (finales duplicados tras conmutar — el dedupe del portero lo tapa).
3. ~~La reconexión preventiva de la compuerta no dispara~~ ✅ **RESUELTO
   (03/08)**: las re-publicaciones periódicas del vigía reiniciaban el
   cronómetro de ocio — corregido, y la reconexión dispara («compuerta
   reabierta tras ocio: reconecto el titular»).

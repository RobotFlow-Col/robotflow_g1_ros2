# 🧪 PRUEBAS — el índice de los bancos

> Los guiones `prueba_*.py` viven junto al módulo que prueban (así cada uno
> encuentra sus imports sin trucos). Este índice dice cuáles son **regresión
> vigente** (correr tras tocar el módulo) y cuáles **historia** (documentan un
> experimento ya decidido — no borrar: son la evidencia).
>
> Todos se corren EN LA JETSON, con las claves cargadas:
> `set -a; source ~/.asistente.env; set +a; python3 <guion>`
> (los que usan Kokoro o pipecat: con `~/pipecat_prueba/.venv/bin/python`).

## ✅ Regresión vigente (correr tras cambios en su área)

| Guion | Prueba | La vara |
|---|---|---|
| `conversacion/prueba_portero.py` | La escalera del portero + fragmentos + árbitro real | Mecánica 11/11 · **CERO cortes indebidos** · árbitro 4/4 |
| `cerebro/prueba_a8.py` | El banco A8 completo sobre el cerebro real (disciplina de gestos, trampas, reparación, grupo, profundo) | Cero etiquetas inválidas · cero impertinencias · lo demás lo juzga una persona |
| `cerebro/prueba_pensadores.py` | Árbitro (guion A32, 16 turnos con verdad) + perfilador-cronista | ≥15/16 · datos solo con nombre declarado |
| `cerebro/prueba_voz.py [romper] --guion` | La cadena de puertas del LLM (google→openrouter→groq) | Responde en español por cualquier puerta |
| `habla/prueba_puertas.py [romper]` | La cadena de voces (cartesia→gemini→kokoro→aviso) | Cambio de voz audible, sin mudez |
| `habla/prueba_decir.py` | decir/callar/pisar en vivo (⚠️ robot habla) | Corte a mitad de palabra; el nuevo pisa al viejo |
| `expresion/prueba_ejecutor.py` | La 4ª capa + interrupción de gesto (⚠️ robot SE MUEVE) | Enfriamiento respetado · corte a medio gesto |

## 🏛️ Historia (evidencia de decisiones — no borrar, no correr por rutina)

| Guion | Qué decidió |
|---|---|
| `habla/prueba_arranque.py` | El flujo perpetuo REFUTADO + arranque real ~250 ms (ficha 143) |
| `habla/prueba_altavoz.py` | El demonio del altavoz recién nacido (M2.1) — superada por prueba_decir |
| `expresion/prueba_ejecutor2.py` | La repetición legible de los actos 3/4/6 de M4.1 |
| `hito_m0.py` | El hito de M0: config en caliente — cumplido y archivado |

## 🔧 Herramientas vivas que parecen pruebas (NO son pruebas)

| Guion | Quién lo usa |
|---|---|
| `habla/prueba_frase.py` | El botón «decirla» del panel (§Habla) |
| `biblioteca/ensayo.py` | El botón «ensayar» del estudio y el cuento en conversación |
| `diagnostico.py` | El parte médico (F1+F3, panel y arranque) |

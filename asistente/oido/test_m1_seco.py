#!/usr/bin/env python3
"""Prueba EN SECO de la lógica de M1 (sin nube, sin robot).

Verifica lo que se puede verificar en el escritorio:
  1. El bus reparte eventos por prefijo y la pizarra recuerda el último.
  2. EstadoOido: transcripción vacía → no_entendi · habla.pa → oído cerrado.
  3. CadenaASR: titular sano → no conmuta · titular mudo → cae al suplente y
     publica oido.fallback · vuelta al titular tras el periodo de paciencia.

Lo que NO prueba (necesita Jetson + robot): Pipecat real, multicast, Deepgram.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from asistente.eventos import bus                    # noqa: E402
from asistente.oido.estados import Oido, EstadoOido  # noqa: E402
from asistente.oido.asr.cadena import CadenaASR      # noqa: E402

fallos = []


def prueba(nombre, condicion):
    print(("  ✅ " if condicion else "  ❌ ") + nombre)
    if not condicion:
        fallos.append(nombre)


# ── 1. el bus ──────────────────────────────────────────────────────────────
print("── 1. bus de eventos ──")
visto = []
bus.suscribir("oido", lambda t, d: visto.append(t))
bus.publicar("oido.estado", estado="escuchando")
bus.publicar("habla.estado", estado="reproduciendo")     # no debe llegar
prueba("filtra por prefijo", visto == ["oido.estado"])
prueba("la pizarra recuerda", bus.ultimo("habla.estado")["estado"] == "reproduciendo")

# ── 2. estados del oído ────────────────────────────────────────────────────
print("── 2. EstadoOido ──")
oido = Oido()
oido.publicar_transcripcion("", quien=None, final=True)
prueba("vacío final → no_entendi", oido.estado == EstadoOido.NO_ENTENDI)
bus.publicar("habla.pa", abierto=True)
prueba("PA abierto → oído CERRADO (ficha 137)", oido.estado == EstadoOido.CERRADO)
bus.publicar("habla.pa", abierto=False)
prueba("PA cerrado → escuchando", oido.estado == EstadoOido.ESCUCHANDO)


# ── 3. la cadena ASR ───────────────────────────────────────────────────────
print("── 3. CadenaASR (proveedores simulados) ──")


class Falso:
    def __init__(self, nombre, responde=True):
        self.nombre, self.responde, self._cb = nombre, responde, None
        self.abierto = False

    def abrir(self):  self.abierto = True
    def cerrar(self): self.abierto = False
    def al_resultado(self, cb): self._cb = cb

    def enviar_audio(self, pcm):
        if self.responde and self._cb:
            self._cb("hola", True)


titular, suplente = Falso("deepgram"), Falso("assemblyai")
conmutaciones = []
bus.suscribir("oido.fallback", lambda t, d: conmutaciones.append((d["de"], d["a"])))

cadena = CadenaASR([titular, suplente], timeout_primer_resultado_s=0.05,
                   reintento_titular_s=0.3)
cadena.abrir()
resultados = []
cadena.al_resultado(lambda texto, final: resultados.append(texto))

cadena.enviar_audio(b"x")                       # titular sano: responde
prueba("titular sano transcribe", resultados == ["hola"] and not conmutaciones)

titular.responde = False                        # el titular se rompe (mudo)
cadena.enviar_audio(b"x")                       # arranca el reloj de vigilancia
time.sleep(0.08)
cadena.enviar_audio(b"x")                       # supera el timeout → cae
prueba("titular mudo → conmuta al suplente",
       conmutaciones == [("deepgram", "assemblyai")] and cadena.indice == 1)
cadena.enviar_audio(b"x")
prueba("el suplente transcribe", resultados[-1] == "hola")
prueba("el titular quedó cerrado", not titular.abierto and suplente.abierto)

titular.responde = True                         # el titular se recupera
time.sleep(0.35)                                # pasa el periodo de paciencia
cadena.enviar_audio(b"x")
prueba("vuelta al titular tras la paciencia",
       cadena.indice == 0 and conmutaciones[-1] == ("assemblyai", "deepgram"))

print()
print("═" * 50)
if fallos:
    print(f"❌ {len(fallos)} fallos: {fallos}")
    sys.exit(1)
print("✅ M1 en seco: TODO PASA (10/10)")

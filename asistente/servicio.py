#!/usr/bin/env python3
"""M6.2 — EL ASISTENTE: el servicio permanente.

    oído → COMPUERTA (sin F1 no viaja un byte) → portero → cerebro → voz+cuerpo

La filosofía (03/08): el robot NO hace nada que un humano no haya pedido.
  · SORDO por defecto: escucha solo con F1 sostenido (el turno lo delimita
    EL DEDO); F1 sobre su voz = corte deliberado; F1+F3 = parte médico
  · el continuo (F3) está DESACTIVADO por config (ficha 151, latente)
  · en reposo cuesta $0 (compuerta de audio: el ASR no recibe nada)
  · si un titular cae, LO DICE en el siguiente turno (aviso de degradación,
    una vez cada 10 min por tipo)
  · arranca con el robot (@reboot) y se gobierna desde el panel §Estado
  · HIGHLANDER: al nacer mata a sus hermanos (el día de los 9 zombis)

Registro en datos/servicio.log · PID en datos/servicio.pid
"""

from __future__ import annotations

import asyncio
import os
import queue
import re
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asistente.config import cargar                    # noqa: E402
from asistente.eventos import bus                      # noqa: E402
from asistente.cerebro.nucleo import Cerebro           # noqa: E402
from asistente.conversacion.portero import Portero     # noqa: E402
from asistente.cerebro import arbitro                  # noqa: E402
from asistente.expresion.coreografo import Coreografo  # noqa: E402
from asistente.expresion.ejecutor import Ejecutor      # noqa: E402
from asistente.expresion import gestos                 # noqa: E402
from asistente.habla.estados import Habla, EstadoHabla  # noqa: E402

cfg = cargar()
ETIQUETA = re.compile(r"\s*\[gesto:([a-z_0-9]+)\]\s*")
FIN_FRASE = re.compile(r"[.!?…]\s")
PIDFILE = Path.home() / "asistente_v2" / "datos" / "servicio.pid"


class Asistente:
    def __init__(self):
        self.habla = Habla()
        self.cerebro = Cerebro()
        self.ejecutor = Ejecutor()
        self.coreografo = Coreografo()
        self.turnos: "queue.Queue[str|None]" = queue.Queue()
        self.hablando = threading.Event()
        self.cuento_pendiente: list = []
        self.cuento_proc: list = []
        self._ultima_dicha = ""
        # EL MANDO (02/08: «un micrófono escuchando todo el tiempo confunde»)
        self._continuo_permitido = bool(cfg.conversacion.permitir_continuo)
        self.continuo = (self._continuo_permitido and
                         str(cfg.conversacion.escucha_defecto) == "continua")
        self._f1_abierto = False
        self._f1_cola_hasta = 0.0
        self._mando_proc = None
        self._ultima_actividad = time.time()
        self._t_primer_trozo = 0.0
        # AVISO DE DEGRADACIÓN (usuario, 03/08): si un titular cae, el robot
        # LO DICE en el siguiente turno — una vez, con enfriamiento
        self._degradado_pendiente: dict = {}
        self._degradado_avisado: dict = {}
        # ESTADO VIVO + GASTO (03/08): el panel es otro proceso — el estado
        # viaja por archivo (datos/estado_vivo.json, cada 2 s) y el gasto
        # facturable se acumula (datos/gasto.json, por día)
        self._vivo = {"escucha": False, "habla": "callado",
                      "cerebro": "escuchando", "oido": "", "gesto": "",
                      "ultimo_turno": "", "ultima_respuesta": "",
                      "latencia_sonido_s": None}
        self._gasto_oido_s = 0.0
        bus.suscribir("habla.estado",
                      lambda t, d: self._vivo.update(habla=d["estado"]))
        bus.suscribir("cerebro.estado",
                      lambda t, d: self._vivo.update(cerebro=d["estado"]))
        bus.suscribir("expresion.gesto", self._al_gesto)
        bus.suscribir("expresion.omitido", self._al_gesto_omitido)
        bus.suscribir("habla.fallback", self._al_degradar)
        bus.suscribir("oido.fallback", self._al_degradar_oido)
        bus.suscribir("cerebro.fallback", self._al_degradar)
        bus.suscribir("habla.altavoz", self._al_altavoz)
        self.portero = Portero(
            robot_hablando=self.hablando.is_set,
            ultimas_del_robot=lambda: self._ultima_dicha[-200:],
            arbitro_interino=self._arbitro_interino,
            al_cerrar_turno=self.turnos.put,
            cortar=self._cortar,
            pausar=self._pausar,
            reanudar=self._reanudar)

    def _al_gesto(self, _, d) -> None:
        self._vivo.update(gesto=d["nombre"])
        print(f"  💪 gesto: {d['nombre']} ({d['origen']})", flush=True)

    def _al_gesto_omitido(self, _, d) -> None:
        # sin esto, un gesto que NO sale es indistinguible de uno que sí
        # (lo aprendimos con los escénicos "mudos", 03/08)
        print(f"  🚫 gesto omitido: {d['gesto']} — {d['motivo']}", flush=True)

    AVISOS_DEGRADACION = {
        "habla": "Un aviso corto: mi voz principal está fallando y hablo "
                 "con una voz de reserva.",
        "oido": "Un aviso corto: mi oído principal está fallando y te "
                "escucho con la reserva — puede que me cueste un poco más.",
        "cerebro": "Un aviso corto: mi cerebro principal está fallando y "
                   "pienso con un suplente.",
    }

    def _al_degradar(self, tema, d) -> None:
        tipo = tema.split(".")[0]
        self._degradado_pendiente[tipo] = time.time()

    def _al_degradar_oido(self, _, d) -> None:
        # el oído solo se AVISA si cayó al 3er peldaño (AssemblyAI) Y el
        # proveedor titular está caído DE VERDAD (03/08: la API de Deepgram
        # es confiable — lo frágil es el websocket de larga vida; anunciar
        # cada parpadeo era alarmismo). Verificación en hilo, 3 s.
        if d.get("peldano") != 2:
            return

        def _verificar():
            import urllib.request
            try:
                clave = os.environ.get("DEEPGRAM_API_KEY", "")
                pet = urllib.request.Request(
                    "https://api.deepgram.com/v1/projects",
                    headers={"Authorization": f"Token {clave}",
                             "User-Agent": "asistente-g1"})
                urllib.request.urlopen(pet, timeout=3)
                print("  🩺 Deepgram responde: parpadeo de conexión, "
                      "sin aviso al usuario")
            except Exception:                # noqa: BLE001 — caído de verdad
                self._degradado_pendiente["oido"] = time.time()

        threading.Thread(target=_verificar, daemon=True).start()

    def _aviso_degradacion(self) -> str | None:
        for tipo, cuando in list(self._degradado_pendiente.items()):
            ultimo = self._degradado_avisado.get(tipo, 0)
            if time.time() - ultimo > 600:       # una vez cada 10 min
                self._degradado_avisado[tipo] = time.time()
                del self._degradado_pendiente[tipo]
                return self.AVISOS_DEGRADACION[tipo]
            del self._degradado_pendiente[tipo]
        return None

    def _al_altavoz(self, _, d) -> None:
        if d.get("evento") == "primer_trozo":
            self._t_primer_trozo = time.time()

    # ── las manos del portero ─────────────────────────────────────────
    def _arbitro_interino(self, texto: str) -> str:
        try:
            v = arbitro.veredicto(texto, None, self._ultima_dicha[-160:],
                                  False, list(self.cerebro.pizarra.personas))
            return v["dirigido_a"]
        except Exception:                    # noqa: BLE001 — duda = contención
            return "duda"

    def _cortar(self) -> None:
        print("  ✂️ portero: CORTE")
        dicho = self.habla.dicho_hasta_ahora()
        self.habla.callar()
        self.cerebro.marcar_interrumpido(dicho)
        if self.cuento_proc:
            self.cuento_proc[0].terminate()

    def _pausar(self) -> None:
        print("  ⏸️ portero: pausa cortés")
        self.habla.callar()

    def _reanudar(self) -> None:
        print("  ▶️ portero: como decía…")
        self.habla.reanudar()

    # ── el oído entra por el portero — SI la escucha está abierta ────
    def _escucha_abierta(self) -> bool:
        return (self.continuo or self._f1_abierto
                or time.time() < self._f1_cola_hasta)

    def _al_transcribir(self, _, d) -> None:
        texto = d["texto"].strip()
        if not texto:
            return
        if not self._escucha_abierta():
            return                            # sin botón no hay turno
        if d["final"]:
            self.portero.final(texto)
        else:
            self.portero.interino(texto)

    # ── el mando: F1 = pulsar-para-hablar · F3 = alternar continuo ───
    def _escuchar_mando(self) -> None:
        import subprocess
        entorno = dict(os.environ, LD_LIBRARY_PATH=str(
            Path.home() / "sdk_arm" / "thirdparty" / "lib" / "aarch64"))
        while True:                          # si ptt_mando muere, se relanza
            self._mando_proc = subprocess.Popen(
                [str(Path.home() / "robot_tools" / "ptt_mando"),
                 str(cfg.red.interfaz_robot)]
                + (["fluido"] if self.continuo else
                   [] if self._continuo_permitido else ["sinfluido"]),
                stdout=subprocess.PIPE, env=entorno)
            self._leer_mando()
            time.sleep(1)

    def _leer_mando(self) -> None:
        for linea in self._mando_proc.stdout:
            ev = linea.decode(errors="replace").strip().split()
            if not ev:
                continue
            self._ultima_actividad = time.time()
            if ev[0] == "PARTE_MEDICO":
                print("  🩺 acorde F1+F3: parte médico")
                # la primera mitad del acorde emitió HABLA_INICIO y el
                # acorde se traga el FIN: cerrar la escucha fugada (02/08)
                self._f1_abierto = False
                self._f1_cola_hasta = 0.0
                self.portero.manual = False
                self.portero.descartar()
                threading.Thread(target=self._parte_medico,
                                 daemon=True).start()
                continue
            if ev[0] == "HABLA_INICIO":
                self._f1_abierto = True
                self.portero.manual = not self.continuo
                if self.hablando.is_set():
                    # el botón ES la declaración: interrupción deliberada,
                    # sin preguntarle al árbitro (02/08)
                    print("  ✂️ F1 con el robot hablando: corte deliberado")
                    self._cortar()
                print("  🎙️ F1: escucho (el turno lo cierra tu dedo)")
            elif ev[0] == "HABLA_FIN":
                self._f1_abierto = False
                cola = float(cfg.conversacion.cola_ptt_s)
                self._f1_cola_hasta = time.time() + cola
                print("  🎙️ F1 soltado: cierro en cuanto llegue el texto")
                self.portero.soltaron_el_boton(cola)
            elif ev[0] == "FLUIDO_ON":
                if not self._continuo_permitido:
                    print("  🎙️ F3 ignorado (continuo desactivado por config)")
                    continue
                self.continuo = True
                self.portero.manual = False
                print("  🎙️ F3: escucha CONTINUA")
            elif ev[0] == "FLUIDO_OFF":
                self.continuo = False
                print("  🎙️ F3: escucha por BOTÓN")

    # ── el bucle de los turnos ────────────────────────────────────────
    def conversar(self) -> None:
        while True:
            texto = self.turnos.get()
            if texto is None:
                return
            # si mientras tanto llegaron más turnos (reformulaciones, eco de
            # la impaciencia), se FUNDEN en uno: una sola respuesta (02/08)
            extras = []
            while not self.turnos.empty():
                otro = self.turnos.get()
                if otro is None:
                    return
                extras.append(otro)
            if extras:
                texto = " ".join([texto] + extras)
            print(f"\n👤 «{texto}»")
            self._vivo["ultimo_turno"] = texto[:120]
            self._turnos_acum += 1
            self._ultima_actividad = time.time()
            self.hablando.set()
            aviso = self._aviso_degradacion()
            if aviso:
                print(f"  📢 {aviso}")
                t_av = time.time()
                self.habla.decir(aviso)
                self.habla.espera_fin(30)
                resto_av = self.habla.pcm_enviado / 32000.0 \
                    - (time.time() - t_av) + 1.2
                if resto_av > 0:
                    time.sleep(resto_av)
            t0 = time.time()
            self._t_primer_trozo = 0.0
            # BOCA TEMPRANA (auditoría 02/08): la 1ª frase se dice mientras
            # el resto se genera — salvo que traiga gestos (necesitan el
            # texto completo para la coreografía fina)
            ttft = None
            t_boca = None
            trozos: list[str] = []
            dicho_temprano = ""
            for delta in self.cerebro.turno(texto):
                if ttft is None:
                    ttft = time.time() - t0
                trozos.append(delta)
                if not dicho_temprano:
                    junto = "".join(trozos)
                    m = FIN_FRASE.search(junto)
                    if m and m.end() > 20 and "[" not in junto[:m.end()]:
                        dicho_temprano = junto[:m.end()].strip()
                        self.habla.decir(dicho_temprano)
                        t_boca = time.time() - t0
            respuesta = "".join(trozos).strip()
            if not respuesta:
                self.hablando.clear()
                continue
            marcados = ETIQUETA.findall(respuesta)
            if dicho_temprano:
                resto = respuesta[len(dicho_temprano):].strip()
                limpia_resto = ETIQUETA.sub(" ", resto).strip()
                if limpia_resto:
                    self.habla.decir_cola(limpia_resto)
                limpia = (dicho_temprano + " " + limpia_resto).strip()
                for g in marcados:            # sin partitura fina: por offset
                    self.ejecutor.simbolo(g)
            else:
                limpia = self.coreografo.decir_con_gestos(self.habla, respuesta)
                t_boca = time.time() - t0
            print(f"🤖 «{limpia}»"
                  + (f"  🕺{marcados}" if marcados else ""))
            print(f"  ⏱ TTFT {ttft:.2f} s · boca {t_boca:.2f} s"
                  + (" (temprana)" if dicho_temprano else " (entera)"))
            self._ultima_dicha = limpia
            self._vivo["ultima_respuesta"] = limpia[:160]
            self.habla.espera_fin(90)
            self._voz_s_acum += self.habla.pcm_enviado / 32000.0
            if self._t_primer_trozo:
                self._vivo["latencia_sonido_s"] = round(
                    self._t_primer_trozo - t0, 2)
                print(f"  ⏱ sonido a los {self._t_primer_trozo - t0:.2f} s del turno")
            self.coreografo.liberar_sin_partitura()
            resto = self.habla.pcm_enviado / 32000.0 - (time.time() - t0) \
                + float(cfg.expresion.compas_arranque_s)
            if resto > 0 and self.habla.estado is not EstadoHabla.INTERRUMPIDO:
                time.sleep(resto)
            self.habla.reposar()
            if self.cuento_pendiente:
                self._narrar(self.cuento_pendiente.pop())
            self.hablando.clear()

    def _publicar_estado_vivo(self) -> None:
        import json
        ruta = Path.home() / "asistente_v2" / "datos" / "estado_vivo.json"
        gasto_ruta = Path.home() / "asistente_v2" / "datos" / "gasto.json"
        while True:
            time.sleep(2)
            try:
                self._vivo["escucha"] = self._escucha_abierta()
                ruta.write_text(json.dumps(
                    {**self._vivo, "actualizado": time.time()},
                    ensure_ascii=False))
                # el gasto del día (aproximado pero honesto)
                hoy = time.strftime("%Y-%m-%d")
                g = {}
                if gasto_ruta.exists():
                    g = json.loads(gasto_ruta.read_text())
                if g.get("fecha") != hoy:
                    g = {"fecha": hoy, "oido_s": 0, "voz_s": 0, "turnos": 0}
                g["oido_s"] = round(g.get("oido_s", 0) + self._gasto_oido_s, 1)
                self._gasto_oido_s = 0.0
                g["voz_s"] = round(g.get("voz_s", 0)
                                   + self._gasto_voz_pendiente(), 1)
                g["turnos"] = g.get("turnos", 0) + self._gasto_turnos_pendientes()
                gasto_ruta.write_text(json.dumps(g))
            except Exception:                # noqa: BLE001 — publicar jamás tumba
                pass

    _voz_s_acum = 0.0
    _turnos_acum = 0

    def _gasto_voz_pendiente(self) -> float:
        v, self._voz_s_acum = self._voz_s_acum, 0.0
        return v

    def _gasto_turnos_pendientes(self) -> int:
        t, self._turnos_acum = self._turnos_acum, 0
        return t

    def _vigilar_compuerta(self) -> None:
        """Publica conversacion.escucha en cada TRANSICIÓN — la compuerta
        del oído (pipeline) la consume: sin F1, el audio no sale (tarea 1)."""
        previo = None
        ciclos = 0
        while True:
            ahora = self._escucha_abierta()
            ciclos += 1
            if ahora != previo or ciclos % 20 == 0:   # re-publicar cada ~3 s
                bus.publicar("conversacion.escucha", abierta=ahora)
                previo = ahora
            if ahora:
                self._gasto_oido_s += 0.15     # segundos facturables del ASR
            time.sleep(0.15)

    def _vigilar_continuo(self) -> None:
        """El continuo es un PRÉSTAMO (02/08): sin actividad, vuelve solo al
        botón — y ptt_mando se reinicia en reposo para que su LED no mienta."""
        while True:
            time.sleep(15)
            tope = float(cfg.conversacion.continuo_apaga_tras_min) * 60
            if (self.continuo
                    and time.time() - self._ultima_actividad > tope):
                print("  🎙️ continuo sin actividad %.0f min → vuelvo al BOTÓN"
                      % (tope / 60))
                self.continuo = False
                if self._mando_proc:
                    self._mando_proc.terminate()   # el lector lo relanza en reposo

    def _parte_medico(self, arranque: bool = False) -> None:
        from asistente import diagnostico
        self.hablando.set()
        try:
            self.habla.callar()
            diagnostico.hablar_parte(self.habla, arranque)
        except Exception as e:               # noqa: BLE001
            print(f"  🩺 el parte falló: {e}")
        finally:
            self.habla.reposar()
            self.hablando.clear()

    def _narrar(self, slug: str) -> None:
        import subprocess
        print(f"  📖 narrando «{slug}» con su partitura oficial…")
        proc = subprocess.Popen(
            ["/home/unitree/pipecat_prueba/.venv/bin/python",
             str(Path(__file__).resolve().parent / "biblioteca" / "ensayo.py"),
             slug], env=os.environ)
        self.cuento_proc.append(proc)
        proc.wait()
        self.cuento_proc.clear()
        print("  📖 fin del cuento")

    # ── arranque y vida ───────────────────────────────────────────────
    async def vivir(self) -> None:
        import asistente.oido.pipeline as oido_pipeline
        # HIGHLANDER (02/08): solo puede quedar uno — el día de los 9 zombis
        # (SIGTERM perdido + arranques repetidos = un coro de servicios con
        # duplicados, gestos sin control y habla picada). Al nacer, mata a
        # todos sus hermanos.
        import subprocess as _sp
        mios = _sp.run(["pgrep", "-f", "asistente/servicio[.]py"],
                       capture_output=True, text=True).stdout.split()
        for pid in mios:
            if pid.strip() and int(pid) != os.getpid():
                try:
                    os.kill(int(pid), signal.SIGKILL)
                    print(f"🗡️ hermano zombi eliminado (pid {pid})")
                except ProcessLookupError:
                    pass
        PIDFILE.parent.mkdir(parents=True, exist_ok=True)
        PIDFILE.write_text(str(os.getpid()))
        self.habla.arrancar()
        self.ejecutor.arrancar()
        self.coreografo.arrancar(self.ejecutor)
        bus.suscribir("oido.transcrito", self._al_transcribir)
        bus.suscribir("cerebro.cuento",
                      lambda t, d: self.cuento_pendiente.append(d["slug"]))
        bus.suscribir("habla.fallback", lambda t, d: print(
            f"  🔀 HABLA: puerta caída {d['desde']} ({d['motivo'][:60]})"))
        bus.suscribir("habla.error", lambda t, d: print(
            f"  ❌ HABLA: {d['motivo'][:80]}"))
        threading.Thread(target=self.conversar, daemon=True).start()
        threading.Thread(target=self._escuchar_mando, daemon=True).start()
        threading.Thread(target=self._vigilar_continuo, daemon=True).start()
        threading.Thread(target=self._vigilar_compuerta, daemon=True).start()
        threading.Thread(target=self._publicar_estado_vivo, daemon=True).start()

        def despedirse(*_):
            # ⚠️ un raise desde el manejador de señales SE PIERDE dentro del
            # bucle de asyncio (probado: SIGTERM ignorado) — la despedida va
            # en un hilo y termina con salida DURA
            def _adios():
                print("👋 despedida: callando y recogiendo brazos…")
                try:
                    self.turnos.put(None)
                    if self.cuento_proc:
                        self.cuento_proc[0].terminate()
                    self.habla.cerrar()
                    gestos.reposo()
                    if self._mando_proc:
                        self._mando_proc.terminate()
                finally:
                    PIDFILE.unlink(missing_ok=True)
                    os._exit(0)

            threading.Thread(target=_adios, daemon=True).start()

        signal.signal(signal.SIGTERM, despedirse)
        print(f"🤖 {cfg.robot.nombre} EN SERVICIO — mic: {cfg.oido.fuente} · "
              f"escucha: {'CONTINUA' if self.continuo else 'POR BOTÓN (F1)'}\n")
        if bool(cfg.diagnostico.al_arrancar):
            def _parte_de_arranque():
                time.sleep(6)                # que el altavoz y el oído asienten
                print("  🩺 parte de arranque (activado en el panel)")
                self._parte_medico(arranque=True)
            threading.Thread(target=_parte_de_arranque, daemon=True).start()
        try:
            # sin reloj de arena: el servicio vive hasta que lo despidan;
            # si el pipeline del oído muere, se RELEVANTA solo
            while True:
                try:
                    await oido_pipeline.principal(None)
                    print("⚠️ el oído terminó solo — lo relevanto en 3 s")
                except Exception as e:       # noqa: BLE001
                    print(f"⚠️ el oído murió ({type(e).__name__}: {e}) — "
                          "lo relevanto en 3 s")
                await asyncio.sleep(3)
        finally:
            PIDFILE.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(Asistente().vivir())

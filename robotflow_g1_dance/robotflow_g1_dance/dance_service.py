import json
import os
import subprocess
import threading
import time

import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from unitree_api.msg import Request, Response
from robotflow_g1_dance_interfaces.srv import PlayDance

NETWORK_IF = 'eth0'
HABLAR_ROBOT = os.path.expanduser('~/robot_tools/hablar_robot')
SDK_LIB_PATH = os.path.expanduser('~/sdk_arm/thirdparty/lib/aarch64')
# Doble START (asistente-g1, expresion/cancelacion.py): el asistente toca este fichero. Si es más reciente que el
# arranque del baile, hay que callar la música (el movimiento lo corta la fábrica / StopCustomAction).
CANCELAR = os.path.expanduser('~/asistente_v2/datos/cancelar_movimiento')
AUDIO_DIR = os.path.expanduser('~/ros2_ws/audio')

# Audio goes out first; the action fires this many seconds later so the
# dance lands on the beat instead of on hablar_robot's own startup latency.
# 21/11/2026: con 1.2 s la música sonaba ~1 s ANTES de que el robot empezara a
# bailar (y acababa con el robot aún bailando), así que el valor baja a 0.2 s y
# se puede afinar sin tocar el código: DANCE_AUDIO_LEAD_S (segundos, >= 0).
# Si la música aún va ADELANTADA, bájalo; si va TARDE, súbelo.
try:
    AUDIO_LEAD_S = max(0.0, float(os.environ.get('DANCE_AUDIO_LEAD_S', '0.2')))
except ValueError:
    AUDIO_LEAD_S = 0.2

# api_id del servicio action_store, observados en el bus con la app Explore
# (firmware V1.5.8, 07/12/2026 — ver vigia_baile en asistente-g1):
API_LISTAR_APPS = 1001      # {}                → apps instaladas, con id y running_status
API_LANZAR = 1005           # {instance_id, action_id} → "运行命令已接受" (aceptado)
API_LISTAR_ACCIONES = 1017  # {instance_id}     → acciones de la app (solo paquetes nuevos)

# Cuánto esperar la respuesta de PC1 a cada consulta. Responde en ~10-30 ms;
# sin respuesta en este plazo se aborta (no se lanza a ciegas).
TIMEOUT_RESPUESTA_S = 3.0


class DanceService(Node):
    """El servicio /play_dance.

    `action_id` de la petición es el HUECO del panel (0-9): solo nombra el WAV.
    Desde V1.5.8 el robot ya no ignora el action_id de la orden de lanzar
    (1005): exige el id REAL de la acción dentro de la app, y la app Explore lo
    resuelve en cada lanzamiento. Aquí se hace igual:

      1. 1001 → la app de ese instance_id: que exista y esté en `running`.
      2. 1017 → sus acciones. Paquete nuevo: la acción `combined` (el baile
         entero; hoy "999"). Paquete antiguo: 1017 responde HTTP 404 y se usa
         el `id` de la app en la tienda (Kameha → "181"), que es lo que manda
         la app Explore en ese caso.
      3. Música (si hay WAV) + 1005 con ese id, y se comprueba que PC1 lo acepta.
    """

    def __init__(self):
        super().__init__('dance_service')
        self.publisher_ = self.create_publisher(Request, '/api/action_store/request', 10)

        # La espera de respuestas ocurre DENTRO del callback del servicio: la
        # suscripción va en otro grupo y el ejecutor es multihilo, o nunca
        # llegaría a procesarse mientras el servicio espera.
        self._pendientes = {}   # identity.id → [Event, Response|None]
        self._lock = threading.Lock()
        self._siguiente_id = int(time.time() * 1000) % 1_000_000_000
        self.create_subscription(
            Response, '/api/action_store/response', self._al_responder, 50,
            callback_group=MutuallyExclusiveCallbackGroup())
        self.create_service(
            PlayDance, 'play_dance', self.handle_play_dance,
            callback_group=MutuallyExclusiveCallbackGroup())
        self.get_logger().info('DanceService ready to play dances!')

    # ── action_store: petición → respuesta ─────────────────────────────────
    def _al_responder(self, msg):
        with self._lock:
            hueco = self._pendientes.get(msg.header.identity.id)
        if hueco is not None:
            hueco[1] = msg
            hueco[0].set()

    def _llamar(self, api_id, parametro):
        """Publica una petición a action_store y espera SU respuesta.

        Devuelve (code_del_header, json_de_data) o lanza RuntimeError si PC1
        no contesta a tiempo."""
        with self._lock:
            self._siguiente_id += 1
            id_ = self._siguiente_id
            hueco = [threading.Event(), None]
            self._pendientes[id_] = hueco

        msg = Request()
        msg.header.identity.id = id_
        msg.header.identity.api_id = api_id
        msg.header.lease.id = 0
        msg.header.policy.priority = 0
        msg.header.policy.noreply = False
        msg.parameter = parametro
        msg.binary = []
        try:
            self.publisher_.publish(msg)
            if not hueco[0].wait(TIMEOUT_RESPUESTA_S):
                raise RuntimeError(f'action_store no respondió a la api {api_id} '
                                   f'en {TIMEOUT_RESPUESTA_S:.0f} s')
        finally:
            with self._lock:
                self._pendientes.pop(id_, None)

        resp = hueco[1]
        try:
            datos = json.loads(resp.data) if resp.data else {}
        except ValueError:
            datos = {}
        return resp.header.status.code, datos

    def _resolver_accion(self, instance_id):
        """→ (action_id real, nombre de la app). RuntimeError con un motivo
        legible para el panel si la danza no se puede lanzar."""
        code, datos = self._llamar(API_LISTAR_APPS, '{}')
        if code != 0 or datos.get('code') != 0:
            raise RuntimeError(f'no se pudo listar las apps (code {code}/{datos.get("code")})')
        apps = (datos.get('data') or {}).get('apps') or []
        app = next((a for a in apps if a.get('instance_id') == instance_id), None)
        if app is None:
            raise RuntimeError(f'la app {instance_id} ya no está instalada — si se '
                               'reinstaló desde UniStore cambió de instance_id: '
                               'vuelve a asignarla en el panel')
        nombre = app.get('name', '?')
        if app.get('running_status') != 'running':
            raise RuntimeError(f'la app «{nombre}» está desactivada '
                               f'({app.get("running_status")}) — actívala en la app Explore')

        code, datos = self._llamar(API_LISTAR_ACCIONES,
                                   json.dumps({'instance_id': instance_id}))
        acciones = []
        if code == 0 and datos.get('code') == 0:
            acciones = (datos.get('data') or {}).get('actions') or []
        combinada = next((a for a in acciones if a.get('kind') == 'combined'), None)
        elegida = combinada or (acciones[0] if acciones else None)
        if elegida is not None:
            return str(elegida['id']), nombre
        # Paquete antiguo (1017 → HTTP 404): el id de la app, como hace Explore.
        if app.get('id') in (None, ''):
            raise RuntimeError(f'la app «{nombre}» no declara acciones ni id')
        return str(app['id']), nombre

    def _cancelado_desde(self, t):
        try:
            return os.stat(CANCELAR).st_mtime > t
        except OSError:
            return False

    def _esperar_musica(self, audio_proc, inicio):
        """Espera a que acabe la música, pero si llega el doble START la calla: hablar_robot atiende SIGTERM
        (PlayStop y salida limpia); si no responde en 3 s, SIGKILL."""
        while audio_proc.poll() is None:
            if self._cancelado_desde(inicio):
                self.get_logger().info('doble START: callando la música')
                audio_proc.terminate()
                try:
                    audio_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    audio_proc.kill()
                return
            time.sleep(0.1)

    # ── /play_dance ─────────────────────────────────────────────────────────
    def handle_play_dance(self, request, response):
        hueco = request.action_id          # solo nombra el WAV del panel
        instance_id = request.instance_id
        wav_path = os.path.join(AUDIO_DIR, f'{hueco}.wav')
        has_audio = os.path.isfile(wav_path)

        if not instance_id:
            response.success = False
            response.message = 'falta instance_id — es lo que identifica la danza en el robot'
            return response

        try:
            accion, nombre = self._resolver_accion(instance_id)
        except RuntimeError as e:
            self.get_logger().error(f'hueco {hueco!r}: {e}')
            response.success = False
            response.message = str(e)
            return response

        # No song uploaded for this id yet: dance silently instead of refusing.
        audio_proc = None
        inicio = time.time()
        if has_audio:
            env = dict(os.environ, LD_LIBRARY_PATH=SDK_LIB_PATH)
            audio_proc = subprocess.Popen(
                [HABLAR_ROBOT, wav_path, NETWORK_IF],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(AUDIO_LEAD_S)

        try:
            code, datos = self._llamar(
                API_LANZAR, json.dumps({'instance_id': instance_id, 'action_id': accion},
                                       separators=(',', ':')))
            if code != 0 or datos.get('code') != 0:
                raise RuntimeError(f'el robot rechazó el baile «{nombre}» (acción {accion}): '
                                   f'{datos.get("message") or f"code {code}"}')
        except RuntimeError as e:
            if audio_proc:
                audio_proc.terminate()
            self.get_logger().error(f'hueco {hueco!r}: {e}')
            response.success = False
            response.message = str(e)
            return response

        self.get_logger().info(f'Lanzado «{nombre}»: hueco {hueco!r} → action_id {accion!r}')

        if audio_proc:
            self._esperar_musica(audio_proc, inicio)

        response.success = True
        response.message = (f'Bailó «{nombre}» (acción {accion}) con {wav_path}' if has_audio
                            else f'Bailó «{nombre}» (acción {accion}) sin música (no hay WAV)')
        return response


def main(args=None):
    rclpy.init(args=args)
    node = DanceService()

    # Give discovery a moment so the service's own publisher isn't dropped
    # on the very first call.
    time.sleep(1.0)

    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    executor.spin()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()

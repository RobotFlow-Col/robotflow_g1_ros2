import os
import subprocess
import time

import rclpy
from rclpy.node import Node
from unitree_api.msg import Request
from robotflow_g1_dance_interfaces.srv import PlayDance

NETWORK_IF = 'eth0'
HABLAR_ROBOT = os.path.expanduser('~/robot_tools/hablar_robot')
SDK_LIB_PATH = os.path.expanduser('~/sdk_arm/thirdparty/lib/aarch64')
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


class DanceService(Node):

    def __init__(self):
        super().__init__('dance_service')
        self.publisher_ = self.create_publisher(Request, '/api/action_store/request', 10)
        self.create_service(PlayDance, 'play_dance', self.handle_play_dance)
        self.get_logger().info('DanceService ready to play dances!')

    def handle_play_dance(self, request, response):
        action_id = request.action_id
        instance_id = request.instance_id
        wav_path = os.path.join(AUDIO_DIR, f'{action_id}.wav')
        has_audio = os.path.isfile(wav_path)

        if not instance_id:
            response.success = False
            response.message = 'falta instance_id — es lo que identifica la danza en el robot'
            return response

        msg = Request()
        msg.header.identity.id = 1557011224
        msg.header.identity.api_id = 1005
        msg.header.lease.id = 0
        msg.header.policy.priority = 0
        msg.header.policy.noreply = False
        msg.parameter = f'{{"instance_id":"{instance_id}","action_id":"{action_id}"}}'
        msg.binary = []

        # No song uploaded for this id yet: dance silently instead of refusing.
        audio_proc = None
        if has_audio:
            env = dict(os.environ, LD_LIBRARY_PATH=SDK_LIB_PATH)
            audio_proc = subprocess.Popen(
                [HABLAR_ROBOT, wav_path, NETWORK_IF],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            time.sleep(AUDIO_LEAD_S)

        self.publisher_.publish(msg)
        self.get_logger().info(f'Published action_store request for action_id {action_id!r}')

        if audio_proc:
            audio_proc.wait()

        response.success = True
        response.message = (f'Played action_id {action_id!r} with {wav_path}' if has_audio
                            else f'Played action_id {action_id!r} with no audio (none uploaded)')
        return response


def main(args=None):
    rclpy.init(args=args)
    node = DanceService()

    # Give discovery a moment so the service's own publisher isn't dropped
    # on the very first call.
    time.sleep(1.0)

    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()

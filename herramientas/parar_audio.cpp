// parar_audio — PlayStop para limpiar streams zombis. Solo audio, no mueve nada.
#include <unitree/robot/g1/audio/g1_audio_client.hpp>
#include <cstdio>
int main(int argc, char** argv) {
    if (argc < 2) { printf("uso: parar_audio <stream_id> [interfaz]\n"); return 1; }
    unitree::robot::ChannelFactory::Instance()->Init(0, (argc>2)?argv[2]:"eth0");
    unitree::robot::g1::AudioClient cli; cli.Init();
    int32_t r = cli.PlayStop(argv[1]);
    printf("PlayStop(%s) = %d\n", argv[1], r);
    return 0;
}

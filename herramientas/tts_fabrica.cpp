#include <unitree/robot/g1/audio/g1_audio_client.hpp>
#include <cstdio>
int main(int argc, char** argv) {
    unitree::robot::ChannelFactory::Instance()->Init(0, (argc>1)?argv[1]:"eth0");
    unitree::robot::g1::AudioClient cli; cli.Init();
    int32_t r = cli.TtsMaker("Testing one two three. If you hear this clearly, the audio service is healthy.", 1);
    printf("TtsMaker = %d\n", r);
    return 0;
}

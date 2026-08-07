// leer_modo — el fsm_id/fsm_mode del robot, RÁPIDO (para el parte de arranque).
//
// leer_loco es de laboratorio (sondas con timeouts: ~40 s); el parte hablado
// necesita el modo en <2 s. ✅ SOLO LECTURA (GET 7001/7002).
//
// Salida:  fsm_id N        (o "fsm_id ?" si no responde)
//          fsm_mode M
//
// Compilar (COMPILAR.md):
//   cd ~/sdk_arm && g++ -std=c++17 -O2 ~/asistente_v2/herramientas/leer_modo.cpp \
//       -Iinclude -Ithirdparty/include -Ithirdparty/include/ddscxx \
//       -Lthirdparty/lib/aarch64 lib/aarch64/libunitree_sdk2.a \
//       -lddsc -lddscxx -lpthread -o ~/robot_tools/leer_modo

#include <unitree/robot/g1/loco/g1_loco_client.hpp>
#include <cstdio>

int main(int argc, char** argv)
{
    std::string ifaz = (argc > 1) ? argv[1] : "eth0";
    unitree::robot::ChannelFactory::Instance()->Init(0, ifaz);
    unitree::robot::g1::LocoClient loco;
    loco.SetTimeout(2.0f);
    loco.Init();
    int fsm_id = -1, fsm_mode = -1;
    if (loco.GetFsmId(fsm_id) == 0) printf("fsm_id %d\n", fsm_id);
    else                            printf("fsm_id ?\n");
    if (loco.GetFsmMode(fsm_mode) == 0) printf("fsm_mode %d\n", fsm_mode);
    else                                printf("fsm_mode ?\n");
    fflush(stdout);
    return 0;
}

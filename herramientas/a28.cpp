// a28 — locomoción por PASOS SEPARADOS (protocolo v4, ficha 115)
// Cada movimiento es una invocación distinta: se anuncia, se ejecuta, se evalúa.
//   a28 estado                 → solo lectura (fsm_id, fsm_mode)
//   a28 damp                   → Damp()  — el paro por software
//   a28 preparar               → StandUp() + Start()  (el SDK toma la marcha)
//   a28 giro  <rad/s> <seg>    → SetVelocity(0,0,omega)
//   a28 paso  <m/s>  <seg>     → SetVelocity(vx,0,0)
//   a28 gait  <0|1>            → ContinuousGait
#include <unitree/robot/g1/loco/g1_loco_client.hpp>
#include <chrono>
#include <cstdio>
#include <string>
#include <thread>

static unitree::robot::g1::LocoClient* pl = nullptr;
#define loco (*pl)

void estado(const char* cuando) {
    int id=-1, modo=-1;
    int r1 = loco.GetFsmId(id), r2 = loco.GetFsmMode(modo);
    const char* nombre = "?";
    switch(id){case 0:nombre="Zero Torque";break;case 1:nombre="Damping";break;
               case 2:nombre="Squat";break;case 3:nombre="Sit";break;
               case 4:nombre="Lock Standing";break;case 500:case 501:nombre="Walk";break;
               case 702:nombre="Lie/Stand";break;case 706:nombre="Balance Squat";break;
               case 801:case 802:nombre="RUN (marcha)";break;}
    printf("  [%s] fsm_id=%d (%s)  fsm_mode=%d (%s)%s\n", cuando, id, nombre, modo,
           modo==0?"estático: admite cambios":"DINÁMICO: cambios bloqueados",
           (r1||r2)?"  ⚠️ lectura con error":"");
    fflush(stdout);
}

int main(int argc, char** argv) {
    if (argc < 2) { printf("uso: a28 estado|damp|preparar|giro|paso|gait ...\n"); return 1; }
    std::string cmd = argv[1];
    unitree::robot::ChannelFactory::Instance()->Init(0, "eth0");
    pl = new unitree::robot::g1::LocoClient();
    loco.SetTimeout(5.0f);
    loco.Init();

    estado("antes");
    int r = 0;
    if (cmd == "estado") { return 0; }
    else if (cmd == "damp")     { printf("→ Damp()\n"); r = loco.Damp(); }
    else if (cmd == "preparar") {
        printf("→ StandUp()\n"); r = loco.StandUp();
        printf("   ret=%d · esperando 6 s a que se ponga de pie...\n", r); fflush(stdout);
        std::this_thread::sleep_for(std::chrono::seconds(6));
        estado("tras StandUp");
        printf("→ Start()  (el SDK toma la marcha)\n"); r = loco.Start();
        std::this_thread::sleep_for(std::chrono::seconds(3));
    }
    else if (cmd == "giro") {
        float w = (argc>2)?atof(argv[2]):0.3f; float t = (argc>3)?atof(argv[3]):1.0f;
        printf("→ SetVelocity(0,0,%.2f) durante %.1f s\n", w, t);
        r = loco.SetVelocity(0.f, 0.f, w, t);
        std::this_thread::sleep_for(std::chrono::milliseconds((int)(t*1000)+1500));
    }
    else if (cmd == "paso") {
        float v = (argc>2)?atof(argv[2]):0.2f; float t = (argc>3)?atof(argv[3]):1.0f;
        printf("→ SetVelocity(%.2f,0,0) durante %.1f s\n", v, t);
        r = loco.SetVelocity(v, 0.f, 0.f, t);
        std::this_thread::sleep_for(std::chrono::milliseconds((int)(t*1000)+1500));
    }
    else if (cmd == "gait") {
        bool f = (argc>2) && atoi(argv[2])!=0;
        printf("→ ContinuousGait(%s)\n", f?"true":"false"); r = loco.ContinuousGait(f);
    }
    else { printf("orden desconocida\n"); return 1; }

    printf("  ret=%d %s\n", r, r? "❌":"✅");
    std::this_thread::sleep_for(std::chrono::milliseconds(500));
    estado("después");
    return 0;
}

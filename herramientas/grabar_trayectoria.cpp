// grabar_trayectoria — captura q/dq del tren superior (17 articulaciones:
// cintura 12-14 + brazos 15-28) desde rt/lowstate a un CSV, a ritmo completo.
//
// El "script de 20 líneas" que el INFORME §6 exige para que los gestos
// enseñados NO queden en caja negra (decisión irreversible si se omite):
//   · Lanzar ANTES de "Start teaching" en la app → captura TU original
//     (el máster humano, a ~1 kHz)
//   · Lanzar de nuevo durante el "Play" → captura la RÉPLICA del servicio
// Ambas valen: el máster para re-targeting futuro; la réplica es lo que los
// escalones 3-5 (modulación/matching) modularían.
//
// ✅ SOLO LECTURA. Termina con Ctrl-C o tras `quietud_s` segundos quieto.
// Uso: grabar_trayectoria <salida.csv> [interfaz] [quietud_s=4]

#include <unitree/robot/channel/channel_subscriber.hpp>
#include <unitree/idl/hg/LowState_.hpp>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdio>
#include <string>
#include <thread>

static const int J_INI = 12, J_FIN = 28;
static const double UMBRAL_DQ = 0.12;
static std::atomic<bool> g_stop{false};
static std::atomic<bool> g_activo{false};   // el callback solo escribe si está activo
static FILE* g_f = nullptr;
static std::atomic<unsigned long> g_n{0};
static std::atomic<double> g_ult_mov{0};
static std::chrono::steady_clock::time_point g_t0;

void al_llegar(const void* msg)
{
    if (!g_activo) return;                  // evita escribir en un fichero cerrado
    auto* st = (const unitree_hg::msg::dds_::LowState_*)msg;
    double t = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - g_t0).count();
    double maxdq = 0;
    fprintf(g_f, "%.4f", t);
    for (int i = J_INI; i <= J_FIN; i++) {
        fprintf(g_f, ",%.5f", st->motor_state()[i].q());
        maxdq = std::max(maxdq, std::fabs((double)st->motor_state()[i].dq()));
    }
    for (int i = J_INI; i <= J_FIN; i++)
        fprintf(g_f, ",%.4f", st->motor_state()[i].dq());
    fprintf(g_f, "\n");
    if (maxdq > UMBRAL_DQ) g_ult_mov = t;
    g_n++;
}

int main(int argc, char** argv)
{
    if (argc < 2) { printf("uso: grabar_trayectoria <salida.csv> [interfaz] [quietud_s]\n"); return 1; }
    std::string salida = argv[1];
    std::string ifaz = (argc > 2) ? argv[2] : "eth0";
    double quietud = (argc > 3) ? std::atof(argv[3]) : 4.0;

    setvbuf(stdout, nullptr, _IOLBF, 0);    // prints visibles aun en segundo plano
    g_f = fopen(salida.c_str(), "w");
    if (!g_f) { printf("❌ no puedo escribir %s\n", salida.c_str()); return 1; }
    fprintf(g_f, "t");
    for (int i = J_INI; i <= J_FIN; i++) fprintf(g_f, ",q%d", i);
    for (int i = J_INI; i <= J_FIN; i++) fprintf(g_f, ",dq%d", i);
    fprintf(g_f, "\n");
    g_activo = true;

    signal(SIGINT, [](int){ g_stop = true; });
    unitree::robot::ChannelFactory::Instance()->Init(0, ifaz.c_str());
    g_t0 = std::chrono::steady_clock::now();
    unitree::robot::ChannelSubscriberPtr<unitree_hg::msg::dds_::LowState_> sub(
        new unitree::robot::ChannelSubscriber<unitree_hg::msg::dds_::LowState_>("rt/lowstate"));
    sub->InitChannel(al_llegar);

    printf("⏺️  grabando %s — mueve cuando quieras; corto tras %.0f s de quietud (o Ctrl-C)\n",
           salida.c_str(), quietud);
    // esperar a que EMPIECE el movimiento, luego cortar por quietud
    bool hubo_mov = false;
    while (!g_stop) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        double t = std::chrono::duration<double>(
            std::chrono::steady_clock::now() - g_t0).count();
        if (!hubo_mov && g_ult_mov > 0.5) { hubo_mov = true; printf("   ▶️ movimiento detectado\n"); }
        if (hubo_mov && t - g_ult_mov > quietud) break;
        if (!hubo_mov && t > 120) { printf("   (2 min sin movimiento — salgo)\n"); break; }
    }
    g_activo = false;                        // primero silenciar el callback...
    std::this_thread::sleep_for(std::chrono::milliseconds(120));
    fclose(g_f);                             // ...luego cerrar: sin carrera
    printf("💾 %s (%lu muestras)\n", salida.c_str(), g_n.load());
    return 0;
}

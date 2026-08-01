// vigia_task — A30: ¿qué acción usa el ASISTENTE DE FÁBRICA al gesticular?
//
// v2: el topic correcto es rt/arm/action/state (JSON {holding,id,name}) —
// documentado en el header del cliente. SportModeState.task_id NO refleja
// los gestos del brazo (calibrado el 31/07: nuestro 33 lo dejó inmóvil).
//
// Si el asistente de fábrica gesticula con IDs de NUESTRO catálogo (11-36),
// usa el mismo mecanismo que nosotros; IDs desconocidos = acciones ocultas;
// el topic MUDO mientras gesticula = generación de movimiento (el hallazgo).
//
// ✅ SOLO LECTURA. No mueve nada.
// Uso: vigia_task [segundos=120] [interfaz] [topic]

#include <unitree/robot/channel/channel_subscriber.hpp>
#include <unitree/idl/ros2/String_.hpp>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>

static std::mutex g_m;
static std::string g_dato;
static std::atomic<unsigned long> g_n{0};

void al_llegar(const void* msg)
{
    auto* st = (const std_msgs::msg::dds_::String_*)msg;
    std::lock_guard<std::mutex> lk(g_m);
    g_dato = st->data();
    g_n++;
}

int main(int argc, char** argv)
{
    int dur = (argc > 1) ? std::atoi(argv[1]) : 120;
    std::string ifaz = (argc > 2) ? argv[2] : "eth0";
    std::string topic = (argc > 3) ? argv[3] : "rt/arm/action/state";

    unitree::robot::ChannelFactory::Instance()->Init(0, ifaz);
    unitree::robot::ChannelSubscriberPtr<std_msgs::msg::dds_::String_> sub(
        new unitree::robot::ChannelSubscriber<std_msgs::msg::dds_::String_>(topic));
    sub->InitChannel(al_llegar);

    using reloj = std::chrono::steady_clock;
    auto t0 = reloj::now();
    auto seg = [&] { return std::chrono::duration<double>(reloj::now() - t0).count(); };

    printf("👁️ vigía en %s durante %d s...\n", topic.c_str(), dur);
    std::this_thread::sleep_for(std::chrono::seconds(2));
    {
        std::lock_guard<std::mutex> lk(g_m);
        if (g_n == 0) printf("   (topic aún mudo — publicará al ejecutarse una acción)\n");
        else printf("   t=%5.1fs  %s   (inicio · %lu msgs)\n", seg(), g_dato.c_str(), g_n.load());
    }
    std::string ult;
    { std::lock_guard<std::mutex> lk(g_m); ult = g_dato; }
    while (seg() < dur) {
        std::string d;
        { std::lock_guard<std::mutex> lk(g_m); d = g_dato; }
        if (d != ult) {
            printf("   t=%5.1fs  %s\n", seg(), d.c_str());
            fflush(stdout);
            ult = d;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    printf("── fin del vigía (%lu mensajes) ──\n", g_n.load());
    return 0;
}

// ptt_mando — el interruptor del asistente: push-to-talk por mando, con LED
//
// Lee el mando desde rt/lowstate y emite eventos por stdout para que los
// consuma el asistente en Python. Gestiona también el LED de estado.
//
// ✅ NO mueve el robot. Solo lee el mando y escribe en la tira RGB.
//
// ── Por qué existe este binario y no se hace todo en Python ──────────────────
// El SDK de Unitree es C++ y el de la Jetson es Python 3.8; la v2 corre en
// Python 3.11 dentro de Docker. Este proceso es el puente: habla DDS en C++ y
// se comunica con Python por una tubería de texto, que funciona igual dentro y
// fuera del contenedor.
//
// ── Protocolo de salida (una línea por evento, sin buffer) ───────────────────
//   LISTO                    arrancado y recibiendo rt/lowstate
//   HABLA_INICIO             F1 pulsado  -> escuchar AHORA (push-to-talk)
//   HABLA_FIN     <ms>       F1 soltado  -> cerrar turno
//   FLUIDO_ON                F3 pulsado  -> escucha continua activada
//   FLUIDO_OFF               F3 pulsado  -> escucha continua desactivada
//   ERROR         <texto>
//
// ── Por qué DOS botones y no uno con duración ────────────────────────────────
// Distinguir "toque" de "mantener" por milisegundos es ambiguo: en la prueba
// del 28/07 aparecieron pulsaciones de 440 y 500 ms, justo en la zona gris.
// Con dos botones cada gesto es inequívoco y no hay umbral que calibrar.
//
// ── Hallazgos que incorpora (ver DESCUBRIMIENTOS) ───────────────────────────
//   · ficha 40: rt/lowstate llega a ~1 kHz; el bit "F2" del protocolo es el
//     botón etiquetado F3 en el mando físico. F1 y F3 están libres.
//   · ficha 41: la fábrica también escribe el LED → hay que refrescarlo cada
//     250 ms para mantener el color.
//   · ficha 25: NO cerrar el asistente de fábrica — se perdería el audio.
//
// Compilar en la Jetson:
//   g++ -std=c++17 -O2 ptt_mando.cpp -o ~/robot_tools/ptt_mando \
//       -I$HOME/sdk_arm/include -I$HOME/sdk_arm/thirdparty/include \
//       -I$HOME/sdk_arm/thirdparty/include/ddscxx \
//       -L$HOME/sdk_arm/thirdparty/lib/aarch64 \
//       $HOME/sdk_arm/lib/aarch64/libunitree_sdk2.a -lddsc -lddscxx -lpthread
//
// Uso:  ptt_mando [interfaz] [fluido]
//         ptt_mando eth0            arranca en reposo
//         ptt_mando eth0 fluido     arranca ya escuchando (recomendado)
//
//   F1 mantenido = push-to-talk    ·    F3 pulsado = alterna modo fluido

#include <unitree/robot/channel/channel_subscriber.hpp>
#include <unitree/idl/hg/LowState_.hpp>
#include <unitree/robot/g1/audio/g1_audio_client.hpp>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>

#define TOPIC_LOWSTATE "rt/lowstate"

// ⚠️ El G1 usa unitree_hg, no unitree_go.
union KeySwitch {
  struct {
    uint8_t R1 : 1, L1 : 1, start : 1, select : 1;
    uint8_t R2 : 1, L2 : 1, F1 : 1, F2 : 1;
    uint8_t A : 1, B : 1, X : 1, Y : 1;
    uint8_t up : 1, right : 1, down : 1, left : 1;
  } b;
  uint16_t value;
};
struct MandoRaw {
  uint8_t head[2];
  KeySwitch btn;
  float lx, rx, ry, L2, ly;
  uint8_t idle[16];
};

// Máscaras. OJO con la etiqueta física (ficha 40).
constexpr uint16_t BIT_F1 = 0x0040;   // etiqueta F1
constexpr uint16_t BIT_F3 = 0x0080;   // ⚠️ el protocolo lo llama F2

std::atomic<bool> g_hablando{false};   // F1 mantenido
std::atomic<bool> g_fluido{false};     // modo continuo (lo alterna F3)
std::atomic<bool> g_prev_f1{false};
std::atomic<bool> g_acorde{false};
std::atomic<bool> g_f3_habilitado{true};
std::atomic<bool> g_prev_f3{false};
std::atomic<int>  g_mensajes{0};
std::atomic<long> g_t_pulsacion{0};

long ahora_ms()
{
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

void Manejar(const void* msg)
{
    auto* st = (const unitree_hg::msg::dds_::LowState_*)msg;
    MandoRaw m{};
    std::memcpy(&m, st->wireless_remote().data(), 40);
    g_mensajes++;

    // ── F1+F3: EL ACORDE del parte médico (M6.3) ──
    bool f1 = (m.btn.value & BIT_F1) != 0;
    bool f3_ya = (m.btn.value & BIT_F3) != 0;
    if (f1 && f3_ya && !g_acorde.load()) {
        g_acorde = true;
        printf("PARTE_MEDICO\n"); fflush(stdout);
    }
    if (!f1 && !f3_ya && g_acorde.load()) {
        g_acorde = false;                 // el acorde termina al soltar AMBOS
        g_prev_f1 = false;                // sin colas de eventos sueltos
        g_prev_f3 = false;
        return;
    }
    if (g_acorde.load()) return;          // durante el acorde, nada individual

    // ── F1: push-to-talk mientras se mantiene ──
    bool f1_antes = g_prev_f1.exchange(f1);
    if (f1 && !f1_antes) {
        g_t_pulsacion = ahora_ms();
        g_hablando = true;
        printf("HABLA_INICIO\n"); fflush(stdout);
    } else if (!f1 && f1_antes) {
        g_hablando = false;
        printf("HABLA_FIN %ld\n", ahora_ms() - g_t_pulsacion.load()); fflush(stdout);
    }

    // ── F3: alterna el modo fluido (se actúa al SOLTAR, para no repetir) ──
    if (!g_f3_habilitado.load()) return;   // F3 desactivado (ficha 151)
    bool f3 = f3_ya;
    bool f3_antes = g_prev_f3.exchange(f3);
    if (!f3 && f3_antes) {
        bool nuevo = !g_fluido.load();
        g_fluido = nuevo;
        printf(nuevo ? "FLUIDO_ON\n" : "FLUIDO_OFF\n"); fflush(stdout);
    }
}

int main(int argc, char** argv)
{
    std::string interfaz = (argc > 1) ? argv[1] : "eth0";
    bool arrancar_fluido = (argc > 2 && std::string(argv[2]) == "fluido");
    if (argc > 2 && std::string(argv[2]) == "sinfluido") g_f3_habilitado = false;

    unitree::robot::ChannelFactory::Instance()->Init(0, interfaz);

    unitree::robot::g1::AudioClient led;
    led.SetTimeout(5.0f);
    led.Init();

    unitree::robot::ChannelSubscriberPtr<unitree_hg::msg::dds_::LowState_> sub(
        new unitree::robot::ChannelSubscriber<unitree_hg::msg::dds_::LowState_>(TOPIC_LOWSTATE));
    sub->InitChannel(Manejar, 1);

    // Espera a recibir estado antes de declararse listo
    for (int i = 0; i < 50 && g_mensajes == 0; ++i)
        std::this_thread::sleep_for(std::chrono::milliseconds(100));

    if (g_mensajes == 0) {
        printf("ERROR no llega rt/lowstate por '%s'\n", interfaz.c_str());
        fflush(stdout);
        return 1;
    }
    if (arrancar_fluido) { g_fluido = true; }
    printf("LISTO%s\n", arrancar_fluido ? " fluido" : "");
    fflush(stdout);

    // ── Bucle del LED (solo controla la LÍNEA DE LOS OJOS, ficha 41) ──
    // Hay que refrescar cada 250 ms para ganarle la disputa a la fábrica.
    //   push-to-talk  -> verde FIJO
    //   fluido        -> verde con RESPIRACIÓN (brillo variable)
    //   reposo        -> apagado
    int fase = 0;
    bool ultimo_activo = false;
    while (true) {
        bool hablando = g_hablando.load();
        bool fluido   = g_fluido.load();

        if (hablando) {
            led.LedControl(0, 255, 0);                    // verde pleno
        } else if (fluido) {
            // respiración: ciclo de ~2 s (8 pasos de 250 ms)
            static const uint8_t curva[8] = {40, 90, 150, 210, 255, 210, 150, 90};
            led.LedControl(0, curva[fase % 8], 0);
            fase++;
        } else if (ultimo_activo) {
            led.LedControl(0, 0, 0);                       // apagar al salir
        }
        ultimo_activo = hablando || fluido;
        std::this_thread::sleep_for(std::chrono::milliseconds(250));
    }
}

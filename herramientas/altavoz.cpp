// altavoz — el DEMONIO del altavoz del robot (M2, el habla)
//
// Evolución de hablar_robot (receta verificada, fichas 39/44/90/91): en vez de
// reproducir UN WAV, vive en marcha y recibe PCM por stdin en streaming — la
// pieza que hace posible decir() en vivo, callar() instantáneo y el flujo
// perpetuo (hipótesis contra el ~1 s de arranque de PlayStream, ficha 91).
//
// ✅ Solo audio. NO mueve el robot.
//
// Protocolo por stdin (binario, tramas):  [tipo:1 byte][longitud:4 bytes LE][carga]
//   'A' + PCM     audio a reproducir (16 kHz · mono · 16 bits, cualquier tamaño)
//   'C' + 0       CALLAR: vacía la cola y PlayStop — corte a mitad de palabra
//   'P' + 0|1     flujo perpetuo apagado/encendido (1 byte de carga)
//   'Q' + 0       terminar (PlayStop + salida limpia)
//
// Eventos por stdout (una línea por evento, para cronometrar desde Python):
//   LISTO | PRIMER_TROZO <ms_epoch> | CALLADO <ms_epoch> | COLA_VACIA | ADIOS
//
// Uso: altavoz [interfaz=eth0] [perpetuo=0|1] [app_name=viernes]
//
// Trampas heredadas (COMPILAR.md): el cliente se crea DESPUÉS de
// ChannelFactory::Init · ret=0 no significa ejecutado · PlayStop(app_name).

#include <unitree/robot/g1/audio/g1_audio_client.hpp>
#include <unitree/common/time/time_tool.hpp>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <thread>
#include <unistd.h>
#include <vector>

using reloj = std::chrono::steady_clock;

static std::deque<uint8_t> cola;            // PCM pendiente de enviar
static std::mutex candado;
static std::atomic<bool> vivir{true};
static std::atomic<bool> perpetuo{false};
static std::atomic<bool> pedir_corte{false};

static long ms_epoch()
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

static bool leer_exacto(void* destino, size_t n)
{
    auto* p = static_cast<uint8_t*>(destino);
    size_t hecho = 0;
    while (hecho < n) {
        ssize_t r = read(STDIN_FILENO, p + hecho, n - hecho);
        if (r <= 0) return false;
        hecho += static_cast<size_t>(r);
    }
    return true;
}

// Hilo lector: stdin → cola / órdenes
static void lector()
{
    while (vivir) {
        uint8_t tipo = 0;
        uint32_t largo = 0;
        if (!leer_exacto(&tipo, 1) || !leer_exacto(&largo, 4)) break;   // stdin cerrado
        std::vector<uint8_t> carga(largo);
        if (largo && !leer_exacto(carga.data(), largo)) break;

        if (tipo == 'A') {
            std::lock_guard<std::mutex> g(candado);
            cola.insert(cola.end(), carga.begin(), carga.end());
        } else if (tipo == 'C') {
            { std::lock_guard<std::mutex> g(candado); cola.clear(); }
            pedir_corte = true;
        } else if (tipo == 'P') {
            perpetuo = largo && carga[0];
        } else if (tipo == 'Q') {
            break;
        }
    }
    vivir = false;
}

int main(int argc, char** argv)
{
    std::string ifaz = (argc > 1) ? argv[1] : "eth0";
    perpetuo = (argc > 2) && argv[2][0] == '1';
    std::string app = (argc > 3) ? argv[3] : "viernes";

    unitree::robot::ChannelFactory::Instance()->Init(0, ifaz.c_str());
    unitree::robot::g1::AudioClient cli;
    cli.SetTimeout(5.0f);
    cli.Init();

    std::string sid = std::to_string(unitree::common::GetCurrentTimeMillisecond());
    printf("LISTO\n"); fflush(stdout);

    std::thread hilo_lector(lector);

    // El emisor: cada TIC saca de la cola lo que el ritmo real permita.
    // Ritmo: 16 kHz · 16 bits = 32000 B/s. Se tolera un ADELANTO acotado
    // (el servicio ya guarda ~1 s propio); PlayStop corta igual (ficha 90).
    const int    TIC_MS   = 50;
    const size_t TROZO    = 8000;      // 250 ms por envío
    const double B_POR_S  = 32000.0;
    const double ADELANTO = 64000.0;   // 2 s de colchón para AUDIO REAL
    const double MARGEN_SILENCIO = 8000.0;   // el silencio del flujo perpetuo va
                                             // PEGADO al reloj (250 ms): si se
                                             // adelantara, la frase real haría
                                             // cola detrás de él en el robot

    auto t0 = reloj::now();
    double enviados = 0;
    bool sono_primero = false;
    bool cola_avisada = true;

    while (vivir) {
        if (pedir_corte.exchange(false)) {
            cli.PlayStop(app);                     // corta EN 1-2 ms (ficha 90)
            sid = std::to_string(unitree::common::GetCurrentTimeMillisecond());
            t0 = reloj::now(); enviados = 0;       // el ritmo arranca de cero
            sono_primero = false;
            printf("CALLADO %ld\n", ms_epoch()); fflush(stdout);
        }

        double pasados = std::chrono::duration<double>(reloj::now() - t0).count();

        while (true) {
            double atraso = pasados * B_POR_S - enviados;   // >0: vamos por detrás del reloj
            std::vector<uint8_t> trozo;
            {
                std::lock_guard<std::mutex> g(candado);
                size_t n = std::min(TROZO, cola.size());
                if (n && atraso > -ADELANTO) {
                    trozo.assign(cola.begin(), cola.begin() + n);
                    cola.erase(cola.begin(), cola.begin() + n);
                }
            }
            if (trozo.empty()) {
                if (!cola_avisada) { printf("COLA_VACIA\n"); fflush(stdout); cola_avisada = true; }
                if (!perpetuo || atraso <= -MARGEN_SILENCIO) break;
                trozo.assign(TROZO, 0);            // perpetuo: silencio PEGADO al reloj
            } else if (cola_avisada) {
                cola_avisada = false;
            }
            if (!sono_primero) {
                sono_primero = true;
                printf("PRIMER_TROZO %ld\n", ms_epoch()); fflush(stdout);
            }
            cli.PlayStream(app, sid, trozo);
            enviados += trozo.size();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(TIC_MS));
    }

    cli.PlayStop(app);
    printf("ADIOS\n"); fflush(stdout);
    if (hilo_lector.joinable()) hilo_lector.join();
    return 0;
}

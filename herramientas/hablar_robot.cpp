// hablar_robot — reproduce un WAV por el ALTAVOZ DEL ROBOT (PlayStream)
//
// Si esto funciona, el Bluetooth deja de ser necesario (ficha 39).
// ✅ Solo reproduce audio. NO mueve el robot.
//
// Requiere WAV: 16 kHz, mono, 16 bits.
// Uso: hablar_robot <fichero.wav> [interfaz]

#include <unitree/robot/g1/audio/g1_audio_client.hpp>
#include <unitree/common/time/time_tool.hpp>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

// Lector WAV mínimo: busca el chunk 'data' y devuelve el PCM
std::vector<uint8_t> leer_wav(const std::string& ruta, int& fs, int& canales, int& bits)
{
    std::vector<uint8_t> pcm;
    std::ifstream f(ruta, std::ios::binary);
    if (!f) { printf("❌ no se puede abrir %s\n", ruta.c_str()); return pcm; }
    char id[5] = {0};
    f.read(id, 4);                       // "RIFF"
    f.seekg(8, std::ios::beg);
    f.read(id, 4);                       // "WAVE"
    while (f) {
        char cid[5] = {0}; uint32_t csz = 0;
        f.read(cid, 4);
        f.read(reinterpret_cast<char*>(&csz), 4);
        if (!f) break;
        if (!std::strncmp(cid, "fmt ", 4)) {
            std::vector<char> fmt(csz);
            f.read(fmt.data(), csz);
            canales = *reinterpret_cast<uint16_t*>(&fmt[2]);
            fs      = *reinterpret_cast<uint32_t*>(&fmt[4]);
            bits    = *reinterpret_cast<uint16_t*>(&fmt[14]);
        } else if (!std::strncmp(cid, "data", 4)) {
            pcm.resize(csz);
            f.read(reinterpret_cast<char*>(pcm.data()), csz);
            break;
        } else {
            f.seekg(csz, std::ios::cur);
        }
    }
    return pcm;
}

int main(int argc, char** argv)
{
    if (argc < 2) { printf("uso: hablar_robot <fichero.wav> [interfaz]\n"); return 1; }
    std::string wav = argv[1];
    std::string ifaz = (argc > 2) ? argv[2] : "eth0";

    int fs = 0, canales = 0, bits = 0;
    auto pcm = leer_wav(wav, fs, canales, bits);
    printf("WAV: %d Hz · %d canal(es) · %d bits · %zu bytes (%.1f s)\n",
           fs, canales, bits, pcm.size(), pcm.size() / (double)(fs * canales * bits / 8));
    if (pcm.empty()) return 1;
    if (fs != 16000 || canales != 1 || bits != 16) {
        printf("❌ Formato incorrecto. PlayStream exige 16000 Hz, mono, 16 bits.\n");
        return 1;
    }

    unitree::robot::ChannelFactory::Instance()->Init(0, ifaz);
    unitree::robot::g1::AudioClient cli;
    cli.SetTimeout(15.0f);
    cli.Init();

    uint8_t vol = 0;
    if (cli.GetVolume(vol) == 0) printf("Volumen actual del robot: %d\n", vol);

    const size_t CHUNK = 96000;                 // 3 s, como el ejemplo oficial
    std::string sid = std::to_string(unitree::common::GetCurrentTimeMillisecond());
    printf("\n▶️  Enviando por PlayStream (stream_id=%s)...\n", sid.c_str());

    size_t off = 0; int n = 0, errores = 0;
    while (off < pcm.size()) {
        size_t sz = std::min(CHUNK, pcm.size() - off);
        std::vector<uint8_t> trozo(pcm.begin() + off, pcm.begin() + off + sz);
        int32_t r = cli.PlayStream("viernes", sid, trozo);
        printf("   trozo %d · %6zu bytes · ret=%d %s\n", ++n, sz, r, r ? "❌" : "✅");
        fflush(stdout);
        if (r) errores++;
        off += sz;
        std::this_thread::sleep_for(std::chrono::seconds(1));
    }

    // 🔴 CRÍTICO: el envío termina mucho antes que la reproducción.
    // Los trozos son de 3 s pero se mandan cada 1 s, así que al acabar el bucle
    // quedan segundos de audio por sonar. Llamar a PlayStop aquí LO CORTA.
    double dur = pcm.size() / (double)(16000 * 2);
    double enviado = n * 1.0;
    double resto = dur - enviado + 1.0;          // +1 de margen
    if (resto > 0) {
        printf("\n⏳ Audio de %.1f s, enviado en %.0f s -> esperando %.1f s a que termine...\n",
               dur, enviado, resto);
        fflush(stdout);
        std::this_thread::sleep_for(std::chrono::milliseconds((int)(resto * 1000)));
    }
    int32_t r1 = cli.PlayStop(sid);
    printf("PlayStop(stream_id)=%d\n", r1);
    printf("\n%s\n", errores ? "⚠️  Hubo errores en el envío"
                             : "✅ Todos los trozos aceptados por el servicio");
    return 0;
}

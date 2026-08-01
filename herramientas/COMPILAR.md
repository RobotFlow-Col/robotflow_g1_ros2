# Compilar las herramientas C++ en la Jetson

Receta verificada (SDK en `~/sdk_arm`):

```bash
cd ~/sdk_arm && g++ -std=c++17 -O2 <fuente>.cpp \
    -Iinclude -Ithirdparty/include -Ithirdparty/include/ddscxx \
    -Lthirdparty/lib/aarch64 lib/aarch64/libunitree_sdk2.a \
    -lddsc -lddscxx -lpthread -o ~/robot_tools/<nombre>
export LD_LIBRARY_PATH=~/sdk_arm/thirdparty/lib/aarch64   # para ejecutar
```

⚠️ Trampas conocidas: los clientes (Loco/Audio/ArmAction) se crean DESPUÉS de
`ChannelFactory::Init` · `ret=0` no significa ejecutado · `PlayStop(app_name)`, no stream_id.

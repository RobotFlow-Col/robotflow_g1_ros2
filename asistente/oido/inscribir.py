#!/usr/bin/env python3
"""Inscribir una voz: captura N segundos del micrófono del robot y guarda la huella.

Uso:  inscribir.py <nombre> [segundos=8]     ·  inscribir.py --lista  ·  --olvidar <nombre>
(En producción, la RONDA del modo reunión hace esto conversando — ficha 74.)
"""
import socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from asistente.config import cargar
from asistente.oido.identidad import Identidad

cfg = cargar()
ident = Identidad(str(cfg.oido.identidad.modelo), str(cfg.oido.identidad.huellas),
                  float(cfg.oido.identidad.umbral), int(cfg.oido.tasa_hz))

if "--lista" in sys.argv:
    print("voces conocidas:", ", ".join(ident.conocidos) or "(ninguna)")
    sys.exit(0)
if "--olvidar" in sys.argv:
    nombre = sys.argv[sys.argv.index("--olvidar") + 1]
    print("olvidada" if ident.olvidar(nombre) else "no existía", "·", nombre)
    sys.exit(0)

nombre = sys.argv[1]
segundos = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("", int(cfg.red.multicast_puerto)))
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
             struct.pack("4s4s", socket.inet_aton(str(cfg.red.multicast_audio)),
                         socket.inet_aton(str(cfg.red.jetson_ip))))
s.settimeout(3)
print(f"🎙️  GRABANDO {segundos:.0f} s — habla con naturalidad, cerca del robot...")
trozos, t0 = [], time.time()
try:
    while time.time() - t0 < segundos:
        trozos.append(s.recvfrom(8192)[0])
except socket.timeout:
    pass
pcm = b"".join(trozos)
print(f"   {len(pcm)//32000} s capturados · calculando la huella...")
if ident.inscribir(nombre, pcm):
    print(f"✅ «{nombre}» inscrito · voces conocidas: {', '.join(ident.conocidos)}")
else:
    print("❌ audio insuficiente para una huella fiable — repite hablando más")

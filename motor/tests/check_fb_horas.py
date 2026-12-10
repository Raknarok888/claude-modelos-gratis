#!/usr/bin/env python3
"""fb.py apunta las horas de freebuff que lee en ~/.freebuff/horas.json (FB_HORAS en pruebas) para que el panel de
/modelos las enseñe sin abrir freebuff: horas, cuándo (ms) y la hora en llano. Sin horas no escribe nada.
Sin red. Imprime COMPROBADOS n; falla con assert."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "freebuff"))
carpeta = Path(tempfile.mkdtemp(prefix="fb_horas_"))
os.environ["FB_HORAS"] = str(carpeta / "horas.json")
import fb  # noqa: E402

n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


archivo = carpeta / "horas.json"
fb.apuntar_horas(None)
ok(not archivo.exists(), "sin horas leídas no se escribe nada")

antes = time.time() * 1000
fb.apuntar_horas(3.5)
d = json.loads(archivo.read_text(encoding="utf-8"))
ok(d["horas"] == 3.5, f"horas apuntadas: {d}")
ok(antes - 1000 <= d["leido"] <= time.time() * 1000 + 1000, "leido en ms desde 1970")
ok(len(d["hora"]) == 11 and d["hora"][2] == "-" and d["hora"][5] == " ", f"hora en llano «dd-mm HH:MM»: {d['hora']}")

fb.apuntar_horas(0)
ok(json.loads(archivo.read_text(encoding="utf-8"))["horas"] == 0, "0 horas también se apunta (y pisa lo anterior)")

fuente = (RAIZ / "freebuff" / "fb.py").read_text(encoding="utf-8")
ok(fuente.count("apuntar_horas(") >= 3, "se apunta al leer las horas en estado y al empezar un trabajo")

print(f"COMPROBADOS {n}")

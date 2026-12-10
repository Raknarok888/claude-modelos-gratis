#!/usr/bin/env python3
"""C2: freebuff real, oculto, hace una tarea de punta a punta: `fb.py lanzar` con Nemotron 3.5 Lightning (no gasta
horas) en una carpeta nueva, bucle de `fb.py esperar` hasta `hecho` (máx. 5 min), el archivo existe con su texto,
el progreso no lleva anuncios, la sesión queda cerrada y el proceso servidor ya no vive. Sin ventana: el servidor
se lanza con CREATE_NO_WINDOW y la pantalla es una ConPTY oculta. Imprime COMPROBADOS n; falla con assert."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FB = RAIZ / "freebuff" / "fb.py"
sys.path.insert(0, str(RAIZ / "freebuff"))
import fb  # noqa: E402

n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


def correr(*args, timeout=600):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, str(FB), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


# --- sin ventana (en el código)
fuente = FB.read_text(encoding="utf-8")
ok(fb.FLAGS_SERVIDOR & 0x08000000, "el servidor lleva CREATE_NO_WINDOW")
ok(fb.FLAGS_SERVIDOR & 0x00000008 and fb.FLAGS_SERVIDOR & 0x00000200, "DETACHED_PROCESS y CREATE_NEW_PROCESS_GROUP")
ok("creationflags=FLAGS_SERVIDOR" in fuente and "CREATE_NEW_CONSOLE" not in fuente, "Popen con esos flags")
ok("PtyProcess.spawn" in fuente, "la pantalla es una ConPTY (pywinpty), no una consola visible")

# --- tarea real
cwd = tempfile.mkdtemp(prefix="fb_vivo_")
rc, out, err = correr("lanzar", "--cwd", cwd, "--texto", "crea vivo.txt con el texto OK-FB",
                      "--modelo", "Nemotron 3.5 Lightning", timeout=60)
ok(rc == 0, f"lanzar falló: {out} {err}")
tid = out.strip().splitlines()[-1].strip()
dirt = fb.dir_trabajos() / tid
ok(dirt.is_dir(), f"carpeta del trabajo {dirt}")
print("trabajo", tid, "en", cwd)

t0 = time.time()
estado = "trabajando"
salida = ""
while time.time() - t0 < 300:
    rc, out, err = correr("esperar", tid, "--max-s", "60", timeout=120)
    salida += out
    sys.stdout.write(out)
    ultimas = [l for l in out.splitlines() if l.startswith("ESTADO: ")]
    ok(ultimas, f"esperar sin línea ESTADO: {out[-500:]} {err[-500:]}")
    estado = ultimas[-1].split(":", 1)[1].strip()
    if estado != "trabajando":
        break
ok(estado == "hecho", f"estado final {estado}")

archivo = Path(cwd) / "vivo.txt"
ok(archivo.is_file(), "vivo.txt creado")
ok(archivo.read_text(encoding="utf-8", errors="replace").strip() == "OK-FB", "contenido OK-FB")

prog = (dirt / "progreso.log").read_text(encoding="utf-8")
ok(prog.strip(), "progreso.log no vacío")
ok("Ad [Report" not in prog and "greptile" not in prog.lower(), "progreso sin anuncios")
ok("Ad [Report" not in salida, "lo que imprime esperar tampoco lleva anuncios")

est = json.loads((dirt / "estado.json").read_text(encoding="utf-8"))
ok(est["estado"] == "hecho" and est["modelo"] == "Nemotron 3.5 Lightning", f"estado.json {est}")
pantalla = (dirt / "pantalla.txt").read_text(encoding="utf-8")
ok(est.get("sesion_cerrada") is True or "Ending session" in pantalla, "sesión cerrada")

pid = est["servidor_pid"]
for _ in range(30):
    if not fb.pid_vivo(pid):
        break
    time.sleep(1)
ok(not fb.pid_vivo(pid), f"el servidor {pid} sigue vivo")
if est.get("freebuff_pid"):
    ok(not fb.pid_vivo(est["freebuff_pid"]), "freebuff cerrado")

print("COMPROBADOS", n)

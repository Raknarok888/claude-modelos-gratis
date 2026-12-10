#!/usr/bin/env python3
"""Test para el subcomando `hacer`."""
import argparse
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


# (a) hacer --help sale con código 0 y muestra --max-s
rc, out, err = correr("hacer", "--help")
ok(rc == 0, f"hacer --help rc={rc} out={out} err={err}")
ok("--max-s" in out, f"hacer --help debe mostrar --max-s: {out}")


# (b) función del punto 2 con repo git temporal
tmpdir = tempfile.mkdtemp(prefix="fb_rapido_git_")
cwd_repo = Path(tmpdir)
subprocess.run(["git", "init"], cwd=str(cwd_repo), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
archivo_libre = cwd_repo / ".free" / "tarea.md"
archivo_libre.parent.mkdir(parents=True, exist_ok=True)
archivo_libre.write_text("test", encoding="utf-8")
# llamar dos veces
fb._asegurar_exclude_free(cwd_repo, str(archivo_libre))
fb._asegurar_exclude_free(cwd_repo, str(archivo_libre))
exclude_path = cwd_repo / ".git" / "info" / "exclude"
ok(exclude_path.exists(), "exclude debe existir")
contenido = exclude_path.read_text(encoding="utf-8")
ok(contenido.count(".free/") == 1, f".free/ debe aparecer una sola vez: {contenido}")


# (c) prueba real con max-s 90: lanza el freebuff real sin --consola (puede gastar horas); solo con FB_VIVO=1
if os.environ.get("FB_VIVO") != "1":
    print("paso (c) vivo SALTADO (freebuff real, puede gastar horas): pon FB_VIVO=1 para correrlo")
    print("COMPROBADOS", n)
    sys.exit(0)
cwd_repo2 = Path(tempfile.mkdtemp(prefix="fb_rapido_git2_"))
subprocess.run(["git", "init"], cwd=str(cwd_repo2), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
t0 = time.time()
rc, out, err = correr("hacer", "--cwd", str(cwd_repo2), "--modelo", "Nemotron 3.5 Lightning",
                      "--texto", "Crea r.txt con el texto R-OK y nada mas", timeout=120)
elapsed = time.time() - t0
ok(elapsed <= 40, f"debe tardar <= 40s, tardó {elapsed}")
rpath = cwd_repo2 / "r.txt"
ok(rpath.is_file(), f"r.txt debe existir en {cwd_repo2}, out={out} err={err}")
ok(rpath.read_text(encoding="utf-8", errors="replace").strip() == "R-OK", f"contenido incorrecto: {rpath.read_text()}")
ok("ESTADO: hecho" in out, f"debe contener ESTADO: hecho: {out}")
ok("r.txt" in out, f"debe mostrar git status con r.txt: {out}")

print("COMPROBADOS", n)

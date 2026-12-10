#!/usr/bin/env python3
"""Con PYTHONUTF8=1 un subprocess que lee texto sin errors= muere en _readerthread con UnicodeDecodeError (byte 0xa2).
Comprueba (1) que el fallo existe con esa forma de llamada y (2) que ningun subprocess de fb.py, oc.py y reparar.py
lee texto sin errors=."""
import ast
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


HIJO = "import sys; sys.stdout.buffer.write(b'git: \\xa2 raro\\n')"
env = dict(os.environ, PYTHONUTF8="1")
env.pop("PYTHONIOENCODING", None)
code = ("import subprocess,sys\n"
        "r = subprocess.run([sys.executable, '-c', %r], capture_output=True, %s)\n"
        "print(repr(r.stdout))\n")
mala = subprocess.run([sys.executable, "-c", code % (HIJO, "text=True")], capture_output=True, env=env)
ok(b"UnicodeDecodeError" in mala.stderr, "reproduccion: text=True sin errors= debe morir con UnicodeDecodeError")
buena = subprocess.run([sys.executable, "-c", code % (HIJO, "text=True, encoding='utf-8', errors='replace'")],
                       capture_output=True, env=env)
ok(buena.returncode == 0 and b"UnicodeDecodeError" not in buena.stderr and "\ufffd".encode() in buena.stdout.replace(b"\\ufffd", "\ufffd".encode()),
   f"con errors='replace' no muere: {buena.stderr[-200:]}")

LLAMADAS = {"run", "Popen", "check_output", "check_call", "call"}
for rel in ("freebuff/fb.py", "opencode/oc.py", "freebuff/reparar.py"):
    arbol = ast.parse((RAIZ / rel).read_text(encoding="utf-8"))
    for nodo in ast.walk(arbol):
        if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr in LLAMADAS
                and isinstance(nodo.func.value, ast.Name) and nodo.func.value.id == "subprocess"):
            continue
        kw = {k.arg: k.value for k in nodo.keywords if k.arg}
        texto = any(isinstance(kw.get(k), ast.Constant) and kw[k].value is True for k in ("text", "universal_newlines")) \
            or "encoding" in kw or "errors" in kw
        if texto:
            ok("errors" in kw, f"{rel}:{nodo.lineno}: subprocess lee texto sin errors=")
        else:
            n += 1  # lee bytes: no hay decodificacion en el hilo lector

print("COMPROBADOS", n)

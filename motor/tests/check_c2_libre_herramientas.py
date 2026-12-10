#!/usr/bin/env python3
"""C2: en modo libre, un claude -p ligero (--bare) vía el router completa una tarea con herramienta
real (lee un archivo con un código aleatorio y lo devuelve) usando un modelo gratis no-Anthropic.

Imprime COMPROBADOS n y falla con assert si algo no se cumple. No gasta créditos de Anthropic:
todo el tráfico va al router en modo libre. Usa un HOME temporal, no toca ~/.modelos-libres.
"""
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ROUTER = RAIZ / "router" / "router.py"


def puerto_libre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def esperar(url: str, seg: int = 20) -> dict:
    t0 = time.time()
    while time.time() - t0 < seg:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(0.3)
    raise AssertionError("el router no arrancó: " + url)


def main() -> None:
    comprobados = 0
    claude = shutil.which("claude")
    assert claude, "no encuentro claude en el PATH"

    tmp = Path(tempfile.mkdtemp(prefix="ml_c2_"))
    home = tmp / "home"
    trabajo = tmp / "trabajo"
    home.mkdir()
    trabajo.mkdir()
    token = "T-" + secrets.token_hex(6)
    (trabajo / "token.txt").write_text(token, encoding="utf-8")

    puerto = puerto_libre()
    env = dict(os.environ, MODELOS_LIBRES_HOME=str(home))
    router = subprocess.Popen([sys.executable, str(ROUTER), "--puerto", str(puerto), "--modo", "libre"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        estado = esperar(f"http://127.0.0.1:{puerto}/_libre/salud")
        assert estado["modo"] == "libre", estado
        comprobados += 1

        env2 = dict(env, ANTHROPIC_BASE_URL=f"http://127.0.0.1:{puerto}", ANTHROPIC_API_KEY="local")
        env2.pop("ANTHROPIC_AUTH_TOKEN", None)
        r = subprocess.run(
            [claude, "-p", "Lee el archivo token.txt de la carpeta actual y responde solo con su contenido exacto, sin nada más.",
             "--bare", "--model", "sonnet", "--allowedTools", "Read", "--no-session-persistence", "--max-turns", "8"],
            cwd=trabajo, env=env2, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        salida = (r.stdout or "") + (r.stderr or "")
        assert token in (r.stdout or ""), f"el código {token} no está en la salida: {salida[-500:]!r}"
        comprobados += 1

        ruta_log = home / "peticiones.jsonl"
        assert ruta_log.exists(), "el router no registró peticiones"
        log = [json.loads(x) for x in ruta_log.read_text(encoding="utf-8").splitlines() if x.strip()]
        servidas = [e for e in log if e.get("status") == 200 and e.get("destino") not in (None, "anthropic")]
        assert servidas, f"ninguna petición la sirvió un modelo libre: {log[-3:]}"
        assert not [e for e in log if e.get("destino") == "anthropic"], "salió tráfico a Anthropic"
        comprobados += 1
        # herramienta de verdad: al menos la pregunta y la vuelta con el resultado de Read
        assert len([e for e in servidas if e.get("nivel")]) >= 2, f"menos de 2 peticiones servidas: {servidas}"
        comprobados += 1

        print("modelos que sirvieron:", sorted({e["destino"] for e in servidas}))
        print("peticiones:", len(log), "| con reintentos:", [e["intentos"] for e in log if e.get("intentos")])
        print(f"COMPROBADOS {comprobados}")
    finally:
        router.terminate()
        try:
            router.wait(timeout=5)
        except Exception:
            router.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

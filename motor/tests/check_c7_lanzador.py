#!/usr/bin/env python3
"""C7: el lanzador claude-libre arranca el router y claude en perfil ligero, y la petición principal mide
como máximo 30000 tokens estimados. Después el lanzador para el router por su PID.

Usa los modelos gratis reales (un par de peticiones mínimas). Imprime COMPROBADOS n; falla con assert."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import util

RAIZ = util.RAIZ
LANZADOR = RAIZ / "lanzador" / "claude_libre.py"


def vivo(puerto: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/_libre/salud", timeout=1.5):
            return True
    except Exception:
        return False


def main() -> None:
    n = 0
    tmp = Path(tempfile.mkdtemp(prefix="ml_c7_"))
    home = tmp / "home"
    trabajo = tmp / "trabajo"
    home.mkdir()
    trabajo.mkdir()
    puerto = util.puerto_libre()
    env = dict(os.environ, MODELOS_LIBRES_HOME=str(home), MODELOS_LIBRES_PUERTO=str(puerto))
    for k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(k, None)
    pid = None
    try:
        r = subprocess.run([sys.executable, str(LANZADOR), "-p", "Responde solo con la palabra OK.",
                            "--no-session-persistence", "--max-turns", "2"],
                           cwd=trabajo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
        salida = (r.stdout or "") + (r.stderr or "")
        assert "OK" in (r.stdout or ""), f"sin OK en la salida: {salida[-500:]!r}"
        n += 1

        assert vivo(puerto), "el lanzador no dejó el router vivo"
        pid = int((home / "router.pid").read_text(encoding="utf-8").strip())
        n += 1

        log = [json.loads(x) for x in (home / "peticiones.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        servidas = [e for e in log if e.get("status") == 200 and e.get("destino") not in (None, "anthropic")]
        assert servidas, f"nada lo sirvió un modelo libre: {log[-3:]}"
        assert not [e for e in log if e.get("destino") == "anthropic"], "salió tráfico a Anthropic"
        n += 1

        mayor = max(e.get("est_tokens") or 0 for e in servidas)
        assert 0 < mayor <= 30000, f"la petición principal mide {mayor} tokens estimados (máximo 30000)"
        n += 1
        print(f"petición principal: ~{mayor} tokens estimados · sirvió: {sorted({e['destino'] for e in servidas})}")

        # /modelos funciona dentro de claude-libre, con la orden exacta que construye el lanzador (una versión apagaba
        # los comandos con barra y salía «Unknown command: /modelos»). Sin herramientas: si el comando no se
        # reconociera, el modelo no podría tocar nada.
        s = subprocess.run([sys.executable, str(LANZADOR), "-p", "/modelos estado", "--tools", "",
                            "--no-session-persistence", "--max-turns", "1"],
                           cwd=trabajo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
        sal = (s.stdout or "") + (s.stderr or "")
        assert "Unknown command" not in sal, f"/modelos no existe dentro de claude-libre:\n{sal[-800:]}"
        assert "Modo general del router" in sal or "no está en marcha" in sal, f"/modelos estado no contestó:\n{sal[-800:]}"
        n += 1

        e = subprocess.run([sys.executable, str(LANZADOR), "--estado"], env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        # la sesión de claude-libre va fijada en libre y no toca el modo general del router
        assert "Router vivo" in e.stdout and "modo general anthropic" in e.stdout, e.stdout
        n += 1

        d = subprocess.run([sys.executable, str(LANZADOR), "--detener"], env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        assert "Router parado" in d.stdout, d.stdout + d.stderr
        for _ in range(20):
            if not vivo(puerto):
                break
            time.sleep(0.25)
        assert not vivo(puerto), "el router sigue vivo tras --detener"
        n += 1

        # robustez (probador 18-10): dos routers no comparten puerto, y un puerto que ocupa otro programa
        # ni se toma por el router ni deja routers huérfanos
        puerto2 = util.puerto_libre()
        env2 = dict(env, MODELOS_LIBRES_PUERTO=str(puerto2), MODELOS_LIBRES_HOME=str(home / "h2"))
        r1 = subprocess.Popen([sys.executable, str(util.ROUTER), "--puerto", str(puerto2)], env=env2,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            util.esperar(f"http://127.0.0.1:{puerto2}/_libre/salud")
            r2 = subprocess.run([sys.executable, str(util.ROUTER), "--puerto", str(puerto2)], env=env2,
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            assert r2.returncode == 2 and "ya está en uso" in r2.stderr, (r2.returncode, r2.stderr)
        finally:
            r1.terminate()
            r1.wait(timeout=5)
        n += 1

        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading

        class Falso(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                cuerpo = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

        puerto3 = util.puerto_libre()
        falso = ThreadingHTTPServer(("127.0.0.1", puerto3), Falso)
        threading.Thread(target=falso.serve_forever, daemon=True).start()
        try:
            env3 = dict(env, MODELOS_LIBRES_PUERTO=str(puerto3), MODELOS_LIBRES_HOME=str(home / "h3"))
            r3 = subprocess.run([sys.executable, str(LANZADOR), "--router"], env=env3, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=60)
            assert r3.returncode != 0 and "otro programa" in (r3.stdout + r3.stderr), (r3.returncode, r3.stdout, r3.stderr)
            e3 = subprocess.run([sys.executable, str(LANZADOR), "--estado"], env=env3, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=30)
            assert "otro programa" in e3.stdout, e3.stdout
            assert not (home / "h3" / "router.pid").exists(), "quedó un router huérfano"
        finally:
            falso.shutdown()
            falso.server_close()
        n += 1

        # el atajo de PowerShell pasa entera una tarea de varias líneas y con comillas dobles (el .cmd la cortaba en la
        # primera línea; PowerShell 5.1 rompe las comillas por la línea de órdenes, por eso el atajo las manda en JSON)
        ps = shutil.which("powershell")
        atajo = Path("__HOME__/AppData/Roaming/npm/claude-libre.ps1")
        assert atajo.exists(), "falta el atajo claude-libre.ps1"
        if ps:
            orden = ("$t = \"INICIO`nTom & Jerry dijeron `\"hola, que tal?`\" %USERNAME%`nFIN\"; & '" + str(atajo)
                     + "' --eco-argv -p $t --model sonnet")
            r5 = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=60, env=env)
            argv = json.loads(r5.stdout.strip().splitlines()[-1])
            assert argv == ["-p", "INICIO\nTom & Jerry dijeron \"hola, que tal?\" %USERNAME%\nFIN", "--model", "sonnet"], argv
            n += 1
    finally:
        if pid and vivo(puerto):
            try:
                os.kill(pid, 15)
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

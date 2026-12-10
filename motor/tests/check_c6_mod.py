#!/usr/bin/env python3
"""C6: el mod «modelos» pasa claude plugin validate y claude plugin test, declara el comando /modelos y las
herramientas consultar y agente_libre, y una sesión real de claude con el mod cargado ejecuta
/modelos estado contra un router. La mirada de una persona (si el panel se entiende y se ve bien) la
pone el probador aparte: este comprobador no la sustituye.
Imprime COMPROBADOS n; falla con assert."""
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import util

MOD = Path(os.environ.get("MODELOS_MOD") or (util.RAIZ / "mod" / "modelos"))


def ejecutar(orden, **kw):
    return subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, **kw)


def main() -> None:
    n = 0
    claude = shutil.which("claude")
    assert claude, "no encuentro claude en el PATH"
    assert (MOD / ".claude-plugin" / "plugin.json").exists(), f"falta el mod en {MOD}"
    codigo = (MOD / "hooks" / "register.tsx").read_text(encoding="utf-8")
    for texto in ("name: 'modelos'", "name: 'consultar'", "name: 'agente_libre'", "mcp__modelos__consultar", "mcp__modelos__agente_libre"):
        assert texto in codigo, f"el mod no declara {texto}"
    n += 1

    v = ejecutar([claude, "plugin", "validate", str(MOD)])
    assert v.returncode == 0, f"claude plugin validate falló:\n{(v.stdout + v.stderr)[-1500:]}"
    n += 1

    t = ejecutar([claude, "plugin", "test", str(MOD)])
    assert t.returncode == 0, f"claude plugin test falló:\n{(t.stdout + t.stderr)[-2500:]}"
    n += 1
    resumen = [x for x in (t.stdout + t.stderr).splitlines() if x.strip()][-3:]

    # sesión real con el mod cargado: /modelos estado contra un router en el puerto que usa el mod (8795)
    arrancado = False
    try:
        with urllib.request.urlopen("http://127.0.0.1:8795/_libre/salud", timeout=1.5):
            pass
    except Exception:
        arrancado = True
    tmp = Path(tempfile.mkdtemp(prefix="ml_c6_"))
    proc = None
    try:
        if arrancado:
            env = dict(os.environ, MODELOS_LIBRES_HOME=str(tmp / "home"), MODELOS_LIBRES_PUERTO="8795")
            (tmp / "home").mkdir()
            proc = subprocess.Popen(["python", str(util.RAIZ / "router" / "router.py"), "--puerto", "8795", "--modo", "libre"],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            util.esperar("http://127.0.0.1:8795/_libre/salud")
        env = dict(os.environ, ANTHROPIC_BASE_URL="http://127.0.0.1:8795", ANTHROPIC_AUTH_TOKEN="local")
        env.pop("ANTHROPIC_API_KEY", None)
        # Sin la lista de mods instalados: así se carga el mod de la carpeta del proyecto y no la copia instalada.
        # Sin herramientas: si el comando no se reconociera, el modelo no podría tocar nada (pasó el 18-10).
        env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
        r = ejecutar([claude, "-p", "/modelos estado", "--plugin-dir", str(MOD), "--setting-sources", "local",
                      "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence",
                      "--tools", ""],
                     cwd=tmp, env=env)
        salida = r.stdout + r.stderr
        # El texto pasó de «Modo:» a «Modo general del router:» cuando el probador pidió explicar el modo por tipo de sesión.
        assert "Modo general del router:" in salida and "Difícil (pide opus)" in salida, \
            f"/modelos estado no contestó como se esperaba:\n{salida[-1200:]}"
        assert "another plugin of that name loads first" not in salida, f"se cargó otra copia del mod:\n{salida[-800:]}"
        n += 1
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        time.sleep(0.2)
        shutil.rmtree(tmp, ignore_errors=True)
    print("claude plugin test:", " | ".join(resumen))
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

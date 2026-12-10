#!/usr/bin/env python3
"""C9: en una sesión real de claude-libre, un Agent lanzado con model sonnet llega al nivel medio mientras el
hilo principal usa el nivel difícil. Se ve en el registro del router: peticiones con pedido «sonnet»
servidas por un modelo libre, y peticiones con pedido «opus» del hilo.

Usa los modelos gratis reales (varias peticiones). Un modelo gratis puede no obedecer a la primera: el
comprobador lo intenta hasta 3 veces y dice qué pasó. Imprime COMPROBADOS n; falla con assert."""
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

LANZADOR = util.RAIZ / "lanzador" / "claude_libre.py"
# El mod cerebro elige el modelo del hilo principal según la tarea: una tarea sencilla la baja a haiku (nivel rápido),
# y si ninguna palabra de su tabla encaja lo decide un modelo, sin garantía. «Revisa este plan» encaja por palabra en
# su categoría «pensar» (opus), así que el hilo pide opus siempre y la comprobación no depende de la suerte.
PROMPT = ("Revisa este plan en dos pasos. Primero usa la herramienta Agent una sola vez, con model sonnet, description "
          "'prueba', y como prompt: Responde solo con la palabra LISTO. Después de que el agente conteste, dime en una "
          "frase qué dijo.")
NIVEL_DE = {"opus": "dificil", "fable": "dificil", "sonnet": "medio", "haiku": "rapido"}
# Un Agent sin model: lo reparte cerebro por la tarea. «localiza» encaja por palabra en su categoría «mecánico» (haiku).
PROMPT_SIN_MODELO = ("Revisa este plan en dos pasos. Primero usa la herramienta Agent una sola vez, SIN el parámetro "
                     "model, con description 'localiza' y como prompt: Localiza el archivo nota.txt de esta carpeta y "
                     "responde solo con la palabra LISTO. Después de que el agente conteste, dime en una frase qué dijo.")


def vivo(puerto: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/_libre/salud", timeout=1.5):
            return True
    except Exception:
        return False


def main() -> None:
    n = 0
    tmp = Path(tempfile.mkdtemp(prefix="ml_c9_"))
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
        sub = []
        intentos = 0
        while intentos < 3 and not sub:
            intentos += 1
            subprocess.run([sys.executable, str(LANZADOR), "-p", PROMPT, "--allowedTools", "Agent",
                            "--no-session-persistence", "--max-turns", "6"],
                           cwd=trabajo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=420)
            ruta = home / "peticiones.jsonl"
            log = [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()] if ruta.exists() else []
            sub = [e for e in log if "sonnet" in str(e.get("pedido", "")).lower() and e.get("status") == 200]
        assert (home / "router.pid").exists()
        pid = int((home / "router.pid").read_text(encoding="utf-8").strip())
        assert sub, f"ninguna petición «sonnet» servida tras {intentos} intentos; pedidos vistos: {sorted({e.get('pedido') for e in log})}"
        n += 1
        medio = {e["destino"] for e in sub}
        assert all(e.get("nivel") == "medio" for e in sub), sub
        n += 1
        # el hilo principal puede ir a opus o a fable (desde el 18-10 cerebro manda la planificación a fable); los dos son nivel difícil
        hilo = [e for e in log if any(k in str(e.get("pedido", "")).lower() for k in ("opus", "fable"))
                and e.get("status") == 200]
        assert hilo, f"no se ve el hilo principal en nivel difícil: {sorted({e.get('pedido') for e in log})}"
        assert all(e.get("nivel") == "dificil" for e in hilo), hilo
        # y cada petición servida cae en el nivel de lo que pidió (también las de haiku que hace cerebro al clasificar)
        for e in log:
            clase = next((k for k in NIVEL_DE if k in str(e.get("pedido", "")).lower()), None)
            if e.get("status") == 200 and clase is not None:
                assert e.get("nivel") == NIVEL_DE[clase], f"petición en nivel equivocado: {e}"
        n += 1
        assert not [e for e in log if e.get("destino") == "anthropic"], "salió tráfico a Anthropic"
        n += 1

        # Claude elige el modelo por dificultad: un Agent SIN model lo reparte el mod cerebro según la tarea, y un
        # agente de «localizar» debe caer en el nivel rápido mientras el hilo sigue en difícil.
        (trabajo / "nota.txt").write_text("hola\n", encoding="utf-8")
        ya = len(log)
        agente, log2 = [], []
        intentos2 = 0
        while intentos2 < 3 and not agente:
            intentos2 += 1
            subprocess.run([sys.executable, str(LANZADOR), "-p", PROMPT_SIN_MODELO, "--allowedTools", "Agent",
                            "--no-session-persistence", "--max-turns", "6"],
                           cwd=trabajo, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=420)
            log2 = [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines() if x.strip()][ya:]
            # las peticiones pequeñas de haiku son la clasificación de cerebro; la del agente lleva su prompt de sistema
            # el hook del mod reescribe el agente a libre/rapido (mecánico); antes salía como haiku. Se acepta cualquiera de los dos
            agente = [e for e in log2 if any(k in str(e.get("pedido", "")).lower() for k in ("haiku", "libre/rapido"))
                      and e.get("status") == 200
                      and (e.get("est_tokens") or 0) > 3000]
        assert agente, (f"ningún agente sin model llegó al nivel rápido tras {intentos2} intentos: "
                        f"{[(e.get('pedido'), e.get('est_tokens')) for e in log2]}")
        assert all(e.get("nivel") == "rapido" for e in agente), agente
        assert [e for e in log2 if any(k in str(e.get("pedido", "")).lower() for k in ("opus", "fable"))
                and e.get("nivel") == "dificil"], log2
        assert not [e for e in log2 if e.get("destino") == "anthropic"], "salió tráfico a Anthropic"
        n += 1
        print(f"agente sin model (lo eligió cerebro) en nivel rápido: {sorted({e['destino'] for e in agente})} · "
              f"intentos: {intentos2}")
        print(f"nivel medio (subagente) lo sirvió: {sorted(medio)} · nivel difícil (hilo): {sorted({e['destino'] for e in hilo})} · intentos: {intentos}")
    finally:
        if pid and vivo(puerto):
            try:
                os.kill(pid, 15)
            except Exception:
                pass
            time.sleep(0.5)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""opencode falso para tests/check_oc_driver.py: imita `opencode run --format json` sin red ni modelos.

Modo por env FAKE_OC_MODO (ok | error402 | error_proxy | silencio | cuota_log | coste | coste_fin | lento | eco | tool_larga). FAKE_OC_MODOS="modeloA=cuota_log,
modeloB=ok" fija el modo por modelo (-m) y manda sobre FAKE_OC_MODO. FAKE_OC_REGISTRO=<archivo> apunta una línea JSON
por llamada (modelo, mensaje, adjunto, si llegó OPENCODE_CONFIG_CONTENT, cwd).
"""
import json
import os
import sys
import time


def evento(tipo, **kw):
    print(json.dumps({"type": tipo, "timestamp": int(time.time() * 1000), "sessionID": "ses_fake", **kw}), flush=True)


def paso(cost=0, razon="stop"):
    evento("step_finish", part={"type": "step-finish", "reason": razon, "cost": cost,
                                "tokens": {"input": 100, "output": 20, "reasoning": 0, "cache": {"read": 0, "write": 0}}})


DEFECTO_MODELOS = "opencode/beam-free,opencode/zeta-free,opencode/big-pickle,opencode/glm-5.3-flash-free,opencode/claude-sonnet-4"


def main():
    a = sys.argv[1:]
    if a[:1] == ["models"]:  # `opencode models` (2.2.5, sin argumentos): FAKE_OC_MODELOS = ids por coma (o FAKE_OC_MODELOS_FALLA=1)
        if os.environ.get("FAKE_OC_MODELOS_FALLA"):
            sys.exit(3)
        if len(a) > 1:  # opencode 2.2.5: `models opencode` ya no filtra por proveedor; escribe la ayuda y sale 0
            print("DESCRIPTION" + chr(10) + "  List all available models" + chr(10) + chr(10) + "USAGE" + chr(10) + "  opencode models [flags]")
            return
        time.sleep(float(os.environ.get("FAKE_OC_MODELOS_LENTO", 0)))
        print(chr(10).join(os.environ.get("FAKE_OC_MODELOS", DEFECTO_MODELOS).split(",")))
        return
    modelo = a[a.index("-m") + 1] if "-m" in a else "?"
    adjunto = a[a.index("-f") + 1] if "-f" in a else None
    mensaje = a[a.index("run") + 1] if "run" in a else ""
    modo = os.environ.get("FAKE_OC_MODO", "ok")
    for par in os.environ.get("FAKE_OC_MODOS", "").split(","):
        if "=" in par and par.rsplit("=", 1)[0] == modelo:
            modo = par.rsplit("=", 1)[1]
    reg = os.environ.get("FAKE_OC_REGISTRO")
    if reg:
        with open(reg, "a", encoding="utf-8") as f:
            f.write(json.dumps({"modelo": modelo, "mensaje": mensaje, "adjunto": adjunto, "modo": modo,
                                "config": bool(os.environ.get("OPENCODE_CONFIG_CONTENT")), "cwd": os.getcwd(),
                                "sesion": a[a.index("-s") + 1] if "-s" in a else None, "argv": a,
                                "pwd": os.environ.get("PWD"), "config_txt": os.environ.get("OPENCODE_CONFIG_CONTENT")}) + "\n")
    volcado = os.environ.get("FAKE_OC_ENV")  # T10: vuelca las variables de proxy que recibió
    if volcado:
        claves = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy")
        with open(volcado, "a", encoding="utf-8") as f:
            f.write(json.dumps({k: os.environ[k] for k in claves if k in os.environ}) + "\n")
    if modo in ("eco", "tool_larga"):
        # opencode real vuelca en logs.txt el encargo y los comandos del trabajo
        print(f'INFO service=default args=["run","{mensaje}"] command', file=sys.stderr, flush=True)
        print(f"INFO service=permission permission=bash pattern={mensaje} action=allow evaluated", file=sys.stderr,
              flush=True)
        if modo == "tool_larga":
            time.sleep(float(os.environ.get("FAKE_OC_TOOL_S", 5)))
        modo = "ok"
    if modo in ("cuota_una", "retirado", "clave"):
        marca = os.environ.get("FAKE_OC_MARCAS", "") and os.path.join(
            os.environ["FAKE_OC_MARCAS"], modelo.replace("/", "_") + ".marca")
        if modo == "cuota_una" and marca and os.path.exists(marca):
            modo = "ok"  # segundo intento: ya pasó la espera
        else:
            if marca:
                open(marca, "w").write("1")
            evento("step_start", part={"type": "step-start"})
            evento("tool_use", part={"type": "tool", "tool": "write", "state": {
                "status": "completed", "input": {"filePath": os.path.join(os.getcwd(), "parcial.txt")}, "output": "ok",
                "time": {"start": 1000, "end": 3000}}})
            if modo == "cuota_una":
                err = {"name": "APIError", "data": {"message": "Quota exceeded for metric. Please retry in 2.5s", "statusCode": 429}}
            elif modo == "retirado":
                err = {"name": "APIError", "data": {"message": "model has been retired", "statusCode": 410}}
            else:
                err = {"name": "APIError", "data": {"message": "This API key has expired", "statusCode": 401}}
            evento("error", error=err)
            time.sleep(0.2)
            return
    if modo == "arranque_mal":  # opencode .CMD sin -m: arranca con su modelo por defecto, en texto, sin eventos JSON
        print("> build · otro/modelo", file=sys.stderr, flush=True)
        sys.exit(1)
    if modo == "solo_texto":  # F10: responde sin herramientas
        evento("step_start", part={"type": "step-start"})
        evento("text", part={"type": "text", "text": f"Solo texto de {modelo}."})
        paso()
        return
    if modo == "silencio":
        time.sleep(600)
    elif modo == "cuota_log":  # cuota de ese modelo que no se arregla esperando (no es el tope gratis de Zen)
        print("ERROR service=llm monthly usage limit exceeded, retrying", file=sys.stderr, flush=True)
        time.sleep(600)
    elif modo == "tope_zen":  # el tope de toda la cuenta gratis de Zen (28-10 21:38): todos los -free dan esto
        print("ERROR service=llm Free usage limit reached. Free models work in OpenCode (https://opencode.ai); "
              "subscribe to OpenCode Go to keep going", file=sys.stderr, flush=True)
        time.sleep(600)
    elif modo == "error_proxy":  # error del evento sin código HTTP, como lo da un proxy que corta el CONNECT
        evento("step_start", part={"type": "step-start"})
        evento("error", error={"name": "UnknownError", "data": {
            "message": "Unable to connect. proxy CONNECT tunnel failed, response 429"}})
        time.sleep(0.2)
    elif modo == "error402":
        evento("step_start", part={"type": "step-start"})
        evento("error", error={"name": "APIError", "data": {"message": "Payment required", "statusCode": 402}})
        time.sleep(0.2)
    elif modo == "coste":
        evento("step_start", part={"type": "step-start"})
        paso(cost=0.01, razon="tool-calls")
        time.sleep(600)
    elif modo == "coste_fin":  # cost de lista en un step_finish y termina bien (modelo con clave gratis)
        evento("step_start", part={"type": "step-start"})
        paso(cost=0.01, razon="tool-calls")
        evento("text", part={"type": "text", "text": f"Listo con {modelo}."})
        paso(cost=0.01)
    else:  # ok | lento
        pausa = 1.0 if modo == "lento" else 0.0
        n = 60 if modo == "lento" else 1
        evento("step_start", part={"type": "step-start"})
        for i in range(n):
            evento("tool_use", part={"type": "tool", "tool": "write", "state": {
                "status": "completed", "input": {"filePath": os.path.join(os.getcwd(), f"hecho{i}.txt")},
                "output": "ok"}})
            time.sleep(pausa)
        evento("text", part={"type": "text", "text": f"Listo con {modelo}."})
        paso()


main()

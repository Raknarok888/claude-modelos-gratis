#!/usr/bin/env python3
"""T10: vía declarada para provocar «sin cuota» delante del motor real: CONSOLA_PROXY_MOTOR -> consola.py --proxy ->
oc.py / fb.py (`--proxy` en lanzar y hacer, `proxy` en estado.json, HTTPS_PROXY solo en el entorno del hijo del motor).
Sin red real: drivers falsos, opencode falso y PtyProcess falso. Imprime COMPROBADOS n; falla con assert."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="check_proxy_"))
HOME, LAT = tmp / "home", tmp / "lateral"
os.environ["CONSOLA_LATERAL_RAIZ"] = str(LAT)
sys.path.insert(0, str(RAIZ / "consola"))
sys.path.insert(0, str(RAIZ / "freebuff"))
sys.path.insert(0, str(RAIZ / "opencode"))
import comun  # noqa: E402
import fb  # noqa: E402
import oc  # noqa: E402

PROXY = "http://127.0.0.1:59999"
VARS = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY")
n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


# --- 1. consola.py enviar: --proxy solo con CONSOLA_PROXY_MOTOR
DRIVER_FALSO = r'''
import json, os, sys
from pathlib import Path
a = sys.argv[1:]
trab = Path(os.environ["FALSO_TRABAJOS"]); trab.mkdir(parents=True, exist_ok=True)
tid = f"t{len(list(trab.glob('t*'))) + 1}"
(trab / tid).mkdir()
(trab / tid / "estado.json").write_text(json.dumps({"estado": "trabajando", "fase": "trabajando", "modelo": "x",
    "inicio": "2026-10-26 10:00:00", "archivos_cambiados": [], "sesion": "S", "consola": True}), encoding="utf-8")
(trab / tid / "progreso.log").write_bytes(b"l\n")
with open(trab.parent / "llamadas.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": a}) + "\n")
print(tid)
'''
(tmp / "driver.py").write_text(DRIVER_FALSO, encoding="utf-8")


def enviar(motor, extra_env, sub):
    raiz = tmp / f"raiz_{sub}"
    proy = tmp / f"proy_{sub}"
    proy.mkdir(exist_ok=True)
    trab = tmp / f"d_{sub}" / "trabajos"
    env = {k: v for k, v in os.environ.items() if k != "CONSOLA_PROXY_MOTOR"}
    env.update(CONSOLA_OC_PY=str(tmp / "driver.py"), CONSOLA_FB_PY=str(tmp / "driver.py"), CONSOLA_LATERAL_RAIZ=str(raiz),
               CONSOLA_OC_TRABAJOS=str(trab), CONSOLA_FB_TRABAJOS=str(trab), FALSO_TRABAJOS=str(trab))
    env.update(extra_env)
    r = subprocess.run([sys.executable, str(RAIZ / "consola" / "consola.py"), "enviar", "--texto", "hola", "--cwd-cc",
                        str(proy), "--sesion-cc", "CC1", "--motor", motor], capture_output=True, text=True,
                       encoding="utf-8", env=env, timeout=60)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert json.loads(r.stdout)["ok"] is True, r.stdout
    linea = (trab.parent / "llamadas.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    return json.loads(linea)["argv"]


for motor in ("opencode", "freebuff"):
    a = enviar(motor, {}, motor + "_sin")
    ok("--proxy" not in a, f"{motor}: sin variable no hay --proxy: {a}")
    a = enviar(motor, {"CONSOLA_PROXY_MOTOR": PROXY}, motor + "_con")
    ok("--proxy" in a and a[a.index("--proxy") + 1] == PROXY and a[0] == "lanzar", f"{motor}: con variable: {a}")
    a = enviar(motor, {"CONSOLA_PROXY_MOTOR": "  "}, motor + "_vacia")
    ok("--proxy" not in a, f"{motor}: variable vacía no cuenta: {a}")

# --- 2. clasificación pura de errores por el proxy
for txt in ("Unable to connect. Is the computer able to access the url? proxy CONNECT tunnel failed, response 429",
            "ProxyError: Cannot connect to proxy", "Error: tunneling socket could not be established, statusCode=429",
            "HTTP 429 Too Many Requests"):
    ok(oc.clasificar(txt, proxy=True) == "cuota", f"oc cuota: {txt}")
ok(oc.clasificar("connect ECONNREFUSED 127.0.0.1:59999", proxy=True) == "cuota", "oc: ECONNREFUSED con proxy = cuota")
ok(oc.clasificar("connect ECONNREFUSED 127.0.0.1:59999") != "cuota", "oc: ECONNREFUSED sin proxy no cambia")
ok(oc.clasificar("Payment required", 402) == "402" and oc.clasificar("boom") == "error", "oc: lo de siempre intacto")
ok(oc.cuota_en_log("ERROR service=llm proxy CONNECT tunnel failed 429", proxy=True) == "cuota", "oc log proxy")
ok(oc.cuota_en_log("INFO todo bien") is None, "oc log normal")

PANTALLA_ERR = "\n".join(["", "  Nemotron 3.5 Lightning", "  Error: tunneling socket could not be established, statusCode=429",
                          "  Enter: retry"])
ok(fb.cuota_red(PANTALLA_ERR, "crea a.txt", True), "fb: error de proxy en pantalla")
ok(fb.cuota_red("  fetch failed: connect ECONNREFUSED 127.0.0.1:59999", "x", True), "fb: ECONNREFUSED con proxy")
ok(fb.cuota_red("  Error 429 Too Many Requests", "x", False), "fb: 429 siempre")
ok(not fb.cuota_red("  connect ECONNREFUSED 127.0.0.1:59999", "x", False), "fb: ECONNREFUSED sin proxy no cuenta")
ok(fb.cuota_red("Can't reach Freebuff's servers. Retrying... Try another network.", "x", True), "fb: sin red al arrancar")
ok(not fb.cuota_red("  Hecho. He creado a.txt", "crea a.txt", True), "fb: pantalla normal no cuenta")
ok(not fb.cuota_red("  usa proxy y tunnel y 429 para crear a.txt en la carpeta", "usa proxy y tunnel y 429 para crear a.txt en la carpeta",
                    True), "fb: el eco del encargo no cuenta")

# fb: Nemotron descartado por cuota -> sin modelo (función pura) y SinModelo con el motivo
CAT = {"GLM 5.3 Flash": 4, "Nemotron 3.5 Lightning": 0}
desc = {}
_m0h_pm, fb.MODELOS_0H = fb.MODELOS_0H, ["Nemotron 3.5 Lightning"]  # (A3: con varios modelos de 0 h seguiría el siguiente)
try:
    fb.descartar_por_cuota("Nemotron 3.5 Lightning", "tunnel 429", CAT, desc, "auto")
    ok(False, "debía lanzar SinModelo")
except fb.SinModelo as e:
    fb.MODELOS_0H = _m0h_pm
    ok(e.motivos == {"Nemotron 3.5 Lightning": "cuota (tunnel 429)"}, f"motivos: {e.motivos}")
    ok(desc == {"Nemotron 3.5 Lightning": "cuota (tunnel 429)"}, "descartados con la cuota")
    ok(str(e) == "Nemotron 3.5 Lightning: cuota (tunnel 429)", str(e))

# fb: servir() deja parado + aviso + progreso + final.md (camino ya conocido, con la cuota por proxy)
os.environ["FB_TRABAJOS"] = str(tmp / "fbtrab")
cwd = tmp / "cwd_fb"
cwd.mkdir()
a = argparse.Namespace(modelo="auto", plazo_min=1, consola=True, continuar=None, proxy=PROXY)
tid, d = fb._nuevo_trabajo(a, cwd, "tarea")
ok(json.loads((d / "estado.json").read_text(encoding="utf-8")).get("proxy") == PROXY, "fb guarda proxy en estado.json")
s = fb.Servidor(tid)
ok(s.est.get("proxy") == PROXY, "fb: el servidor lee proxy de estado.json")
s.CADA_S = 0.2


def trabajar_cuota():
    fb.descartar_por_cuota("Nemotron 3.5 Lightning", "proxy 429", CAT, s.est.setdefault("descartados", {}), "auto")


s._trabajar = trabajar_cuota
fb.MODELOS_0H = ["Nemotron 3.5 Lightning"]  # (A3: con varios modelos de 0 h seguiría el siguiente)
s.servir()
fb.MODELOS_0H = _m0h_pm
e = json.loads((d / "estado.json").read_text(encoding="utf-8"))
ok(e["estado"] == "parado" and e["aviso"].startswith("sin modelo gratis: Nemotron 3.5 Lightning: cuota"), f"{e}")
ok(e["descartados"] == {"Nemotron 3.5 Lightning": "cuota (proxy 429)"}, f"descartados: {e['descartados']}")
ok(e["aviso"] in (d / "progreso.log").read_text(encoding="utf-8"), "aviso en progreso.log")
ok(e["aviso"] in (d / "final.md").read_text(encoding="utf-8"), "aviso en final.md")

# --- 3. fb.py: --proxy en lanzar y hacer; Pantalla lo pone solo en el entorno del hijo
for orden in ("lanzar", "hacer"):
    cap = subprocess.run([sys.executable, str(RAIZ / "freebuff" / "fb.py"), orden, "--help"], capture_output=True,
                         text=True, encoding="utf-8")
    ok("--proxy" in cap.stdout, f"fb.py {orden} acepta --proxy")
    cap = subprocess.run([sys.executable, str(RAIZ / "opencode" / "oc.py"), orden, "--help"], capture_output=True,
                         text=True, encoding="utf-8")
    ok("--proxy" in cap.stdout, f"oc.py {orden} acepta --proxy")

a2 = argparse.Namespace(modelo="auto", plazo_min=1, consola=True, continuar=None)
tid2, dd2 = fb._nuevo_trabajo(a2, cwd, "tarea")
ok("proxy" not in json.loads((dd2 / "estado.json").read_text(encoding="utf-8")), "fb sin --proxy: sin clave proxy")

llamadas = []


class PtyFalso:
    pid = 4321

    @classmethod
    def spawn(cls, argv, **kw):
        llamadas.append(kw)
        return cls()

    def isalive(self):
        return False

    def read(self, n):
        raise EOFError


import pyte  # noqa: E402

fb._deps = lambda: (pyte, PtyFalso)
fb.shutil.which = lambda x: "freebuff.cmd"
for v in VARS + tuple(x.lower() for x in VARS):
    os.environ.pop(v, None)
fb.Pantalla(cwd)
ok(not any(v in (llamadas[-1].get("env") or {}) for v in VARS), "fb: sin proxy el env del hijo no lleva proxy")
fb.Pantalla(cwd, proxy=PROXY)
env = llamadas[-1].get("env") or {}
ok(all(env.get(v) == PROXY for v in VARS), f"fb: el env del hijo lleva el proxy: { {k: env.get(k) for k in VARS} }")
ok(not any(os.environ.get(v) for v in VARS), "fb: el entorno del proceso no se toca")

# --- 4. oc.py: proxy en estado.json, en el env del hijo opencode, y no sin --proxy
ok(all(oc.env_hijo(proxy=PROXY)[v] == PROXY for v in VARS), "oc.env_hijo(proxy) pone las tres")
ok(not any(v in oc.env_hijo() for v in VARS), "oc.env_hijo() sin proxy no las pone")
ok(oc.env_hijo(proxy=PROXY, modelo="opencode/aa-free", cwd=tmp)["OPENCODE_CONFIG_CONTENT"].count("small_model") == 1,
   "oc.env_hijo conserva small_model con proxy")

FAKE = str(RAIZ / "tests" / "fake_opencode.py")
POT = tmp / "potencia.json"
M1, M2 = "opencode/aa-free", "opencode/bb-free"
POT.write_text(json.dumps({"modelos": {"oc:aa": {"nombre_opencode": M1, "notas": {"codigo-agentes": 30}},
                                       "oc:bb": {"nombre_opencode": M2, "notas": {"codigo-agentes": 20}}}}), encoding="utf-8")
DUMP = tmp / "env.jsonl"


def cli(*args, **extra):
    e = {k: v for k, v in os.environ.items() if k not in VARS and k.lower() not in [x.lower() for x in VARS]}
    e.update(OC_HOME=str(HOME), OC_BIN=json.dumps([sys.executable, FAKE]), MODELOS_LIBRES_POTENCIA=str(POT),
             OC_SILENCIO_S="90", OC_ENFRIAR_H="3", PYTHONIOENCODING="utf-8", CONSOLA_LATERAL_RAIZ=str(LAT),
             OC_LANZAR_DIRECTO="1", FAKE_OC_ENV=str(DUMP))
    e.pop("FAKE_OC_MODO", None)
    e.pop("FAKE_OC_MODOS", None)
    e.update({k: str(v) for k, v in extra.items()})
    r = subprocess.run([sys.executable, str(RAIZ / "opencode" / "oc.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=e, timeout=90)
    return r.stdout.strip()


def estado_oc(tid):
    return json.loads((HOME / "trabajos" / tid / "estado.json").read_text(encoding="utf-8"))


def esperar(tid, max_s=60):
    fin = time.time() + max_s
    while time.time() < fin:
        e = estado_oc(tid)
        if e.get("fase") == "fin":
            return e
        time.sleep(0.3)
    raise AssertionError(f"no acabó {tid}: {estado_oc(tid)}")


def volcado():
    return [json.loads(l) for l in DUMP.read_text(encoding="utf-8").splitlines()] if DUMP.exists() else []


def carpeta(nombre):
    c = tmp / nombre
    c.mkdir()
    return c


for orden in ("lanzar", "hacer"):
    if DUMP.exists():
        DUMP.unlink()
    extra = ["--max-s", "60"] if orden == "hacer" else []
    sal = cli(orden, "--cwd", str(carpeta("oc_" + orden)), "--texto", "haz", "--consola", "--proxy", PROXY, *extra)
    if orden == "lanzar":
        tid = sal.splitlines()[-1]
    else:
        tid = sorted((HOME / "trabajos").iterdir(), key=lambda p: p.stat().st_mtime)[-1].name
    e = esperar(tid)
    ok(e.get("proxy") == PROXY, f"oc {orden}: estado.json guarda proxy")
    ok(e["estado"] == "hecho", f"oc {orden}: hecho: {e['estado']}")
    v = volcado()
    ok(len(v) == 1 and all(v[0].get(k) == PROXY for k in VARS), f"oc {orden}: env del hijo opencode lleva el proxy: {v}")

if DUMP.exists():
    DUMP.unlink()
sal = cli("lanzar", "--cwd", str(carpeta("oc_sin")), "--texto", "haz", "--consola")
e = esperar(sal.splitlines()[-1])
ok("proxy" not in e, "oc sin --proxy: estado.json sin proxy")
v = volcado()
ok(len(v) == 1 and not any(v[0].get(k) for k in VARS), f"oc sin --proxy: el env del hijo no lleva proxy: {v}")

# error por el proxy en opencode = cuota -> respaldo (otro gratis) y, sin más, parado con aviso
sal = cli("lanzar", "--cwd", str(carpeta("oc_resp")), "--texto", "haz", "--consola", "--modelo", M1, "--proxy", PROXY,
          FAKE_OC_MODOS=f"{M1}=error_proxy")
e = esperar(sal.splitlines()[-1])
ok(e["estado"] == "hecho" and e["modelo"] == M2, f"oc: tras el error de proxy pasa al siguiente gratis: {e['estado']} {e['modelo']}")
ok("cuota" in e["descartados"][M1], f"oc: descartado por cuota: {e['descartados']}")
sal = cli("lanzar", "--cwd", str(carpeta("oc_para")), "--texto", "haz", "--consola", "--modelo", M1, "--proxy", PROXY,
          FAKE_OC_MODO="error_proxy")
e = esperar(sal.splitlines()[-1])
ok(e["estado"] == "parado" and e["aviso"].startswith("sin modelo gratis:") and "cuota" in e["aviso"], f"oc parado: {e}")

print(f"COMPROBADOS {n}")

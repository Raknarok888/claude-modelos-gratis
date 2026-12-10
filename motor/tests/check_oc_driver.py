#!/usr/bin/env python3
"""Driver de opencode (oc.py) con un opencode falso: lista blanca, cadena auto, cuota en logs, silencio, coste > 0,
error 402, y hacer/lanzar/esperar/parar/estado/modelos/probar con OC_HOME temporal. Sin red ni modelos reales.
Imprime COMPROBADOS n; falla con assert."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "opencode"))
import oc  # noqa: E402

OC = str(RAIZ / "opencode" / "oc.py")
FAKE = str(Path(__file__).resolve().parent / "fake_opencode.py")
n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


tmp = Path(tempfile.mkdtemp(prefix="check_oc_"))
HOME = tmp / "home"
REG = tmp / "registro.jsonl"
POT = tmp / "potencia.json"
M1, M2, M3 = "opencode/aa-free", "opencode/bb-free", "openrouter/x/cc:free"
POT.write_text(json.dumps({"modelos": {
    "oc:aa": {"nombre_opencode": M1, "notas": {"codigo-agentes": 30}},
    "oc:bb": {"nombre_opencode": M2, "notas": {"codigo-agentes": 20}},
    "oc:cc": {"nombre_opencode": M3, "notas": {"codigo-agentes": None}},
    "oc:pago": {"nombre_opencode": "opencode/claude-sonnet-4", "notas": {"codigo-agentes": 99}}}}), encoding="utf-8")


def entorno(**extra):
    e = dict(os.environ)
    e.update(OC_HOME=str(HOME), OC_BIN=json.dumps([sys.executable, FAKE]), MODELOS_LIBRES_POTENCIA=str(POT),
             FAKE_OC_REGISTRO=str(REG), OC_SILENCIO_S="90", OC_ENFRIAR_H="3", PYTHONIOENCODING="utf-8",
             CLI_HUB_RAIZ=str(tmp / "sin-hub"))
    e.pop("FAKE_OC_MODO", None)
    e.pop("FAKE_OC_MODOS", None)
    e.update({k: str(v) for k, v in extra.items()})
    return e


def oc_cli(*args, env=None, timeout=60):
    t = time.time()
    r = subprocess.run([sys.executable, OC, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env or entorno(), timeout=timeout)
    return r.stdout, r.stderr, r.returncode, time.time() - t


def limpiar(conservar_simulado=False):
    for f in (HOME / "disponibles.json", REG) + (() if conservar_simulado else (HOME / "trabajos" / "simulado_estado.json",)):
        if f.exists():
            f.unlink()


def registro():
    return [json.loads(l) for l in REG.read_text(encoding="utf-8").splitlines()] if REG.exists() else []


def disp():
    return json.loads((HOME / "disponibles.json").read_text(encoding="utf-8"))


obra = tmp / "obra"
obra.mkdir()

os.environ["MODELOS_LIBRES_POTENCIA"] = str(POT)

# --- lista blanca (funciones puras)
for bueno in ("opencode/glm-5.3-flash-free", "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
              "opencode/big-pickle", "ollama-cloud/gpt-oss:120b"):
    ok(oc.permitido(bueno), f"permitido {bueno}")
for malo in ("opencode/claude-sonnet-4", "opencode/gpt-5", "opencode/glm-5.3-flash", "ollama-cloud/qwen3:480b",
             "anthropic/claude-opus-4:paid", "", None, "opencode/x-free; rm -rf /"):
    ok(not oc.permitido(malo), f"rechazado {malo!r}")
try:
    oc.exigir("opencode/claude-sonnet-4")
    ok(False, "exigir debía fallar")
except SystemExit as e:
    ok("lista blanca" in str(e), "mensaje de exigir")

# --- lista desde potencia.json: ordenada por nota y sin el de pago
lista = [m for m, _ in oc.cargar_lista()]
ok(lista == [M1, M2, M3], f"orden por nota, sin pago: {lista}")
# cadena real: se lee de `opencode models` (el falso; con un argumento escribe la ayuda, como 2.2.5), solo free de opencode, orden fijo y los nuevos al final
del os.environ["MODELOS_LIBRES_POTENCIA"]
os.environ.update(OC_HOME=str(tmp / "home_lista"), OC_BIN=json.dumps([sys.executable, FAKE]))
os.environ["FAKE_OC_MODELOS"] = ("opencode/zeta-free,opencode/beam-free,opencode/claude-sonnet-4,opencode/big-pickle,"
                                 "opencode/glm-5.3-flash-free,nvidia/z-ai/glm-5.3,google/gemini-3.5-flash-lite,opencode/zz-free")
# sin caché: ningún trabajo espera a opencode; lista interna al momento y refresco en segundo plano
os.environ["FAKE_OC_MODELOS_LENTO"] = "6"
t_l = time.time()
ok([m for m, _ in oc.cargar_lista()] == oc.ORDEN_FREE, "sin caché: la interna al momento")
ok(time.time() - t_l < 3, f"cargar_lista no espera al refresco ({time.time() - t_l:.1f} s)")
for _ in range(60):
    if (tmp / "home_lista" / "modelos_free.json").exists():
        break
    time.sleep(0.5)
cad = [m for m, _ in oc.cargar_lista()]
ok(cad == ["opencode/big-pickle", "opencode/beam-free", "opencode/zeta-free", "opencode/glm-5.3-flash-free",
           "opencode/zz-free"], f"refresco en segundo plano: orden fijo, nuevos al final, sin pago ni nvidia/google: {cad}")
del os.environ["FAKE_OC_MODELOS_LENTO"]
ok(json.loads((tmp / "home_lista" / "modelos_free.json").read_text(encoding="utf-8"))["modelos"] == cad, "caché escrita")
os.environ["FAKE_OC_MODELOS"] = "opencode/beam-free"  # con caché de < 1 h no se vuelve a preguntar
ok([m for m, _ in oc.cargar_lista()] == cad, "caché de 1 h")
t_l = time.time()
ok(oc.modelos_free_opencode(time.time() + 7200) == cad and time.time() - t_l < 3, "caché caducada: se usa la vieja al momento")
ok(oc.modelos_free_opencode(time.time() + 7200, sincrono=True) == ["opencode/beam-free"], "refresco síncrono: el que desaparece sale")
time.sleep(1)
(tmp / "home_lista" / "modelos_free.json").unlink()
os.environ["FAKE_OC_MODELOS_FALLA"] = "1"
ok(oc.modelos_free_opencode(sincrono=True) == oc.ORDEN_FREE and len(oc.ORDEN_FREE) == 10, "si opencode models falla: los 10 internos")
ok("opencode/glm-5.3-flash-free" not in oc.ORDEN_FREE and oc.ORDEN_FREE[-3:] == ["opencode/hy4-flash-free", "opencode/iceman-free", "opencode/tidepool-alpha-free"], "ORDEN_FREE sin glm y con los 3 nuevos al final")
del os.environ["FAKE_OC_MODELOS_FALLA"], os.environ["FAKE_OC_MODELOS"]
os.environ["MODELOS_LIBRES_POTENCIA"] = str(POT)

# --- funciones puras: clasificar, cuota, tool, enfriado
ok(oc.clasificar("Payment required", 402) == "402", "402")
ok(oc.clasificar("Free usage limit reached", None) == "cuota", "cuota por texto")
ok(oc.clasificar("boom", 429) == "cuota", "429")
ok(oc.clasificar("Model is unavailable", None) == "no disponible", "no disponible")
ok(oc.clasificar("algo raro", 500) == "error", "error")
ok(oc.cuota_en_log("INFO x monthly usage limit exceeded") == "cuota", "log monthly")
ok(oc.cuota_en_log("INFO took 429ms id=abc429 ok") is None, "429 de otra cosa no cuenta")
ok(oc.cuota_en_log("WARN status 429 retrying") == "cuota", "429 suelto")
ok(oc.cuota_en_log("INFO duration=429 service=x") is None, "duration=429 no cuenta")
ok(oc.cuota_en_log("ERROR statusCode=429") == "cuota", "statusCode=429")
ok(oc.cuota_en_log("ERROR Model is unavailable") == "no disponible", "log unavailable")
ok(oc.cuota_en_log("INFO service=bus publishing") is None, "log normal")
ok(oc.cuota_en_log('INFO service=default args=["run","anade rate limiting"]') is None, "eco de args no cuenta")
ok(oc.cuota_en_log("INFO service=permission permission=bash pattern=curl HTTP 429") is None, "eco de permiso no cuenta")
ok(oc.cuota_en_log("INFO file=/x/rate-limit.py\nERROR Free usage limit reached") == "cuota", "error real tras eco")
ok(oc.herramienta_empezada("INFO service=permission permission=bash pattern=x evaluated"), "tool empezada")
ok(not oc.herramienta_empezada("INFO service=bus publishing"), "log normal no es tool")
env_t = {k for k in oc.env_hijo()}
ok(json.loads(oc.env_hijo(modelo="opencode/x-free")["OPENCODE_CONFIG_CONTENT"]).get("small_model") == "opencode/x-free", "small_model = el mismo modelo gratis (nunca el de pago por defecto)")
ok(not any(k.upper().startswith(("CLAUDE_CODE", "ANTHROPIC_")) or k.upper().endswith("_TOKEN") for k in env_t),
   "env del hijo sin tokens ajenos")
ev = {"type": "tool_use", "part": {"tool": "edit", "state": {"status": "completed",
      "input": {"filePath": str(obra / "calc.py")}}}}
ev["part"]["state"]["time"] = {"start": 1000, "end": 3400}
ok(oc.linea_paso(ev, 3, obra) == "paso 3 · edit calc.py · 2 s", f"línea de paso: {oc.linea_paso(ev, 3, obra)}")
ok(oc.linea_paso({"type": "text"}, 1) is None, "text no es tool")
ok(oc.linea_paso({"type": "tool_use", "part": {"tool": "bash", "state": {"status": "running"}}}, 1) is None, "running no es paso")
bl = {"type": "tool_use", "part": {"tool": "write", "state": {"status": "error", "input": {"filePath": "C:/otra/x.txt"},
      "error": "The user has specified a rule which prevents you from using this specific tool call."}}}
ok(oc.linea_paso(bl, 4, obra).endswith("· bloqueado: fuera de la carpeta") and "[completed]" not in oc.linea_paso(bl, 4, obra), oc.linea_paso(bl, 4, obra))
er = {"type": "tool_use", "part": {"tool": "bash", "state": {"status": "error", "input": {"command": "pytest"}, "error": "exit 1 boom"}}}
ok(oc.linea_paso(er, 5, obra) == "paso 5 · bash pytest · 0 s · error: exit 1 boom", oc.linea_paso(er, 5, obra))
ok(oc.duracion_larga(187) == "3 min 7 s" and oc.duracion_larga(42) == "42 s" and oc.duracion_larga(3720) == "1 h 2 min" and oc.duracion_larga(102) == "1 min 42 s", "duración larga")
# esperas y clasificación nuevas
ok(oc.espera_aviso("Quota exceeded ... Please retry in 44.134217054s") == 45, "retry in 44.13s -> 45")
ok(oc.espera_aviso("retry-after: 30") == 30 and oc.espera_aviso("Please retry in 900s") == 120, "Retry-After y tope 120")
ok(oc.espera_aviso("rate limited") == 20, "sin cifra: 20 s")
ok(oc.espera_aviso("Free usage limit reached") is None and oc.espera_aviso("monthly usage limit") is None, "límite mensual no se espera")
ok(oc.clasificar("Service temporarily overloaded", None) == "cuota" and oc.tipo_espera("Service temporarily overloaded") == "saturación", "saturación")
ok(oc.clasificar("gone", 410) == "no disponible" and oc.clasificar("model not found", 404) == "no disponible", "retirado")
ok(oc.clasificar("This API key has expired", 401) == "clave caducada", "clave caducada")
ok(oc.cuota_en_log("ERROR This API key has expired") == "clave caducada", "clave caducada en log")
ahora = int(time.time() * 1000)
ok(oc.enfriado({"ok": False, "ts": ahora - 3600_000}, ahora, 3), "enfriado hace 1 h")
ok(not oc.enfriado({"ok": False, "ts": ahora - 4 * 3600_000}, ahora, 3), "pasadas 3 h ya no")
ok(not oc.enfriado({"ok": True, "ts": ahora}, ahora, 3), "ok no se enfría")
ok(oc.enfriado({"ok": False, "motivo": "cobra", "ts": ahora - 99 * 3600_000}, ahora, 3), "cobra no caduca nunca")
ok(oc.candidatos([(M1, 3), (M2, 2)], {M1: {"ok": False, "ts": ahora}}, ahora, 3) == [M2], "candidatos salta enfriados")
ok(oc.armar_mensaje("hola", True).endswith("mira git diff antes de empezar."), "hint de reintento")
ok(oc.binario() is not None, "binario resuelve")
os.environ["OC_BIN"] = json.dumps(["a", "b c"])
ok(oc.binario() == ["a", "b c"], "OC_BIN lista JSON")
del os.environ["OC_BIN"]

# --- CLI: lista blanca rechaza pagos (nunca se ejecuta)
limpiar()
out, err, rc, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", "opencode/claude-sonnet-4")
ok(rc != 0 and "lista blanca" in (out + err), "hacer rechaza modelo de pago")
ok(registro() == [], "el falso no llegó a ejecutarse con el modelo de pago")
out, err, rc, _ = oc_cli("probar", "--modelo", "opencode/gpt-5")
ok(rc != 0 and registro() == [], "probar rechaza pagos")

# --- hacer ok con modelo fijo
limpiar()
out, err, rc, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "crea algo", "--modelo", M2)
ok("ESTADO: hecho" in out, f"hecho: {out}")
ok("[oc] modelo: " + M2 in out and "paso 1 · write hecho0.txt · " in out and "[completed]" not in out, "progreso con paso y modelo")
ok(re.search(r"terminó en (?:\d+ s|\d+ min \d+ s)", out), f"línea final: {out}")
est0 = json.loads(sorted((HOME / "trabajos").iterdir())[-1].joinpath("estado.json").read_text(encoding="utf-8"))
ok(est0["espera_cuota_s"] == 0 and est0["segundos"] >= 0 and est0["cadena"] == [M2, M1, M3] and est0["sesion"] == "ses_fake", f"campos nuevos: {est0}")
ok("Listo con " + M2 in out and "coste 0" in out and "tokens" in out, "final.md con texto y resumen")
r0 = registro()
ok(len(r0) == 1 and r0[0]["config"] and r0[0]["adjunto"] is None and r0[0]["cwd"].lower() == str(obra).lower(),
   f"llamada: {r0}")
ok(disp()[M2]["ok"] is True and disp()[M2]["motivo"] == "ok", "disponibles apunta ok")

# --- O1: modelo fijo que falla: baja al siguiente de la lista (sin --consola también)
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1,
                      env=entorno(FAKE_OC_MODOS=f"{M1}=error402,{M2}=ok"))
ok("ESTADO: hecho" in out and "Listo con " + M2 in out, f"O1: fijo 402 → baja a M2 y termina: {out}")
ok([r["modelo"] for r in registro()] == [M1, M2], f"O1: con --modelo fijo prueba el siguiente: {registro()}")
ok(f"descartado: 402" in out and "bajo a opencode/bb-free" in out, f"O1: la línea de progreso dice a cuál baja: {out}")
ok(disp()[M1] == {**disp()[M1], "ok": False, "motivo": "402"}, "error402 marca disponibles")
estO1 = json.loads((sorted((HOME / "trabajos").glob("2*"))[-1] / "estado.json").read_text(encoding="utf-8"))
ok(estO1["modelo"] == M2 and estO1["cadena"] == [M1, M2, M3], f"O1: cadena fijo + resto en orden: {estO1['cadena']}")
# fijo a mitad de la lista: el resto en su orden, sin el fijo (M2 falla → M1, M3)
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M2,
                      env=entorno(FAKE_OC_MODOS=f"{M2}=error402,{M1}=silencio,{M3}=ok", OC_SILENCIO_S=2))
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()] == [M2, M1, M3], f"O1: error y colgado bajan en orden: {registro()}")
# todos fallan con un fijo: no queda ninguno → parado (no error)
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1, env=entorno(FAKE_OC_MODO="error402"))
ok("ESTADO: parado" in out and [r["modelo"] for r in registro()] == [M1, M2, M3], f"O1: fijo y todos caen → parado: {out}")
# clave caducada del fijo
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1, env=entorno(FAKE_OC_MODOS=f"{M1}=clave,{M2}=ok"))
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()] == [M1, M2], f"O1: clave caducada del fijo baja: {out}")
# un fijo que cobra sigue cortando
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1, env=entorno(FAKE_OC_MODO="coste"))
ok("ESTADO: error" in out and "cobra" in out and len(registro()) == 1, f"O1: cobra del fijo sigue cortando: {out}")

# --- auto: cuota_log corta pronto y pasa al siguiente
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x",
                      env=entorno(FAKE_OC_MODOS=f"{M1}=cuota_log,{M2}=ok"))
ok("ESTADO: hecho" in out and "Listo con " + M2 in out, f"auto pasa al siguiente: {out}")
ok(f"[oc] {M1} descartado: cuota" in out, "descartado con motivo")
ok(t < 15, f"cuota_log corta en < 15 s ({t:.1f})")
ok([r["modelo"] for r in registro()] == [M1, M2], "orden por nota")
ok(disp()[M1]["motivo"] == "cuota" and disp()[M1]["ok"] is False, "cuota apuntada")

# --- auto salta enfriados (M1 quedó enfriado arriba)
REG.unlink()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok([r["modelo"] for r in registro()] == [M2], f"salta el enfriado: {registro()}")
ok("ESTADO: hecho" in out, "hecho tras saltar")

# --- reintento: el segundo intento lleva el aviso si el primero tocó archivos
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODOS=f"{M1}=error402"))
rr = registro()
ok(len(rr) == 2 and "git diff" not in rr[1]["mensaje"], "sin cambios previos no hay aviso")

# --- silencio con OC_SILENCIO_S corto
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(
    FAKE_OC_MODOS=f"{M1}=silencio,{M2}=ok", OC_SILENCIO_S=2))
ok("ESTADO: hecho" in out and f"[oc] {M1} descartado: colgado" in out, f"silencio → colgado: {out}")
ok(disp()[M1]["motivo"] == "colgado", "colgado apuntado")
ok(t < 20, f"silencio corto ({t:.1f})")

# --- coste > 0: parar, error cobra, sin probar otro
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="coste"))
ok("ESTADO: error" in out and "cobra" in out, f"coste → error cobra: {out}")
ok(len(registro()) == 1, "tras cobrar no se prueba otro modelo")
ok(disp()[M1]["motivo"] == "cobra", "cobra apuntado")
ok(t < 15, "coste corta al instante")


# --- modelos por las claves gratis del router (NVIDIA, Google): lista blanca, clave solo del modelo que corre, sin cobra
P_N, P_G = "nvidia/z-ai/glm-5.3", "google/gemini-3.5-flash-lite"
ok(oc.permitido(P_N) and oc.permitido(P_G), "PROPIOS están en la lista blanca")
ok(not oc.permitido("nvidia/z-ai/glm-5.3-pro") and not oc.permitido("google/gemini-3.5-pro"), "otros ids de nvidia/google siguen fuera")
claves_tmp = Path(tempfile.mkdtemp()) / "claves.json"
claves_tmp.write_text(json.dumps({"nvidia": "NV-FALSA", "gemini": "GE-FALSA"}), encoding="utf-8")
os.environ["OC_CLAVES"] = str(claves_tmp)
ok(oc.env_hijo(modelo=P_N).get("NVIDIA_API_KEY") == "NV-FALSA", "modelo de NVIDIA recibe NVIDIA_API_KEY")
ok("GOOGLE_GENERATIVE_AI_API_KEY" not in oc.env_hijo(modelo=P_N), "y no la de Google")
ok(oc.env_hijo(modelo=P_G).get("GOOGLE_GENERATIVE_AI_API_KEY") == "GE-FALSA", "Gemini recibe la suya")
ok("NVIDIA_API_KEY" not in oc.env_hijo(modelo="opencode/x-free"), "un modelo de Zen no recibe ninguna clave del router")
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", P_N,
                      env=entorno(FAKE_OC_MODO="coste_fin", OC_CLAVES=str(claves_tmp)))
ok("ESTADO: hecho" in out and "cobra" not in out, f"cost de lista en un modelo con clave gratis no es cobra: {out[:200]}")
del os.environ["OC_CLAVES"]

# --- permisos de escritura: solo dentro de la carpeta del trabajo; bash sin comandos destructivos
pc = oc.permisos_cwd(r"__HOME__\trabajos\2026-10-25-x")
ok(pc["edit"]["*"] == "deny" and pc["edit"].get("**/__USUARIO__/trabajos/2026-10-25-x/**") == "allow", f"edit solo en la carpeta: {pc['edit']}")
ok(pc["bash"]["*"] == "allow" and pc["bash"]["rm *"] == "deny" and pc["bash"]["taskkill*"] == "deny", "bash sin rm ni taskkill")
cfg_h = json.loads(oc.env_hijo(modelo="opencode/x-free", cwd=str(obra))["OPENCODE_CONFIG_CONTENT"])
ok(cfg_h["permission"]["external_directory"] == "deny" and cfg_h["permission"]["edit"]["*"] == "deny", "env_hijo(cwd) conserva external_directory y añade edit")
ok("edit" not in json.loads(oc.env_hijo()["OPENCODE_CONFIG_CONTENT"])["permission"], "sin cwd no toca edit")
ok("edit" not in oc.CONFIG_HIJO["permission"], "CONFIG_HIJO no se contamina entre llamadas")

# --- el encargo dice "rate limit": el eco en logs.txt no es cuota
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "Anade rate limiting, HTTP 429 y Model is unavailable",
                      env=entorno(FAKE_OC_MODO="eco"))
ok("ESTADO: hecho" in out and "descartado" not in out and len(registro()) == 1, f"eco no es cuota: {out}")
ok(not (HOME / "disponibles.json").exists() or all(v["ok"] for v in disp().values()), "nada enfriado por el eco")

# --- herramienta larga (silencio > OC_SILENCIO_S) no es cuelgue
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1,
                      env=entorno(FAKE_OC_MODO="tool_larga", FAKE_OC_TOOL_S=5, OC_SILENCIO_S=2))
ok("ESTADO: hecho" in out and "colgado" not in out, f"tool larga no es colgado: {out}")
ok(disp()[M1]["ok"] is True, "tool larga no enfría el modelo")

# --- todos fallan
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="error402"))
ok("ESTADO: parado" in out and "sin modelo gratis" in out and len(registro()) == 3, f"todos fallan: {out}")
estp = json.loads(sorted((HOME / "trabajos").iterdir())[-1].joinpath("estado.json").read_text(encoding="utf-8"))
ok(estp["estado"] == "parado" and estp["sin_modelo"] and chr(10) not in estp["aviso"], f"aviso de una línea: {estp['aviso']}")
fin_md = sorted((HOME / "trabajos").iterdir())[-1].joinpath("final.md").read_text(encoding="utf-8")
ok("Lo que llevaba hecho" in fin_md and "Archivos cambiados" in fin_md, "final.md con lo hecho")
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()][-1:] == [M1], f"O2: todos enfriados → se prueban igual: {out}")

# --- encargo largo y --archivo van con -f
limpiar()
oc_cli("hacer", "--cwd", str(obra), "--texto", "y" * 7000, "--modelo", M1)
ok(registro()[0]["adjunto"] and registro()[0]["adjunto"].endswith("encargo.md"), "texto largo con -f")
ok(len(registro()[0]["mensaje"]) < 300, "mensaje corto")
arch = tmp / "tarea.md"
arch.write_text("haz algo", encoding="utf-8")
oc_cli("hacer", "--cwd", str(obra), "--archivo", str(arch), "--modelo", M1)
ok(Path(registro()[1]["adjunto"]).name == "tarea.md", "--archivo con -f")

# --- lanzar / esperar / estado / parar con un trabajo lento
limpiar()
out, _, rc, _ = oc_cli("lanzar", "--cwd", str(obra), "--texto", "x", "--modelo", M1, env=entorno(FAKE_OC_MODO="lento"))
tid = out.strip()
ok(rc == 0 and len(tid.split("-")) == 3, f"lanzar imprime solo el id: {out!r}")
out, _, _, _ = oc_cli("esperar", tid, "--max-s", "4", env=entorno(FAKE_OC_MODO="lento"))
ok(f"ID: {tid}" in out and "ESTADO: trabajando" in out and "write hecho" in out, f"esperar mientras trabaja: {out}")
est = json.loads(oc_cli("estado", tid)[0])
ok(est["estado"] == "trabajando" and est["modelo"] == M1 and est["servidor_vivo"], f"estado vivo: {est}")
glob = json.loads(oc_cli("estado")[0])
ok(glob["modo"] == "off" and glob["trabajos"][-1]["id"] == tid and len(glob["modelos"]) == 3, f"estado global: {glob}")
(HOME / "modo.json").write_text(json.dumps({"modo": "on", "modelo": M1}), encoding="utf-8")
ok(json.loads(oc_cli("estado")[0])["modo"] == "on", "lee modo.json")
out, _, _, t = oc_cli("parar", tid)
fin = json.loads(out)
ok(fin["estado"] == "parado" and not fin["servidor_vivo"], f"parar: {out}")
out, _, _, _ = oc_cli("esperar", tid, "--max-s", "5")
ok("ESTADO: parado" in out, "esperar tras parar")
time.sleep(1)
ok((HOME / "trabajos" / tid / "final.md").read_text(encoding="utf-8").strip() != "", "final parcial al parar")

# --- modelos
mods = json.loads(oc_cli("modelos")[0])
ok([m["modelo"] for m in mods] == [M1, M2, M3] and mods[0]["nota"] == 30 and mods[2]["nota"] is None, "modelos")
ok("ok" in mods[0] and "motivo" in mods[0] and "hora" in mods[0], "modelos con disponibilidad")

# --- probar corta si un modelo cobra
limpiar()
out, _, _, _ = oc_cli("probar", "--modelo", M1, "--modelo", M2, env=entorno(FAKE_OC_MODO="coste"))
ok("cobra" in out and len(registro()) == 1, f"probar para tras cobrar: {out} {registro()}")

# --- probar (de uno en uno) y --fondo
limpiar()
out, _, _, _ = oc_cli("probar", "--modelo", M1, "--modelo", M2, env=entorno(FAKE_OC_MODOS=f"{M1}=error402,{M2}=ok"))
lineas = out.strip().splitlines()
ok(len(lineas) == 2 and lineas[0].startswith(M1 + ": 402") and lineas[1].startswith(M2 + ": ok"), f"probar: {out}")
ok(disp()[M1]["ok"] is False and disp()[M2]["ok"] is True, "probar actualiza disponibles")
limpiar()
out, _, _, t = oc_cli("probar", "--modelo", M2, "--fondo", env=entorno(FAKE_OC_MODO="ok"))
ok("segundo plano" in out and t < 5, "probar --fondo vuelve al momento")
for _ in range(40):
    if (HOME / "disponibles.json").exists():
        break
    time.sleep(0.5)
ok((HOME / "disponibles.json").exists() and disp()[M2]["ok"] is True, "probar --fondo termina y apunta")

# --- permisos 1.19.5: ninguna regla en ask, PWD = carpeta del trabajo (con espacios y ñ), editar solo dentro
raro = tmp / "año con espacio" / "trab"
raro.mkdir(parents=True)
os.environ["PWD"] = str(tmp)  # como deja Git Bash: otra carpeta
eh = oc.env_hijo(modelo="opencode/x-free", cwd=str(raro))
ok(eh["PWD"] == str(raro.resolve()) and "OLDPWD" not in eh, f"PWD del hijo = su carpeta: {eh['PWD']}")
cfgp = json.loads(eh["OPENCODE_CONFIG_CONTENT"])["permission"]
ok(cfgp["*"] == "allow" and cfgp["external_directory"] == "deny" and cfgp["doom_loop"] == "deny", f"permisos base: {cfgp}")
ok(list(cfgp)[0] == "*", "el * va primero: las reglas posteriores mandan")
planas = [cfgp[k] if isinstance(cfgp[k], str) else list(cfgp[k].values()) for k in cfgp]
ok("ask" not in json.dumps(planas), "ninguna regla en ask")
ok(cfgp["edit"]["**/" + "/".join(raro.resolve().parts[-3:]) + "/**"] == "allow" and cfgp["edit"]["*"] == "deny", f"edit con espacios y ñ: {cfgp['edit']}")
limpiar()
oc_cli("hacer", "--cwd", str(raro), "--texto", "x", "--modelo", M2, env=entorno(PWD=str(tmp)))
ok(Path(registro()[0]["pwd"]).resolve() == raro.resolve(), f"opencode recibe PWD de su carpeta: {registro()[0]['pwd']}")


def ultimo_trabajo():
    d = sorted((HOME / "trabajos").glob("2*"))[-1]
    return json.loads((d / "estado.json").read_text(encoding="utf-8")), (d / "progreso.log").read_text(encoding="utf-8")


MARCAS = tmp / "marcas"
MARCAS.mkdir()


def lim_marcas():
    for f in MARCAS.glob("*"):
        f.unlink()


# --- cuota a media tarea: espera lo que dice el aviso, cuenta atrás, MISMO modelo y MISMA sesión
limpiar()
lim_marcas()
t = time.time()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo largo",
                      env=entorno(FAKE_OC_MODOS=f"{M1}=cuota_una", FAKE_OC_MARCAS=MARCAS, OC_CUENTA_S=1))
est, prog = ultimo_trabajo()
rr = registro()
ok("ESTADO: hecho" in out, f"cuota y sigue: {out}")
ok([r["modelo"] for r in rr] == [M1, M1], f"reintenta el mismo modelo: {[r['modelo'] for r in rr]}")
ok(rr[1]["sesion"] == "ses_fake" and "Sigue con la tarea" in rr[1]["mensaje"], f"misma sesión, sin empezar de cero: {rr[1]}")
ok("esperando: aa-free pidió esperar 3 s por cuota · quedan 3 s" in prog and "quedan 1 s" in prog, f"cuenta atrás: {prog}")
ok(3 <= est["espera_cuota_s"] <= 5 and est["segundos"] >= est["espera_cuota_s"], f"espera_cuota_s y segundos: {est['espera_cuota_s']} {est['segundos']}")
ok("paso 1 · write parcial.txt · 2 s" in prog and "[completed]" not in prog, f"pasos legibles: {prog}")
ok(re.search(r"terminó en \d+ s\s*$", prog), "última línea: terminó en")
ok(disp()[M1]["ok"] is True, "tras reintentar bien, el modelo queda ok")

# --- retirado (410): siguiente free al momento, misma sesión, sin esperar
limpiar()
lim_marcas()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODOS=f"{M1}=retirado,{M2}=ok", OC_CUENTA_S=1))
est, prog = ultimo_trabajo()
rr = registro()
ok("ESTADO: hecho" in out and [r["modelo"] for r in rr] == [M1, M2], f"retirado salta: {out}")
ok(rr[1]["sesion"] == "ses_fake" and est["espera_cuota_s"] == 0 and t < 15, "misma sesión y sin espera")
ok(est["descartados"][M1].startswith("no disponible"), est["descartados"])

# --- clave caducada: aviso claro y siguiente
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODOS=f"{M1}=clave,{M2}=ok"))
est, prog = ultimo_trabajo()
ok("ESTADO: hecho" in out and est["descartados"][M1].startswith("clave caducada") and "clave caducada: aa-free" in prog, f"clave: {prog}")

# --- cuota permanente («Free usage limit reached») no se espera
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODOS=f"{M1}=cuota_log,{M2}=ok"))
est, _ = ultimo_trabajo()
ok("ESTADO: hecho" in out and est["espera_cuota_s"] == 0, "límite mensual: sin espera")

# --- simular.json: cuota, retirado y todos (sin llamar al modelo para ese intento)
SIM = HOME / "trabajos" / "simular.json"
limpiar()
SIM.write_text(json.dumps({"cuota": M1, "espera_s": 2}), encoding="utf-8")
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok", OC_CUENTA_S=1))
est, prog = ultimo_trabajo()
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()] == [M1], f"simular cuota: un solo intento real tras la espera: {registro()} {out}")
ok("pidió esperar 2 s por cuota" in prog and est["espera_cuota_s"] >= 2, prog)
limpiar()
SIM.write_text(json.dumps({"retirado": M1}), encoding="utf-8")
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()] == [M2], f"simular retirado: {registro()}")
limpiar()
SIM.write_text(json.dumps({"todos": True, "espera_s": 1}), encoding="utf-8")
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo", env=entorno(FAKE_OC_MODO="ok", OC_CUENTA_S=1))
est, prog = ultimo_trabajo()
fin_md = sorted((HOME / "trabajos").glob("2*"))[-1].joinpath("final.md").read_text(encoding="utf-8")
ok("ESTADO: parado" in out and registro() == [], f"simular todos: parado y sin llamar al modelo: {out}")
ok(est["estado"] == "parado" and est["sin_modelo"] and est["aviso"].startswith("sin modelo gratis") and chr(10) not in est["aviso"], est["aviso"])
ok(fin_md.startswith("sin modelo gratis") and "Archivos cambiados" in fin_md and "terminó en" in prog, fin_md)
SIM.unlink()
limpiar()

# --- parar durante la cuenta atrás
limpiar()
lim_marcas()
SIM.write_text(json.dumps({"cuota": M1, "espera_s": 60}), encoding="utf-8")
out, _, _, _ = oc_cli("lanzar", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok", OC_CUENTA_S=1))
tid = out.strip()
time.sleep(4)
ok("quedan" in (HOME / "trabajos" / tid / "progreso.log").read_text(encoding="utf-8"), "cuenta atrás en marcha")
out, _, _, t = oc_cli("parar", tid)
ok(json.loads(out)["estado"] == "parado" and t < 15, f"parar corta la espera: {out}")
SIM.unlink()
limpiar()

# --- F6: un retirado no vuelve hasta que el refresco lo liste otra vez Y pasen 24 h
ahora_ms = int(time.time() * 1000)
H = 3600_000
(Path(os.environ["OC_HOME"])).mkdir(parents=True, exist_ok=True)
cache_f = Path(os.environ["OC_HOME"]) / "modelos_free.json"
cache_f.write_text(json.dumps({"ts": time.time() - 3 * H / 1000, "modelos": [M2]}), encoding="utf-8")
dret = {M1: {"ok": False, "motivo": "no disponible", "ts": ahora_ms - 2 * H}}
ok(oc.candidatos([(M1, 3), (M2, 2)], dret, ahora_ms, enfriados_al_final=True) == [M2], "retirado hace 2 h: fuera, también con enfriados_al_final")
dret[M1]["ts"] = ahora_ms - 30 * H
ok(oc.candidatos([(M1, 3), (M2, 2)], dret, ahora_ms) == [M2], "retirado hace 30 h pero el refresco no lo lista: sigue fuera")
cache_f.write_text(json.dumps({"ts": time.time() - 3, "modelos": [M1, M2]}), encoding="utf-8")
ok(oc.candidatos([(M1, 3), (M2, 2)], dret, ahora_ms) == [M1, M2], "listado de nuevo tras el fallo y > 24 h: vuelve")
dret[M1]["ts"] = ahora_ms - 2 * H
ok(oc.candidatos([(M1, 3), (M2, 2)], dret, ahora_ms) == [M2], "listado pero < 24 h: sigue fuera")
dcuo = {M1: {"ok": False, "motivo": "cuota", "ts": ahora_ms - 15 * 60_000}}
ok(oc.candidatos([(M1, 3), (M2, 2)], dcuo, ahora_ms) == [M1, M2], "la cuota sigue con su enfriado corto (10 min)")
cache_f.unlink()

# --- F10: una tarea que solo responde texto deja «paso N · respuesta · S s»
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", M1, env=entorno(FAKE_OC_MODO="solo_texto"))
est, prog = ultimo_trabajo()
ok("ESTADO: hecho" in out and re.search(r"paso 1 · respuesta · \d+ s", prog) and "[completed]" not in prog, f"respuesta como paso: {prog}")

# --- F9: {"todos": true, "tras_pasos": N}: el primer modelo trabaja de verdad N pasos y luego todo da cuota (con reintentos)
SIM = HOME / "trabajos" / "simular.json"
limpiar()
SIM.write_text(json.dumps({"todos": True, "tras_pasos": 3, "espera_s": 1}), encoding="utf-8")
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo largo", env=entorno(FAKE_OC_MODO="lento", OC_CUENTA_S=1), timeout=120)
est, prog = ultimo_trabajo()
fin_md = sorted((HOME / "trabajos").glob("2*"))[-1].joinpath("final.md").read_text(encoding="utf-8")
ok("ESTADO: parado" in out and len(registro()) == 1, f"tras_pasos: solo el primer modelo corre de verdad: {out[:300]} {registro()}")
ok("paso 3 · write hecho2.txt" in prog and "paso 4" not in prog and "simulado:" in prog, f"3 pasos reales y luego simulado: {prog}")
ok(est["sin_modelo"] and "hecho0.txt, hecho1.txt, hecho2.txt" in fin_md and est["sesion"] == "ses_fake", f"lo que llevaba hecho con contenido real: {fin_md}")
SIM.unlink()
limpiar()


# --- P3: el opencode hijo no carga nada de Claude Code; bash no escribe fuera de la carpeta
eh = oc.env_hijo(modelo="opencode/x-free", cwd=str(obra))
ok(all(eh.get(v) == "1" for v in ("OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS",
                                  "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT", "OPENCODE_DISABLE_EXTERNAL_SKILLS")),
   "el hijo no lee skills, CLAUDE.md ni agentes de Claude Code")
pb = oc.permisos_cwd(str(obra))["bash"]
for cmd in ("echo x > /tmp/a", "echo x >> C:/otra/a", "echo x > ~/a", "echo x >/etc/a", "echo x > ../a", 'echo x > "/tmp/a"',
            "mkdir /tmp/d", "mkdir -p C:/d", "touch ../a", "cp a.txt /tmp/b", "mv a ../b", "echo x | tee /tmp/a"):
    ok(oc.bash_prohibido(cmd, pb), f"bash fuera de la carpeta bloqueado: {cmd}")
for cmd in ("echo x > dentro.txt", "mkdir sub", "cp a.txt b.txt", "python -m pytest -q", "echo x > sub/a.txt", "ls /tmp"):
    ok(not oc.bash_prohibido(cmd, pb), f"bash normal permitido: {cmd}")

# --- P4: final.md con lo que llevaba hecho (pasos, archivos leídos/cambiados, último texto)
limpiar()
SIMP = HOME / "trabajos" / "simular.json"
SIMP.write_text(json.dumps({"todos": True, "tras_pasos": 3, "espera_s": 1}), encoding="utf-8")
oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo largo", env=entorno(FAKE_OC_MODO="lento", OC_CUENTA_S=1), timeout=120)
fin_md = sorted((HOME / "trabajos").glob("2*"))[-1].joinpath("final.md").read_text(encoding="utf-8")
ok("aún no había escrito nada" not in fin_md and "Pasos hechos:" in fin_md and "paso 1 · write hecho0.txt" in fin_md
   and "Archivos cambiados: hecho0.txt" in fin_md, f"P4: final.md con los pasos hechos: {fin_md}")
SIMP.unlink()

# --- P5: lo simulado nunca persiste (ni disponibles.json, ni retirados, ni enfriados)
limpiar()
for sim in ({"retirado": M1}, {"cuota": M1, "espera_s": 1}, {"todos": True, "espera_s": 1}):
    SIMP.write_text(json.dumps(sim), encoding="utf-8")
    oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok", OC_CUENTA_S=1))
    d_ = json.loads((HOME / "disponibles.json").read_text(encoding="utf-8")) if (HOME / "disponibles.json").exists() else {}
    ok(all(v.get("ok") is True for v in d_.values()), f"P5: nada simulado queda como fallo en disponibles.json con {sim}: {d_}")
    if (HOME / "disponibles.json").exists():
        (HOME / "disponibles.json").unlink()
SIMP.unlink()
limpiar()


# --- P6: «Free usage limit reached» es el tope de toda la cuenta gratis de Zen, no de un modelo
ZEN = HOME / "zen_tope.json"
AVISO_ZEN = ("se acabó el uso gratis de opencode por ahora (límite de opencode, no de un modelo) · vuelve solo cuando lo "
             "reponga · mientras, usa /freebuff o `modelo <otro gratis>`")


def trabajos_zen():
    return sorted((HOME / "trabajos").glob("2*"))


limpiar()
if ZEN.exists():
    ZEN.unlink()
t = time.time()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo", env=entorno(FAKE_OC_MODO="tope_zen", OC_MODELOS_FREE=f"{M1},{M2}"))
d_ = trabajos_zen()[-1]
est = json.loads((d_ / "estado.json").read_text(encoding="utf-8"))
prog = (d_ / "progreso.log").read_text(encoding="utf-8")
fin_md = (d_ / "final.md").read_text(encoding="utf-8")
ok("ESTADO: parado" in out and len(registro()) == 1, f"P6: al ver el tope se para sin probar los demás: {[r['modelo'] for r in registro()]}")
ok(est["aviso"] == AVISO_ZEN and est["sin_modelo"], f"P6: aviso exacto de una línea: {est['aviso']}")
ok(prog.count("límite gratis de opencode alcanzado") == 1 and AVISO_ZEN not in prog, f"P6: el progreso dice otra cosa que el aviso: {prog}")
ok(fin_md.startswith(AVISO_ZEN) and "Lo que llevaba hecho" in fin_md, f"P6: final.md = aviso + lo hecho: {fin_md}")
ok(ZEN.exists() and not (HOME / "disponibles.json").exists(), "P6: enfriado global apuntado y nada por modelo")
ok(est["espera_cuota_s"] == 0, "P6: no espera como una cuota por minuto")

# --- dentro del enfriado: un solo sondeo; si sigue el tope, para
limpiar()
out, _, _, t = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo", env=entorno(FAKE_OC_MODO="tope_zen", OC_MODELOS_FREE=f"{M1},{M2}"))
ok("ESTADO: parado" in out and len(registro()) == 1 and t < 20, f"P6: 1 sondeo y para ({len(registro())} llamadas, {t:.1f} s)")
# si ya repuso, el sondeo pasa y el trabajo sigue (sondeo + trabajo)
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "haz algo", env=entorno(FAKE_OC_MODO="ok", OC_MODELOS_FREE=f"{M1},{M2}"))
ok("ESTADO: hecho" in out and len(registro()) == 2 and not ZEN.exists(), f"P6: repuesto: sondeo ok y sigue; borra el enfriado ({len(registro())})")

# --- modelo fijado a mano que no es de Zen: no le afecta ni siquiera con el enfriado puesto
ZEN.write_text(json.dumps({"ts": time.time()}), encoding="utf-8")
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", "--modelo", "nvidia/z-ai/glm-5.3",
                      env=entorno(FAKE_OC_MODO="ok", OC_CLAVES=str(claves_tmp)))
ok("ESTADO: hecho" in out and [r["modelo"] for r in registro()] == ["nvidia/z-ai/glm-5.3"], f"P6: nvidia sin sondeo ni parada: {out[:200]}")
# enfriado caducado (> 30 min): se trabaja normal, sin sondeo
ZEN.write_text(json.dumps({"ts": time.time() - 3600}), encoding="utf-8")
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok", OC_MODELOS_FREE=f"{M1},{M2}"))
ok("ESTADO: hecho" in out and len(registro()) == 1, "P6: enfriado caducado: sin sondeo")
if ZEN.exists():
    ZEN.unlink()
limpiar()


# --- P7: lo simulado vale para los trabajos siguientes mientras exista simular.json (simulado_estado.json), y no toca lo real
limpiar()
SIM7 = HOME / "trabajos" / "simular.json"
SE7 = HOME / "trabajos" / "simulado_estado.json"
if SE7.exists():
    SE7.unlink()
SIM7.write_text(json.dumps({"retirado": M1}), encoding="utf-8")
oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok(SE7.exists() and json.loads(SE7.read_text(encoding="utf-8"))[M1]["motivo"] == "no disponible", "P7: el retiro simulado queda en simulado_estado.json")
ok(not (HOME / "disponibles.json").exists() or M1 not in disp() or disp()[M1]["ok"] is True, "P7: disponibles.json real intacto")
SIM7.write_text(json.dumps({"cuota": "otro-free"}), encoding="utf-8")  # simular.json sigue ahí, con otro contenido
limpiar(conservar_simulado=True)
oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok([r["modelo"] for r in registro()] == [M2], f"P7: el retirado simulado no vuelve en el trabajo siguiente: {[r['modelo'] for r in registro()]}")
SIM7.unlink()  # al quitar simular.json deja de contar
limpiar()
oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="ok"))
ok([r["modelo"] for r in registro()] == [M1], f"P7: sin simular.json el modelo vuelve: {[r['modelo'] for r in registro()]}")
if SE7.exists():
    SE7.unlink()
limpiar()


# --- P8: con simular.json la simulación va primero, aunque el enfriado del tope Zen esté puesto
ZEN8 = HOME / "zen_tope.json"
SIM8 = HOME / "trabajos" / "simular.json"
ZEN8.write_text(json.dumps({"ts": time.time()}), encoding="utf-8")
SIM8.write_text(json.dumps({"cuota": M1, "espera_s": 2}), encoding="utf-8")
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x",
                      env=entorno(FAKE_OC_MODO="ok", OC_MODELOS_FREE=f"{M1},{M2}", OC_CUENTA_S=1))
est8, prog8 = ultimo_trabajo()
ok("ESTADO: hecho" in out and "pidió esperar 2 s por cuota · quedan 2 s" in prog8 and "quedan 1 s" in prog8
   and est8["espera_cuota_s"] >= 2 and "límite gratis de opencode" not in prog8, f"P8: espera simulada entera pese al tope Zen: {prog8}")
SIM8.unlink()
if ZEN8.exists():
    ZEN8.unlink()
limpiar()

# --- O2: enfriados al final (sin --consola); los retirados siguen fuera
limpiar()
ahora_o2 = int(time.time() * 1000)
(HOME / "disponibles.json").write_text(json.dumps({M1: {"ok": False, "motivo": "cuota", "ts": ahora_o2}}), encoding="utf-8")
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="error402"))
ok([r["modelo"] for r in registro()] == [M2, M3, M1], f"O2: el enfriado va al final de la cadena: {registro()}")
limpiar()
(HOME / "disponibles.json").write_text(json.dumps({M1: {"ok": False, "motivo": "no disponible", "ts": ahora_o2}}), encoding="utf-8")
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODO="error402"))
ok(M1 not in [r["modelo"] for r in registro()], f"O2: el retirado sigue fuera: {registro()}")
limpiar()

# --- nota de herramientas cli-anything en el texto de cada trabajo nuevo
HUB = tmp / "hub"
(HUB / ".venv" / "Scripts").mkdir(parents=True)
(HUB / ".venv" / "Scripts" / "cli-anything-mermaid.exe").write_text("", encoding="utf-8")
sk_dir = HUB / ".venv" / "Lib" / "site-packages" / "cli_anything" / "mermaid" / "skills"
sk_dir.mkdir(parents=True)
(sk_dir / "SKILL.md").write_text("# skill mermaid\n", encoding="utf-8")
gobra = tmp / "gobra"
(gobra / ".git").mkdir(parents=True)
env_n = entorno(CLI_HUB_RAIZ=str(HUB), FAKE_OC_MODO="ok")
limpiar()
oc_cli("hacer", "--cwd", str(gobra), "--texto", "haz un mermaid del flujo", "--modelo", M1, env=env_n)
msg_n = Path(registro()[0]["adjunto"]).read_text(encoding="utf-8")  # la nota lleva saltos de línea: va en encargo.md, no en el argv
ok(msg_n.startswith("haz un mermaid del flujo") and "Herramienta ya instalada para esta tarea" in msg_n
   and ".free/cli-mermaid-SKILL.md" in msg_n and msg_n.count("Herramienta ya instalada") == 1, f"nota en --texto: {msg_n}")
ok((gobra / ".free" / "cli-mermaid-SKILL.md").read_text(encoding="utf-8") == "# skill mermaid\n", "SKILL.md copiado a .free")
exc = (gobra / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
ok(".free/" in exc and exc.count(".free/") == 1, f".free/ fuera de git: {exc}")
oc_cli("hacer", "--cwd", str(gobra), "--texto", "otro mermaid", "--modelo", M1, env=env_n)
ok((gobra / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines().count(".free/") == 1, "exclude sin duplicar")
# sin coincidencia: texto intacto y sin .free nuevo
limpiar()
oc_cli("hacer", "--cwd", str(obra), "--texto", "crea algo", "--modelo", M1, env=env_n)
ok(registro()[0]["mensaje"] == "crea algo" and not (obra / ".free").exists(), "sin coincidencia: texto intacto")
# encargo largo: la nota va en encargo.md
limpiar()
largo = "mermaid " + "y" * 7000
oc_cli("hacer", "--cwd", str(gobra), "--texto", largo, "--modelo", M1, env=env_n)
enc = Path(registro()[0]["adjunto"])
ok(enc.name == "encargo.md" and enc.read_text(encoding="utf-8").startswith(largo)
   and "Herramienta ya instalada" in enc.read_text(encoding="utf-8"), "nota en encargo.md")
# --archivo: el original no se toca; la copia del driver lleva la nota
limpiar()
orig = tmp / "pide.md"
orig.write_text("dibuja un mermaid", encoding="utf-8")
oc_cli("hacer", "--cwd", str(gobra), "--archivo", str(orig), "--modelo", M1, env=env_n)
adj = Path(registro()[0]["adjunto"])
ok(orig.read_text(encoding="utf-8") == "dibuja un mermaid", "el archivo del usuario no se modifica")
ok(adj != orig and adj.name == "pide.md" and "Herramienta ya instalada" in adj.read_text(encoding="utf-8")
   and adj.read_text(encoding="utf-8").startswith("dibuja un mermaid"), f"copia con nota: {adj}")
# --archivo sin coincidencia: se adjunta el original
limpiar()
oc_cli("hacer", "--cwd", str(gobra), "--archivo", str(arch), "--modelo", M1, env=env_n)
ok(Path(registro()[0]["adjunto"]) == arch.resolve(), "sin nota se adjunta el original")
# reintento: la nota no se duplica
limpiar()
env_n2 = entorno(CLI_HUB_RAIZ=str(HUB), FAKE_OC_MODOS=f"{M1}=error402,{M2}=ok")
oc_cli("hacer", "--cwd", str(gobra), "--texto", "un mermaid", env=env_n2)
ok(all(r["mensaje"].count("Herramienta ya instalada") <= 1 for r in registro()) and len(registro()) == 2, "sin nota doble en reintentos")
# módulo que no se puede importar: el trabajo sigue sin nota
limpiar()
os.environ["CLI_HUB_RAIZ"] = str(HUB)
ok("Herramienta ya instalada" in oc._con_nota("un mermaid", gobra), "_con_nota en proceso añade la nota")
_prev = sys.modules.get("nota_cli")
sys.modules["nota_cli"] = None  # import falla
ok(oc._con_nota("un mermaid", gobra) == "un mermaid", "sin módulo importable, el trabajo sigue sin nota")
if _prev is None:
    del sys.modules["nota_cli"]
else:
    sys.modules["nota_cli"] = _prev
del os.environ["CLI_HUB_RAIZ"]
limpiar()

# --- exe real, mensaje nunca multilínea en el argv, guarda de arranque
limpiar()
multi = "primera línea\nsegunda con & y %PATH% y \"comillas\"\ntercera"
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", multi, env=entorno(FAKE_OC_MODOS=f"{M1}=ok"))
rr = registro()
ok("ESTADO: hecho" in out and len(rr) == 1, f"texto multilínea: {out[:200]}")
av = rr[0]["argv"]
ok(all("\n" not in x and "\r" not in x for x in av), f"argv sin saltos de línea: {av}")
ok(av[av.index("-m") + 1] == rr[0]["modelo"] and av[av.index("--format") + 1] == "json", f"lleva -m y --format json: {av}")
ok(rr[0]["adjunto"] and multi in Path(rr[0]["adjunto"]).read_text(encoding="utf-8"), "-f lleva el texto completo")
# el driver, directamente: mensaje multilínea sin adjunto va a un archivo del trabajo y sale MENSAJE_ADJUNTO
limpiar()
dl = tmp / "dlogs1"
CORRE = ("m = sys.argv[1]; msg = sys.argv[2]; adj = sys.argv[3] or None; d = sys.argv[4]\n"
         "import time; r = oc.correr(m, msg, d, adj, d, 30, time.time() + 60); print(r['motivo'], r['detalle'])")
def lanza(msg, adj, d, **extra):
    r = subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, %r); import oc\n" % str(Path(OC).parent) + CORRE,
                        M1, msg, adj or "", str(d)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=entorno(**{"FAKE_OC_MODOS": f"{M1}=ok", **extra}), timeout=60)
    return r.stdout + r.stderr
res = lanza(multi, None, dl)
rr = registro()
ok(res.startswith("ok"), f"correr directo multilínea: {res}")
ok(all("\n" not in x for x in rr[0]["argv"]) and rr[0]["mensaje"] == oc.MENSAJE_ADJUNTO, f"mensaje = MENSAJE_ADJUNTO: {rr[0]['argv']}")
ok(Path(rr[0]["adjunto"]).read_text(encoding="utf-8") == multi and Path(rr[0]["adjunto"]).parent == dl, "texto completo en archivo de dlogs")
# reintento con HINT_REINTENTO: una sola línea (sin adjunto → archivo; con adjunto → aplanado)
limpiar()
msg_h = oc.armar_mensaje("arregla esto", True)
lanza(msg_h, None, tmp / "dlogs2")
rr = registro()
ok(all("\n" not in x for x in rr[0]["argv"]) and msg_h == Path(rr[0]["adjunto"]).read_text(encoding="utf-8"), "hint sin adjunto: archivo con el texto completo")
limpiar()
adj = tmp / "adj.md"
adj.write_text("encargo", encoding="utf-8")
lanza(oc.armar_mensaje(oc.MENSAJE_ADJUNTO, True), adj, tmp / "dlogs3")
rr = registro()
ok(all("\n" not in x and "\r" not in x for x in rr[0]["argv"]) and oc.HINT_REINTENTO in rr[0]["mensaje"]
   and Path(rr[0]["adjunto"]) == adj.resolve(), f"hint con adjunto: aplanado a una línea: {rr[0]['argv']}")
# .cmd: caracteres de cmd.exe también van por archivo
ok(oc._mensaje_peligroso("hola & adios", True) and not oc._mensaje_peligroso("hola & adios", False)
   and oc._mensaje_peligroso("a\nb", False) and not oc._mensaje_peligroso("hola mundo", True), "_mensaje_peligroso")

# binario(): exe real. Rutas inyectables (oc.REAL, oc.REAL_NUEVO) y shim .cmd falso
_antes = (oc.REAL, oc.REAL_NUEVO, os.environ.get("PATH"), os.environ.pop("OC_BIN", None))
try:
    npm = tmp / "npmfalso"
    exe_nuevo = npm / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
    exe_nuevo.parent.mkdir(parents=True)
    exe_nuevo.write_text("x", encoding="utf-8")
    oc.REAL = tmp / "viejo" / "opencode.exe"
    oc.REAL_NUEVO = exe_nuevo
    ok(oc.binario() == [str(exe_nuevo)], "binario: ruta nueva @opencode/cli")
    viejo = tmp / "viejo" / "opencode.exe"
    viejo.parent.mkdir()
    viejo.write_text("x", encoding="utf-8")
    ok(oc.binario() == [str(viejo)], "binario: el REAL viejo primero")
    oc.REAL = tmp / "nada1.exe"
    oc.REAL_NUEVO = tmp / "nada2.exe"
    (npm / "opencode.cmd").write_text('@ECHO off\r\nSET dp0=%~dp0\r\n"%dp0%\\node_modules\\@opencode\\cli\\bin\\opencode.exe" %*\r\n', encoding="utf-8")
    os.environ["PATH"] = str(npm)
    b = oc.binario()
    ok(len(b) == 1 and Path(b[0]).resolve() == exe_nuevo.resolve(), f"binario: shim .cmd apunta al exe: {b}")
    exe_nuevo.unlink()
    b = oc.binario()
    ok(len(b) == 1 and b[0].lower().endswith("opencode.cmd"), f"binario: sin exe, el shim: {b}")
finally:
    oc.REAL, oc.REAL_NUEVO = _antes[0], _antes[1]
    os.environ["PATH"] = _antes[2]
    if _antes[3] is not None:
        os.environ["OC_BIN"] = _antes[3]

# guarda de arranque: salió sin eventos y con otro modelo → error de invocación, un intento, sin marcar ni bajar
limpiar()
out, _, _, _ = oc_cli("hacer", "--cwd", str(obra), "--texto", "x", env=entorno(FAKE_OC_MODOS=f"{M1}=arranque_mal,{M2}=ok"))
est, prog = ultimo_trabajo()
ok("ESTADO: error" in out and "no arrancó con el modelo pedido" in (out + est.get("error", "")), f"arranque: {out[:300]} {est.get('error')}")
ok(len(registro()) == 1, f"arranque: un solo intento: {len(registro())}")
ok(not (HOME / "disponibles.json").exists() or all(not k.startswith(M1) for k in disp()), "arranque: el modelo no se marca")
res = lanza("x", None, tmp / "dlogs4", FAKE_OC_MODOS=f"{M1}=arranque_mal")
ok(res.startswith("arranque") and "otro/modelo" in res, f"correr devuelve motivo arranque: {res}")
limpiar()

# sin_herramientas (medir visión): servidor propio (--standalone, si no manda la config del servicio compartido) y todos los
# permisos en deny; el adjunto -f sigue yendo
limpiar()
CORRE_SIN = CORRE.replace("time.time() + 60)", "time.time() + 60, sin_herramientas=True)")
r_sin = subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, %r); import oc\n" % str(Path(OC).parent) + CORRE_SIN,
                        M1, "pregunta", str(adj), str(tmp / "dlogs_sin")], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=entorno(FAKE_OC_MODOS=f"{M1}=ok"), timeout=60)
rs = registro()[0]
cfg_sin = json.loads(rs["config_txt"])
ok(r_sin.stdout.startswith("ok") and "--standalone" in rs["argv"] and rs["adjunto"] == str(adj.resolve()), f"sin_herramientas: {r_sin.stdout} {rs['argv']}")
# antes: permission == {"*": "deny"}; con todo en deny Zen rechaza la petición («Free usage limit reached», retryAfter 24 h): exige
# alguna herramienta. Ahora: «*» allow y deny explícito de shell, read, edit, glob, grep, web, skill y subagentes (queda solo
# execute, un JavaScript restringido sin archivos ni procesos)
perm_sin = cfg_sin["permission"]
ok(perm_sin.get("*") == "allow" and all(perm_sin.get(k) == "deny" for k in ("shell", "read", "edit", "glob", "grep", "webfetch", "websearch", "skill", "subagent", "external_directory"))
   and cfg_sin["share"] == "disabled", f"sin_herramientas: herramientas en deny: {cfg_sin}")
limpiar()
lanza("pregunta", adj, tmp / "dlogs_con")
rc_ = registro()[0]
ok("--standalone" not in rc_["argv"] and json.loads(rc_["config_txt"])["permission"].get("read") != "deny", "correr normal: sin --standalone y con permisos de trabajo")
# modelos de PROPIOS (google/nvidia con clave del router): sin --standalone el servicio compartido no los enruta («Model unavailable»,
# medido 23-11 con 2.2.5), con servidor propio sí: llevan --standalone y su config de permisos sí rige
limpiar()
M_PROPIO = "google/gemini-3.5-flash-lite"
subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, %r); import oc\n" % str(Path(OC).parent) + CORRE,
                M_PROPIO, "pregunta", str(adj), str(tmp / "dlogs_propio")], capture_output=True, text=True,
               env=entorno(FAKE_OC_MODOS=f"{M_PROPIO}=ok"), timeout=60)
rp = registro()[0]
ok("--standalone" in rp["argv"] and rp["modelo"] == M_PROPIO, f"PROPIOS lleva --standalone: {rp['argv']}")
limpiar()

# varios adjuntos (fotogramas): cada uno con su -f
limpiar()
CORRE_MULTI = CORRE.replace("time.time() + 60)", "time.time() + 60, adjuntos_extra=[sys.argv[5], sys.argv[6]])")
subprocess.run([sys.executable, "-c", "import sys, json; sys.path.insert(0, %r); import oc\n" % str(Path(OC).parent) + CORRE_MULTI,
                M1, "pregunta", str(adj), str(tmp / "dlogs_multi"), "x1.png", "x2.png"], capture_output=True, text=True,
               env=entorno(FAKE_OC_MODOS=f"{M1}=ok"), timeout=60)
am = registro()[0]["argv"]
ok(am.count("-f") == 3 and am[am.index("x1.png") - 1] == "-f" and am[am.index("x2.png") - 1] == "-f", f"adjuntos_extra: {am}")
limpiar()

# opencode 2.2.5: el evento error trae {type, message, status} sin «data»: el detalle no queda vacío y se clasifica
for tipo, msg, st, motivo in (
        ("provider.quota", "Add usage credits or subscribe", 402, "402"),
        ("provider.invalid-request", "The model 'x' has reached its end of life and is no longer available.", 410, "no disponible"),
        ("provider.no-route", "Model unavailable: google/x", None, "no disponible"),
        ("provider.free-limit", "Free usage limit reached. Connect a provider", 429, "cuota")):
    ev225 = {"type": "error", "error": {"type": tipo, "message": msg, **({"status": st} if st else {}),
                                         "response": {"body": "x" * 5000}}}
    t225, s225 = oc.mensaje_error(ev225)
    ok(msg in t225 and len(t225) < 600, f"mensaje_error 2.2.5 ({tipo}): {t225[:80]!r}")
    ok(oc.clasificar(t225, s225) == motivo, f"clasificar 2.2.5 ({tipo}) = {oc.clasificar(t225, s225)}")


print(f"COMPROBADOS {n}")

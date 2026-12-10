#!/usr/bin/env python3
"""oc.py con --consola / --sesion, con el opencode falso (sin red). Prueba: `-s ID` en la línea de comando, `sesion`
guardada, espera del candado de carpeta con aviso, archivos_cambiados, cambio de modelo por cuota con modelo fijado,
`parado` con aviso si no queda ninguno, candado soltado, y que sin --consola nada cambia.
Usa CONSOLA_LATERAL_RAIZ y OC_HOME temporales. Imprime COMPROBADOS n; falla con assert."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp(prefix="check_ocons_"))
HOME, LAT = tmp / "home", tmp / "lateral"
os.environ["CONSOLA_LATERAL_RAIZ"] = str(LAT)  # antes de importar comun
sys.path.insert(0, str(RAIZ / "consola"))
import comun  # noqa: E402

OC = str(RAIZ / "opencode" / "oc.py")
FAKE = str(Path(__file__).resolve().parent / "fake_opencode.py")
REG = tmp / "registro.jsonl"
POT = tmp / "potencia.json"
M1, M2 = "opencode/aa-free", "opencode/bb-free"
POT.write_text(json.dumps({"modelos": {
    "oc:aa": {"nombre_opencode": M1, "notas": {"codigo-agentes": 30}},
    "oc:bb": {"nombre_opencode": M2, "notas": {"codigo-agentes": 20}}}}), encoding="utf-8")

# envoltorio: apunta argv, crea un archivo en la carpeta de trabajo y delega en el opencode falso
ENVOLTORIO = tmp / "envoltorio.py"
ENVOLTORIO.write_text(f'''import json, os, runpy, sys
with open({str(REG)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd()}}) + "\\n")
open(os.path.join(os.getcwd(), "nuevo_oc.txt"), "w").write("hola")
sys.argv = [{FAKE!r}] + sys.argv[1:]
runpy.run_path({FAKE!r}, run_name="__main__")
''', encoding="utf-8")

n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


def entorno(**extra):
    e = dict(os.environ)
    e.update(OC_HOME=str(HOME), OC_BIN=json.dumps([sys.executable, str(ENVOLTORIO)]), MODELOS_LIBRES_POTENCIA=str(POT),
             OC_SILENCIO_S="90", OC_ENFRIAR_H="3", PYTHONIOENCODING="utf-8", CONSOLA_LATERAL_RAIZ=str(LAT),
             OC_LANZAR_DIRECTO="1", CLI_HUB_RAIZ=str(tmp / "sin-hub"))
    for k in ("FAKE_OC_MODO", "FAKE_OC_MODOS"):
        e.pop(k, None)
    e.update({k: str(v) for k, v in extra.items()})
    return e


def cli(*args, env=None, timeout=90):
    r = subprocess.run([sys.executable, OC, *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env or entorno(), timeout=timeout)
    return r.stdout.strip(), r.returncode


def limpiar():
    for f in (HOME / "disponibles.json", REG):
        if f.exists():
            f.unlink()


def registro():
    return [json.loads(l) for l in REG.read_text(encoding="utf-8").splitlines()] if REG.exists() else []


def estado(tid):
    return json.loads((HOME / "trabajos" / tid / "estado.json").read_text(encoding="utf-8"))


def esperar_estado(tid, finales=("hecho", "parado", "error", "plazo"), max_s=60):
    fin = time.time() + max_s
    while time.time() < fin:
        e = estado(tid)
        if e.get("estado") in finales and e.get("fase") == "fin":
            return e
        time.sleep(0.3)
    raise AssertionError(f"el trabajo {tid} no acabó: {estado(tid)}")


def carpeta(nombre):
    d = tmp / nombre
    d.mkdir()
    (d / "viejo.txt").write_text("v")
    return d


# --- 1. éxito con --consola y --sesion: -s en la línea, sesion guardada, archivos_cambiados, candado soltado
limpiar()
c1 = carpeta("c1")
sal, rc = cli("lanzar", "--cwd", str(c1), "--texto", "haz algo", "--consola", "--sesion", "ses_previa")
tid = sal.splitlines()[-1]
e = esperar_estado(tid)
ok(e["estado"] == "hecho", f"hecho: {e}")
ok(e["consola"] is True, "consola true")
ok(e["sesion"] == "ses_fake", f"sesion = la de los eventos: {e['sesion']}")
ok(e["tarea"] == "haz algo", "tarea = texto que recibió el motor, sin historial")
reg = registro()
ok(len(reg) == 1 and reg[0]["argv"][reg[0]["argv"].index("-s") + 1] == "ses_previa", f"-s ID en la línea: {reg}")
ok(e["archivos_cambiados"] == ["nuevo_oc.txt"], f"archivos_cambiados: {e.get('archivos_cambiados')}")
ok(comun.quien_ocupa(c1) is None, "candado soltado al acabar")
ok(e["archivos_segun_motor"] == ["hecho0.txt"], f"T25: archivos_segun_motor: {e.get('archivos_segun_motor')}")
ok(isinstance(e.get("servidor_creado"), float) and abs(e["servidor_creado"] - time.time()) < 86400,
   f"T25: servidor_creado: {e.get('servidor_creado')}")

# --- T25: ruta_escrita lee write/edit/patch/multiedit de los eventos reales, relativa a la carpeta
import importlib.util  # noqa: E402
_sp = importlib.util.spec_from_file_location("oc_mod", OC)
oc_mod = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(oc_mod)


def ev_tool(tool, entrada, status="completed"):
    return {"type": "tool_use", "part": {"type": "tool", "tool": tool, "state": {"status": status, "input": entrada}}}


base25 = tmp / "base25"
ok(oc_mod.ruta_escrita(ev_tool("edit", {"filePath": str(base25 / "src" / "a.py")}), base25) == "src/a.py", "T25: edit")
ok(oc_mod.ruta_escrita(ev_tool("write", {"filePath": str(base25 / ".gitignore")}), base25) == ".gitignore", "T25: write punto")
ok(oc_mod.ruta_escrita(ev_tool("patch", {"path": str(base25 / "p.txt")}), base25) == "p.txt", "T25: patch con path")
ok(oc_mod.ruta_escrita(ev_tool("multiedit", {"filePath": str(base25 / "m.txt")}), base25) == "m.txt", "T25: multiedit")
ok(oc_mod.ruta_escrita(ev_tool("read", {"filePath": str(base25 / "r.txt")}), base25) is None, "T25: read no escribe")
ok(oc_mod.ruta_escrita(ev_tool("bash", {"command": "ls"}), base25) is None, "T25: bash no")
ok(oc_mod.ruta_escrita(ev_tool("edit", {"filePath": str(base25 / "x")}, "error"), base25) is None, "T25: edit fallido no cuenta")
ok(oc_mod.ruta_escrita(ev_tool("write", {"filePath": "C:/fuera/z.txt"}), base25).endswith("z.txt"), "T25: fuera de la carpeta, tal cual")
ok((HOME / "trabajos" / tid / "servidor.log").is_file(), "servidor.log lo abre el servidor")

# --- 2. --consola sin --sesion: conversación nueva (sin -s); tras ella sesion = la de los eventos
limpiar()
c2 = carpeta("c2")
sal, rc = cli("hacer", "--cwd", str(c2), "--texto", "otra", "--consola", "--max-s", "60")
ok("ESTADO: hecho" in sal, f"hacer --consola: {sal}")
ok("-s" not in registro()[0]["argv"], "sin --sesion no hay -s")

# --- 3. carpeta ocupada por otro motor: sale el aviso, espera y sigue al soltarse
limpiar()
c3 = carpeta("c3")
ok(comun.tomar_carpeta(c3, "freebuff", "fb-1", os.getpid()) is None, "tomo la carpeta como freebuff")
sal, rc = cli("lanzar", "--cwd", str(c3), "--texto", "espera", "--consola")
tid3 = sal.splitlines()[-1]
d3 = HOME / "trabajos" / tid3
fin = time.time() + 30
while time.time() < fin and "ocupada" not in (d3 / "progreso.log").read_text(encoding="utf-8"):
    time.sleep(0.3)
prog = (d3 / "progreso.log").read_text(encoding="utf-8")
ok("carpeta ocupada: freebuff" in prog, f"aviso en progreso.log: {prog!r}")
ok(estado(tid3)["fase"] == "esperando", "fase esperando")
time.sleep(2.5)
ok(estado(tid3)["estado"] == "trabajando" and registro() == [], "sigue esperando, opencode sin arrancar")
comun.soltar_carpeta(c3, "fb-1")
e3 = esperar_estado(tid3)
ok(e3["estado"] == "hecho" and len(registro()) == 1, f"al soltarse trabaja: {e3['estado']}")
ok(e3["archivos_cambiados"] == ["nuevo_oc.txt"], "el cambio de la espera no cuenta")
ok(comun.quien_ocupa(c3) is None, "candado soltado tras la espera")

# --- 4. modelo fijado que cae por cuota: pasa al siguiente gratis y lo apunta en descartados
limpiar()
c4 = carpeta("c4")
env = entorno(FAKE_OC_MODOS=f"{M1}=cuota_log")
sal, rc = cli("lanzar", "--cwd", str(c4), "--texto", "t", "--consola", "--modelo", M1, env=env)
e4 = esperar_estado(sal.splitlines()[-1])
ok(e4["estado"] == "hecho" and e4["modelo"] == M2, f"cambió de modelo: {e4['estado']} {e4['modelo']}")
ok(M1 in e4["descartados"] and "cuota" in e4["descartados"][M1], f"descartados: {e4['descartados']}")
ok([r["argv"][r["argv"].index("-m") + 1] for r in registro()] == [M1, M2], "intentó M1 y luego M2")

# --- 5. sin modelo que quede: parado con aviso en estado, progreso y final.md; candado soltado
limpiar()
c5 = carpeta("c5")
env = entorno(FAKE_OC_MODO="cuota_log")
sal, rc = cli("lanzar", "--cwd", str(c5), "--texto", "t", "--consola", "--modelo", M1, env=env)
tid5 = sal.splitlines()[-1]
e5 = esperar_estado(tid5)
d5 = HOME / "trabajos" / tid5
ok(e5["estado"] == "parado", f"parado: {e5['estado']}")
ok(e5["aviso"].startswith("sin modelo gratis:") and "cuota" in e5["aviso"], f"aviso: {e5['aviso']}")
ok(e5["aviso"] in (d5 / "progreso.log").read_text(encoding="utf-8"), "aviso en progreso.log")
ok(e5["aviso"] in (d5 / "final.md").read_text(encoding="utf-8"), "aviso en final.md")
ok(set(e5["descartados"]) == {M1, M2}, f"probó los dos: {e5['descartados']}")
ok(comun.quien_ocupa(c5) is None, "candado soltado con parado")
sal, rc = cli("esperar", tid5, "--max-s", "5")
ok("ESTADO: parado" in sal and "sin modelo gratis" in sal, f"esperar enseña el aviso: {sal}")

# --- 6. parar suelta el candado
limpiar()
c6 = carpeta("c6")
env = entorno(FAKE_OC_MODO="lento")
sal, rc = cli("lanzar", "--cwd", str(c6), "--texto", "largo", "--consola", env=env)
tid6 = sal.splitlines()[-1]
fin = time.time() + 30
while time.time() < fin and comun.quien_ocupa(c6) is None:
    time.sleep(0.3)
ok(comun.quien_ocupa(c6) is not None and comun.quien_ocupa(c6)["motor"] == "opencode", "candado tomado mientras trabaja")
cli("parar", tid6, env=env)
e6 = esperar_estado(tid6)
ok(e6["estado"] == "parado", f"parar: {e6['estado']}")
ok(comun.quien_ocupa(c6) is None, "candado soltado con parar")

# --- 7. sin --consola todo igual: sin -s, sin consola/sesion/archivos_cambiados, sin candados
limpiar()
c7 = carpeta("c7")
antes_cand = sorted(p.name for p in (LAT / "carpetas").glob("*")) if (LAT / "carpetas").is_dir() else []
sal, rc = cli("hacer", "--cwd", str(c7), "--texto", "normal", "--max-s", "60")
ok("ESTADO: hecho" in sal, f"hacer sin consola: {sal}")
tid7 = [p for p in sorted((HOME / "trabajos").iterdir(), key=lambda p: p.stat().st_mtime)][-1].name
e7 = estado(tid7)
ok("consola" not in e7 and "archivos_cambiados" not in e7, f"estado sin campos nuevos: {e7.keys()}")
ok("-s" not in registro()[0]["argv"], "sin -s")
ok(sorted(p.name for p in (LAT / "carpetas").glob("*")) == antes_cand if (LAT / "carpetas").is_dir() else True,
   "sin candados nuevos")

# --- 8. T11: con --proxy no se apunta nada en disponibles.json (ni fallos ni éxitos)
limpiar()
c8 = carpeta("c8")
sal, rc = cli("lanzar", "--cwd", str(c8), "--texto", "t", "--consola", "--proxy", "http://127.0.0.1:9",
              env=entorno(FAKE_OC_MODOS=f"{M1}=cuota_log"))
e8 = esperar_estado(sal.splitlines()[-1])
ok(e8["estado"] == "hecho" and e8["modelo"] == M2, f"con proxy cae y acaba: {e8['estado']} {e8['modelo']}")
ok(not (HOME / "disponibles.json").exists(), "con proxy no se escribe disponibles.json")
sal, rc = cli("lanzar", "--cwd", str(c8), "--texto", "t", "--consola", "--proxy", "http://127.0.0.1:9",
              env=entorno(FAKE_OC_MODO="cuota_log"))
e8 = esperar_estado(sal.splitlines()[-1])
ok(e8["estado"] == "parado" and not (HOME / "disponibles.json").exists(), "con proxy y todo fallido tampoco se apunta")


def enfriar(*modelos):
    ts = int(time.time() * 1000)
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "disponibles.json").write_text(json.dumps({m: {"ok": False, "motivo": "cuota", "ts": ts - i * 1000}
                                                       for i, m in enumerate(modelos)}), encoding="utf-8")


# --- 9. T11: con --consola y todos enfriados, los prueba igualmente (el más antiguo primero) y acaba hecho
limpiar()
enfriar(M1, M2)  # M2 es el fallo más antiguo
c9 = carpeta("c9")
sal, rc = cli("lanzar", "--cwd", str(c9), "--texto", "t", "--consola")
e9 = esperar_estado(sal.splitlines()[-1])
ok(e9["estado"] == "hecho", f"enfriados con --consola se prueban: {e9['estado']} {e9.get('aviso')}")
ok([r["argv"][r["argv"].index("-m") + 1] for r in registro()][:1] == [M2], f"más antiguo primero: {registro()}")
ok(json.loads((HOME / "disponibles.json").read_text(encoding="utf-8"))[M2]["ok"] is True, "el que respondió se apunta ok")
# y si fallan de verdad: parado con aviso, como siempre
limpiar()
enfriar(M1, M2)
sal, rc = cli("lanzar", "--cwd", str(c9), "--texto", "t", "--consola", env=entorno(FAKE_OC_MODO="cuota_log"))
e9 = esperar_estado(sal.splitlines()[-1])
ok(e9["estado"] == "parado" and e9["aviso"].startswith("sin modelo gratis:") and set(e9["descartados"]) == {M1, M2},
   f"enfriados que fallan de verdad: {e9['estado']} {e9.get('descartados')}")

# --- 10. O2: sin --consola los enfriados también van al final y se prueban (antes se quitaban)
limpiar()
enfriar(M1, M2)
c10 = carpeta("c10")
sal, rc = cli("hacer", "--cwd", str(c10), "--texto", "t", "--max-s", "60")
ok("ESTADO: hecho" in sal and [r["argv"][r["argv"].index("-m") + 1] for r in registro()][:1] == [M2], f"sin --consola prueba enfriados, el más antiguo primero: {sal}")

# --- 11. T22: carpeta demasiado grande o el home: sin archivos_cambiados, con aviso_carpeta (estado y progreso.log)
AVISO_HOME = "es tu carpeta personal: no listo los cambios; usa /opencode cd <proyecto>"
limpiar()
c11 = carpeta("c11")
for i in range(6):
    (c11 / f"extra{i}.txt").write_text(str(i))
sal, rc = cli("lanzar", "--cwd", str(c11), "--texto", "grande", "--consola", env=entorno(CONSOLA_MAX_ARCHIVOS="3"))
tid11 = sal.splitlines()[-1]
e11 = esperar_estado(tid11)
ok(e11["estado"] == "hecho" and e11["archivos_cambiados"] is None, f"grande: sin lista de cambios: {e11.get('archivos_cambiados')}")
AVISO = e11["aviso_carpeta"]
ok(AVISO.startswith("carpeta demasiado grande para listar los cambios (más de 3 archivos")
   and AVISO.endswith("usa /opencode cd <tu proyecto>"), f"aviso_carpeta con el motivo real: {AVISO}")
ok(e11["archivos_segun_motor"] == ["hecho0.txt"], f"T25: sin lista de carpeta, lo que dice el motor: {e11.get('archivos_segun_motor')}")
ok(AVISO in (HOME / "trabajos" / tid11 / "progreso.log").read_text(encoding="utf-8"), "el aviso va a progreso.log")
ok(comun.quien_ocupa(c11) is None, "candado soltado también con carpeta grande")
limpiar()
c11b = carpeta("c11b")
sal, rc = cli("lanzar", "--cwd", str(c11b), "--texto", "home", "--consola", env=entorno(USERPROFILE=str(c11b), HOME=str(c11b)))
e11b = esperar_estado(sal.splitlines()[-1])
ok(e11b["archivos_cambiados"] is None and e11b["aviso_carpeta"] == AVISO_HOME, f"home: {e11b.get('aviso_carpeta')}")
ok(e11b["archivos_segun_motor"] == ["hecho0.txt"], f"T25: en el home también: {e11b.get('archivos_segun_motor')}")

# --- 12. T22: el progreso que ve el usuario no lleva jerga interna
limpiar()
c12 = carpeta("c12")
sal, rc = cli("lanzar", "--cwd", str(c12), "--texto", "x", "--consola", env=entorno(FAKE_OC_MODOS=f"{M1}=cuota_log"))
tid12 = sal.splitlines()[-1]
esperar_estado(tid12)
prog = (HOME / "trabajos" / tid12 / "progreso.log").read_text(encoding="utf-8")
ok("[oc]" not in prog and "logs.txt" not in prog and "descartado" not in prog, f"sin jerga: {prog}")
ok(f"{M1} sin cuota: pruebo otro modelo gratis" in prog and f"modelo: {M1}" in prog, f"texto llano: {prog}")
ok(set(estado(tid12)["descartados"]) >= {M1}, "descartados sigue igual en estado.json")


# --- 13. T28: modelo fijado que no responde: el progreso no promete otro modelo si después da error
limpiar()
c13 = carpeta("c13")
sal, rc = cli("lanzar", "--cwd", str(c13), "--texto", "x", "--consola", "--modelo", M1,
              env=entorno(FAKE_OC_MODOS=f"{M1}=silencio,{M2}=ok", OC_SILENCIO_S="2"))
tid13 = sal.splitlines()[-1]
e13 = esperar_estado(tid13)
prog13 = (HOME / "trabajos" / tid13 / "progreso.log").read_text(encoding="utf-8")
ok(e13["estado"] == "hecho" and e13["modelo"] == M2, f"O1: modelo fijado colgado baja al siguiente: {e13['estado']}")
ok("no respondió a tiempo" in prog13 and "pruebo otro" in prog13 and "bajo a bb-free" in prog13, f"O1: dice a cuál baja: {prog13}")
# T28 sigue valiendo cuando no queda otro: fijo colgado y el resto también → parado, sin prometer nada tras el último
limpiar()
c13b = carpeta("c13b")
sal, rc = cli("lanzar", "--cwd", str(c13b), "--texto", "x", "--consola", "--modelo", M1,
              env=entorno(FAKE_OC_MODO="silencio", OC_SILENCIO_S="2"))
tid13b = sal.splitlines()[-1]
e13b = esperar_estado(tid13b)
prog13b = (HOME / "trabajos" / tid13b / "progreso.log").read_text(encoding="utf-8")
ok(e13b["estado"] == "parado" and prog13b.count("pruebo otro") == 1, f"T28: el último no promete otro: {prog13b}")

# --- 14. T30: el pie de final.md lleva el nombre corto del modelo y «paso»/«pasos» bien; la pestaña lo enseña literal
pie1 = (HOME / "trabajos" / tid / "final.md").read_text(encoding="utf-8").strip().splitlines()[-1]
pasos1 = e.get("pasos", 0)
ok(pie1.startswith("modelo: aa-free · ") and f" · {pasos1} {'paso' if pasos1 == 1 else 'pasos'} · " in pie1,
   f"T30: pie con nombre corto y plural bien: {pie1}")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "opencode"))
import oc  # noqa: E402
ok(oc.modelo_corto("nvidia/nvidia/nemotron-3-ultra-550b-a55b") == "nemotron-3-ultra"
   and oc.modelo_corto("google/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
   and oc.modelo_corto("opencode/beam-free") == "beam-free", "T30: modelo_corto como modeloCorto del mod")

# --- nota cli también con --consola: .free/ fuera de git
HUBC = tmp / "hub"
(HUBC / ".venv" / "Scripts").mkdir(parents=True)
(HUBC / ".venv" / "Scripts" / "cli-anything-mermaid.exe").write_text("", encoding="utf-8")
skc = HUBC / ".venv" / "Lib" / "site-packages" / "cli_anything" / "mermaid" / "skills"
skc.mkdir(parents=True)
(skc / "SKILL.md").write_text("# skill", encoding="utf-8")
limpiar()
cn = carpeta("cn")
(cn / ".git").mkdir()
sal, rc = cli("lanzar", "--cwd", str(cn), "--texto", "haz un mermaid", "--consola", env=entorno(CLI_HUB_RAIZ=str(HUBC)))
en = esperar_estado(sal.splitlines()[-1])
nota_c = Path(en["adjunto"]).read_text(encoding="utf-8") if en.get("adjunto") else en["tarea"]  # la nota va en encargo.md
ok(en["estado"] == "hecho" and "Herramienta ya instalada" in nota_c, f"nota con --consola: {nota_c}")
ok(".free/" in (cn / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines(), ".free/ fuera de git con --consola")

print(f"COMPROBADOS {n}")

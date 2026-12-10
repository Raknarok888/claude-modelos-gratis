#!/usr/bin/env python3
"""freegrupo: reparte tareas de código entre opencode y freebuff en paralelo, con 0 tokens de Claude.

Cada tarea trabaja en su propia copia de la carpeta (sin secretos). Cada intento pasa dos capas:
  1. el check (pytest u otro comando) lo corre este programa, sin modelos;
  2. un modelo gratis del router local (libre/razonar por defecto) lee el encargo y el diff y dice si cumple.
Si falla, la tarea pasa al otro motor con los problemas encontrados (hasta --vueltas intentos). Lo que no se
resuelve queda «para Claude». Nada toca la carpeta original hasta `aplicar`.

Uso:
  python freegrupo.py correr --tareas tareas.json [--vueltas 2] [--revisor libre/razonar] [--plazo-min 20]
  python freegrupo.py correr --cwd DIR --check "python -m pytest -q" --tarea "..." --tarea "..."
  python freegrupo.py estado [RUN]          RESUMEN.md del último run (o del indicado)
  python freegrupo.py aplicar RUN ID        aplica cambios.patch de la tarea ID en su carpeta original

tareas.json: {"cwd": "...", "check": "...", "tareas": [{"id", "encargo", "cwd"?, "check"?, "motor"?}]}
Salida: ~/.freegrupo/runs/<fecha>/ con RESUMEN.md (<= 10 líneas), resultados.json y <id>/ (copia, intentos,
cambios.patch).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOME = Path.home()
LIBRES = Path(r"__MOTOR__")
OC = LIBRES / "opencode" / "oc.py"
FB = LIBRES / "freebuff" / "fb.py"
ROUTER = "http://127.0.0.1:8795/v1/messages"
RUNS = HOME / ".freegrupo" / "runs"
CUPO = {"opencode": 3, "freebuff": 1}
_SEMAFOROS = {m: threading.Semaphore(n) for m, n in CUPO.items()}

PROHIBIDAS_EXACTAS = [HOME, HOME / "proyectos"]
PROHIBIDAS_DEBAJO = [HOME / ".claude", HOME / ".modelos-libres", HOME / ".ssh",
                     HOME / ".opencode-mod", HOME / ".freebuff"]
PALABRAS_PRIVADAS = re.compile(
    r"\.env\b|claves\.json|credencial|api[ _-]?key|contrase(ñ|n)a|password|secret|token de|\.pem\b|\.ssh",
    re.IGNORECASE)
IGNORAR_COPIA = shutil.ignore_patterns(
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", "target",
    ".env*", "*claves*", "*.pem", "*.key", "credentials*", "secrets*", ".freegrupo")


# ---------- guardias ----------

def ruta_prohibida(p: Path) -> bool:
    p = Path(p).resolve()
    if any(p == x.resolve() for x in PROHIBIDAS_EXACTAS):
        return True
    for base in PROHIBIDAS_DEBAJO:
        b = base.resolve()
        if p == b or b in p.parents:
            return True
    return "privado" in str(p).lower() or any(c in str(p) for c in ('"', "$"))


def encargo_privado(texto: str) -> bool:
    return bool(PALABRAS_PRIVADAS.search(texto or ""))


# ---------- copia y diff ----------

def _git(copia: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=freegrupo", "-c", "user.email=fg@local",
                           "-c", "core.autocrlf=false", *args], cwd=copia, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def preparar_copia(origen: Path, copia: Path) -> None:
    if copia.exists():
        shutil.rmtree(copia)
    shutil.copytree(origen, copia, ignore=IGNORAR_COPIA)
    _git(copia, "init", "-q")
    # Basura que generan el check y los motores: fuera del diff sin tocar el .gitignore del proyecto.
    (copia / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (copia / ".git" / "info" / "exclude").write_text(
        "__pycache__/\n*.pyc\n.pytest_cache/\n.mypy_cache/\ntarget/\nnode_modules/\n.venv/\n.free/\n"
        ".opencode/\n.env*\n*claves*\n*.pem\n*.key\n", encoding="utf-8")
    _git(copia, "add", "-A")
    _git(copia, "commit", "-q", "--allow-empty", "-m", "base")


def _git_bytes(copia: Path, *args: str) -> bytes:
    _git(copia, "add", "-A")
    return subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=copia, capture_output=True).stdout


def diff_copia(copia: Path) -> str:
    _git(copia, "add", "-A")
    return _git(copia, "diff", "--cached", "HEAD").stdout


def otro_motor(m: str) -> str:
    # FREEGRUPO_SIN_FREEBUFF=1: tras un strike de freebuff (encargos parecidos seguidos) el reintento sigue en opencode.
    if os.environ.get("FREEGRUPO_SIN_FREEBUFF"):
        return "opencode"
    return "freebuff" if m == "opencode" else "opencode"


def correr_check(cmd: str, copia: Path) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, cwd=copia, shell=True, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=280)
        return r.returncode, ((r.stdout or "") + (r.stderr or ""))[-3000:]
    except subprocess.TimeoutExpired:
        return 124, "check: timeout 280 s"


# ---------- motores y revisor (reales; en las pruebas se sustituyen) ----------

def ejecutar_motor(nombre: str, copia: Path, encargo_txt: str, plazo_min: int, carpeta_intento: Path) -> dict:
    driver = OC if nombre == "opencode" else FB
    archivo = carpeta_intento / "encargo.md"
    archivo.write_text(encargo_txt, encoding="utf-8")
    cmd = [sys.executable, str(driver), "hacer", "--cwd", str(copia), "--archivo", str(archivo),
           "--plazo-min", str(plazo_min), "--max-s", "20"]
    if nombre == "freebuff":
        cmd.append("--consola")  # solo modelos a 0 h: no gasta horas de freebuff
    log = carpeta_intento / "motor.log"
    salida = _correr_driver(cmd, 120)
    log.write_text(salida, encoding="utf-8")
    m_id = re.search(r"^ID:\s*(\S+)", salida, re.MULTILINE)
    estado = _ultimo_estado(salida)
    fin = time.time() + plazo_min * 60 + 600
    while estado == "trabajando" and m_id and time.time() < fin:
        salida = _correr_driver([sys.executable, str(driver), "esperar", m_id.group(1), "--max-s", "540"], 600)
        with log.open("a", encoding="utf-8") as f:
            f.write(salida)
        estado = _ultimo_estado(salida) or "trabajando"
    if estado == "trabajando" and m_id:
        _correr_driver([sys.executable, str(driver), "parar", m_id.group(1)], 120)
        estado = "plazo"
    return {"estado": estado or "error", "id": m_id.group(1) if m_id else None,
            "informe": log.read_text(encoding="utf-8")[-2500:]}


def _correr_driver(cmd: list[str], timeout: int) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return "\nESTADO: trabajando\n"


def _ultimo_estado(texto: str) -> str | None:
    est = re.findall(r"ESTADO:\s*(\w+)", texto or "")
    return est[-1] if est else None


def parsear_revision(texto: str) -> dict:
    for m in reversed(list(re.finditer(r"\{.*?\}", texto or "", re.DOTALL))):
        try:
            d = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
        if "cumple" in d:
            return {"cumple": bool(d["cumple"]), "problemas": list(d.get("problemas") or [])}
    return {"cumple": False, "problemas": ["el revisor no devolvió un JSON válido"]}


PROMPT_REVISOR = """Eres revisor de código estricto. Decide si el cambio cumple el encargo.
Encargo:
<<<
{encargo}
>>>
Resultado del check automático:
<<<
{check}
>>>
Diff (puede estar recortado):
<<<
{diff}
>>>
Busca: lo pedido que falta, bugs, tests trucados o borrados para que pase, archivos fuera de lugar.
Responde SOLO con JSON: {{"cumple": true|false, "problemas": ["...", "..."]}}"""


def revisar(encargo: str, diff: str, salida_check: str, modelo: str) -> dict:
    cuerpo = {"model": modelo, "max_tokens": 1500, "messages": [{"role": "user", "content": PROMPT_REVISOR.format(
        encargo=encargo[:6000], check=salida_check[-2500:], diff=diff[:30000])}]}
    req = urllib.request.Request(ROUTER, data=json.dumps(cuerpo).encode("utf-8"), method="POST", headers={
        "x-api-key": "libre", "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            resp = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"cumple": False, "problemas": [f"revisor sin respuesta: {e}"], "modelo": None}
    texto = "".join(b.get("text", "") for b in resp.get("content", []) if isinstance(b, dict))
    out = parsear_revision(texto)
    out["modelo"] = resp.get("model")
    if str(out["modelo"] or "").lower().startswith("claude"):
        out["aviso_claude"] = True
    return out


# ---------- orquestación ----------

def _encargo_txt(t: dict, copia: Path, previos: list[str]) -> str:
    partes = [f"Carpeta de trabajo (cwd): {copia}", "Trabaja solo dentro de esa carpeta.", "", t["encargo"]]
    if t.get("check"):
        partes += ["", f"Al terminar debe pasar este comando: {t['check']}",
                   "No borres ni debilites tests para que pase."]
    if previos:
        partes += ["", "Un intento anterior en esta misma carpeta NO cumplió. Problemas:"] + [f"- {p}" for p in previos]
    return "\n".join(partes) + "\n"


def correr_tarea(t: dict, run: Path, vueltas: int, revisor: str, plazo_min: int) -> dict:
    res = {"id": t["id"], "encargo": t["encargo"][:200], "cwd": t["cwd"], "intentos": [], "resultado": None}
    origen = Path(t["cwd"])
    if encargo_privado(t["encargo"]) or ruta_prohibida(origen) or not origen.is_dir():
        res["resultado"] = "rechazada"
        res["motivo"] = "encargo con datos privados o carpeta prohibida/inexistente"
        return res
    carpeta = run / t["id"]
    copia = carpeta / "copia"
    carpeta.mkdir(parents=True, exist_ok=True)
    preparar_copia(origen, copia)
    motor = t.get("motor") or "opencode"
    problemas: list[str] = []
    for n in range(1, vueltas + 1):
        ci = carpeta / f"intento{n}_{motor}"
        ci.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        with _SEMAFOROS[motor]:
            m = ejecutar_motor(motor, copia, _encargo_txt(t, copia, problemas), plazo_min, ci)
        diff = diff_copia(copia)
        intento = {"n": n, "motor": motor, "estado_motor": (m or {}).get("estado"), "id_motor": (m or {}).get("id"),
                   "min": round((time.time() - t0) / 60, 1)}
        rc, salida = (None, "sin check")
        if t.get("check"):
            rc, salida = correr_check(t["check"], copia)
        intento["check_rc"] = rc
        if not diff.strip():
            rev = {"cumple": False, "problemas": ["no cambió ningún archivo"], "modelo": None}
        elif rc not in (None, 0):
            rev = {"cumple": False, "problemas": [f"el check falla (rc {rc}): {salida[-600:]}"], "modelo": None}
        else:
            rev = revisar(t["encargo"], diff, salida, revisor)
        intento["revision"] = rev
        (ci / "revision.json").write_text(json.dumps(intento, ensure_ascii=False, indent=1), encoding="utf-8")
        res["intentos"].append(intento)
        if rev["cumple"]:
            res["resultado"] = "cumple" if rc == 0 else "sin_verificar"
            break
        problemas = rev["problemas"][:8]
        motor = otro_motor(motor)
    if res["resultado"] is None:
        res["resultado"] = "para_claude"
        res["motivo"] = "; ".join(problemas)[:300]
    # Bytes tal cual: write_text en Windows convierte \n en \r\n y rompe el parche para git apply.
    (carpeta / "cambios.patch").write_bytes(_git_bytes(copia, "diff", "--cached", "--binary", "HEAD"))
    return res


def correr_grupo(tareas: list[dict], run: Path, vueltas: int = 2, revisor: str = "libre/razonar",
                 plazo_min: int = 20) -> dict:
    run.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, min(len(tareas), sum(CUPO.values()) + 2))) as ex:
        resultados = list(ex.map(lambda t: _seguro(t, run, vueltas, revisor, plazo_min), tareas))
    cuenta = {k: sum(r["resultado"] == k for r in resultados)
              for k in ("cumple", "sin_verificar", "para_claude", "rechazada")}
    intentos = [i for r in resultados for i in r["intentos"]]
    datos = {"run": str(run), "min": round((time.time() - t0) / 60, 1), "tareas": resultados, "resumen": {
        "cumplen": cuenta["cumple"], "sin_verificar": cuenta["sin_verificar"], "para_claude": cuenta["para_claude"],
        "rechazadas": cuenta["rechazada"], "intentos": len(intentos),
        "revisiones_en_claude": sum(bool(i["revision"].get("aviso_claude")) for i in intentos),
        "tokens_claude": 0 if not any(i["revision"].get("aviso_claude") for i in intentos) else "ver aviso"}}
    (run / "resultados.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    escribir_resumen(run, datos)
    return datos


def _seguro(t, run, vueltas, revisor, plazo_min) -> dict:
    try:
        return correr_tarea(t, run, vueltas, revisor, plazo_min)
    except Exception as e:  # noqa: BLE001
        return {"id": t.get("id"), "encargo": str(t.get("encargo"))[:200], "cwd": t.get("cwd"), "intentos": [],
                "resultado": "para_claude", "motivo": f"error de freegrupo: {e}"}


def escribir_resumen(run: Path, datos: dict) -> None:
    r = datos["resumen"]
    lineas = [f"# freegrupo {run.name} · {datos['min']} min · tokens de Claude: {r['tokens_claude']}",
              f"Cumplen {r['cumplen']} · sin verificar {r['sin_verificar']} · para Claude {r['para_claude']} · "
              f"rechazadas {r['rechazadas']} · intentos {r['intentos']}"]
    for t in datos["tareas"]:
        if len(lineas) >= 8:
            lineas.append("… más tareas en resultados.json")
            break
        motores = "→".join(i["motor"] for i in t["intentos"]) or "-"
        if t["resultado"] == "cumple":
            lineas.append(f"- {t['id']}: cumple ({motores})")
        else:
            etiqueta = {"para_claude": "para Claude", "sin_verificar": "sin verificar (no hay check)",
                        "rechazada": "rechazada"}.get(t["resultado"], t["resultado"])
            lineas.append(f"- {t['id']}: {etiqueta} ({motores}) {t.get('motivo', '')[:140]}")
    lineas.append(f"Aplicar: python freegrupo.py aplicar {run.name} <id> · detalle: {run / 'resultados.json'}")
    (run / "RESUMEN.md").write_text("\n".join(lineas[:10]) + "\n", encoding="utf-8")


def aplicar(run_nombre: str, tid: str) -> int:
    run = RUNS / run_nombre if not Path(run_nombre).is_dir() else Path(run_nombre)
    datos = json.loads((run / "resultados.json").read_text(encoding="utf-8"))
    t = next(x for x in datos["tareas"] if x["id"] == tid)
    parche = (run / tid / "cambios.patch").resolve()
    destino = Path(t["cwd"]).resolve()
    if not parche.read_bytes().strip():
        print(f"{tid}: sin cambios")
        return 1
    # Sin esto, si destino está dentro de otro repo (p. ej. __HOME__), git aplica las rutas desde la raíz de
    # ese repo, se salta las de fuera de la subcarpeta y aun así sale con 0.
    env = dict(os.environ)
    if not (destino / ".git").exists():
        env["GIT_CEILING_DIRECTORIES"] = str(destino.parent)
    chk = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--check", str(parche)], cwd=destino, capture_output=True, text=True,
                         env=env)
    if chk.returncode != 0:
        print(f"no se puede aplicar limpio: {chk.stderr.strip()[:400]}")
        return 1
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", str(parche)], cwd=destino, check=True, env=env)
    copia = run / tid / "copia"
    nombres = _git(copia, "diff", "--cached", "--name-status", "HEAD").stdout.splitlines()
    malos = []
    for linea in nombres:
        estado, _, ruta = linea.partition("\t")
        ruta = ruta.split("\t")[-1]
        dst, src = destino / ruta, copia / ruta
        if estado.startswith("D"):
            if dst.exists():
                malos.append(ruta)
        elif not dst.exists() or dst.read_bytes() != src.read_bytes():
            malos.append(ruta)
    if malos:
        print(f"aplicado a medias: no coinciden {malos[:5]}")
        return 1
    print(f"aplicado {tid} en {destino} ({len(nombres)} archivos comprobados)")
    return 0


def main() -> int:
    try:  # la consola de Windows (cp1252) no imprime «→» y tumbaba el final del run
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    c = sub.add_parser("correr")
    c.add_argument("--tareas")
    c.add_argument("--cwd")
    c.add_argument("--check", default="")
    c.add_argument("--tarea", action="append", default=[])
    c.add_argument("--motor", choices=["opencode", "freebuff", "alterno"], default="alterno")
    c.add_argument("--vueltas", type=int, default=2)
    c.add_argument("--revisor", default="libre/razonar")
    c.add_argument("--plazo-min", type=int, default=20)
    c.add_argument("--run")
    e = sub.add_parser("estado")
    e.add_argument("run", nargs="?")
    a = sub.add_parser("aplicar")
    a.add_argument("run")
    a.add_argument("id")
    args = ap.parse_args()

    if args.orden == "estado":
        runs = sorted(RUNS.glob("*")) if not args.run else [RUNS / args.run]
        if not runs:
            print("sin runs")
            return 1
        print((runs[-1] / "RESUMEN.md").read_text(encoding="utf-8") if (runs[-1] / "RESUMEN.md").exists()
              else f"{runs[-1].name}: en marcha")
        return 0
    if args.orden == "aplicar":
        return aplicar(args.run, args.id)

    if args.tareas:
        cfg = json.loads(Path(args.tareas).read_text(encoding="utf-8"))
    else:
        cfg = {"cwd": args.cwd, "check": args.check, "tareas": [{"encargo": x} for x in args.tarea]}
    tareas = []
    for i, t in enumerate(cfg["tareas"], 1):
        t = dict(t)
        t.setdefault("id", f"t{i}")
        t.setdefault("cwd", cfg.get("cwd"))
        t.setdefault("check", cfg.get("check", ""))
        if not t.get("motor"):
            t["motor"] = args.motor if args.motor != "alterno" else ("freebuff" if i % 4 == 0 else "opencode")
        tareas.append(t)
    if not tareas or any(not t.get("cwd") for t in tareas):
        print("faltan tareas o cwd")
        return 1
    run = Path(args.run) if args.run else RUNS / time.strftime("%Y%m%d-%H%M%S")
    datos = correr_grupo(tareas, run, args.vueltas, args.revisor, args.plazo_min)
    print((run / "RESUMEN.md").read_text(encoding="utf-8"))
    return 0 if datos["resumen"]["para_claude"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())

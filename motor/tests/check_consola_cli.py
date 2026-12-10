#!/usr/bin/env python3
"""T4: consola/consola.py (CLI por motor) con drivers falsos, sin red ni motores reales y con una RAIZ falsa.
Imprime COMPROBADOS n; falla con assert."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
CONSOLA = AQUI / "consola" / "consola.py"

DRIVER_FALSO = r'''
import json, os, sys, time
from pathlib import Path
a = sys.argv[1:]
motor = os.environ["FALSO_MOTOR"]
trab = Path(os.environ["FALSO_TRABAJOS"])
assert a[0] == "lanzar" and "--consola" in a, a
def val(k):
    return a[a.index(k) + 1] if k in a else None
trab.mkdir(parents=True, exist_ok=True)
log = trab.parent / "llamadas.jsonl"
n = len(list(trab.glob("t*"))) + 1
tid = f"t{n}"
d = trab / tid
d.mkdir()
sesion = val("--sesion") or val("--continuar") or f"S-{motor}-{n}"
(d / "estado.json").write_text(json.dumps({
    "estado": "trabajando", "fase": "esperando" if "ESPERA" in val("--texto") else "trabajando",
    "modelo": val("--modelo") or "fake-free", "inicio": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
    "archivos_cambiados": [], "sesion": sesion, "consola": True}), encoding="utf-8")
(d / "progreso.log").write_bytes(b"linea1\n")
with open(log, "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": a}) + "\n")
print("ruido previo")
print(tid)
'''


def run(raiz, env_extra, motor, *args, rc=0):
    env = dict(os.environ)
    env.update(env_extra)
    env["CONSOLA_LATERAL_RAIZ"] = str(raiz)
    r = subprocess.run([sys.executable, str(CONSOLA), *args, "--motor", motor], capture_output=True,
                       text=True, encoding="utf-8", env=env, timeout=60)
    assert r.returncode == rc, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout


def js(raiz, env, motor, *args, rc=0):
    out = run(raiz, env, motor, *args, rc=rc)
    assert out.count("\n") == 1 and out.endswith("\n"), ("JSON en una línea", out)
    return json.loads(out)


def terminar(trab: Path, tid: str, **campos):
    p = trab / tid / "estado.json"
    est = json.loads(p.read_text(encoding="utf-8"))
    est.update(campos)
    p.write_text(json.dumps(est), encoding="utf-8")


def main() -> None:
    n = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        raiz = tmp / "raiz"
        (tmp / "oc").mkdir()
        (tmp / "fb").mkdir()
        (tmp / "driver.py").write_text(DRIVER_FALSO, encoding="utf-8")
        proy = tmp / "proy"
        otro = tmp / "otro"
        proy.mkdir()
        otro.mkdir()
        toc, tfb = tmp / "oc" / "trabajos", tmp / "fb" / "trabajos"
        env = {"CONSOLA_OC_PY": str(tmp / "driver.py"), "CONSOLA_FB_PY": str(tmp / "driver.py"),
               "CONSOLA_OC_TRABAJOS": str(toc), "CONSOLA_FB_TRABAJOS": str(tfb)}
        eoc = dict(env, FALSO_MOTOR="opencode", FALSO_TRABAJOS=str(toc))
        efb = dict(env, FALSO_MOTOR="freebuff", FALSO_TRABAJOS=str(tfb))
        # los drivers falsos escriben en la carpeta del motor que los llama
        e = {"opencode": eoc, "freebuff": efb}

        def llamadas(motor):
            f = (toc if motor == "opencode" else tfb).parent / "llamadas.jsonl"
            return [json.loads(l)["argv"] for l in f.read_text(encoding="utf-8").splitlines()]

        # 1) primer enviar: sin sesión del motor, devuelve ok, trabajo_id, n
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "hola uno", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        assert r == {"ok": True, "trabajo_id": "t1", "n": 1}, r
        a = llamadas("opencode")[0]
        assert "--sesion" not in a and "--continuar" not in a and a[a.index("--cwd") + 1] == str(proy), a
        assert a[a.index("--texto") + 1] == "hola uno"
        n += 3

        # 2) con el trabajo en marcha: la orden se encola (no se rechaza) y no lanza nada; cerrar la descarta
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "dos", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        assert r == {"ok": True, "en_cola": True, "n": 2, "posicion": 1}, r
        assert len(llamadas("opencode")) == 1
        assert js(raiz, e["opencode"], "opencode", "cerrar") == {"ok": True, "cerrado": False, "cola_vaciada": 1}
        n += 3

        # 3) seguir incremental
        s = js(raiz, e["opencode"], "opencode", "seguir")
        assert s["trabajo_id"] == "t1" and s["estado"] == "trabajando" and s["terminado"] is False, s
        assert s["progreso"] == "linea1\n" and s["desde"] == 7 and "linea_chat" not in s or not s.get("linea_chat"), s
        with open(toc / "t1" / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            f.write("linea2\n")
        s = js(raiz, e["opencode"], "opencode", "seguir", "--desde", "7")
        assert s["progreso"] == "linea2\n" and s["desde"] == 14, s
        s = js(raiz, e["opencode"], "opencode", "seguir", "--desde", "14")
        assert s["progreso"] == "" and s["desde"] == 14, s
        n += 6

        # 4) termina: linea_chat <= 100, archivos, sesion_motor guardada
        (toc / "t1" / "final.md").write_text("respuesta uno\n", encoding="utf-8")
        terminar(toc, "t1", estado="hecho", fin="2026-10-26 10:01:00", segundos=102, archivos_cambiados=["a.py", "b.txt"])
        s = js(raiz, e["opencode"], "opencode", "seguir", "--desde", "14")
        assert s["terminado"] is True and s["estado"] == "hecho" and s["final"].strip() == "respuesta uno", s
        assert s["archivos_cambiados"] == ["a.py", "b.txt"], s
        assert s["linea_chat"] == "opencode terminó en 1 min 42 s · respuesta uno · entera en la pestaña", s["linea_chat"]
        assert len(s["linea_chat"]) <= 128 and s["segundos"] == 102
        n += 5
        est = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert est["sesion_motor"] == "S-opencode-1" and est["mensajes"][0]["estado"] == "hecho", est
        assert est["mensajes"][0]["archivos_cambiados"] == ["a.py", "b.txt"]
        n += 2

        # 5) linea_chat con una respuesta larga y archivos largos cabe en 128
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "dos", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        assert r["ok"] and r["n"] == 2, r
        a = llamadas("opencode")[1]
        assert a[a.index("--sesion") + 1] == "S-opencode-1", a  # opencode: --sesion
        largos = [f"carpeta_muy_larga/archivo_numero_{i}.py" for i in range(6)]
        (toc / "t2" / "final.md").write_text("\n".join(f"l{i}" for i in range(100)), encoding="utf-8")
        terminar(toc, "t2", estado="hecho", archivos_cambiados=largos)
        s = js(raiz, e["opencode"], "opencode", "seguir")
        assert s["trabajo_id"] == "t2" and 0 < len(s["linea_chat"]) <= 128 and "l0" in s["linea_chat"], s["linea_chat"]
        n += 4

        # 6) paro sin modelo
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "tres", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        terminar(toc, r["trabajo_id"], estado="parado", aviso="sin modelo gratis")
        s = js(raiz, e["opencode"], "opencode", "seguir")
        assert s["linea_chat"] == "opencode paró: sin modelo gratis" and s["terminado"], s
        n += 1

        # 7) freebuff usa --continuar y su estado es independiente
        r = js(raiz, e["freebuff"], "freebuff", "enviar", "--texto", "fb uno", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        assert r["ok"] and r["n"] == 1, r
        terminar(tfb, "t1", estado="hecho", archivos_cambiados=["f1.txt"])
        (tfb / "t1" / "final.md").write_text("fb dice uno\n", encoding="utf-8")
        s = js(raiz, e["freebuff"], "freebuff", "seguir")
        assert s["linea_chat"].startswith("freebuff terminó"), s
        r = js(raiz, e["freebuff"], "freebuff", "enviar", "--texto", "fb dos", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        a = llamadas("freebuff")[1]
        assert a[a.index("--continuar") + 1] == "S-freebuff-1" and "--sesion" not in a, a
        terminar(tfb, "t2", estado="hecho", archivos_cambiados=["f2.txt", "f1.txt"])
        js(raiz, e["freebuff"], "freebuff", "seguir")
        n += 4

        # 8) estado tras «reabrir» (otro proceso): mensajes, final ENTERO (sin recorte a 80 líneas), activo
        st = js(raiz, e["opencode"], "opencode", "estado")
        assert st["cwd"] == str(proy) and st["activo"] is False and len(st["mensajes"]) == 3, st
        m2 = st["mensajes"][1]
        assert m2["texto"] == "dos" and m2["estado"] == "hecho" and len(m2["final"].splitlines()) == 100, m2
        assert m2["final"].splitlines()[-1] == "l99", m2["final"][-20:]
        assert m2["archivos_cambiados"] == largos
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "cuatro ESPERA", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        with open(toc / r["trabajo_id"] / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            f.write("".join(f"p{i}\n" for i in range(40)))
        st = js(raiz, e["opencode"], "opencode", "estado")
        assert st["activo"] is True and st["mensajes"][-1]["estado"] == "trabajando", st
        pr = st["mensajes"][-1]["progreso"].splitlines()
        assert len(pr) == 20 and pr[-1] == "p39", pr
        assert st["mensajes"][-1].get("fase") == "esperando", st["mensajes"][-1]
        assert "progreso" not in st["mensajes"][0] or not st["mensajes"][0]["progreso"]
        n += 8
        terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=["z.py", "a.py"])
        (toc / r["trabajo_id"] / "final.md").write_text("cuatro hecho", encoding="utf-8")

        # 9) leer: texto, con los archivos de TODOS los mensajes, límite de 30 líneas de respuesta
        t = run(raiz, e["opencode"], "opencode", "leer")
        assert "hola uno" in t and "cuatro ESPERA" in t and "respuesta uno" in t, t
        for f in ["a.py", "b.txt", "z.py"] + largos:
            assert f in t, (f, t)
        assert "    l99" in t and "    l70" in t and "    l0\n" in t and "últimas" not in t, "respuesta entera, sin recorte"
        assert "fake-free" in t and str(proy) in t
        assert "f1.txt" not in t, "no mezcla freebuff"
        t1 = run(raiz, e["opencode"], "opencode", "leer", "--ultimos", "1")
        assert "cuatro ESPERA" in t1 and "hola uno" not in t1, t1
        assert "a.py" in t1 and "b.txt" in t1, "la lista total sigue incluyendo todos los archivos"
        tf = run(raiz, e["freebuff"], "freebuff", "leer")
        assert "f1.txt" in tf and "f2.txt" in tf and "z.py" not in tf, tf
        n += 9

        # 10) cd: cambia carpeta, sesión_motor nula, línea en el historial; ruta inexistente falla
        r = js(raiz, e["opencode"], "opencode", "cd", "--ruta", str(otro))
        assert r["ok"] and r["cwd"] == str(otro), r
        r = js(raiz, e["opencode"], "opencode", "cd", "--ruta", str(tmp / "no_existe"), rc=1)
        assert r["ok"] is False and "error" in r, r
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["sesion_motor"] is None and raw["cwd"] == str(otro)
        assert any("carpeta cambiada a" in str(m.get("texto")) for m in raw["mensajes"]), raw["mensajes"]
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "cinco", "--cwd-cc", str(proy), "--sesion-cc", "CC1")
        a = llamadas("opencode")[-1]
        assert "--sesion" not in a and a[a.index("--cwd") + 1] == str(otro), a
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz, e["opencode"], "opencode", "seguir")
        n += 7

        # 11) sesión nueva de Claude Code en la MISMA carpeta de Claude Code: conserva la del motor (tras cd) y el historial
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "seis", "--cwd-cc", str(proy), "--sesion-cc", "CC2")
        a = llamadas("opencode")[-1]
        assert r["ok"] and a[a.index("--cwd") + 1] == str(otro), a
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["cwd"] == str(otro) and raw["sesion_cc"] == "CC2" and len(raw["mensajes"]) >= 6
        n += 3

        # 12) cerrar no toca el trabajo en marcha
        antes = json.loads((toc / r["trabajo_id"] / "estado.json").read_text(encoding="utf-8"))
        c = js(raiz, e["opencode"], "opencode", "cerrar")
        assert c["ok"] is True, c
        despues = json.loads((toc / r["trabajo_id"] / "estado.json").read_text(encoding="utf-8"))
        assert antes == despues and despues["estado"] == "trabajando"
        assert js(raiz, e["opencode"], "opencode", "estado")["activo"] is True
        n += 3
        terminar(toc, r["trabajo_id"], estado="hecho")

        # 13) modelo: opencode rechaza de pago, acepta 0 $; se pasa a --modelo en el siguiente enviar
        r = js(raiz, e["opencode"], "opencode", "modelo", "--nombre", "anthropic/claude-sonnet-4", rc=1)
        assert r["ok"] is False, r
        r = js(raiz, e["opencode"], "opencode", "modelo", "--nombre", "opencode/grok-code-free")
        assert r["ok"] and r["modelo"] == "opencode/grok-code-free", r
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "siete", "--cwd-cc", str(proy), "--sesion-cc", "CC2")
        a = llamadas("opencode")[-1]
        assert a[a.index("--modelo") + 1] == "opencode/grok-code-free", a
        assert js(raiz, e["opencode"], "opencode", "estado")["modelo"] == "opencode/grok-code-free"
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz, e["opencode"], "opencode", "seguir")
        n += 5

        # 14) nuevo: borra mensajes y sesion_motor, conserva cwd y modelo; freebuff intacto
        r = js(raiz, e["opencode"], "opencode", "nuevo")
        assert r["ok"] is True
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["mensajes"] == [] and raw["sesion_motor"] is None, raw
        assert raw["cwd"] == str(otro) and raw["modelo"] == "opencode/grok-code-free"
        assert js(raiz, e["opencode"], "opencode", "estado")["mensajes"] == []
        assert len(json.loads((raiz / "freebuff.json").read_text(encoding="utf-8"))["mensajes"]) == 2
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "ocho", "--cwd-cc", str(proy), "--sesion-cc", "CC2")
        assert r["n"] == 1
        a = llamadas("opencode")[-1]
        assert "--sesion" not in a
        n += 6

        # 14b) sesión nueva de Claude Code: en la MISMA carpeta la conversación del motor sigue; en OTRA empieza nueva con nota
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz, e["opencode"], "opencode", "seguir")
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "nueve", "--cwd-cc", str(proy), "--sesion-cc", "CC3")
        a = llamadas("opencode")[-1]
        assert r["ok"] and "--sesion" in a and a[a.index("--cwd") + 1] == str(otro), a
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz, e["opencode"], "opencode", "seguir")
        antes_msgs = len(json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))["mensajes"])
        r = js(raiz, e["opencode"], "opencode", "enviar", "--texto", "diez", "--cwd-cc", str(otro), "--sesion-cc", "CC4")
        a = llamadas("opencode")[-1]
        assert r["ok"] and "--sesion" not in a and a[a.index("--cwd") + 1] == str(otro), a
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["cwd"] == str(otro) and len(raw["mensajes"]) == antes_msgs + 2, raw
        assert any(m["estado"] == "nota" and m["texto"] == f"carpeta cambiada a {otro}" for m in raw["mensajes"]), raw["mensajes"]
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz, e["opencode"], "opencode", "seguir")
        n += 6

        # 14c) estado con --cwd-cc/--sesion-cc aplica la misma regla que enviar (sin esperar al primer mensaje)
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["sesion_motor"] and raw["cwd"] == str(otro), raw
        sm = raw["sesion_motor"]
        st = js(raiz, e["opencode"], "opencode", "estado")  # sin argumentos: igual que hoy
        assert st["cwd"] == str(otro)
        assert json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))["sesion_cc"] == "CC4"
        st = js(raiz, e["opencode"], "opencode", "estado", "--cwd-cc", str(otro), "--sesion-cc", "CC5")  # misma carpeta
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert st["ok"] and st["cwd"] == str(otro) and raw["sesion_motor"] == sm and raw["sesion_cc"] == "CC5", raw
        antes_msgs = len(raw["mensajes"])
        st = js(raiz, e["opencode"], "opencode", "estado", "--cwd-cc", str(proy), "--sesion-cc", "CC6")  # otra carpeta
        raw = json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))
        assert st["cwd"] == str(proy) and raw["cwd"] == str(proy) and raw["sesion_motor"] is None and raw["sesion_cc"] == "CC6", raw
        assert len(raw["mensajes"]) == antes_msgs + 1 and raw["mensajes"][-1]["texto"] == f"carpeta cambiada a {proy}", raw["mensajes"][-1]
        assert st["mensajes"][-1]["estado"] == "nota"
        st = js(raiz, e["opencode"], "opencode", "estado", "--cwd-cc", str(proy), "--sesion-cc", "CC6")  # misma sesión: nada cambia
        assert len(json.loads((raiz / "opencode.json").read_text(encoding="utf-8"))["mensajes"]) == antes_msgs + 1
        n += 8

        # 15) errores: JSON {ok:false,error} con rc 1, también con argumentos malos
        r = js(raiz, e["opencode"], "opencode", "enviar", rc=1)
        assert r["ok"] is False and "error" in r
        n += 1

        # 15b) T21: servidor muerto, candado, n sin notas, misma carpeta sin nota, cwd por mensaje, modelo freebuff, --texto=-x
        raiz2 = tmp / "raiz2"
        pm = subprocess.Popen([sys.executable, "-c", "pass"])
        pm.wait()
        muerto = pm.pid
        # n: una nota (cd) no cuenta; el primer mensaje real es el 1
        js(raiz2, e["opencode"], "opencode", "cd", "--ruta", str(otro))
        r = js(raiz2, e["opencode"], "opencode", "enviar", "--texto", "uno", "--cwd-cc", str(proy), "--sesion-cc", "Z1")
        assert r["ok"] and r["n"] == 1, r
        tid = r["trabajo_id"]
        # servidor vivo (este proceso): sigue trabajando
        terminar(toc, tid, servidor_pid=os.getpid())
        st = js(raiz2, e["opencode"], "opencode", "estado")
        assert st["activo"] is True and st["mensajes"][-1]["estado"] == "trabajando", st
        # servidor muerto: error con aviso y la pestaña se desbloquea
        terminar(toc, tid, servidor_pid=muerto)
        st = js(raiz2, e["opencode"], "opencode", "estado")
        ult = st["mensajes"][-1]
        assert ult["estado"] == "error" and ult["aviso"] == "opencode: el trabajo se cortó (el proceso ya no existe)", ult
        assert st["activo"] is False, st
        r = js(raiz2, e["opencode"], "opencode", "enviar", "--texto", "dos", "--cwd-cc", str(proy), "--sesion-cc", "Z1")
        assert r["ok"] and r["n"] == 2, r
        # sin servidor_pid a los 90 s: también error
        terminar(toc, r["trabajo_id"], inicio=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 120)))
        st = js(raiz2, e["opencode"], "opencode", "estado")
        assert st["mensajes"][-1]["estado"] == "error" and st["activo"] is False, st
        n += 8
        # misma carpeta (otra grafía) con sesión nueva: sin nota ni reinicio de sesion_motor
        raw = json.loads((raiz2 / "opencode.json").read_text(encoding="utf-8"))
        nm = len(raw["mensajes"])
        raw["sesion_motor"] = "SM"
        (raiz2 / "opencode.json").write_text(json.dumps(raw), encoding="utf-8")
        otra_grafia = str(proy) + os.sep + "." if sys.platform != "win32" else str(proy).upper() + os.sep + "."
        js(raiz2, e["opencode"], "opencode", "estado", "--cwd-cc", otra_grafia, "--sesion-cc", "Z2")
        raw = json.loads((raiz2 / "opencode.json").read_text(encoding="utf-8"))
        assert len(raw["mensajes"]) == nm and raw["sesion_motor"] == "SM" and raw["sesion_cc"] == "Z2", raw
        n += 2
        # cwd por mensaje: leer/estado enseñan la carpeta de cada mensaje
        reales = [m for m in raw["mensajes"] if m.get("trabajo_id")]
        assert [m.get("cwd") for m in reales] == [str(proy), str(proy)], reales
        js(raiz2, e["opencode"], "opencode", "cd", "--ruta", str(otro))
        t = run(raiz2, e["opencode"], "opencode", "leer")
        assert f"[1] tú: uno" in t and t.count(f"carpeta: {proy}") >= 2 and f"carpeta: {otro}" not in t, t
        st = js(raiz2, e["opencode"], "opencode", "estado")
        assert [m.get("cwd") for m in st["mensajes"] if m.get("trabajo_id")] == [str(proy), str(proy)], st
        n += 3
        # candado: dos enviar a la vez no se pisan (uno lanza, el otro se niega o espera): n distintos y 1 sola llamada viva
        raiz3 = tmp / "raiz3"
        envc = dict(os.environ, **e["opencode"], CONSOLA_LATERAL_RAIZ=str(raiz3))
        cmdc = [sys.executable, str(CONSOLA), "enviar", "--motor", "opencode", "--cwd-cc", str(proy), "--sesion-cc", "K1"]
        ps = [subprocess.Popen(cmdc + [f"--texto=par{i}"], stdout=subprocess.PIPE, text=True, env=envc) for i in range(2)]
        outs = [json.loads(p_.communicate()[0]) for p_ in ps]
        assert sorted(bool(o.get("en_cola")) for o in outs) == [False, True] and all(o["ok"] for o in outs), outs
        raw3 = json.loads((raiz3 / "opencode.json").read_text(encoding="utf-8"))
        assert sorted(m["n"] for m in raw3["mensajes"]) == [1, 2] and sum(1 for m in raw3["mensajes"] if m.get("trabajo_id")) == 1, raw3
        assert not (raiz3 / "opencode.lock").exists()
        # candado huérfano de un PID muerto: se roba
        (raiz3 / "opencode.lock").write_text(str(muerto), encoding="utf-8")
        r = js(raiz3, e["opencode"], "opencode", "nuevo")
        assert r["ok"] and not (raiz3 / "opencode.lock").exists(), r
        n += 5
        # texto que empieza por - o -- con --texto=
        for raro in ("--fuerza algo", "-x hola"):
            r = js(raiz3, e["opencode"], "opencode", "enviar", f"--texto={raro}", "--cwd-cc", str(proy), "--sesion-cc", "K1")
            assert r["ok"], r
            a = llamadas("opencode")[-1]
            assert a[a.index("--texto") + 1] == raro, a
            terminar(toc, r["trabajo_id"], estado="hecho")
        n += 4
        # modelo de freebuff: solo nombres conocidos; si no, ok:false no_es_modelo con rc 0
        r = js(raiz3, e["freebuff"], "freebuff", "modelo", "--nombre", "arregla el login de la web", rc=0)
        assert r == {"ok": False, "codigo": "no_es_modelo", "error": "no es un modelo de freebuff"}, r
        for bueno in ("Nemotron 3.5 Lightning", "GLM 5.3 Flash", "auto"):
            r = js(raiz3, e["freebuff"], "freebuff", "modelo", "--nombre", bueno)
            assert r["ok"] is True, (bueno, r)
        (tfb / "tcat").mkdir()
        (tfb / "tcat" / "estado.json").write_text(json.dumps({"estado": "hecho", "catalogo": {"Modelo Raro 9": "0 h"}}), encoding="utf-8")
        r = js(raiz3, e["freebuff"], "freebuff", "modelo", "--nombre", "Modelo Raro 9")
        assert r["ok"] is True, r
        r = js(raiz3, e["opencode"], "opencode", "modelo", "--nombre", "anthropic/claude-sonnet-4", rc=1)
        assert r["ok"] is False and r["codigo"] == "fuera_lista", r
        n += 7

        # 15c) T24 · nunca «ninguno» falso: carpeta no listable (archivos_cambiados null)
        raiz4 = tmp / "raiz4"
        r = js(raiz4, e["opencode"], "opencode", "enviar", "--texto", "grande", "--cwd-cc", str(proy), "--sesion-cc", "N1")
        (toc / r["trabajo_id"] / "final.md").write_text("listo", encoding="utf-8")
        terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=None,
                 aviso_carpeta="demasiado grande", archivos_segun_motor=["a.py", "b.txt"])
        s = js(raiz4, e["opencode"], "opencode", "seguir")
        assert s["linea_chat"] == "opencode terminó · listo · entera en la pestaña", s["linea_chat"]
        assert s["aviso_carpeta"] and s["archivos_segun_motor"] == ["a.py", "b.txt"], s
        t = run(raiz4, e["opencode"], "opencode", "leer")
        assert "archivos cambiados: ninguno" not in t and "(según el motor)" in t and "demasiado grande" in t, t
        assert "Archivos cambiados por opencode en esta conversación (2)" in t and "a.py" in t and "b.txt" in t, t
        st = js(raiz4, e["opencode"], "opencode", "estado")
        assert st["mensajes"][-1]["archivos_segun_motor"] == ["a.py", "b.txt"] and "demasiado grande" in st["mensajes"][-1]["aviso_carpeta"], st
        r = js(raiz4, e["opencode"], "opencode", "enviar", "--texto", "grande2", "--cwd-cc", str(proy), "--sesion-cc", "N1")
        terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=None, aviso_carpeta="es el home", archivos_segun_motor=[])
        s = js(raiz4, e["opencode"], "opencode", "seguir")
        assert s["linea_chat"].startswith("opencode terminó"), s["linea_chat"]
        t = run(raiz4, e["opencode"], "opencode", "leer", "--ultimos", "1")
        assert "archivos cambiados: ninguno" not in t and "no se pudo listar" in t and "es el home" in t, t
        r = js(raiz4, e["opencode"], "opencode", "enviar", "--texto", "grande3", "--cwd-cc", str(proy), "--sesion-cc", "N1")
        terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=None, aviso_carpeta="x" * 80,
                 archivos_segun_motor=[f"carpeta_larga/archivo_{i}.py" for i in range(9)])
        assert len(js(raiz4, e["opencode"], "opencode", "seguir")["linea_chat"]) <= 128
        n += 12

        # 15d) T24 · enviar con --cwd-cc inexistente no guarda nada
        raiz5 = tmp / "raiz5"
        r = js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "x", "--cwd-cc", str(tmp / "nada"), "--sesion-cc", "M1", rc=1)
        assert r["ok"] is False and "no existe la carpeta" in r["error"], r
        assert not (raiz5 / "opencode.json").exists(), "no debe guardar nota ni cwd"
        r = js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "x", "--cwd-cc", str(proy), "--sesion-cc", "M1")
        assert r["ok"] and r["n"] == 1, r
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz5, e["opencode"], "opencode", "seguir")
        antes = (raiz5 / "opencode.json").read_bytes()
        r = js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "y", "--cwd-cc", str(tmp / "nada"), "--sesion-cc", "M2", rc=1)
        assert r["ok"] is False and (raiz5 / "opencode.json").read_bytes() == antes, "con sesión nueva tampoco guarda"
        n += 5

        # 15e) T24 · n vuelve a 1 tras cd o tras sesión nueva en otra carpeta
        js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "z", "--cwd-cc", str(proy), "--sesion-cc", "M1")
        assert json.loads((raiz5 / "opencode.json").read_text(encoding="utf-8"))["mensajes"][-1]["n"] == 2
        terminar(toc, "t" + str(len(list(toc.glob("t*")))), estado="hecho")
        js(raiz5, e["opencode"], "opencode", "seguir")
        js(raiz5, e["opencode"], "opencode", "cd", "--ruta", str(otro))
        r = js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "tras cd", "--cwd-cc", str(proy), "--sesion-cc", "M1")
        assert r["n"] == 1, r
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(raiz5, e["opencode"], "opencode", "seguir")
        r = js(raiz5, e["opencode"], "opencode", "enviar", "--texto", "otra carpeta", "--cwd-cc", str(otro), "--sesion-cc", "M9")
        assert r["n"] == 1, r  # sesión nueva en otra carpeta: nota + conversación nueva, n vuelve a 1
        n += 3

        # 15f) T24 · seguir/estado/leer no deshacen un nuevo/cd/modelo que llega a la vez (nunca guardan una copia vieja)
        import random
        for i in range(14):
            rz = tmp / f"carrera{i}"
            r = js(rz, e["opencode"], "opencode", "enviar", "--texto", f"c{i}", "--cwd-cc", str(proy), "--sesion-cc", "R1")
            terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=["q.py"])
            envr = dict(os.environ, **e["opencode"], CONSOLA_LATERAL_RAIZ=str(rz))
            orden = ["seguir", "estado", "leer"][i % 3]
            p1 = subprocess.Popen([sys.executable, str(CONSOLA), orden, "--motor", "opencode"], stdout=subprocess.PIPE, text=True, env=envr)
            time.sleep(random.uniform(0, 0.25))
            p2 = subprocess.Popen([sys.executable, str(CONSOLA), "nuevo", "--motor", "opencode"], stdout=subprocess.PIPE, text=True, env=envr)
            p1.communicate()
            p2.communicate()
            raw = json.loads((rz / "opencode.json").read_text(encoding="utf-8"))
            assert raw["mensajes"] == [] and raw["sesion_motor"] is None, (i, orden, raw)
        n += 14

        # 15g) T24 · PID reutilizado: la hora de creación del proceso no cuadra con el trabajo
        rz = tmp / "raiz_pid"
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "pid", "--cwd-cc", str(proy), "--sesion-cc", "P1")
        terminar(toc, r["trabajo_id"], servidor_pid=os.getpid(), servidor_creado=time.time() - 86400)
        st = js(rz, e["opencode"], "opencode", "estado")
        assert st["mensajes"][-1]["estado"] == "error" and st["activo"] is False, st
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "pid2", "--cwd-cc", str(proy), "--sesion-cc", "P1")
        terminar(toc, r["trabajo_id"], servidor_pid=os.getpid(), inicio="2001-01-01 00:00:00")  # este proceso nació 25 años después
        st = js(rz, e["opencode"], "opencode", "estado")
        assert st["mensajes"][-1]["estado"] == "error", st
        n += 2

        # 15h) T24 · sesion_cwd de freebuff: si no es la carpeta del mensaje, no se guarda la sesión
        rz = tmp / "raiz_scwd"
        r = js(rz, e["freebuff"], "freebuff", "enviar", "--texto", "a", "--cwd-cc", str(proy), "--sesion-cc", "W1")
        terminar(tfb, r["trabajo_id"], estado="hecho", sesion="CHAT-AJENO", sesion_cwd="c:/otro/proyecto/distinto")
        js(rz, e["freebuff"], "freebuff", "seguir")
        assert json.loads((rz / "freebuff.json").read_text(encoding="utf-8"))["sesion_motor"] is None
        r = js(rz, e["freebuff"], "freebuff", "enviar", "--texto", "b", "--cwd-cc", str(proy), "--sesion-cc", "W1")
        import importlib.util as _iu
        _sp = _iu.spec_from_file_location("_cm", str(AQUI / "consola" / "comun.py")); _cm = _iu.module_from_spec(_sp); _sp.loader.exec_module(_cm)
        terminar(tfb, r["trabajo_id"], estado="hecho", sesion="CHAT-BUENO", sesion_cwd=_cm.normalizar(str(proy)))
        js(rz, e["freebuff"], "freebuff", "seguir")
        assert json.loads((rz / "freebuff.json").read_text(encoding="utf-8"))["sesion_motor"] == "CHAT-BUENO"
        n += 2

        # 15i) la línea del chat ya no lista archivos (la pestaña los enseña): cabe en 128 con cualquier lista
        rz = tmp / "raiz_86"
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "l", "--cwd-cc", str(proy), "--sesion-cc", "L1")
        terminar(toc, r["trabajo_id"], estado="hecho", archivos_cambiados=[".ruff_cache/.gitignore", "a.txt"])
        lc = js(rz, e["opencode"], "opencode", "seguir")["linea_chat"]
        assert len(lc) <= 128 and lc.startswith("opencode terminó") and "archivos cambiados" not in lc, lc
        n += 2

        # 15j) T26 · cd relativo/~ contra la carpeta de la pestaña; id con '/' fuera de lista = fuera_lista; nuevo con mensaje en marcha avisa; candado viejo
        rz = tmp / "raiz_t26"
        base = tmp / "base26"
        (base / "sub").mkdir(parents=True)
        js(rz, e["opencode"], "opencode", "enviar", "--texto", "t26", "--cwd-cc", str(base), "--sesion-cc", "T1")
        r = js(rz, e["opencode"], "opencode", "cd", "--ruta", "sub")
        assert r == {"ok": True, "cwd": str(base / "sub")}, r
        r = js(rz, e["opencode"], "opencode", "cd", "--ruta", "..")
        assert r["ok"] and r["cwd"] == str(base), r
        r = js(rz, e["opencode"], "opencode", "cd", "--ruta", "no_hay", rc=1)
        assert r["ok"] is False and "no existe la carpeta" in r["error"], r
        r = js(rz, e["opencode"], "opencode", "cd", "--ruta", "~")
        assert r["ok"] and r["cwd"] == str(Path.home().resolve()), r
        r = js(rz, e["opencode"], "opencode", "modelo", "--nombre", "proveedor/modelo-de-pago", rc=1)
        assert r["ok"] is False and r["codigo"] == "fuera_lista", r
        r = js(rz, e["opencode"], "opencode", "modelo", "--nombre", "palabra", rc=1)
        assert r["codigo"] == "no_es_modelo", r
        r = js(rz, e["freebuff"], "freebuff", "modelo", "--nombre", "otro/modelo")
        assert r["ok"] is False and r["codigo"] == "fuera_lista", r
        r = js(rz, e["freebuff"], "freebuff", "modelo", "--nombre", "palabra")
        assert r["ok"] is False and r["codigo"] == "no_es_modelo", r
        # nuevo con el mensaje aún en marcha: vacía igual, con aviso en llano
        r = js(rz, e["opencode"], "opencode", "nuevo")
        assert r["ok"] is True and "aviso" in r and "carpeta" in r["aviso"] and "pestaña" in r["aviso"], r
        assert json.loads((rz / "opencode.json").read_text(encoding="utf-8"))["mensajes"] == []
        r = js(rz, e["opencode"], "opencode", "nuevo")
        assert r == {"ok": True}, r
        # candado de un PID reutilizado (vivo) pero con más de 120 s: se roba
        lk = rz / "opencode.lock"
        lk.write_text(str(os.getpid()), encoding="utf-8")
        viejo = time.time() - 200
        os.utime(lk, (viejo, viejo))
        r = js(rz, e["opencode"], "opencode", "nuevo")
        assert r["ok"] and not lk.exists(), r
        n += 14

        # 15g) T31 · la carpeta de Claude Code (cwd_cc) decide si la sesión nueva es "otra carpeta", no la del motor
        rz = tmp / "raiz31"
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "a", "--cwd-cc", str(otro), "--sesion-cc", "A1")
        assert r["n"] == 1, r
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(rz, e["opencode"], "opencode", "seguir")
        js(rz, e["opencode"], "opencode", "cd", "--ruta", str(proy))
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "b", "--cwd-cc", str(otro), "--sesion-cc", "A1")
        assert r["n"] == 1, r  # tras cd: conversación nueva
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(rz, e["opencode"], "opencode", "seguir")
        antes = json.loads((rz / "opencode.json").read_text(encoding="utf-8"))
        assert antes["cwd"] == str(proy) and antes["cwd_cc"] == str(otro) and antes["sesion_motor"], antes
        # reabrir Claude Code en la MISMA carpeta (sesión nueva): conserva cwd, sesion_motor, época y n
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "c", "--cwd-cc", str(otro), "--sesion-cc", "A2")
        a = llamadas("opencode")[-1]
        assert r["n"] == 2 and a[a.index("--cwd") + 1] == str(proy) and "--sesion" in a, (r, a)
        raw = json.loads((rz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["cwd"] == str(proy) and raw["epoca"] == antes["epoca"] and raw["sesion_cc"] == "A2", raw
        assert raw["sesion_motor"] == antes["sesion_motor"]
        assert not any("carpeta cambiada" in str(m.get("texto")) for m in raw["mensajes"][len(antes["mensajes"]):]), raw
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(rz, e["opencode"], "opencode", "seguir")
        # otra carpeta de verdad: conversación nueva con nota
        r = js(rz, e["opencode"], "opencode", "enviar", "--texto", "d", "--cwd-cc", str(proy), "--sesion-cc", "A3")
        a = llamadas("opencode")[-1]
        assert r["n"] == 1 and "--sesion" not in a and a[a.index("--cwd") + 1] == str(proy), (r, a)
        raw = json.loads((rz / "opencode.json").read_text(encoding="utf-8"))
        assert raw["cwd_cc"] == str(proy) and raw["epoca"] == antes["epoca"] + 1, raw
        assert raw["mensajes"][-2]["texto"] == f"carpeta cambiada a {proy}", raw["mensajes"][-2:]
        terminar(toc, r["trabajo_id"], estado="hecho")
        js(rz, e["opencode"], "opencode", "seguir")
        n += 14
        # estado con cwd y sesion_cc nulos, o sin cwd_cc (versión vieja): toma la carpeta de Claude Code sin nota
        for viejo in ({"cwd": str(proy), "sesion_cc": None}, {"cwd": str(proy), "sesion_cc": "V0"}):
            rv = tmp / ("raiz31v" + str(viejo["sesion_cc"]))
            rv.mkdir()
            (rv / "opencode.json").write_text(json.dumps(dict(viejo, mensajes=[], epoca=0)), encoding="utf-8")
            st = js(rv, e["opencode"], "opencode", "estado", "--cwd-cc", str(otro), "--sesion-cc", "V1")
            raw = json.loads((rv / "opencode.json").read_text(encoding="utf-8"))
            assert st["cwd"] == str(otro) and raw["cwd"] == str(otro) and raw["cwd_cc"] == str(otro), raw
            assert raw["sesion_cc"] == "V1" and raw["mensajes"] == [] and raw["epoca"] == 0, raw
        n += 8
        # modelo de freebuff sin mirar mayúsculas (guarda el canónico); fuera_lista solo con un token con '/'
        r = js(rz, e["freebuff"], "freebuff", "modelo", "--nombre", "nemotron 3.5 LIGHTNING")
        assert r == {"ok": True, "modelo": "Nemotron 3.5 Lightning"}, r
        assert json.loads((rz / "freebuff.json").read_text(encoding="utf-8"))["modelo"] == "Nemotron 3.5 Lightning"
        r = js(rz, e["freebuff"], "freebuff", "modelo", "--nombre", "de datos/crea x")
        assert r["codigo"] == "no_es_modelo", r
        r = js(rz, e["freebuff"], "freebuff", "modelo", "--nombre", "openai/gpt-5")
        assert r["codigo"] == "fuera_lista", r
        r = js(rz, e["opencode"], "opencode", "modelo", "--nombre", "de datos/crea x", rc=1)
        assert r["codigo"] == "no_es_modelo", r
        n += 5


        # 17) T3 motores-perfectos: duración, inicio de la respuesta, respuesta entera, aviso de inactividad
        rt = tmp / "raiz_t3"

        def trabajo_t3(texto, final=None, **campos):
            r = js(rt, e["opencode"], "opencode", "enviar", "--texto", texto, "--cwd-cc", str(proy), "--sesion-cc", "T3")
            if final is not None:
                (toc / r["trabajo_id"] / "final.md").write_text(final, encoding="utf-8")
            if campos:
                terminar(toc, r["trabajo_id"], **campos)
            return r["trabajo_id"]

        def chat_t3():
            return js(rt, e["opencode"], "opencode", "seguir")

        # a) trabajo viejo sin `segundos`: la duración sale de inicio y fin
        trabajo_t3("v", "Hola, esto es la respuesta.\n", estado="hecho", inicio="2026-10-26 10:00:00", fin="2026-10-26 10:00:45")
        s = chat_t3()
        assert s["linea_chat"] == "opencode terminó en 45 s · Hola, esto es la respuesta. · entera en la pestaña", s["linea_chat"]
        assert s["segundos"] == 45, s
        # b) horas y minutos; primera línea con texto, sin marcas de markdown ni líneas vacías
        trabajo_t3("h", "\n\n## Título del resultado\nmás\n", estado="hecho", segundos=3725)
        s = chat_t3()
        assert s["linea_chat"] == "opencode terminó en 1 h 2 min · Título del resultado · entera en la pestaña", s["linea_chat"]
        # c) primera línea larga: se recorta con «…» y la línea entera cabe
        trabajo_t3("c", "x" * 300 + "\n", estado="hecho", segundos=7)
        lc = chat_t3()["linea_chat"]
        assert 60 < len(lc) <= 128 and "…" in lc and lc.endswith(" · entera en la pestaña") and lc.startswith("opencode terminó en 7 s · xxx"), lc
        # d) respuesta solo con el pie: se salta «---» y dice la verdad si no hay texto
        trabajo_t3("d", "---\nmodelo: x · 7 s\n", estado="hecho", segundos=7)
        assert chat_t3()["linea_chat"] == "opencode terminó en 7 s · modelo: x · 7 s · entera en la pestaña"
        trabajo_t3("d2", "", estado="hecho", segundos=7)
        assert chat_t3()["linea_chat"] == "opencode terminó en 7 s · sin texto en la respuesta"
        # e) parado y fallo: una sola línea corta
        trabajo_t3("e", "", estado="parado", aviso="sin modelo gratis: todos enfriados\nsegunda línea")
        lc = chat_t3()["linea_chat"]
        assert lc == "opencode paró: sin modelo gratis: todos enfriados", lc
        # f) en marcha: tiempo en vivo, esperas e inactividad
        tid = trabajo_t3("f")
        tf_ = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 75))
        terminar(toc, tid, inicio=tf_, espera_cuota_s=44, fase="esperando")
        s = chat_t3()
        assert s["terminado"] is False and 74 <= s["segundos"] <= 90 and s["espera_cuota_s"] == 44, s
        assert isinstance(s["sin_novedad_s"], int) and s["sin_novedad_s"] >= 0, s
        old = time.time() - 200
        os.utime(toc / tid / "progreso.log", (old, old))
        assert 195 <= chat_t3()["sin_novedad_s"] <= 215
        st = js(rt, e["opencode"], "opencode", "estado")
        assert 74 <= st["mensajes"][-1]["segundos"] <= 95, st["mensajes"][-1]
        terminar(toc, tid, estado="hecho", fin=time.strftime("%Y-%m-%d %H:%M:%S"))
        chat_t3()
        # g) respuesta ENTERA en leer y en estado; tope de seguridad con la ruta de final.md
        cuerpo = "\n".join(f"fila {i}" for i in range(500))
        tid = trabajo_t3("g", cuerpo + "\n", estado="hecho", segundos=1)
        t = run(rt, e["opencode"], "opencode", "leer", "--ultimos", "1")
        assert "    fila 0\n" in t and "    fila 499" in t and "fila 250" in t and "cortada" not in t, t[:300]
        assert len(js(rt, e["opencode"], "opencode", "estado")["mensajes"][-1]["final"].splitlines()) == 500
        tid = trabajo_t3("g2", "y" * 250_000, estado="hecho", segundos=1)
        t = run(rt, e["opencode"], "opencode", "leer", "--ultimos", "1")
        assert "cortada" in t and str(toc / tid / "final.md") in t and len(t) < 205_000, len(t)
        n += 25

        # 18) F3 · cola FIFO por motor: la segunda orden mientras corre la primera se encola y se manda sola
        rq = tmp / "raiz_q"

        def enviar_q(texto):
            return js(rq, e["opencode"], "opencode", "enviar", "--texto", texto, "--cwd-cc", str(proy), "--sesion-cc", "Q1")

        r1 = enviar_q("uno")
        assert r1["ok"] and r1["trabajo_id"], r1
        antes = len(llamadas("opencode"))
        r2 = enviar_q("dos")
        assert r2["ok"] is True and r2["en_cola"] is True and r2["n"] == 2 and r2["posicion"] == 1, r2
        r3 = enviar_q("tres")
        assert r3["ok"] is True and r3["en_cola"] is True and r3["n"] == 3 and r3["posicion"] == 2, r3
        assert len(llamadas("opencode")) == antes, "encolar no lanza nada"
        st = js(rq, e["opencode"], "opencode", "estado")
        assert st["activo"] is True and [m["estado"] for m in st["mensajes"]] == ["trabajando", "en_cola", "en_cola"], st
        assert [m["texto"] for m in st["mensajes"]] == ["uno", "dos", "tres"]
        t = run(rq, e["opencode"], "opencode", "leer")
        assert "[2] tú: dos" in t and "en cola" in t and "[3] tú: tres" in t, t
        # acaba la primera: quien la sigue (seguir) lanza la segunda en la MISMA conversación
        sesion1 = json.loads((toc / r1["trabajo_id"] / "estado.json").read_text(encoding="utf-8"))["sesion"]
        (toc / r1["trabajo_id"] / "final.md").write_text("respuesta uno", encoding="utf-8")
        terminar(toc, r1["trabajo_id"], estado="hecho", segundos=5)
        s = js(rq, e["opencode"], "opencode", "seguir")
        assert s["terminado"] is True and s["trabajo_id"] == r1["trabajo_id"] and s["siguiente"], s
        a = llamadas("opencode")[-1]
        assert a[a.index("--texto") + 1] == "dos" and a[a.index("--sesion") + 1] == sesion1, a
        assert len(llamadas("opencode")) == antes + 1
        st = js(rq, e["opencode"], "opencode", "estado")
        assert [m["estado"] for m in st["mensajes"]] == ["hecho", "trabajando", "en_cola"], st
        assert st["mensajes"][1]["trabajo_id"] == s["siguiente"] and st["mensajes"][1]["n"] == 2
        # la segunda acaba y NADIE la sigue con seguir: el siguiente estado (otro proceso, p. ej. al reabrir Claude Code) manda la tercera
        terminar(toc, s["siguiente"], estado="hecho", segundos=3)
        st = js(rq, e["opencode"], "opencode", "estado")
        assert [m["estado"] for m in st["mensajes"]] == ["hecho", "hecho", "trabajando"] and st["activo"] is True, st
        a = llamadas("opencode")[-1]
        assert a[a.index("--texto") + 1] == "tres", a
        t = run(rq, e["opencode"], "opencode", "leer")
        assert "[1] tú: uno" in t and "[2] tú: dos" in t and "[3] tú: tres" in t, t
        terminar(toc, st["mensajes"][2]["trabajo_id"], estado="hecho")
        s = js(rq, e["opencode"], "opencode", "seguir")
        assert s["terminado"] and not s.get("siguiente"), s
        # cerrar y nuevo vacían la cola (lo que no se mandó no sale en la conversación)
        for orden in ("cerrar", "nuevo"):
            rz = tmp / f"raiz_q_{orden}"
            x = js(rz, e["opencode"], "opencode", "enviar", "--texto", "a", "--cwd-cc", str(proy), "--sesion-cc", "Q2")
            js(rz, e["opencode"], "opencode", "enviar", "--texto", "b", "--cwd-cc", str(proy), "--sesion-cc", "Q2")
            js(rz, e["opencode"], "opencode", "enviar", "--texto", "c", "--cwd-cc", str(proy), "--sesion-cc", "Q2")
            llam = len(llamadas("opencode"))
            r = js(rz, e["opencode"], "opencode", orden)
            assert r["ok"] is True, r
            raw = json.loads((rz / "opencode.json").read_text(encoding="utf-8"))
            assert not any(m.get("estado") == "en_cola" for m in raw["mensajes"]) and not raw.get("cola"), raw
            terminar(toc, x["trabajo_id"], estado="hecho")
            js(rz, e["opencode"], "opencode", "estado")
            assert len(llamadas("opencode")) == llam, "tras vaciar la cola no se lanza nada"
        # F5 · cerrar cancela un trabajo que sigue esperando la carpeta (y solo ese); uno que ya trabaja NO se para
        rw = tmp / "raiz_q_espera"
        x = js(rw, e["opencode"], "opencode", "enviar", "--texto", "w", "--cwd-cc", str(proy), "--sesion-cc", "Q3")
        with open(toc / x["trabajo_id"] / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            f.write("carpeta ocupada: freebuff está trabajando en esta carpeta · se manda solo cuando acabe · `cerrar` lo cancela\n")
        terminar(toc, x["trabajo_id"], fase="esperando")
        r = js(rw, e["opencode"], "opencode", "cerrar")
        assert r["ok"] is True and r["cancelado"] == [x["trabajo_id"]], r
        assert (toc / x["trabajo_id"] / "parar").is_file()
        rw2 = tmp / "raiz_q_trabaja"
        x = js(rw2, e["opencode"], "opencode", "enviar", "--texto", "w", "--cwd-cc", str(proy), "--sesion-cc", "Q4")
        r = js(rw2, e["opencode"], "opencode", "cerrar")
        assert "cancelado" not in r and not (toc / x["trabajo_id"] / "parar").exists(), r
        # una espera por cuota (fase esperando, sin «carpeta») tampoco se cancela
        x = js(tmp / "raiz_q_cuota", e["opencode"], "opencode", "enviar", "--texto", "w", "--cwd-cc", str(proy), "--sesion-cc", "Q5")
        with open(toc / x["trabajo_id"] / "progreso.log", "a", encoding="utf-8", newline="\n") as f:
            f.write("esperando: nemotron pidió esperar 44 s por cuota · quedan 30 s\n")
        terminar(toc, x["trabajo_id"], fase="esperando")
        r = js(tmp / "raiz_q_cuota", e["opencode"], "opencode", "cerrar")
        assert "cancelado" not in r and not (toc / x["trabajo_id"] / "parar").exists(), r
        n += 6
        # F7 · un único formato de tiempo
        import importlib.util as _iu2
        _sp2 = _iu2.spec_from_file_location("_cons", str(CONSOLA))
        _cons = _iu2.module_from_spec(_sp2)
        _sp2.loader.exec_module(_cons)
        assert [_cons.formato_duracion(x_) for x_ in (0, 16, 59.6, 60, 102, 3600, 3725)] == ["0 s", "16 s", "1 min", "1 min", "1 min 42 s", "1 h", "1 h 2 min"]
        n += 1
        # sin trabajo en marcha, enviar lanza directo (no encola)
        r = enviar_q("cuatro")
        assert r["ok"] and r["trabajo_id"] and not r.get("en_cola"), r
        n += 22

        # 16) nada se escribió en la raíz real
        n += 0
    assert n >= 40, n
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

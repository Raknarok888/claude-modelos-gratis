#!/usr/bin/env python3
"""C20: lista negra manual (catalogo.json «lista_negra») y cuarentena automática en el router.

 a) un modelo de la lista negra no se intenta en un nivel, y pedido directo (libre/<id>) da un error claro sin llamar;
 b) ventana de 24 h por modelo: con >= 8 intentos y >= 80 % de fallo sale en cuarentena (con 7 todavía se intenta);
 c) acabada la cuarentena hay un solo intento de prueba: si falla, otra cuarentena; si va bien, vuelve;
 d) la ventana se siembra al arrancar con la cola del log (solo las últimas 24 h) y la cuarentena queda en estado.json;
 e) un modelo sano con 429 sueltos (por debajo del 80 %) no cae; el estado (/_libre/estado) lo enseña todo.
Sin red: destino falso. La cuarentena dura 4 s (MODELOS_LIBRES_CUARENTENA_S) para que el check sea corto.
Imprime COMPROBADOS n; falla con assert."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import util

CUARENTENA_S = 4


@contextlib.contextmanager
def router_con_home(cat: dict, home: Path, entorno: dict):
    """Como util.router, pero con una carpeta de estado ya preparada (log sembrado) antes de arrancar."""
    tmp = Path(tempfile.mkdtemp(prefix="ml_c20_"))
    ruta_cat = tmp / "catalogo.json"
    ruta_cat.write_text(json.dumps(cat), encoding="utf-8")
    puerto = util.puerto_libre()
    env = dict(os.environ, **entorno)
    env["MODELOS_LIBRES_HOME"] = str(home)
    proc = subprocess.Popen([sys.executable, str(util.ROUTER), "--puerto", str(puerto), "--catalogo", str(ruta_cat),
                             "--modo", "libre"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        util.esperar(f"http://127.0.0.1:{puerto}/_libre/salud")
        yield SimpleNamespace(url=f"http://127.0.0.1:{puerto}", home=home)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def fila_log(hace_s: float, destino, status, intentos) -> dict:
    t = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - hace_s))
    return {"modo": "libre", "pedido": "libre/medio", "nivel": "medio", "destino": destino, "status": status,
            "ms": 100, "intentos": intentos, "t": t}


def estado(r) -> dict:
    return json.loads(util.http(r.url + "/_libre/estado")[2])


def fila_estado(est: dict, nivel: str, alias: str) -> dict:
    return [f for f in est["niveles"][nivel] if f["alias"] == alias][0]


def main() -> None:
    n = 0
    destino = util.DestinoFalso()
    home = Path(tempfile.mkdtemp(prefix="ml_c20_home_"))
    try:
        modelos = {"negro": "ok-negro", "malo": "caido-malo", "bueno": "ok-bueno", "siete": "caido-siete",
                   "sembrado": "ok-sembrado", "sano429": "ok-sano429", "viejo": "caido-viejo"}
        niveles = {"medio": ["negro", "malo", "bueno"], "otro": ["sembrado", "sano429", "viejo", "siete"]}
        cat = util.catalogo_con_destino(destino, modelos, niveles)
        cat["lista_negra"] = {"negro": {"motivo": "15/15 TimeoutError medidos", "desde": "2026-10-22"}}

        # log sembrado: «sembrado» 9 de 10 fallos (90 %) en las últimas horas; «sano429» 5 de 15 (33 %) con 429;
        # «viejo» 10 de 10 fallos pero de hace 2 días (fuera de la ventana de 24 h)
        filas = []
        for i in range(9):
            filas.append(fila_log(3600 + i, None, "fallo", [["sembrado", 429]]))
        filas.append(fila_log(3000, "sembrado", 200, []))
        for i in range(10):
            filas.append(fila_log(2000 + i, "sano429", 200, []))
        for i in range(5):
            filas.append(fila_log(1000 + i, None, "fallo", [["sano429", 429], ["viejo", "contexto"]]))
        for i in range(10):
            filas.append(fila_log(2 * 86400 + i, None, "fallo", [["viejo", "red-TimeoutError"]]))
        (home / "peticiones.jsonl").write_text("".join(json.dumps(f) + "\n" for f in filas), encoding="utf-8")
        (home / "claves.json").write_text(json.dumps({"falso": "k"}), encoding="utf-8")

        with router_con_home(cat, home, {"MODELOS_LIBRES_CUARENTENA_S": str(CUARENTENA_S)}) as r:
            t_arranque = time.time()
            # d1. la siembra mete a «sembrado» en cuarentena y deja fuera a «sano429» (33 %) y a «viejo» (fuera de 24 h)
            est = estado(r)
            fs = fila_estado(est, "otro", "sembrado")
            assert fs["vetado"] == "cuarentena" and fs["enfriado"], fs
            assert "sembrado" in est["cuarentena"], est.get("cuarentena")
            assert fila_estado(est, "otro", "sano429")["vetado"] is None, fila_estado(est, "otro", "sano429")
            assert fila_estado(est, "otro", "viejo")["vetado"] is None, fila_estado(est, "otro", "viejo")
            n += 1

            # a1. lista negra: el nivel salta a «negro» sin llamarlo
            antes = len(destino.peticiones)
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/medio"))
            assert st == 200 and cab["x-libre-modelo"] == "bueno", (st, cab, cuerpo[:200])
            pedidos = [p["modelo"] for p in destino.peticiones[antes:]]
            assert "ok-negro" not in pedidos and pedidos == ["caido-malo", "ok-bueno"], pedidos
            n += 1

            # a2. pedido directo a un modelo de la lista negra: error claro y ninguna llamada
            antes = len(destino.peticiones)
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/negro"))
            e = json.loads(cuerpo)
            assert st == 400 and "lista negra" in e["error"]["message"] and "15/15" in e["error"]["message"], (st, e)
            assert len(destino.peticiones) == antes
            n += 1

            # a3. el estado enseña la lista negra manual
            est = estado(r)
            fn = fila_estado(est, "medio", "negro")
            assert fn["vetado"] == "lista_negra" and fn["enfriado"] and "lista negra" in fn["motivo"], fn
            assert est["lista_negra"]["negro"]["motivo"].startswith("15/15"), est["lista_negra"]
            n += 1

            # b1. «siete»: 7 fallos seguidos todavía no bastan (hacen falta 8 intentos); el octavo sí llega al destino
            for i in range(8):
                antes = len(destino.peticiones)
                st, _, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/siete"))
                assert st == 429 and [p["modelo"] for p in destino.peticiones[antes:]] == ["caido-siete"], (i, st)
            n += 1
            # b2. tras 8 de 8 fallos, en cuarentena: el noveno no llega y dice hasta cuándo
            antes = len(destino.peticiones)
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/siete"))
            e = json.loads(cuerpo)
            assert st == 400 and "cuarentena" in e["error"]["message"], (st, e)
            assert len(destino.peticiones) == antes, destino.peticiones[antes:]
            fsi = fila_estado(estado(r), "otro", "siete")
            assert fsi["vetado"] == "cuarentena" and fsi["cuarentena_hasta"], fsi
            n += 1
            # b3. y queda guardada en estado.json
            guardado = json.loads((home / "estado.json").read_text(encoding="utf-8"))
            assert "siete" in guardado.get("cuarentena", {}), guardado
            n += 1

            # b4. en un nivel, un modelo en cuarentena no se intenta ni al final de la cola
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/otro"))
            pedidos = [p["modelo"] for p in destino.peticiones[antes:]]
            assert st == 200 and "ok-sembrado" not in pedidos and "caido-siete" not in pedidos, (st, pedidos)
            n += 1

            # c1. acabada la cuarentena de «sembrado» (sano en el destino): un intento de prueba que va bien y vuelve
            time.sleep(max(0.0, t_arranque + CUARENTENA_S + 0.6 - time.time()))
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/sembrado"))
            assert st == 200 and [p["modelo"] for p in destino.peticiones[antes:]] == ["ok-sembrado"], st
            assert fila_estado(estado(r), "otro", "sembrado")["vetado"] is None
            st, _, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/sembrado"))
            assert st == 200
            n += 1

            # c2. acabada la de «siete» (sigue caído): un solo intento de prueba, falla y vuelve a cuarentena
            time.sleep(CUARENTENA_S + 0.6)
            antes = len(destino.peticiones)
            st, _, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/siete"))
            assert [p["modelo"] for p in destino.peticiones[antes:]] == ["caido-siete"], destino.peticiones[antes:]
            antes = len(destino.peticiones)
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/siete"))
            assert st == 400 and b"cuarentena" in cuerpo and len(destino.peticiones) == antes, (st, cuerpo[:200])
            n += 1

            # e. «sano429» (33 % de fallos por 429) sigue en uso
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/sano429"))
            assert st == 200 and cab["x-libre-modelo"] == "sano429", (st, cab)
            n += 1

        # d2. al rearrancar, la cuarentena guardada sigue y la prueba que salió bien no se vuelve a contar
        with router_con_home(cat, home, {"MODELOS_LIBRES_CUARENTENA_S": "60"}) as r:
            est = estado(r)
            assert "siete" in est["cuarentena"], est["cuarentena"]
            assert "sembrado" not in est["cuarentena"], est["cuarentena"]
            assert fila_estado(est, "otro", "sembrado")["vetado"] is None, fila_estado(est, "otro", "sembrado")
            n += 1
    finally:
        destino.cerrar()
        shutil.rmtree(home, ignore_errors=True)
    print(f"COMPROBADOS {n}")
    assert n == 12, n


if __name__ == "__main__":
    main()

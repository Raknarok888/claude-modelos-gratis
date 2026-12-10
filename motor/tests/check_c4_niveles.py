#!/usr/bin/env python3
"""C4: los alias opus, sonnet y haiku de Claude Code caen en niveles difícil, medio y rápido distintos,
libre/<modelo> elige uno concreto y se puede fijar el primero de un nivel. Sin red: destino falso.
Imprime COMPROBADOS n; falla con assert."""
import re
import shutil
import subprocess
from pathlib import Path

import util

MODELOS = {"d1": "ok-d1", "d2": "ok-d2", "m1": "ok-m1", "m2": "ok-m2", "r1": "ok-r1", "r2": "ok-r2"}
NIVELES = {"dificil": ["d1", "d2"], "medio": ["m1", "m2"], "rapido": ["r1", "r2"]}


def pedir(r, modelo: str):
    st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje(modelo))
    assert st == 200, (modelo, st, cuerpo[:200])
    return cab


def main() -> None:
    n = 0
    destino = util.DestinoFalso()
    try:
        cat = util.catalogo_con_destino(destino, MODELOS, NIVELES)
        with util.router(cat, claves={"falso": "k"}) as r:
            esperado = {
                "claude-opus-5-5": ("d1", "dificil"), "claude-fable-5-1": ("d1", "dificil"),
                "claude-sonnet-5-5": ("m1", "medio"), "claude-haiku-5-5": ("r1", "rapido"),
                "libre/dificil": ("d1", "dificil"), "libre/rapido": ("r1", "rapido"),
                "libre/r2": ("r2", ""), "gpt-9-desconocido": ("m1", "medio"),
            }
            usados = {}
            for pedido, (alias, nivel) in esperado.items():
                cab = pedir(r, pedido)
                assert cab.get("x-libre-modelo") == alias, (pedido, cab.get("x-libre-modelo"), alias)
                assert cab.get("x-libre-nivel", "") == nivel, (pedido, cab.get("x-libre-nivel"), nivel)
                usados[pedido] = alias
                n += 1
            # los tres alias de Claude Code reparten en tres modelos distintos
            tres = {usados["claude-opus-5-5"], usados["claude-sonnet-5-5"], usados["claude-haiku-5-5"]}
            assert len(tres) == 3, tres
            n += 1
            # el destino recibió el id real del modelo, no el alias
            recibidos = [p["modelo"] for p in destino.peticiones]
            assert "ok-d1" in recibidos and "ok-m1" in recibidos and "ok-r1" in recibidos, recibidos
            n += 1
            # fijar un modelo concreto como primero de un nivel y volver a soltarlo
            st, _, _ = util.http(r.url + "/_libre/fijar", {"nivel": "medio", "modelo": "m2"})
            assert st == 200
            assert pedir(r, "claude-sonnet-5-5").get("x-libre-modelo") == "m2"
            n += 1
            util.http(r.url + "/_libre/fijar", {"nivel": "medio", "modelo": None})
            assert pedir(r, "claude-sonnet-5-5").get("x-libre-modelo") == "m1"
            n += 1
            # el estado del panel lista niveles y alias
            st, _, cuerpo = util.http(r.url + "/_libre/estado")
            import json
            e = json.loads(cuerpo)
            assert e["modo"] == "libre" and set(e["niveles"]) >= {"dificil", "medio", "rapido"}
            assert e["alias_claude"]["opus"] == "dificil"
            assert all(f["clave"] for f in e["niveles"]["dificil"])
            n += 1
            # cambio de modo en caliente
            st, _, _ = util.http(r.url + "/_libre/modo", {"modo": "anthropic"})
            assert st == 200
            st, _, cuerpo = util.http(r.url + "/_libre/salud")
            assert json.loads(cuerpo)["modo"] == "anthropic"
            st, _, _ = util.http(r.url + "/_libre/modo", {"modo": "inventado"})
            assert st == 400
            n += 1
            # /v1/models y count_tokens en modo libre
            util.http(r.url + "/_libre/modo", {"modo": "libre"})
            st, _, cuerpo = util.http(r.url + "/v1/models")
            assert st == 200 and any(m["id"] == "libre/dificil" for m in json.loads(cuerpo)["data"])
            st, _, cuerpo = util.http(r.url + "/v1/messages/count_tokens", util.mensaje("claude-sonnet-5-5"))
            assert st == 200 and json.loads(cuerpo)["input_tokens"] > 0
            n += 1
            # la página web del panel se descarga y su JavaScript es válido (node --check)
            st, cab, cuerpo = util.http(r.url + "/_libre/")
            assert st == 200 and cab["content-type"].startswith("text/html"), cab
            html = cuerpo.decode("utf-8")
            guion = re.search(r"<script>(.*?)</script>", html, re.S)
            assert guion, "la página no tiene script"
            node = shutil.which("node")
            if node:
                js = Path(r.tmp) / "panel.js"
                js.write_text(guion.group(1), encoding="utf-8")
                res = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, encoding="utf-8", errors="replace")
                assert res.returncode == 0, res.stderr[-500:]
            n += 1
            # protección: nada que venga de una página web o de otro Host puede tocar el router
            for cab_malo in ({"Origin": "http://evil.example"}, {"Host": "evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
                st, _, _ = util.http(r.url + "/_libre/modo", {"modo": "anthropic"}, cab=cab_malo)
                assert st == 403, (cab_malo, st)
            st, _, cuerpo = util.http(r.url + "/_libre/salud")
            assert json.loads(cuerpo)["modo"] == "libre"
            st, _, _ = util.http(r.url + "/_libre/fijar", {"nivel": "medio", "modelo": None}, cab={"Origin": r.url})
            assert st == 200  # la página del propio router sí puede
            n += 1
            # Content-Length negativo: error limpio, el hilo no se cuelga; la página no se puede enmarcar
            import http.client
            conn = http.client.HTTPConnection("127.0.0.1", r.puerto, timeout=5)
            conn.request("POST", "/v1/messages", body=b"", headers={"Content-Length": "-1", "Content-Type": "application/json"})
            assert conn.getresponse().status == 400
            conn.close()
            st, cab, _ = util.http(r.url + "/_libre/")
            assert cab.get("x-frame-options") == "DENY" and "frame-ancestors 'none'" in cab.get("content-security-policy", ""), cab
            assert json.loads(util.http(r.url + "/_libre/salud")[2]).get("app") == "modelos-libres"
            n += 1
        # sin --modo ni estado guardado el modo general es anthropic: las sesiones de claude-libre van fijadas aparte
        with util.router(cat, modo=None, claves={"falso": "k"}) as r2:
            assert json.loads(util.http(r2.url + "/_libre/salud")[2])["modo"] == "anthropic"
        n += 1
    finally:
        destino.cerrar()
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

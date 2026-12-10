#!/usr/bin/env python3
"""C22: respaldo gratis entre niveles. Si fallan todos los candidatos del nivel, antes de devolver error el router
prueba (como mucho 3) modelos gratis sanos de OTROS niveles: no los de la lista negra ni los enfriados, y solo los que
admiten el tamaño de la petición (la misma estimación de contexto). En el log queda «respaldo_de: <nivel>».
Así, cuando todo un nivel da 429, la petición no acaba en Sonnet (22-10: 18 veces en 6 minutos).
Sin red: destino falso. Imprime COMPROBADOS n; falla con assert."""
import json
import time

import util


def main() -> None:
    n = 0
    destino = util.DestinoFalso()
    try:
        modelos = {"a1": "lim-a1", "a2": "lim-a2", "b1": "ok-b1", "negro": "ok-negro", "chico": "ok-chico",
                   "g1": "lim-g1", "g2": "lim-g2", "h1": "caido-h1", "h2": "caido-h2", "h3": "caido-h3",
                   "h4": "caido-h4", "hok": "ok-hok", "d1": "lim-d1"}
        niveles = {"a": ["a1", "a2"], "b": ["negro", "b1"],
                   "g": ["g1", "g2"], "grande": ["chico", "b1"],
                   "h": ["d1"], "malos": ["h1", "h2", "h3", "h4", "hok"]}
        cat = util.catalogo_con_destino(destino, modelos, niveles, {"chico": 1000})
        cat["config"]["respaldo_libre"] = 3
        cat["lista_negra"] = {"negro": {"motivo": "prueba", "desde": "2026-10-22"}}
        with util.router(cat, claves={"falso": "k"}) as r:
            # 1. nivel «a» todo 429, «b» sano: sirve b1 (y no el de la lista negra)
            antes = len(destino.peticiones)
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/a"))
            assert st == 200 and cab["x-libre-modelo"] == "b1", (st, cab, cuerpo[:200])
            assert cab.get("x-libre-respaldo-de") == "a", cab
            assert json.loads(cuerpo)["content"][0]["text"] == "OK ok-b1"
            pedidos = [p["modelo"] for p in destino.peticiones[antes:]]
            assert pedidos == ["lim-a1", "lim-a2", "ok-b1"], pedidos
            n += 1

            # 2. el log lo apunta
            filas = []
            for _ in range(20):  # el router escribe el log justo después de responder
                filas = [x for x in r.log() if x.get("destino") == "b1"]
                if filas:
                    break
                time.sleep(0.1)
            fila = filas[-1]
            assert fila.get("respaldo_de") == "a" and fila["status"] == 200, fila
            n += 1

            # 3. petición grande: el respaldo se salta el modelo de contexto chico (no cabe) y sirve b1
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/g", "x" * 9000))
            pedidos = [p["modelo"] for p in destino.peticiones[antes:]]
            assert st == 200 and cab["x-libre-modelo"] == "b1", (st, cab)
            assert "ok-chico" not in pedidos and pedidos[-1] == "ok-b1", pedidos
            n += 1

            # 4. como mucho 3 modelos de respaldo, y los enfriados no cuentan como sanos
            #    (a1, a2, g1, g2 acaban de dar 429: están enfriados y no se repiten)
            r2 = None
            cat2 = json.loads(json.dumps(cat))
            cat2["niveles"] = {"h": ["d1"], "malos": ["a1", "h1", "h2", "h3", "h4", "hok"]}
            with util.router(cat2, claves={"falso": "k"}) as r2:
                util.http(r2.url + "/v1/messages", util.mensaje("libre/a1"))  # a1 queda enfriado
                antes = len(destino.peticiones)
                st, cab, cuerpo = util.http(r2.url + "/v1/messages", util.mensaje("libre/h"))
                pedidos = [p["modelo"] for p in destino.peticiones[antes:]]
                assert st == 429, (st, cuerpo[:200])
                assert pedidos == ["lim-d1", "caido-h1", "caido-h2", "caido-h3"], pedidos
                n += 1

            # 5. un pedido directo (libre/<id>) no tiene nivel: no hay respaldo
            antes = len(destino.peticiones)
            st, _, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/d1"))
            assert st == 429 and [p["modelo"] for p in destino.peticiones[antes:]] == ["lim-d1"], st
            n += 1

        # 6. sin «respaldo_libre» en la config (catálogos viejos) el router se comporta como antes
        cat3 = json.loads(json.dumps(cat))
        del cat3["config"]["respaldo_libre"]
        with util.router(cat3, claves={"falso": "k"}) as r3:
            st, _, _ = util.http(r3.url + "/v1/messages", util.mensaje("libre/a"))
            assert st == 429, st
            n += 1
    finally:
        destino.cerrar()
    print(f"COMPROBADOS {n}")
    assert n == 6, n


if __name__ == "__main__":
    main()

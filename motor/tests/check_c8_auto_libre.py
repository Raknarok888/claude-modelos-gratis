#!/usr/bin/env python3
"""C8: en modo anthropic con el paso automático activado, cuando Anthropic responde que no quedan
créditos o uso del plan, el router pasa solo a modo libre y sirve esa misma petición, sin reiniciar
Claude Code. Un límite por ritmo (peticiones por minuto) NO cambia el modo.

SIMULADO: se prueba contra un Anthropic falso; no se puede agotar a propósito el plan real.
Imprime COMPROBADOS n; falla con assert."""
import json

import util


def main() -> None:
    n = 0
    anth = util.AnthropicFalso()
    dest = util.DestinoFalso()
    try:
        cat = util.catalogo_con_destino(dest, {"m1": "ok-m1"}, {"medio": ["m1"]})
        oauth = {"Authorization": "Bearer sk-ant-oat-falso", "anthropic-beta": "oauth-2025-04-20"}
        ruta = "/v1/messages?beta=true"
        with util.router(cat, modo="anthropic", claves={"falso": "k"},
                         entorno={"MODELOS_LIBRES_ANTHROPIC": f"http://127.0.0.1:{anth.puerto}"}) as r:

            def modo() -> str:
                return json.loads(util.http(r.url + "/_libre/salud")[2])["modo"]

            # 0. reenvío normal: llega a Anthropic con la credencial del cliente y no toca los modelos libres
            st, cab, cuerpo = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 200 and cab["x-libre-modelo"] == "anthropic", (st, cab)
            assert anth.peticiones[-1]["auth"].startswith("Bearer sk-ant"), anth.peticiones[-1]
            assert not dest.peticiones
            n += 1

            # 0b. una sesión fijada en libre (cabecera o credencial falsa) se sirve en libre aunque el modo general sea
            #     anthropic, y su credencial nunca llega a Anthropic
            antes = len(anth.peticiones)
            st, cab, _ = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab={"x-libre-sesion": "libre"})
            assert st == 200 and cab["x-libre-modelo"] == "m1", (st, cab)
            st, cab, _ = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab={"Authorization": "Bearer local"})
            assert st == 200 and cab["x-libre-modelo"] == "m1", (st, cab)
            assert len(anth.peticiones) == antes and modo() == "anthropic"
            base_dest = len(dest.peticiones)
            n += 1

            # 1. sin paso automático, el error de límite se devuelve tal cual y el modo no cambia
            anth.modo = "limite"
            st, cab, cuerpo = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 429 and b"usage limit" in cuerpo, (st, cuerpo[:200])
            assert modo() == "anthropic"
            n += 1

            # 2. con el paso automático, un límite por ritmo NO cambia el modo
            st, _, _ = util.http(r.url + "/_libre/auto", {"auto": True})
            assert st == 200
            anth.modo = "ritmo"
            st, cab, cuerpo = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 429 and b"per minute" in cuerpo and cab.get("retry-after") == "1", (st, cab, cuerpo[:200])
            assert modo() == "anthropic" and len(dest.peticiones) == base_dest
            n += 1

            # 3. créditos agotados: pasa solo a libre y esa misma petición sale servida por un modelo libre
            anth.modo = "limite"
            st, cab, cuerpo = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 200 and cab["x-libre-modelo"] == "m1", (st, cab, cuerpo[:200])
            assert json.loads(cuerpo)["content"][0]["text"] == "OK ok-m1"
            assert modo() == "libre"
            e = json.loads(util.http(r.url + "/_libre/estado")[2])
            assert e["nota"] and "libre" in e["nota"].lower(), e["nota"]
            n += 1

            # 4. ya en libre, las siguientes no vuelven a molestar a Anthropic
            antes = len(anth.peticiones)
            st, cab, _ = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 200 and cab["x-libre-modelo"] == "m1" and len(anth.peticiones) == antes
            n += 1

            # 5. al volver los créditos se vuelve a mano (o con el panel) y se reenvía otra vez a Anthropic
            anth.modo = "ok"
            st, _, _ = util.http(r.url + "/_libre/modo", {"modo": "anthropic"})
            assert st == 200
            st, cab, _ = util.http(r.url + ruta, util.mensaje("claude-sonnet-5-5"), cab=oauth)
            assert st == 200 and cab["x-libre-modelo"] == "anthropic"
            n += 1

            # 6. el registro deja constancia del cambio, sin contenido de mensajes
            eventos = [x for x in r.log() if x.get("evento") == "auto-libre"]
            assert len(eventos) == 1 and eventos[0]["status"] == 429, eventos
            n += 1
    finally:
        anth.cerrar()
        dest.cerrar()
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

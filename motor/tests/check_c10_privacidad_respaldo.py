#!/usr/bin/env python3
"""C10 (líneas 7 y 8 del contrato v3), con destinos falsos:
 a) a un proveedor gratis nunca salen el bloque «# userEmail», el correo del usuario, su usuario ni una cadena sk-ant-;
 b) un gratis que responde 200 con algo que no es una respuesta de modelo (HTML, JSON sin content) cuenta como fallo y
    se prueba otro gratis del mismo nivel;
 c) si fallan todos los gratis y la sesión es híbrida (credencial real del cliente) la misma petición se reenvía a
    Anthropic con claude-sonnet-5-5; una sesión libre (x-libre-sesion, «Bearer local», sin credencial) NUNCA sale a
    Anthropic.
Imprime COMPROBADOS n; falla con assert."""
import json

import util

CORREO = "usuario.prueba@example.com"
USUARIO = "usuario.prueba"
OAUTH = {"Authorization": "Bearer sk-ant-oat-falso", "anthropic-beta": "oauth-2025-04-20"}
RUTA = "/v1/messages?beta=true"


def main() -> None:
    n = 0
    anth = util.AnthropicFalso()
    dest = util.DestinoFalso()
    try:
        modelos = {"ok1": "ok-1", "lim": "lim-1", "caido": "caido-1", "roto": "roto-1", "vacio": "vacio-1", "ok2": "ok-2",
                   "chunk": "chunk-1", "sinct": "sinct-1", "sseroto": "sseroto-1", "ssevacio": "ssevacio-1"}
        niveles = {"medio": ["ok1"], "dificil": ["roto", "ok2"], "rapido": ["lim", "caido"],
                   "vacio": ["vacio", "ok2"], "rotos": ["roto", "vacio"], "chunk": ["chunk"], "sinct": ["sinct"],
               "sserotos": ["sseroto", "ssevacio", "ok2"]}
        cat = util.catalogo_con_destino(dest, modelos, niveles)
        with util.router(cat, modo="anthropic", claves={"falso": "k"},
                         entorno={"MODELOS_LIBRES_ANTHROPIC": f"http://127.0.0.1:{anth.puerto}"}) as r:

            # ---------------- a) privacidad
            system = [{"type": "text", "text": "Eres un agente.\n# userEmail\nThe user's email address is " + CORREO
                       + ". Use it only to identify the user.\n# gitStatus\nThis is the git status at the start.\nM a.py\n# otro\nfin"}]
            memoria = ("Memoria: contacto " + CORREO.upper() + " y carpeta C:\\Users\\" + USUARIO + "\\x; "
                       "token sk-ant-oat01-ABCdef_123-xyz y sk-ant-api03-QQQ.")
            cuerpo = util.mensaje("libre/medio", system=system,
                                  messages=[{"role": "user", "content": [
                                      {"type": "text", "text": memoria},
                                      {"type": "tool_result", "tool_use_id": "t1", "content": "mi correo " + CORREO},
                                  ]}])
            st, cab, _ = util.http(r.url + RUTA, cuerpo, cab=OAUTH)
            assert st == 200 and cab["x-libre-modelo"] == "ok1", (st, cab)
            enviado = dest.peticiones[-1]["texto"].lower()
            for prohibido in ("usuario.prueba", "useremail", "sk-ant-", "example.com", "m a.py"):
                assert prohibido not in enviado, (prohibido, enviado)
            assert "[redactado]" in enviado and "eres un agente" in enviado and "fin" in enviado, enviado
            n += 1

            # el bloque de correo en un mensaje de usuario (system-reminder) y como texto plano
            cuerpo = util.mensaje("libre/medio", texto="<system-reminder>\n# userEmail\nThe user's email address is "
                                  + CORREO + ".\n# gitStatus\nrama x\n</system-reminder>\npregunta real")
            st, _, _ = util.http(r.url + RUTA, cuerpo, cab=OAUTH)
            enviado = dest.peticiones[-1]["texto"].lower()
            assert st == 200 and "usuario.prueba" not in enviado and "pregunta real" in enviado, enviado
            n += 1

            # ---------------- b) 200 que no es respuesta de modelo → otro gratis
            for modo_stream in (False, True):  # el 2.º ya encuentra a «roto» enfriado y va directo a ok2
                st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/dificil", stream=modo_stream), cab=OAUTH)
                assert st == 200 and cab["x-libre-modelo"] == "ok2", (st, cab, cuerpo[:100])
                assert b"portal cautivo" not in cuerpo and b"OK ok-2" in cuerpo, cuerpo[:200]
            n += 1
            st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/vacio"), cab=OAUTH)
            assert st == 200 and cab["x-libre-modelo"] == "ok2" and b"OK ok-2" in cuerpo, (st, cab, cuerpo[:100])
            n += 1
            # ya cuentan como error del modelo roto (no como éxito)
            estado = json.loads(util.http(r.url + "/_libre/estado")[2])
            fila = [f for f in estado["niveles"]["dificil"] if f["alias"] == "roto"][0]
            assert fila["err"] >= 1 and fila["ok"] == 0, fila
            n += 1

            # b2) streams en chunked (Ollama Cloud): el bueno pasa entero, con o sin text/event-stream; el roto o vacío falla
            for nivel in ("chunk", "sinct"):
                st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/" + nivel, stream=True), cab=OAUTH)
                assert st == 200 and cab["x-libre-modelo"] == nivel, (nivel, st, cab, cuerpo[:100])
                assert cuerpo.startswith(b"event: message_start") and b"OK " + nivel.encode() in cuerpo                     and b"message_stop" in cuerpo, cuerpo[:200]
            n += 1
            st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/sserotos", stream=True), cab=OAUTH)
            assert st == 200 and cab["x-libre-modelo"] == "ok2" and b"portal cautivo" not in cuerpo, (st, cab, cuerpo[:100])
            assert "sseroto" in cab["x-libre-intentos"] and "ssevacio" in cab["x-libre-intentos"], cab
            n += 1
            estado = json.loads(util.http(r.url + "/_libre/estado")[2])
            assert [f for f in estado["niveles"]["chunk"] if f["alias"] == "chunk"][0]["err"] == 0, estado["niveles"]["chunk"]
            n += 1

            # ---------------- c) todos los gratis fallan
            # c1. sesión híbrida (credencial real): sale a Anthropic con claude-sonnet-5-5, tal cual, también en stream
            for stream in (False, True):
                antes = len(anth.peticiones)
                st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/rapido", stream=stream), cab=OAUTH)
                assert st == 200 and cab["x-libre-modelo"] == "anthropic", (st, cab, cuerpo[:200])
                nuevas = anth.peticiones[antes:]
                assert [p["modelo"] for p in nuevas] == ["claude-sonnet-5-5"], nuevas
                assert nuevas[0]["auth"].startswith("Bearer sk-ant"), nuevas
            n += 1
            # lo mismo si todos son respuestas rotas
            antes = len(anth.peticiones)
            st, cab, _ = util.http(r.url + RUTA, util.mensaje("libre/rotos"), cab=OAUTH)
            assert st == 200 and [p["modelo"] for p in anth.peticiones[antes:]] == ["claude-sonnet-5-5"], (st, cab)
            n += 1
            # el registro lo deja anotado
            assert any(x.get("respaldo") == "claude-sonnet-5-5" for x in r.log()), r.log()[-3:]
            n += 1

            # c2. las sesiones libres NUNCA salen a Anthropic
            for cab_libre in ({"x-libre-sesion": "libre"}, {"Authorization": "Bearer local"},
                              {"x-api-key": "local"}, {}, {"x-libre-sesion": "libre", **OAUTH}):
                antes = len(anth.peticiones)
                st, cab, _ = util.http(r.url + RUTA, util.mensaje("libre/rapido"), cab=cab_libre)
                assert st == 429 and len(anth.peticiones) == antes, (cab_libre, st, anth.peticiones[antes:])
            n += 1

            # c3. con el paso automático y Anthropic sin créditos no hay bucle: se devuelve su error
            util.http(r.url + "/_libre/auto", {"auto": True})
            anth.modo = "limite"
            antes = len(anth.peticiones)
            st, cab, cuerpo = util.http(r.url + RUTA, util.mensaje("libre/rapido"), cab=OAUTH, timeout=20)
            assert st == 429 and len(anth.peticiones) == antes + 1, (st, anth.peticiones[antes:])
            n += 1
    finally:
        anth.cerrar()
        dest.cerrar()
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()

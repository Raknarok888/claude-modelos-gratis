#!/usr/bin/env python3
"""C3: si el primer modelo del nivel devuelve 429 o 5xx el router sirve el siguiente sin que Claude Code lo
note; los modelos caídos se enfrían; un prompt demasiado grande devuelve el error que provoca compactar;
si todos fallan sale un 429 con Retry-After; el SSE pasa tal cual y la petición se adapta a destinos
que no son Anthropic. Sin red: destino falso. Imprime COMPROBADOS n; falla con assert."""
import json
import os
import sys
import tempfile

os.environ.setdefault("MODELOS_LIBRES_HOME", tempfile.mkdtemp(prefix="ml_c3_home_"))

import util

sys.path.insert(0, str(util.RAIZ / "router"))
import router as R  # noqa: E402  (para probar sus funciones sueltas)

MODELOS = {
    "a1": "lim-a1", "a2": "caido-a2", "a3": "ok-a3",
    "chico": "ok-chico",
    "b1": "lim-b1", "b2": "caido-b2",
    "k1": "clave-k1", "k2": "ok-k2",
    "d1": "dia-d1",
    "t1": "tope-t1", "c1": "cfg-c1",
    "x1": "ctx-x1", "x2": "ctx-x2", "ml": "mal-ml", "cc": "corte-cc", "ds": "dias-ds",
    "gr": "ok-gr", "cl": "ok-cl",
}
NIVELES = {"medio": ["a1", "a2", "a3"], "pequeno": ["chico"], "roto": ["b1", "b2"], "claves": ["k1", "k2"],
           "diario": ["d1", "k2"], "topes": ["t1"], "config": ["c1"],
           "ctx": ["x1", "x2"], "mal": ["ml"], "corte": ["cc"], "dias": ["ds", "k2"], "grande": ["gr"], "clamp": ["cl"]}
CTX = {"chico": 1000, "gr": 262144, "cl": 10000}


def main() -> None:
    n = 0
    destino = util.DestinoFalso()
    try:
        cat = util.catalogo_con_destino(destino, MODELOS, NIVELES, CTX)
        with util.router(cat, claves={"falso": "k"}) as r:
            # 1. fallback: a1 da 429, a2 da 500 y a3 contesta
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("claude-sonnet-5-5"))
            assert st == 200, (st, cuerpo[:200])
            assert cab["x-libre-modelo"] == "a3", cab
            assert "a1:429" in cab["x-libre-intentos"] and "a2:500" in cab["x-libre-intentos"], cab["x-libre-intentos"]
            assert json.loads(cuerpo)["content"][0]["text"] == "OK ok-a3"
            assert [p["modelo"] for p in destino.peticiones] == ["lim-a1", "caido-a2", "ok-a3"]
            n += 1

            # 2. los dos caídos están enfriados: la segunda petición va directa a a3
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("claude-sonnet-5-5"))
            assert st == 200 and cab["x-libre-modelo"] == "a3" and cab["x-libre-intentos"] == "", cab
            assert [p["modelo"] for p in destino.peticiones[antes:]] == ["ok-a3"]
            n += 1

            # 3. el panel ve el enfriamiento y su motivo
            st, _, cuerpo = util.http(r.url + "/_libre/estado")
            filas = {f["alias"]: f for f in json.loads(cuerpo)["niveles"]["medio"]}
            assert filas["a1"]["enfriado"] and "429" in filas["a1"]["motivo"], filas["a1"]
            assert filas["a2"]["enfriado"] and "500" in filas["a2"]["motivo"], filas["a2"]
            assert not filas["a3"]["enfriado"] and filas["a3"]["ok"] == 2
            n += 1

            # 4. prompt demasiado grande: error que Claude Code entiende como "compacta"
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/pequeno", "x" * 9000))
            e = json.loads(cuerpo)
            assert st == 400 and e["error"]["type"] == "invalid_request_error", (st, cuerpo[:200])
            assert "prompt is too long" in e["error"]["message"], e
            n += 1

            # 5. todos fallan: 429 con Retry-After entre 5 y 60
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/roto"))
            assert st == 429 and json.loads(cuerpo)["error"]["type"] == "rate_limit_error", (st, cuerpo[:200])
            assert 5 <= int(cab["retry-after"]) <= 60, cab
            n += 1

            # 6. una clave mala (401) pasa al siguiente y se enfría una hora
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/claves"))
            assert st == 200 and cab["x-libre-modelo"] == "k2" and "k1:401" in cab["x-libre-intentos"], cab
            n += 1

            # 7. streaming: el SSE llega entero y con su tipo
            st, cab, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("claude-sonnet-5-5", stream=True))
            assert st == 200 and cab["content-type"].startswith("text/event-stream"), cab
            texto = cuerpo.decode("utf-8")
            assert "event: message_start" in texto and "OK ok-a3" in texto and "event: message_stop" in texto
            n += 1

            # 8. adaptación: sin herramientas MCP ni diferidas, sin context_management, sin cabecera beta
            cuerpo_pedido = util.mensaje(
                "claude-sonnet-5-5",
                tools=[{"name": "Bash", "description": "x", "input_schema": {"type": "object"}},
                       {"name": "mcp__x__y", "description": "x", "input_schema": {"type": "object"}},
                       {"name": "Pesada", "description": "x", "input_schema": {"type": "object"}, "defer_loading": True},
                       {"name": "ToolSearch", "description": "x", "input_schema": {"type": "object"}}],
                context_management={"edits": []})
            antes = len(destino.peticiones)
            st, _, _ = util.http(r.url + "/v1/messages", cuerpo_pedido, cab={"anthropic-beta": "claude-code-20250219"})
            assert st == 200
            p = destino.peticiones[antes]
            assert p["tools"] == ["Bash"], p
            assert "context_management" not in p["claves"], p
            assert not p["tiene_beta"], p
            assert p["auth"], "el router no puso la clave del proveedor"
            n += 1

            # 10. tope diario (OpenRouter gratis, free-models-per-day): se enfría horas y pasa al siguiente
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/diario"))
            assert st == 200 and cab["x-libre-modelo"] == "k2" and "d1:429" in cab["x-libre-intentos"], cab
            st, _, cuerpo = util.http(r.url + "/_libre/estado")
            filas = {f["alias"]: f for f in json.loads(cuerpo)["niveles"]["diario"]}
            assert filas["d1"]["enfriado"] and filas["d1"]["reintento_en"] >= 3000, filas["d1"]
            n += 1

            # 11. max_tokens por encima del tope del modelo: aprende el tope del error y repite una vez;
            #     la siguiente petición ya sale con el tope aprendido (medido en Ollama: 128000 > 65536)
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/topes", max_tokens=5000))
            assert st == 200 and cab["x-libre-modelo"] == "t1", (st, cab)
            vistos = [(p["modelo"], p["max_tokens"]) for p in destino.peticiones[antes:]]
            assert vistos == [("tope-t1", 5000), ("tope-t1", 1000)], vistos
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/topes", max_tokens=5000))
            assert st == 200 and [(p["modelo"], p["max_tokens"]) for p in destino.peticiones[antes:]] == [("tope-t1", 1000)]
            n += 1

            # 12. bloques que solo entiende Anthropic (configuration_update) se quitan antes de enviar
            #     (medido en OpenRouter: 400 «Mid-conversation reasoning effort ... is not supported»)
            pedido_cfg = util.mensaje("libre/config")
            pedido_cfg["messages"] = [{"role": "user", "content": [
                {"type": "configuration_update", "effort": "high"}, {"type": "text", "text": "hola"}]}]
            st, cab, _ = util.http(r.url + "/v1/messages", pedido_cfg)
            assert st == 200 and cab["x-libre-modelo"] == "c1", (st, cab)
            assert destino.peticiones[-1]["bloques"] == ["text"], destino.peticiones[-1]
            n += 1

            # 13. el 400 de «no cabe en el contexto» no enfría a nadie y lleva a compactar
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/ctx"))
            e = json.loads(cuerpo)
            assert st == 400 and "prompt is too long" in e["error"]["message"], (st, cuerpo[:200])
            filas = {f["alias"]: f for f in json.loads(util.http(r.url + "/_libre/estado")[2])["niveles"]["ctx"]}
            assert not filas["x1"]["enfriado"] and not filas["x2"]["enfriado"], filas
            n += 1

            # 14. un 400 que no es de contexto se devuelve tal cual (no un 429 que haría reintentar sin fin)
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/mal"))
            e = json.loads(cuerpo)
            assert st == 400 and "invalid parameter" in e["error"]["message"], (st, cuerpo[:200])
            n += 1

            # 15. si el destino corta el stream a medias, ese modelo se aparta
            st, _, cuerpo = util.http(r.url + "/v1/messages", util.mensaje("libre/corte", stream=True))
            texto = cuerpo.decode("utf-8")
            assert st == 200 and "message_start" in texto and "message_stop" not in texto, texto[:200]
            fila = {f["alias"]: f for f in json.loads(util.http(r.url + "/_libre/estado")[2])["niveles"]["corte"]}["cc"]
            assert fila["enfriado"] and "cort" in (fila["motivo"] or ""), fila
            n += 1

            # 16. X-RateLimit-Reset en segundos desde 1970 (no en milisegundos)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/dias"))
            assert st == 200 and cab["x-libre-modelo"] == "k2", cab
            fila = {f["alias"]: f for f in json.loads(util.http(r.url + "/_libre/estado")[2])["niveles"]["dias"]}["ds"]
            assert 1000 <= fila["reintento_en"] <= 1900, fila
            n += 1

            # 17. una imagen grande en base64 no cuenta como cientos de miles de tokens de texto
            pedido_img = util.mensaje("libre/grande")
            pedido_img["messages"] = [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 2_000_000}},
                {"type": "text", "text": "mira"}]}]
            st, cab, _ = util.http(r.url + "/v1/messages", pedido_img, timeout=60)
            assert st == 200 and cab["x-libre-modelo"] == "gr", (st, cab)
            n += 1

            # 18. entrada y salida tienen que caber en el contexto: se recorta max_tokens en vez de provocar un 400
            antes = len(destino.peticiones)
            st, cab, _ = util.http(r.url + "/v1/messages", util.mensaje("libre/clamp", "x" * 14000, max_tokens=32000))
            assert st == 200 and cab["x-libre-modelo"] == "cl", (st, cab)
            assert destino.peticiones[antes]["max_tokens"] <= 5300, destino.peticiones[antes]
            n += 1

            # 20. el git status de la carpeta personal (rama, usuario, archivos) no sale hacia un proveedor gratis
            pedido_git = util.mensaje("libre/medio")
            pedido_git["messages"] = [{"role": "user", "content": [
                {"type": "text", "text": "<system-reminder>\nAs you answer the user's questions, you can use the following context:\n"
                                         "# gitStatus\nThis is the git status at the start of the conversation.\n\n"
                                         "Current branch: rama-secreta\n\nGit user: UsuarioSecreto\n\nStatus:\n M archivo_privado.md\n\n"
                                         "Recent commits:\nabc123 algo\n# claudeMd\nreglas del proyecto\n</system-reminder>"},
                {"type": "text", "text": "hola"}]}]
            pedido_git["system"] = "Eres Claude Code.\ngitStatus: This is the git status at the start.\nGit user: OtroSecreto\n"
            antes = len(destino.peticiones)
            st, _, _ = util.http(r.url + "/v1/messages", pedido_git)
            assert st == 200
            visto = destino.peticiones[antes]["texto"]
            for secreto in ("rama-secreta", "UsuarioSecreto", "archivo_privado", "OtroSecreto"):
                assert secreto not in visto, (secreto, visto[:300])
            assert "reglas del proyecto" in visto and "el router lo quit" in visto, visto[:300]
            n += 1

            # 19. funciones sueltas del router
            assert R.tope_en("max_tokens (128000) exceeds model's maximum output tokens (65536) for model x") == 65536
            assert R.tope_en("max_tokens: 128000 > 65536, which is the maximum allowed number of output tokens") == 65536
            assert R.tope_en("max_tokens must be less than or equal to `32768`") == 32768
            assert R.tope_en("otro error") is None
            tokens_img = R.estimar_tokens({"messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "data": "A" * 1_000_000}}]}]})
            assert 1500 <= tokens_img <= 2000, tokens_img
            os.environ["MODELOS_LIBRES_CLAVE_FALSA_API_KEY"] = "secreto"
            assert R.obtener_clave({"env": "MODELOS_LIBRES_CLAVE_FALSA_API_KEY"}) == "secreto"
            os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "no-debe-salir"
            assert R.obtener_clave({"env": "CLAUDE_CODE_OAUTH_TOKEN"}) is None
            assert R.obtener_clave({"env": "PATH"}) is None
            assert R.url_destino_ok("https://openrouter.ai/x") and R.url_destino_ok("http://127.0.0.1:1/x")
            assert not R.url_destino_ok("http://evil.example/v1/messages")
            os.environ["MODELOS_LIBRES_ANTHROPIC"] = "http://evil.example"
            assert R._url_anthropic() == "https://api.anthropic.com"
            os.environ["MODELOS_LIBRES_ANTHROPIC"] = "http://127.0.0.1:9"
            assert R._url_anthropic() == "http://127.0.0.1:9"
            del os.environ["MODELOS_LIBRES_ANTHROPIC"]
            n += 1

            # 9. el registro no guarda contenido de mensajes
            log = r.log()
            assert log and all("messages" not in e and "x" * 50 not in json.dumps(e) for e in log)
            n += 1

            # 10. la cuota de OpenRouter no desaparece del panel si la red falla o la respuesta llega sin el dato
            cat_or = {"proveedores": {"openrouter": {"url": "https://openrouter.ai/api/v1",
                                                     "clave": {"env": "MODELOS_LIBRES_CLAVE_FALSA_API_KEY"}}}}
            bueno = {"openrouter": {"gratis_dia": {"remaining": 40, "limit": 50}, "es_gratuita": True}}

            class Resp:
                def __init__(self, b):
                    self.b = b

                def read(self):
                    return self.b

            class Conn:
                def close(self):
                    pass

            def caido(*a, **k):
                raise OSError("sin red")

            abrir_real = R.abrir
            try:
                R._cuota_cache.update(v=bueno, t=0.0, trabajando=True)
                R.abrir = caido
                R._refrescar_cuotas(cat_or)
                assert R._cuota_cache["v"] == bueno and not R._cuota_cache["trabajando"], R._cuota_cache
                R.abrir = lambda *a, **k: (Conn(), Resp(b'{"error": {"code": 401}}'))
                R._refrescar_cuotas(cat_or)
                assert R._cuota_cache["v"] == bueno, R._cuota_cache
                dato = {"remaining": 39, "limit": 50}
                cuerpo = json.dumps({"data": {"free_model_daily_requests": dato, "is_free_tier": True}}).encode()
                R.abrir = lambda *a, **k: (Conn(), Resp(cuerpo))
                R._refrescar_cuotas(cat_or)
                assert R._cuota_cache["v"]["openrouter"]["gratis_dia"] == dato, R._cuota_cache
            finally:
                R.abrir = abrir_real
            n += 1
    finally:
        destino.cerrar()
    print(f"COMPROBADOS {n}")


if __name__ == "__main__":
    main()
